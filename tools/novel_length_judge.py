"""清書のあとに章の分量を判定する（計画 20261121_metron-length-relaxation §10.2）。

章の合計字数（章末ステータスのブロックと通知の行は数えない）を、次の二つと比べる。

- 章の目標: 今回の指定 → 必須字数（下限厳守）→ design_specification.md の章の「**分量目安**」の順に取る。
  「N字」は N、「N〜M字」のような範囲は下限、「N字以上」は N。読めなければ「保留」。
  目安の不足が15%超なら章項確認、必須下限は厳守。--loop と --request で同じ依頼を再開する。
- 場面の床: METRON の作品で、その章に属する場面（scene_id が chNN- で始まる）の床 × 0.9 の合計。
  清書のあとの本文には場面の境目の印が無いので、場面ごとの判定は後追い計測（writing_bridge）に任せる。

数値の正は tools/metron/length.py。本文も設計書も書き換えない。

    uv run python tools/novel_length_judge.py novels/NNN_作品名 --chapter 3 [--target 8000] [--json]
"""
from __future__ import annotations

import argparse
import hashlib
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re
import sys
import time
from tempfile import TemporaryDirectory
from typing import Any

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from metron.length import (  # noqa: E402
    can_start_deepen, growth_cap, effective_floor, target_length_status,
)
from novel_char_count import count_chars  # noqa: E402

_CHAPTER_RE = re.compile(r"^###\s*第\s*([0-9０-９]+)\s*章")
_TARGET_LINE_RE = re.compile(r"^\*\*分量目安\*\*\s*[：:]\s*(.+)$")
_NUMBER = r"[0-9０-９][0-9０-９,，]*"
# 字のあとに続いてよいのは、目安の言い方と区切りだけ（「8000字未満」のような上限の書き方は読まない）。
_TAIL = r"(?:以上|程度|前後|くらい|ぐらい|ほど|目安)?\s*(?:[（(、。,，].*)?$"
# 「4,000〜8,000文字程度」「4,000字〜8,000字」「4000-8000字」は下限を取る。
_RANGE_RE = re.compile(rf"^({_NUMBER})\s*(?:文?字)?\s*[〜~～\-－]\s*{_NUMBER}\s*文?字\s*{_TAIL}")
# 「8,000字以上」「8000字」「8,000文字程度」は N を取る。
_SINGLE_RE = re.compile(rf"^({_NUMBER})\s*文?字\s*{_TAIL}")
_UPPER_BOUND_RE = re.compile(r"未満|以下|以内|まで")
_FILE_RE = re.compile(r"^novel_text(\d+)(?:_(\d+))?\.md$")


@dataclass(frozen=True)
class ChapterLength:
    chapter: int
    chars: int
    files: list[str]
    target: int | None
    target_source: str  # 明示 / 今回・設計の必須字数 / 設計の分量目安 / 保留 / なし
    target_status: str  # ok / reported / below / 保留
    floor_total: int | None  # 場面の床 × 0.9 の合計（METRON の場面が無ければ None）
    floor_status: str  # ok / below / なし
    judged: bool  # 目標か場面の床のどちらかで判定できたか（どちらも無ければ保留）
    complete: bool
    notes: list[str]
    coverage: str
    missing_items: list[int]
    version: str
    base_version: str
    base_chars: int
    cap: int
    remaining: int
    can_deepen: bool
    reason: str


def _number(text: str) -> int:
    return int(text.translate(str.maketrans("０１２３４５６７８９", "0123456789")).replace(",", "").replace("，", ""))


def parse_target(value: str) -> int | None:
    """分量目安の値を読む。読めなければ None（保留）。"""

    text = value.strip()
    if _UPPER_BOUND_RE.search(text):
        return None  # 「8000字未満」「8000字（以内）」など上限の書き方は目標にしない
    match = _RANGE_RE.match(text) or _SINGLE_RE.match(text)
    return _number(match.group(1)) if match else None


def chapter_target_line(design_text: str, chapter: int, *, required: bool = False) -> str | None:
    """章の分量目安、または必須字数の値。無ければ None。"""

    current: int | None = None
    for line in design_text.splitlines():
        heading = _CHAPTER_RE.match(line)
        if heading:
            current = _number(heading.group(1))
            continue
        if re.match(r"^#{1,3}\s", line):  # 章の見出し以外の見出しで、章の範囲を切る
            current = None
            continue
        if current == chapter:
            found = (re.match(r"^\*\*必須字数\*\*\s*[：:]\s*(.*)$", line.strip())
                     if required else _TARGET_LINE_RE.match(line.strip()))
            if found:
                return found.group(1)
    return None


def chapter_text_files(work: Path, chapter: int) -> list[Path]:
    files = []
    for path in sorted((work / "_novel_text").glob("novel_text*.md")):
        match = _FILE_RE.match(path.name)
        if match and int(match.group(1)) == chapter:
            files.append((int(match.group(2) or 0), path))
    return [path for _, path in sorted(files)]


def chapter_hash(work: Path, chapter: int) -> str | None:
    files = chapter_text_files(work, chapter)
    if not files:
        return None
    if len(files) == 1:
        return hashlib.sha256(files[0].read_bytes()).hexdigest()
    digest = hashlib.sha256()
    for path in files:
        name = path.relative_to(work).as_posix().encode("utf-8")
        content = path.read_bytes()
        digest.update(len(name).to_bytes(8, "big"))
        digest.update(name)
        digest.update(len(content).to_bytes(8, "big"))
        digest.update(content)
    return digest.hexdigest()


def archive_draft(work: Path, loop: Path, state: dict, stage: str, files: list[Path],
                  chars: int, version: str) -> None:
    """退避先は章・依頼・工程ごとに固定し、書込みと照合の完了後に公開する。"""
    if stage not in ("first", "checked"):
        raise ValueError("不明な退避段階")
    if stage == "first" and state["base"] != version:
        raise ValueError("基準稿が変わっています。初稿を取り直さず退避版を確認してください")
    if stage == "checked" and "first" not in state:
        raise ValueError("検査前の退避記録がありません。既稿の仕上げでは --draft を外し、新規起草なら上書き前に停止してください")
    request_key = hashlib.sha256(state["request"].encode()).hexdigest()[:20]
    folder = loop.parent / "drafts" / f"ch{state['chapter']:02d}-{request_key}" / stage
    if not folder.resolve().is_relative_to(work.resolve()):
        raise ValueError("退避先が作品外です")
    digest = chapter_hash(work, state["chapter"])
    entry: dict[str, Any] = dict(path=folder.relative_to(work).as_posix(), version=version, chars=chars,
                                 sha256=digest, files=[path.name for path in files])
    if stage in state and state[stage] != entry:
        raise ValueError("退避済みの版が異なります")
    if not folder.exists() and stage not in state:
        folder.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=folder.parent) as temp:
            snapshot = Path(temp) / stage
            snapshot.mkdir()
            for path in files:
                (snapshot / path.name).write_bytes(path.read_bytes())
            if any((snapshot / path.name).read_bytes() != path.read_bytes() for path in files):
                raise ValueError("退避した本文が一致しません")
            snapshot.rename(folder)
    if (not folder.is_dir() or {p.name for p in folder.iterdir()} != set(entry["files"])
            or any((folder / p.name).read_bytes() != p.read_bytes() for p in files)
            or chapter_hash(work, state["chapter"]) != digest):
        raise ValueError("退避稿と現在の本文が一致しません。上書きせず確認してください")
    state[stage] = entry


def scene_floors(work: Path, chapter: int) -> tuple[list[tuple[str, int]], list[str]]:
    """その章の METRON の場面と床、および beats.yaml を読めなかった場面。"""

    try:
        from work_paths import iter_unit_ids, resolve_unit
        from metron.contract import load_beat_plan
    except ImportError:
        return [], []
    prefix = f"ch{chapter:02d}-"
    result = []
    unreadable: list[str] = []
    for scene_id in iter_unit_ids(work, "metron"):
        if not scene_id.startswith(prefix):
            continue
        beats = resolve_unit(work, "metron", scene_id).base / "beats.yaml"
        if not beats.is_file():
            continue
        try:
            result.append((scene_id, load_beat_plan(beats).generation.chars_floor))
        except Exception:  # noqa: BLE001 - 読めない場面は理由を問わず判定を保留にする
            unreadable.append(scene_id)
    return result, unreadable


def chapter_items(spec: str, chapter: int) -> list[str]:
    active = False
    items = []
    for line in spec.splitlines():
        heading = _CHAPTER_RE.match(line)
        if heading:
            active = _number(heading[1]) == chapter
        elif re.match(r"^#{1,3}\s", line):
            active = False
        elif active and re.match(r"^\s*\d+[.．、)]\s*", line):
            items.append(line.strip())
    return items


def latest_record(loop: Path, chapter: int) -> dict | None:
    """旧形式の絶対パス由来のキーも、行内の章と依頼で復元する。"""
    if not loop.exists():
        return None
    for line in reversed(loop.read_text(encoding="utf-8").splitlines()):
        if not line.startswith("- 分量記録 "):
            continue
        data = json.loads(line.partition("分量記録 ")[2].partition(" ")[2])
        if not isinstance(data, dict) or type(data.get("chapter")) is not int:
            raise ValueError(f"分量記録を確認してください: {loop}")
        if data["chapter"] != chapter:
            continue
        if (not {"base", "chars", "target", "source", "deepen", "request"} <= data.keys()
                or type(data["chars"]) is not int or data["chars"] < 0
                or not isinstance(data["source"], str)
                or not isinstance(data["request"], str) or not data["request"]
                or type(data["deepen"]) is not bool
                or (data["source"] in ("明示", "今回の必須字数")
                    and (type(data["target"]) is not int or data["target"] <= 0))):
            raise ValueError(f"分量記録を確認してください: {loop}")
        return data
    return None


def _resume(work, loop, chapter, request, begin, author, deepen):
    if not loop:
        return None, None
    if loop.name != "loop.md" or not loop.resolve().is_relative_to(work.resolve()):
        raise ValueError("作品内の loop.md を指定してください")
    saved = latest_record(loop, chapter)
    if saved and saved["request"] == request:
        if author:
            raise ValueError("再開時に依頼原文を再指定できません")
        return saved, None
    if not begin:
        raise ValueError("この依頼・章の記録がありません。開始時の loop.md と依頼IDを確認")
    prior = []
    for path in work.rglob("loop.md"):
        record = latest_record(path, chapter)
        if record:
            prior.append((record.get("started", 0), path, record))
    if not prior:
        return None, None
    _, path, previous = max(prior, key=lambda row: (row[0], row[1]))
    if not author or any(r["request"] == request for _, _, r in prior):
        raise ValueError(f"既存記録を再開してください: {path} --request {previous['request']}")
    if deepen:
        from novel_pending_work import _headers, _to_int

        for _, prior_path, record in prior:
            if not record["deepen"] or record.get("author") != author:
                continue
            content = prior_path.read_text(encoding="utf-8")
            headers = _headers(content)
            finished = (headers.get("状態") == "完了"
                        and _to_int(headers.get("対象章", "")) == chapter)
            marker = f"- 分量依頼完了 第{chapter}章 " + json.dumps(record["request"], ensure_ascii=False)
            if not finished and marker not in content.splitlines():
                raise ValueError(f"同じ深化依頼が未完了です: {prior_path} --request {record['request']}")
    return None, previous


def judge_chapter(work: Path, chapter: int, *, target: int | None = None,
                  required: int | None = None, deepen: bool = False,
                  loop: Path | None = None, request: str | None = None,
                  begin: bool = False, coverage: str | None = None,
                  version: str | None = None, missing_items: list[int] | None = None,
                  author: str | None = None, draft: str | None = None) -> ChapterLength:
    if draft and (not loop or coverage or (draft == "checked" and begin)):
        raise ValueError("退避には分量記録を指定し、章項確認と分けてください")
    if loop:
        loop = loop.resolve()
        work = work.resolve()
    if author is not None and (not author.strip() or not begin):
        raise ValueError("新規依頼の原文は開始時だけ指定してください")
    if missing_items and coverage != "missing":
        raise ValueError("章項番号は missing のときだけ指定してください")
    if bool(loop) != bool(request) or ((begin or coverage) and not loop):
        raise ValueError("記録・再開には --loop と --request が必要です")
    if (target is not None and required is not None) or any(
            n is not None and n <= 0 for n in (target, required)):
        raise ValueError("目標か必須下限を正の字数で一つ指定してください")
    files = chapter_text_files(work, chapter)
    if not files:
        raise FileNotFoundError(f"第{chapter}章の本文ファイルがありません: {work / '_novel_text'}")
    initial_digest = chapter_hash(work, chapter) if draft else None
    texts = [(path.name, path.read_text(encoding="utf-8")) for path in files]
    chars = sum(count_chars(body, strip_fm=True) for _, body in texts)
    design = work / "design_specification.md"
    notes: list[str] = []
    unreadable_estimate = False
    try:
        spec = design.read_text(encoding="utf-8") if design.is_file() else ""
    except (OSError, UnicodeDecodeError):
        spec = ""
        notes.append("設計書を読めない。目標は保留")


    def digest(value: object) -> str:
        return hashlib.sha256(json.dumps(value, ensure_ascii=False).encode()).hexdigest()

    items = chapter_items(spec, chapter)
    current = digest([texts, items])
    key = "- 分量記録 " + digest([chapter, request]) + " "
    saved, previous = _resume(work, loop, chapter, request, begin, author, deepen)
    if saved and (target is not None or required is not None or deepen):
        raise ValueError("再開時は記録した指定を使います。別依頼には新しいIDを指定してください")
    if saved:
        deepen = saved["deepen"]
    if saved and saved["source"] in ("今回の必須字数", "明示"):
        target, source = saved["target"], saved["source"]
    elif required is not None:
        target, source = required, "今回の必須字数"
    elif target is not None:
        source = "明示"
    else:
        line = chapter_target_line(spec, chapter, required=True)
        source = "設計の必須字数"
        if line is None:
            line = chapter_target_line(spec, chapter)
            source = "設計の分量目安" if line is not None else "なし"
        if line is not None:
            target = parse_target(line)
            if not target:
                unreadable_estimate = source == "設計の分量目安"
                source = "保留（目標を読めない）"
            notes.append(f"{source}: {line.strip()}")
    if notes and not spec and target is None:
        source = "保留（設計書を読めない）"
    state: dict[str, Any] = saved or dict(
        chapter=chapter, request=request, base=current, chars=chars,
        source=source, target=target, deepen=deepen,
        author=author, started=time.time_ns())
    if previous and not deepen:
        state.update(base=previous["base"], chars=previous["chars"])
    strict = source.endswith("必須字数")
    estimate = source == "設計の分量目安"
    target_status = target_length_status(target, chars) if target else "保留"
    if strict and target is not None and chars < target:
        target_status = "below"
    check = "不要"
    pending = state.get("missing_items", [])
    if state.get("coverage") == "missing" and not pending:
        check = "報告"
    elif state.get("coverage") == "報告":
        check = "報告"
    elif pending and state.get("coverage") == "missing":
        check = "missing" if state["version"] == current else "補修後確認"
    elif estimate and target_status == "below":
        check = state.get("coverage", "要確認") if state.get("version") == current else "要確認"
    if coverage:
        if check not in ("要確認", "補修後確認") or version != current or coverage not in ("ok", "missing"):
            raise ValueError("章項確認の対象版が違います。再判定してください")
        check = coverage
        if coverage == "missing":
            if pending:
                check = "報告"
            else:
                valid = {int(m[0]) for item in items if (m := re.match(r"\d+", item))}
                if not missing_items or not set(missing_items) <= valid:
                    raise ValueError("抜けた章項の番号を --missing-items で指定してください")
                pending = sorted(set(missing_items))
                state.update(missing_items=pending)
        state.update(version=current, coverage=check)
    floors, unreadable = scene_floors(work, chapter)
    floor_total = sum(effective_floor(floor) for _, floor in floors) if floors else None
    floor_status = "なし" if floor_total is None else ("ok" if chars >= floor_total else "below")
    if unreadable:
        # 読めない場面の床を抜いて合計すると、足りない章を完了と判定しうる。判定を保留にする。
        floor_status = "保留"
        notes.append("beats.yaml を読めない場面: " + "、".join(unreadable) + "（場面の床の判定は保留）")
    if floors:
        notes.append("場面の床: " + "、".join(f"{scene} {floor}" for scene, floor in floors)
                     + "（場面ごとの判定は後追い計測で見る）")
    judged = floor_status != "保留" and (target_status != "保留" or floor_status != "なし")
    if source.startswith("保留") and not unreadable_estimate:
        judged = False
    complete = judged and check in ("不要", "ok") and (target_status != "below" or check == "ok") and floor_status != "below"
    base = state["chars"]
    cap = growth_cap(base)
    remaining = max(0, cap - chars)
    from novel_sub_episode_need import read_triage

    triage, errors = read_triage(work, chapter)
    eligible = False
    if errors or triage.held:
        reason = "採否表の確認・未返答の処理が先"
    elif check == "報告":
        reason = "補修済み。残る不足を作者へ報告し、再補修しない"
    elif check == "補修後確認":
        reason = "記録した章項だけを再確認"
    elif check == "missing" or (check == "要確認" and not deepen):
        reason = "章項と本文を照合" if check == "要確認" else "抜けた場面だけ確認・補修"
    elif source.startswith("保留") and not unreadable_estimate:
        reason = "設計の指定を確認"
    elif floor_status != "なし":
        reason = "METRONの場面別判定に従う"
    elif not deepen and (estimate or complete or not target):
        reason = "目安だけでは増量しない" if estimate else "自動深化不要"
    elif not remaining:
        reason = "累計上限到達。残る不足を報告"
    elif not can_start_deepen(base, 0 if estimate else target or 0, 0) or (
            strict and target is not None and cap < target):
        reason = "累計上限では下限に届かない。残る不足を報告"
    else:
        eligible = True
        reason = "作者の深化依頼" if deepen else "指定量へ累計上限内で調整可能"
    new_draft = draft and draft not in state
    if draft and loop:  # draft には loop が必須（冒頭で検証済み）
        if initial_digest != chapter_hash(work, chapter):
            raise ValueError("退避の準備中に本文が変わりました")
        archive_draft(work, loop, state, draft, files, chars, current)
        notes.append(f"退避 {draft}: {state[draft]['path']} ({chars}字)")
    if loop and (not saved or coverage or new_draft):
        with loop.open("a", encoding="utf-8") as out:
            out.write("\n" + key + json.dumps(state, ensure_ascii=False) + "\n")
    return ChapterLength(chapter, chars, [path.name for path in files], target, source,
                         target_status, floor_total, floor_status, judged, complete, notes,
                         check, pending, current, state["base"], base, cap, remaining, eligible, reason)


def render(result: ChapterLength) -> str:
    lines = [f"第{result.chapter}章: {result.chars}字（{'、'.join(result.files)}）"]
    if result.target:
        lines.append(f"- 章の目標: {result.target}字（{result.target_source}）→ {result.target_status}"
                     f"（不足 {max(0, result.target-result.chars)}字）")
    else:
        lines.append(f"- 章の目標: {result.target_source}")
    if result.floor_total is not None:
        lines.append(f"- 場面の床 × 0.9 の合計: {result.floor_total}字 → {result.floor_status}")
    lines.extend(f"- {note}" for note in result.notes)
    lines.append(f"章項確認 {result.coverage} {result.missing_items} / 版 {result.version}")
    lines.append(f"深化 {result.can_deepen}（{result.reason}）基準 {result.base_version} "
                 f"{result.base_chars}字、上限 {result.cap}字、残り {result.remaining}字")
    if not result.judged:
        reason = "読めない場面の床がある" if result.floor_status == "保留" else result.target_source
        lines.append(f"判定: 保留（{reason}）")
    else:
        lines.append("判定: " + ("完了" if result.complete else "未完了"))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="清書のあとに章の分量を判定する（本文は書き換えない）")
    parser.add_argument("work", type=Path, help="作品フォルダ（novels/NNN_作品名）")
    parser.add_argument("--chapter", type=int, required=True)
    parser.add_argument("--target", type=int, help="ユーザーが明示した章の目標字数（設計書より優先）")
    parser.add_argument("--required", type=int, help="今回の必須下限")
    parser.add_argument("--deepen", action="store_true", help="作者の新規深化依頼")
    parser.add_argument("--loop", type=Path)
    parser.add_argument("--request", help="今回の依頼ID")
    parser.add_argument("--begin", action="store_true")
    parser.add_argument("--draft", choices=["first", "checked"], help="句読点検査前・通過後の退避")
    parser.add_argument("--coverage", choices=["ok", "missing"])
    parser.add_argument("--author-request", help="作者の新規依頼原文")
    parser.add_argument("--missing-items", nargs="+", type=int)
    parser.add_argument("--version", help="章項確認した版")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.target is not None and args.target <= 0:
        parser.error("--target must be positive")
    try:
        result = judge_chapter(args.work, args.chapter, target=args.target, required=args.required,
                               deepen=args.deepen, loop=args.loop, request=args.request,
                               begin=args.begin, coverage=args.coverage, version=args.version,
                               author=args.author_request, missing_items=args.missing_items, draft=args.draft)
    except (OSError, ValueError) as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    else:
        print(render(result))
    if not result.judged:
        return 3
    return 0 if result.complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
