#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""作品の途中の作業を集める（読み取り専用）。

Usage:
    uv run python tools/novel_pending_work.py novels/164_作品名
    uv run python tools/novel_pending_work.py novels/164_作品名 --json

定義は friendly-entry「途中の章を先に見る」。集めるもの:

- 章の途中の作業
  - loop: 未完了の `loop.md`（次の段が手渡し待ちなら handoff）
  - held: goal の `triage.md` と、未完了の評価ループの `triage_r*.md` に残る未返答の保留（区分が `保留（…）` のままの行）
  - adopted_unfinished: 区分が `反映（お任せ採用）` / `反映（goal 自動採用）` / `承認（…）` で、`[反映済み]` の印が無い行
    （`[段] 保存/検証/同期` の印から次の段を出す）
  - adopted_check: 採用・承認の行で、段の印が無い・成功を示していない・[反映済み] なのに段が欠ける行（元の記録を確かめる）
  - held_check: `保留（…）` のままメモに「承認」「却下」らしい語がある行（古い書式で返答済みかもしれない。元の判断を確かめる）
- 作品の途中の作業
  - dialogue_flow: 全体の会話の見直しの `findings.md` で状態が `未完了` か `案待ち`
  - character_preview: `CHARACTER_PREVIEW` が IMAGE / TAG で、確認完了・タグ作成済み（TAG）・明示スキップでないもの。記録が無ければ設定から未着手。読込エラーは errors（未着手にしない）

読むのは novel-review-loop「採否表の行の記録」の区分と印だけで、メモの自由な語では判定しない。
評価の作業フォルダは work_paths で新旧の置き場の全日付と、移行中の印がある日付を見る（前日以前も対象）。
置き場の競合・移行中・読めないファイルは「なし」にせず errors に入れ、終了コード 2 を返す。
判断（採るか、どう答えるか）はしない。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

from work_paths import WorkPathError, iter_unit_ids, new_only_location, resolve_unit  # noqa: E402

KIND_LABEL = {
    "chapter_arrange": "章構成の反映",
    "loop": "未完了の評価ループ",
    "handoff": "評価2の手渡し待ち",
    "held": "未返答の保留",
    "adopted_unfinished": "反映途中の採用・承認",
    "adopted_check": "採用・承認の記録を確かめる",
    "held_check": "返答済みかもしれない保留（元の判断を確かめる）",
    "dialogue_flow": "全体の会話の見直し",
    "character_preview": "本編起草前の人物プレビュー",
}

_CHAPTER_RE = re.compile(r"第\s*([0-9０-９]+)\s*章")
# 値は印のあとの一語（版・run・op、検証は OK）。空白・括弧から先は添え書きとして読まない。
_STEP_RE = re.compile(r"\[段\]\s*(着手|設計|保存|検証|同期)\s*[:：][ \t]*([^\s（(\[|]*)")
_STEPS = ("保存", "検証", "同期")
# 保存の前の段（子エピソードの承認のあとの同期で書く。任意）。着手の値は変更前の版、設計は OK。
_PRE_STEPS = ("着手", "設計")
# 古い書式で返答を自由に書いた可能性のある語。返答済みとは判定せず、確かめる対象として出すためだけに使う。
_LEGACY_ANSWER_RE = re.compile(r"(?<!未)承認(?!待ち)|却下")
_HEADER_LINE_RE = re.compile(r"^\s*(?:[-*]\s*)?([^:：|]+?)\s*[:：]\s*(.*?)\s*$")


@dataclass
class Item:
    kind: str
    chapter: int | None
    source: str
    next_step: str = ""
    detail: str = ""


@dataclass
class Result:
    novel: str
    chapter_items: list[Item] = field(default_factory=list)
    work_items: list[Item] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _to_int(text: str) -> int | None:
    digits = text.translate(str.maketrans("０１２３４５６７８９", "0123456789"))
    match = re.search(r"\d+", digits)
    return int(match.group()) if match else None


def _chapter_in(text: str) -> int | None:
    match = _CHAPTER_RE.search(text)
    return _to_int(match.group(1)) if match else None


def _read(path: Path, work: Path, result: Result) -> str | None:
    try:
        return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as error:
        result.errors.append(f"読めない: {path.relative_to(work).as_posix()} ({error.__class__.__name__})")
        return None


def _headers(text: str) -> dict[str, str]:
    """表より前の「名前: 値」の行を読む（`- 状態: 未完了` の形も読む）。"""
    values: dict[str, str] = {}
    for line in text.splitlines():
        if line.lstrip().startswith("|"):
            break
        match = _HEADER_LINE_RE.match(line)
        if match and match.group(1) not in values:
            values[match.group(1).strip()] = match.group(2)
    return values


def _cells(line: str) -> list[str] | None:
    stripped = line.strip()
    if not stripped.startswith("|") or not stripped.endswith("|"):
        return None
    cells = [cell.strip() for cell in stripped[1:-1].split("|")]
    if all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells if cell):
        return None
    return cells


def collect_loop(path: Path, work: Path, result: Result) -> bool:
    """未完了の loop.md を拾う。未完了なら True（同じフォルダの採否表も読む）。"""
    text = _read(path, work, result)
    if text is None:
        return False
    values = _headers(text)
    if values.get("状態", "") != "未完了":
        return False
    next_step = values.get("次の段", "")
    kind = "handoff" if "手渡し" in next_step else "loop"
    result.chapter_items.append(
        Item(kind, _to_int(values.get("対象章", "")), path.relative_to(work).as_posix(), next_step,
             f"作業種別: {values.get('作業種別', '')}"
             + (REJUDGE_NOTE if values.get("再判定待ち", "") == "あり" else ""))
    )
    return True


REJUDGE_STEP = "追加後の再判定"
REJUDGE_NOTE = "。子エピソードの再判定待ち（確認待ちが解消したら先に追加後の再判定）"


def _apply_rejudge(loop_item: Item, rows: list[Item]) -> None:
    """再判定待ち: あり のループで、未返答の保留が残っていなければ次の段を追加後の再判定として出す。

    novel-review-loop「足したあとの再判定」: 確認待ちが解消したら、loop.md の次の段（仕上げ3小段・評価2 など）
    より先に再判定へ進む。loop.md の値は detail に残す（ファイルは書き換えない）。
    """
    if REJUDGE_NOTE not in loop_item.detail or loop_item.kind != "loop":
        return
    if loop_item.next_step == REJUDGE_STEP:
        return
    # 未返答・返答を確かめる行・反映の途中の行が残るあいだは、それが先（loop.md の値のまま）
    if any(item.kind in ("held", "held_check", "adopted_unfinished", "adopted_check") for item in rows):
        return
    loop_item.detail += f"。loop.md の次の段は「{loop_item.next_step or '（空）'}」（再判定が先）"
    loop_item.next_step = REJUDGE_STEP


@dataclass(frozen=True)
class TriageRow:
    chapter: int | None
    category: str
    where: str
    details: str
    memo: str


def triage_rows(text: str):
    """通常とgoalで共用。見出しのない旧表のみ区分・どこ・扱い・メモの順で読む。"""
    chapter = None
    header = None
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            header = None
            if line.startswith("#"):
                number = _chapter_in(line)
                if number is not None:
                    chapter = number
            continue
        cells = _cells(line)
        if not cells:
            continue  # Markdownの区切り行では列の対応を保持
        labels = [v.strip("*` ") for v in cells]
        if "区分" in labels and (header is None or "どこ" in labels or "箇所" in labels):
            header = {v: i for i, v in enumerate(labels)}
            continue
        columns = header or {"区分": 0, "どこ": 1}
        index = columns["区分"]
        if index >= len(cells) or not cells[index]:
            continue
        location = next((columns[k] for k in ("どこ", "箇所", "場所", "対象") if k in columns), None)
        if location is None and index == 0:
            location = 1
        where = cells[location] if location is not None and location < len(cells) else ""
        memo_index = columns.get("メモ", columns.get("備考"))
        if header is None and len(cells) >= 4:
            memo_index = len(cells) - 1
        memo = cells[memo_index] if memo_index is not None and memo_index < len(cells) else ""
        details = " | ".join(v for i, v in enumerate(cells) if i not in (index, location))
        yield TriageRow(_chapter_in(where) or chapter, cells[index], where, details, memo)


def collect_triage(path: Path, work: Path, result: Result) -> None:
    text = _read(path, work, result)
    if text is None:
        return
    for row in triage_rows(text):
        category, where, chapter = row.category, row.where, row.chapter
        rest = f"{where} | {row.details}"
        source = path.relative_to(work).as_posix()
        if category.startswith("保留（"):
            _, _, transition = category.partition("→")
            if _LEGACY_ANSWER_RE.search(row.memo) or _LEGACY_ANSWER_RE.search(transition):
                result.chapter_items.append(
                    Item("held_check", chapter, source, "元の判断を確かめてから区分を移す（採否を決め直さない）",
                         f"{category} {where}。区分の変更履歴かメモに返答らしい語がある（古い書式の可能性）")
                )
            else:
                result.chapter_items.append(Item("held", chapter, source, "返答待ち", f"{category} {where}"))
        elif (
            category.startswith("反映（お任せ採用）")
            or category.startswith("反映（goal 自動採用）")
            or category.startswith("承認（")
        ):
            item = _adopted_item(category, where, rest, chapter, source)
            if item is not None:
                result.chapter_items.append(item)


# 失敗を示す値（値は一語なので、語全体との一致で見る。部分一致では判定しない）
_FAILURE_VALUES = frozenset({"NG", "失敗", "エラー", "ERROR", "FAIL", "FAILED", "FAILURE", "中断", "未了", "未完了"})
# 段を通していないことを示す値。同期の要らない直しでもストーリー反映の op を書く（差分なしでも op はある）ので、成功として読まない。
_ABSENT_VALUES = frozenset({"なし", "無し", "不要", "省略", "-", "—", "ー", "N/A", "NA", "NONE"})
# 正しい途中の状態は、先頭から順にそろった段だけ（保存 → 保存・検証 → 保存・検証・同期）。
_VALID_PREFIXES = tuple(_STEPS[:n] for n in range(1, len(_STEPS) + 1))


def _normalize(value: str) -> str:
    """値の外側のバッククォートと末尾の句読点を外す（Markdown の装飾。部分一致には使わない）。"""
    value = value.strip().rstrip("。、.,;；:：")
    while len(value) >= 2 and value[0] == value[-1] == "`":
        value = value[1:-1].strip()
    return value.rstrip("。、.,;；:：")


def _step_ok(name: str, value: str) -> bool:
    value = _normalize(value)
    if name in ("検証", "設計"):
        return value.upper() == "OK"
    return bool(value) and value.upper() not in _FAILURE_VALUES and value.upper() not in _ABSENT_VALUES


def _split_pre(order: tuple[str, ...]) -> tuple[tuple[str, ...], tuple[str, ...]] | None:
    """先頭の保存の前の段（着手 → 設計の順に一度ずつ、どちらも任意）と残りに分ける。順が崩れていれば None。"""
    index = 0
    pre: list[str] = []
    for name in _PRE_STEPS:
        if index < len(order) and order[index] == name:
            pre.append(name)
            index += 1
    rest = order[index:]
    if any(name in _PRE_STEPS for name in rest):
        return None
    return tuple(pre), rest


def _adopted_item(category: str, where: str, rest: str, chapter: int | None, source: str) -> Item | None:
    """採用・承認の行を段の印で読む。書式・順が合わなければ「確かめる」として返す（完了にしない）。"""
    found = _STEP_RE.findall(rest)
    order = tuple(name for name, _ in found)  # 記録された順（重複・逆順をそのまま残す）
    marked_done = "[反映済み]" in rest
    check = "元の行と退避の版を確かめる（本文を変える前に）"
    if not found:
        note = "[反映済み] はあるが段の印が無い" if marked_done else "段の印が無い（古い書式の可能性）"
        return Item("adopted_check", chapter, source, check, f"{category} {where}。{note}")
    done = "、".join(f"{name}={value.strip() or '（空）'}" for name, value in found)
    bad = [name for name, value in found if not _step_ok(name, value.strip())]
    if bad:
        return Item("adopted_check", chapter, source, check + "（" + "・".join(bad) + "の印が成功を示していない）",
                    f"{category} {where}。段: {done}")
    split = _split_pre(order)
    present = split[1] if split else order
    if split is None or (present and present not in _VALID_PREFIXES):
        return Item("adopted_check", chapter, source, check + "（段が（着手 → 設計 →）保存 → 検証 → 同期の順に一度ずつ記録されていない。保存からやり直さない）",
                    f"{category} {where}。段: {done}")
    if not present:
        pre = split[0]
        if marked_done:
            return Item("adopted_check", chapter, source, check + "（[反映済み] だが保存・検証・同期の印が無い）",
                        f"{category} {where}。段: {done}")
        if pre[-1] == "設計":
            step = "保存から再開（設計・YAML の段は済み。設計の項を足し直さない）"
        else:
            step = ("設計から再開（先に novel_sub_episode_sync_check.py --episode で、設計の項・登録が"
                    "途中まで済んでいないか確かめる。同じ文の項を二重に足さない）")
        return Item("adopted_unfinished", chapter, source, step, f"{category} {where}。済んだ段: {done}")
    if len(present) == len(_STEPS):
        return None if marked_done else Item("adopted_unfinished", chapter, source, "[反映済み] を書く",
                                             f"{category} {where}。済んだ段: {done}")
    if marked_done:
        missing = "・".join(_STEPS[len(present):])
        return Item("adopted_check", chapter, source, check + f"（[反映済み] だが {missing} の印が無い）",
                    f"{category} {where}。段: {done}")
    return Item("adopted_unfinished", chapter, source, f"{_STEPS[len(present)]}から再開",
                f"{category} {where}。済んだ段: {done}")


# 表でなく番号ごとの節で書かれた記録（`- **行の状態**: 案・未返答`）も数える（正本は表。古い・崩れた書き方でも件数を落とさない）。
_STATE_ITEM_RE = re.compile(r"^\s*[-*]\s*\**行の状態\**\s*[:：]\s*\**案・未返答")


def _is_unanswered(line: str) -> bool:
    if "案・未返答" not in line:
        return False
    return _cells(line) is not None or bool(_STATE_ITEM_RE.match(line))


def collect_findings(path: Path, work: Path, result: Result) -> None:
    text = _read(path, work, result)
    if text is None:
        return
    values = _headers(text)
    state = values.get("状態", "")
    if state not in ("未完了", "案待ち"):
        return
    unanswered = sum(1 for line in text.splitlines() if _is_unanswered(line))
    result.work_items.append(
        Item("dialogue_flow", None, path.relative_to(work).as_posix(), values.get("次の段", ""),
             f"状態: {state}。範囲: {values.get('範囲', '')}。未返答の案: {unanswered}件")
    )


def collect(work: Path) -> Result:
    result = Result(novel=work.name)
    days = set(iter_unit_ids(work, "reader"))
    migrating = work / "_work" / ".migrating" / "reader"
    if migrating.is_dir():
        days.update(marker.stem for marker in migrating.glob("*.json"))
    for day in sorted(days):
        try:
            unit = resolve_unit(work, "reader", day)
        except WorkPathError as error:
            result.errors.append(f"{error.code}: reader/{day} {error}")
            continue
        base = unit.base
        for loop in sorted(base.glob("loop_*/loop.md")):
            if collect_loop(loop, work, result):
                loop_item = result.chapter_items[-1]
                start, errors_before = len(result.chapter_items), len(result.errors)
                # 完了したループの採否表は読まない（終わった回の保留・承認を途中の作業に数えない）
                for triage_r in sorted(loop.parent.glob("triage_r*.md")):
                    collect_triage(triage_r, work, result)
                if len(result.errors) == errors_before:  # 読めない採否表があれば未返答を確かめられない
                    _apply_rejudge(loop_item, result.chapter_items[start:])
        triage = base / "triage.md"
        if triage.is_file():
            collect_triage(triage, work, result)
        for findings in sorted(base.glob("dialogue_flow_*/findings.md")):
            collect_findings(findings, work, result)
    collect_chapter_arrange(work, result)
    collect_character_preview(work, result)
    result.chapter_items.sort(key=lambda item: (item.chapter is None, item.chapter or 0, item.source))
    return result


def collect_chapter_arrange(work: Path, result: Result) -> None:
    # 初期の試行記録も、移動や書き換えをせず検出する。
    for root in (new_only_location(work, "chapter_arrange"), work / "_work/chapter-arrange"):
        for path in sorted(root.glob("*/mapping.md")):
            text = _read(path, work, result)
            if text is None:
                continue
            source = path.relative_to(work).as_posix()
            state = _headers(text.lstrip("\ufeff")).get("状態")
            if state in {"反映済み", "取消済み"}:
                continue
            if state not in {"準備中", "未完了"}:
                result.errors.append(f"章構成の反映状態を確認: {source}")
                continue
            result.work_items.append(Item("chapter_arrange", None, source,
                                          "対応表と退避・変更案・正本を照合", state))


def collect_character_preview(work: Path, result: Result) -> None:
    from character_preview import pending_work_item  # noqa: PLC0415

    item, error = pending_work_item(work)
    if error:
        result.errors.append(error)
        return
    if item is None:
        return
    result.work_items.append(
        Item(
            item["kind"],
            None,
            item["source"],
            item.get("next_step", ""),
            item.get("detail", ""),
        )
    )


def render(result: Result) -> str:
    lines = [f"作品: {result.novel}"]
    chapters = sorted({item.chapter for item in result.chapter_items}, key=lambda c: (c is None, c or 0))
    lines.append(f"章の途中の作業: {len(result.chapter_items)}件"
                 + (f"（{len(chapters)}章: " + "・".join('不明' if c is None else f'第{c}章' for c in chapters) + "）"
                    if result.chapter_items else ""))
    for item in result.chapter_items:
        chapter = "章不明" if item.chapter is None else f"第{item.chapter}章"
        lines.append(f"  - {chapter} {KIND_LABEL[item.kind]}: 次の段={item.next_step or '（空）'} / {item.detail} / {item.source}")
    lines.append(f"作品の途中の作業: {len(result.work_items)}件")
    for item in result.work_items:
        lines.append(f"  - {KIND_LABEL[item.kind]}: 次の段={item.next_step or '（空）'} / {item.detail} / {item.source}")
    if result.errors:
        lines.append(f"エラー: {len(result.errors)}件（「途中の作業なし」と扱わない）")
        lines.extend(f"  - {error}" for error in result.errors)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="作品の途中の作業を集める（読み取り専用）")
    parser.add_argument("novel", help="作品フォルダ（novels/164_作品名）")
    parser.add_argument("--json", action="store_true", help="JSON で出す")
    args = parser.parse_args(argv)
    work = Path(args.novel).resolve()
    if not work.is_dir():
        print(f"作品フォルダが無い: {args.novel}", file=sys.stderr)
        return 2
    result = collect(work)
    if args.json:
        print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    else:
        print(render(result))
    return 2 if result.errors else 0


if __name__ == "__main__":
    sys.exit(main())
