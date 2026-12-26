"""既稿の章境界を組み直す。保存前に全候補を検証し、中断時は旧版へ戻す。"""
from __future__ import annotations

import argparse
import difflib
from collections import defaultdict
from contextlib import contextmanager
import json
from dataclasses import asdict
from pathlib import Path
import re
import sys
from typing import Any

import chapter_status
import inspection_flags
from goal_status import judge_scene
import novel_meta_char_table as counts
import novel_meta_check as meta
import novel_pending_work as pending
from novel_migration_audit import read_file
from novel_work_format import _expectation_check
import story_reflection_op as story
from console_io import configure_stdio_utf8
from fixed_dialogue import MARKER, preserves_dialogue
from novel_chapter_arrange import chapters, references, items, changed_items
from novel_char_count import strip_yaml_front_matter
from work_paths import new_only_location, iter_unit_ids, resolve_unit, WorkPathError

DESIGN = "design_specification.md"
META = "_meta.md"
TEXT = "_novel_text"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def encoded(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2).encode("utf8")


def read(path):
    return path.read_text(encoding="utf-8-sig")


def regular(path):
    require(not path.is_symlink() and path.resolve() == path.absolute(), f"リンク先は対象外 {path}")


def body_number(name):
    """本文ファイル名から (章, 節) を読む。規則外の名前は止める。"""
    number = story.parse_body_filename(name)
    if number is None:
        raise ValueError(f"対象不明 {Path(name).name}")
    return number


def inventory(root):
    files = {}
    regular(root)
    regular(root / TEXT)
    for path in (root / TEXT).iterdir():
        if path.name.lower().startswith("novel_text") and path.suffix.lower() == ".md":
            body_number(path.name)
            regular(path)
            files[f"{TEXT}/{path.name}"] = story.sha256_file(path)
    for name in (DESIGN, META, "config.md", "proposal.md"):
        if name == "proposal.md" and not (root / name).exists():
            continue
        regular(root / name)
        files[name] = story.sha256_file(root / name)
    return files


def inspect_work(work):
    """場面ごとの最新 run と再構成で見直す計測資料。既存の判定器を使う。"""
    flags = inspection_flags.load_inspection_flags(work / "config.md")
    inspection_flags.require_linked_inspection_flags(flags)
    scenes = []
    for scene in sorted(set(iter_unit_ids(work, "writing")) | set(iter_unit_ids(work, "metron"))):
        match = re.match(r"ch(\d+)-", scene)
        state: dict[str, Any] = asdict(judge_scene(work, scene, int(match[1]))) if match else {"scene_id": scene}
        folder = resolve_unit(work, "metron", scene).base
        state["materials"] = [name for name in ("beats.yaml", "contract.yaml", "episodes.yaml")
                              if (folder / name).is_file()]
        scenes.append(state)
    return dict(metron=flags.metron.value, chronos=flags.chronos.value, scenes=scenes,
                pending=asdict(pending.collect(work)), drafts=groups(inventory(work)))


def preflight(work, record):
    result = pending.collect(work)
    own = (record / "mapping.md").relative_to(work).as_posix()
    require(not result.errors and not result.chapter_items and
            not any(item.source != own for item in result.work_items), "途中作業または読取エラーを先に確認")
    flags = inspection_flags.load_inspection_flags(work / "config.md")
    inspection_flags.require_linked_inspection_flags(flags)
    require(flags.metron != inspection_flags.InspectionFlag.ON,
            "METRON ON は writing_bridge の publish が必要。既稿の直接保存を停止")
    # 既存の計測と執筆接続を別の章に帰属させない。
    for kind in ("writing", "metron"):
        require(not iter_unit_ids(work, kind), f"{kind} の記録あり。稼働状況を確認し、記録を継承しない比較枝で実施")
    require(not any((work / "chronos").rglob("*.yaml")), "CHRONOS の旧記録を継承しない比較枝で実施")


def set_state(record, state):
    path = record / "mapping.md"
    rest = read(path).partition("\n")[2] if path.exists() else ""
    story.atomic_write_text(path, f"状態: {state}\n" + rest)


@contextmanager
def batch_guard(work, record, *, recover=False):
    """同じ作業の強制終了で残ったロックだけ、OS 排他を再取得して復旧する。"""
    paths = story.NovelPaths(work)
    op_id = "chapter-arrange-" + record.name
    if recover and paths.lock.exists():
        held = story.hold_existing_lock(paths)
        if held.operation_id != op_id:
            held.close_fd()
            raise ValueError("別の反映操作がロックを保持")
    else:
        held = story.acquire_lock(paths, op_id)
    try:
        state = story.classify_state(current=story.load_current(paths.current),
                                     journal=story.parse_journal(paths.journal),
                                     lock=held.payload, own_lock_id=op_id,
                                     design_hash=story.sha256_file(paths.design))
        require(state["verdict"] in {"missing", "terminal", "terminal_match"},
                "ストーリー反映の未完了操作を確認")
        yield
    finally:
        require(story.unlink_owned_lock(held), "ストーリー反映の排他を解除できない")


def prepare(work, record, first, last):
    if first is None or last is None or not 1 <= first <= last:
        raise ValueError("旧章の範囲を指定")
    with batch_guard(work, record):
        preflight(work, record)
        files = inventory(work)
        require(last <= len(chapters(read(work / DESIGN))), "対象章なし")
        require(set(range(first, last + 1)) <= groups(files).keys(), "既稿のある連続範囲を指定")
        record.mkdir(parents=True, exist_ok=False)
        for name, digest in files.items():
            data = (work / name).read_bytes()
            require(story.sha256_bytes(data) == digest, f"退避中に変更 {name}")
            for side in ("before", "after"):
                story.atomic_write_bytes(record / side / name, data)
        story.atomic_write_bytes(record / "base.json", encoded(dict(first=first, last=last, files=files)))
        # 退避が完了してから途中作業として公開する。
        story.atomic_write_text(record / "mapping.md", f"状態: 準備中\n旧対象: 第{first}〜{last}章\n")
        return {"record": str(record), "state": "準備中"}


def groups(files):
    result = defaultdict(dict)
    for name in files:
        if name.startswith(TEXT + "/"):
            n, section = body_number(name)
            part = section or 0
            require(n > 0 and section != 0 and part not in result[n], f"本文番号の重複・不正 {name}")
            result[n][part] = name
    for n, parts in result.items():
        require(set(parts) == {0} or sorted(parts) == list(range(1, len(parts) + 1)),
                f"第{n}章の通常稿と分割稿の混在・欠番")
    return {n: [parts[k] for k in sorted(parts)] for n, parts in sorted(result.items())}


CHAPTER_TITLE = re.compile(r"^[ \t]{0,3}#{1,6}[ \t　]*第[ \t　]*(\d+)[ \t　]*章[^\r\n]*", re.M)


def split_heading(text, name):
    body = strip_yaml_front_matter(text)
    front = text[:len(text) - len(body)]
    matches = list(CHAPTER_TITLE.finditer(body))
    if not matches:
        return front, "", body
    heading = matches[0]
    require(len(matches) == 1 and not body[:heading.start()].strip(), f"章見出しは先頭に一つだけ {name}")
    require(int(heading[1]) == body_number(name)[0], f"章見出しとファイルの章番号が不一致 {name}")
    tail = body[heading.end():]
    return front, heading[0], body[:heading.start()] + tail.removeprefix("\n")


def draft_layout(root, name):
    front, title, body = split_heading(read(root / name), name)
    return dict(heading=title, front_matter=front,
                blank_lines=[i for i, s in enumerate(body.splitlines(), 1) if not s.strip()])


def review_diff(before, after, old, new):
    review = {}
    for name in (DESIGN, META):
        review[name] = list(difflib.unified_diff(
            read(before / name).splitlines(), read(after / name).splitlines(),
            fromfile="before/" + name, tofile="after/" + name, lineterm=""))
    for name in differences(old, new):
        if not name.startswith(TEXT + "/"):
            continue
        a = draft_layout(before, name) if name in old else {}
        b = draft_layout(after, name) if name in new else {}
        changes = {key: {"before": a.get(key), "after": b.get(key)}
                   for key in sorted(a.keys() | b.keys()) if a.get(key) != b.get(key)}
        if changes:
            review[name] = changes
    return review


def inspect_side(root, files, first, end, mode):
    design = read(root / DESIGN)
    blocks = chapters(design)
    bodies = groups(files)
    paragraphs, evidence, spans = [], {}, {}
    for n, names in bodies.items():
        if not first <= n <= end:
            continue
        require(n in blocks, f"第{n}章の設計なし")
        start = len(paragraphs)
        by_target = defaultdict(list)
        for name in names:
            target = story.resolve_target(design, name)
            require(target["ok"], f"章・項の解決不能 {name}")
            by_target[target["label"]].append(name)
            _, _, text = split_heading(read(root / name), name)
            scan = chapter_status.scan(text)
            expected = int(mode == "TEXT" and name == names[-1])
            require(not scan.errors and len(scan.blocks) == expected, f"章末表示の数・位置を確認 {name}")
            if scan.blocks:
                block = scan.blocks[0]
                require(block.content.strip() and not text[block.end:].strip(), f"章末表示を確認 {name}")
                text = text[:block.start]
            lines = [line for line in text.splitlines() if line.strip()]
            require(lines, f"本文が空 {name}")
            paragraphs.extend(lines)
        spans[n] = [start + 1, len(paragraphs)]
        require(preserves_dialogue("\n".join(paragraphs[start:]), story.chapter_fixed_dialogue(design, n)),
                f"第{n}章の確定台詞が本文と不一致")
        for label, paths in by_target.items():
            # 一つの証跡に複数の解決先を混ぜない。候補も独立した作品として採取する。
            evidence[label] = story.cmd_evidence(
                story.NovelPaths(root), paths, intended_design=root / DESIGN, intended_meta=root / META
            )["evidence"]
    return paragraphs, spans, evidence


def validate(record, base, new):
    old = base["files"]
    first, last = base["first"], base["last"]
    before, after = record / "before", record / "after"
    story.check_watchlist(before / META, (after / META).read_bytes())
    require(old["config.md"] == new["config.md"], "設定変更は別作業")
    require(old.get("proposal.md") == new.get("proposal.md"), "企画書の変更は別作業")
    if "proposal.md" in old:
        def payoff(root):
            return _expectation_check("読者の期待と回収計画",
                                      {n: read_file(root / n) for n in ("proposal.md", DESIGN)})
        if payoff(before)[0] == "ok":
            state, message = payoff(after)
            require(state == "ok", message)
    require(old[DESIGN] != new[DESIGN] and old[META] != new[META], "設計と進捗を両方更新する")
    a, b = read(before / DESIGN), read(after / DESIGN)
    blocks, proposed = chapters(a), chapters(b)
    delta = len(proposed) - len(blocks)
    end = last + delta
    require(end >= first, "統合後に残す隣章を範囲に含める")
    require(MARKER.findall(a) == MARKER.findall(b), "確定台詞の原文・発話順を保持する")
    for n, block in blocks.items():
        if first <= n <= last:
            continue
        target = n if n < first else n + delta
        require(references(proposed[target]) == references(block), f"対象外の設計変更 第{n}章")
    source = items(blocks, first, last)
    dest = items(proposed, first, end, candidate=True)
    changes_path = record / "changes.json"
    regular(changes_path)
    changes = None
    if changes_path.exists():
        changes = json.loads(read(changes_path))
        changed_items(source, dest, changes)
    else:
        require([references(x[2]) for x in source] == [references(x[2]) for x in dest],
                "設計の章項の欠落・追加・変更。承認された変更は changes.json に明示")
    left, right = groups(old), groups(new)
    for n in left.keys() | right.keys():
        if n < first or (not delta and n > last):
            require(left.get(n) == right.get(n) and all(old[k] == new[k] for k in left[n]),
                    f"対象外の本文変更 第{n}章")
    if delta:
        for n in range(last + 1, len(blocks) + 1):
            src_names, dst_names = left.get(n, []), right.get(n + delta, [])
            require(len(src_names) == len(dst_names), f"後続章の分割数を確認 第{n}章")
            for src_name, dst_name in zip(src_names, dst_names):
                fm1, _, text1 = split_heading(read(before / src_name), src_name)
                fm2, _, text2 = split_heading(read(after / dst_name), dst_name)
                require((fm1, text1) == (fm2, text2), f"後続章は改番だけにする 第{n}章")
    require(all(n in left for n in range(first, last + 1)) and
            all(n in right for n in range(first, end + 1)), "既稿の連続した範囲を指定")
    require(max(left) <= len(blocks) and right and max(right) <= len(proposed), "設計外の本文")
    mode = chapter_status.load_chapter_status(after / "config.md").mode.value
    src, src_spans, src_proof = inspect_side(before, old, first, len(blocks) if delta else last, mode)
    dst, dst_spans, dst_proof = inspect_side(after, new, first, len(proposed) if delta else end, mode)
    require(src == dst, "本文の欠落・重複・順序・文言変更を確認")
    require(src_spans != dst_spans or left != right, "本文の所属変更なし")
    for n in dst_spans:
        if n <= end and src_spans.get(n) != dst_spans[n]:
            require(blocks.get(n) != proposed[n], f"第{n}章の確定出来事と実文字数を更新")
    md = read(after / META)
    sync = meta.machine_records(md)["story_sync"]
    require(len(sync) == 1 and f"op={record.name}" in sync[0].split(),
            "出来事同期に今回の記録名を記す")
    rows = counts.measure_chapters(after)
    actual = {r["chapter"]: r["chars"] for r in rows}
    table = counts.extract_table_section(md) or ""
    states = counts.parse_status_map(table)
    require(set(actual) == set(states), "章別文字数表の各章の状態を確認")
    for row in rows:
        label, body = re.escape(row["label"]), re.escape(row["body"])
        require(re.search(rf"^\s*\|\s*{label}\s*\|\s*{body}\s*\|", table, re.M),
                f"章別文字数表の本文名を確認 {row['body']}")
    old_md = read(before / META)
    old_records, new_records = meta.machine_records(old_md), meta.machine_records(md)
    for key in ("goal_block", "evaluation_rows"):
        require(old_records[key] == new_records[key],
                "既存の評価・goal 履歴を保護する")
    require(meta.check_text(old_md).form == meta.check_text(md).form, "進捗ファイルの形式が変化")
    require(counts.parse_table_rows(table) == (actual, sum(actual.values())),
            f"章別文字数表と合計を再計測 {actual}")
    transfers = []
    for old_n, (lo, hi) in src_spans.items():
        for new_n, (start, stop) in dst_spans.items():
            a1, a2 = max(lo, start), min(hi, stop)
            if a1 <= a2:
                transfers.append(dict(old=old_n, new=new_n, old_lines=[a1-lo+1, a2-lo+1],
                                      new_lines=[a1-start+1, a2-start+1]))
    return dict(before=src_proof, after=dst_proof, transfers=transfers, chars=actual, changes=changes,
                invalidated=dict(old_chapters=list(src_spans), new_chapters=list(dst_spans)))


def differences(old, new):
    # 本文を先に揃え、正本の進捗を最後に確定。削除は新しい本文の保存後。
    texts = sorted(k for k in old.keys() | new.keys()
                   if k.startswith(TEXT + "/") and old.get(k) != new.get(k))
    return sorted(texts, key=lambda k: k not in new) + [DESIGN, META]


def install(work, source, name, expected, target):
    path = work / name
    regular(path)
    current = story.sha256_file(path) if path.exists() else None
    if current == target:
        return
    require(current == expected, f"外部変更のため上書きしない {name}")
    if target is None:
        path.unlink()
    else:
        data = (source / name).read_bytes()
        require(story.sha256_bytes(data) == target, f"候補または退避が変化 {name}")
        story.atomic_write_bytes(path, data)


def rollback(work, record, old, new):
    current = inventory(work)
    for name in current.keys() | old.keys() | new.keys():
        require(current.get(name) in (old.get(name), new.get(name)), f"外部変更を保護 {name}")
    for name in reversed(differences(old, new)):
        install(work, record / "before", name, new.get(name), old.get(name))
    require(inventory(work) == old, "復元未完了")
    set_state(record, "取消済み")


def run(work, record, action, approval=None):
    for name in ("mapping.md", "base.json", "batch.json", "before", "after"):
        regular(record / name)
    state = read(record / "mapping.md").splitlines()[0]
    require(state in {"状態: 準備中", "状態: 未完了"}, "終了済みまたは状態不明")
    if (action == "recover" and state == "状態: 準備中" and not (record / "base.json").exists()
            and not (record / "batch.json").exists()):
        require("旧対象:" in read(record / "mapping.md"), "既稿の準備記録を確認")
        set_state(record, "取消済み")
        return {"state": "取消済み"}
    base = json.loads(read(record / "base.json"))
    old = inventory(record / "before")
    require(old == base["files"], "退避の不一致")
    current = inventory(work)
    journal = record / "batch.json"
    if action == "recover":
        if journal.exists():
            saved = json.loads(read(journal))
            require(saved["base"] == base, "退避と反映記録が不一致")
            # 復元に変更案のファイルは不要。記録から扱えるパスを限定する。
            new = saved["new"]
            require(isinstance(new, dict) and all(
                name in {DESIGN, META, "config.md", "proposal.md"} or re.fullmatch(r"_novel_text/novel_text\d+(?:_\d+)?\.md", name)
                for name in new), "反映記録のパスが不正")
            require(all(name in new for name in (DESIGN, META, "config.md")), "反映記録の不足")
            rollback(work, record, old, new)
        else:
            require(current == old, "保存記録がなく正本が不一致")
            set_state(record, "取消済み")
        return {"state": "取消済み"}
    require(not journal.exists() and state == "状態: 準備中", "中断記録あり。recover で旧版へ復元")
    require(current == old, "退避後に正本が変更された")
    preflight(work, record)
    new = inventory(record / "after")
    evidence = validate(record, base, new)
    note = read(record / "mapping.md")
    for key in ("承認範囲", "照合済み"):
        require(re.search(rf"^{key}:[ \t]*\S", note, re.M), f"対応表に{key}の内容を記録")
    batch = dict(base=base, new=new, evidence=evidence, record=record.name, mapping=note)
    token = story.sha256_bytes(encoded(batch))
    names = differences(old, new)
    if action == "check":
        return dict(approval=token, files=names, evidence=evidence,
                    review={"要確認": review_diff(record / "before", record / "after", old, new)})
    require(action == "apply" and approval == token, "検査時の承認範囲・変更案と不一致")
    require(inventory(work) == old and inventory(record / "before") == old and
            inventory(record / "after") == new and read(record / "mapping.md") == note, "検証中に変更あり")
    preflight(work, record)
    batch["files"] = names
    story.atomic_write_bytes(journal, encoded(batch))
    set_state(record, "未完了")
    try:
        for name in names:
            install(work, record / "after", name, old.get(name), new.get(name))
        require(inventory(work) == new, "保存後の不一致")
        set_state(record, "反映済み")
    except Exception:
        rollback(work, record, old, new)
        raise
    return dict(state="反映済み", files=names, chars=evidence["chars"], invalidated=evidence["invalidated"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["inspect", "prepare", "check", "apply", "recover"])
    parser.add_argument("work", type=Path)
    parser.add_argument("record", nargs="?", help="作品内で一意の作業名")
    parser.add_argument("--first", type=int)
    parser.add_argument("--last", type=int)
    parser.add_argument("--approved", help="check が返した approval")
    args = parser.parse_args(argv)
    try:
        work = args.work.resolve(strict=True)
        if args.action == "inspect":
            print(json.dumps(inspect_work(work), ensure_ascii=False, indent=2))
            return 0
        require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", args.record or ""), "作業名を確認")
        require((work / DESIGN).is_file() and (work / META).is_file(), "作品の設計書または進捗がない")
        record = new_only_location(work, "chapter_arrange") / args.record
        regular(record)
        if args.action == "prepare":
            result = prepare(work, record, args.first, args.last)
        elif args.action == "check":
            result = run(work, record, "check")
        else:
            with batch_guard(work, record, recover=args.action == "recover"):
                result = run(work, record, args.action, args.approved)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, OSError, KeyError, IndexError, TypeError, story.OpError,
            meta.MetaError, WorkPathError) as exc:
        print(f"反映停止 {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    configure_stdio_utf8()
    raise SystemExit(main())
