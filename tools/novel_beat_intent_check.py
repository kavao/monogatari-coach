#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Beat の intent が、結果を認識の動詞（知る・気づく・認める・分かる・口にする・理解する・悟る）で
まとめていないかを調べる（助言）。

`--paren-check` を付けたときは、intent の丸括弧・欠如の動詞と、forbidden の定型外も調べる（error）。
設計書の項数と Beat 数の一致は前提にしない。章番号を場面 ID から取れるときだけ、
設計書の括弧（欠如を含む執筆注）が intent へ漏れていないかを任意照合する。

`--design-check` は `design_specification.md` の章項・深度行・必須構成要素で、丸括弧と台詞引用の外に
欠如の動詞が残っていないかを一覧する（助言。核の拒否と約束の区別は人がする）。

`novel-text-file-output` の規則「intent は動作だけにする」を、Beat を書いた時点で確かめるための検査。
intent の「〜と知る」は本文の「〜と知った」に写りやすい（計画 _workingspace/plans/20261114_model-adaptive-writing-support.md §13 H3・§14.7）。
括弧・欠如の通過保証は計画 _workingspace/plans/20261207_novel-163-negation-and-meta-leak-prevention.md Phase 1。

LLM / provider を呼ばず、作品ファイルを書き換えない。METRON 場面の置き場は tools/work_paths.py で解決する。
終了コード: 0 = 検査できた（助言の件数によらない。`--paren-check` の error が無い） /
1 = `--paren-check` の error がある / 2 = 作品フォルダが無い・beats.yaml を読めない・`--design-check` で設計書が無い
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

import yaml  # noqa: E402

import work_paths  # noqa: E402

# 語幹ごとに、活用の続きを限る（「知らせる」「分かれる」「認め印」などを拾わない）。
COGNITIVE_VERB = re.compile(
    r"(知る|知った|知って|知り|"
    r"気づ[くいかけ]|気付[くいかけ]|"
    r"認め[るたて]|"
    r"分か[るっり]|わか[るっり]|"
    r"口にす|口にし|"
    r"理解す|理解し|"
    r"悟[るっり])"
)
ADVICE = "何を見て・数えて・触って知るのかを書く。口にするなら、台詞の中身を書く。"
DESIGN_ADVICE = (
    "核の拒否・中断は外に残してよい。約束・上限・描かない場所は（　）へ。"
    "動作へ言い換えられるなら外を肯定の動作にする。"
)
PAREN_RE = re.compile(r"[（）()]")
# 欠如の動詞。除外語（まず／必ず／ずつ／うなずく／少ない 等）と台詞引用（「〜」／『〜』）は照合前に潰す。
QUOTE_RE = re.compile(r"「[^」]*」|『[^』]*』")
ABSENCE_EXCLUDE_RE = re.compile(
    r"(まず|必ず|ずっと|ずれ|ずいぶん|ずつ|"
    r"うなず[くきい]|しず[かくめむみ]|わずか|はず[れしすむみ]?|いずれ|"
    r"みずから|みず|たずね|あず[けか]|わずら|むずかし|おのず|きず|くずれ|さずけ|すず|ちず|"
    r"少ない|危ない|幼い|切ない|あどけない|はかない|情けない|仕方ない|せわしない|何気ない|"
    r"もったいない|たわいない|そっけない|すくない|あぶない|おさない|せつない)"
)
ABSENCE_RE = re.compile(r"(しない|せず|しなかった|なかった|無い|ない|(?<!ま)(?<!必)ず)")
FORBIDDEN_CANON_RE = re.compile(r"描かない|地の文で言わない|書かない|という語を(?:本文に)?書く")
SCENE_CHAPTER_RE = re.compile(r"^ch0*([1-9]\d*)(?:-|$)")
CHAPTER_HEADING_RE = re.compile(r"^### 第(\d+)章", re.MULTILINE)
DESIGN_PAREN_RE = re.compile(r"（([^）]+)）|\(([^)]+)\)")
DESIGN_ITEM_RE = re.compile(r"^(\d+)\.\s+(.*)$")
DESIGN_META_RE = re.compile(
    r"^\*\*(深度|越え方|状態変化・関係変化|状態変化)\*\*\s*[：:]?\s*(.*)$"
)
MUST_HEADING_RE = re.compile(r"^##\s+.*必須構成要素", re.MULTILINE)
TABLE_ROW_RE = re.compile(r"^\|\s*([^|]+)\|\s*([^|]+)\|")
_NORM_STRIP = dict.fromkeys(map(ord, "はをがのにもへで、。．　 \t「」『』（）()"), None)

KIND_COGNITIVE = "cognitive"
KIND_PAREN = "paren"
KIND_ABSENCE = "absence"
KIND_FORBIDDEN = "forbidden"
KIND_DESIGN_LEAK = "design_leak"
KIND_DESIGN_OUTER = "design_outer"


@dataclass
class Finding:
    scene_id: str
    beat_id: str
    word: str
    intent: str
    beats_path: str
    kind: str = KIND_COGNITIVE
    severity: str = "advice"


@dataclass
class Report:
    novel: str
    scenes: list[str]
    beat_count: int
    findings: list[Finding]
    ignored: list[str]
    errors: list[str]
    paren_check: bool = False
    paren_error_count: int = 0
    design_check: bool = False
    design_outer_count: int = 0
    design_path: str = ""


def find_cognitive_verbs(intent: str) -> list[str]:
    return sorted({m.group(1) for m in COGNITIVE_VERB.finditer(intent)})


def find_absence_hits(intent: str, *, strip_quotes: bool = False) -> list[str]:
    text = QUOTE_RE.sub("　", intent) if strip_quotes else intent
    masked = ABSENCE_EXCLUDE_RE.sub("　", text)
    return sorted({m.group(1) for m in ABSENCE_RE.finditer(masked)})


def has_paren(intent: str) -> bool:
    return bool(PAREN_RE.search(intent))


def forbidden_is_canonical(item: str) -> bool:
    return bool(FORBIDDEN_CANON_RE.search(item))


def chapter_from_scene(scene_id: str) -> int | None:
    match = SCENE_CHAPTER_RE.match(scene_id)
    if not match:
        return None
    return int(match.group(1))


def _norm(text: str) -> str:
    return text.translate(_NORM_STRIP)


def extract_chapter_block(design_text: str, chapter: int) -> str:
    parts = re.split(r"(?=^### 第\d+章)", design_text, flags=re.MULTILINE)
    for part in parts:
        match = CHAPTER_HEADING_RE.match(part)
        if match and int(match.group(1)) == chapter:
            return part
    return ""


def strip_notes_and_quotes(text: str) -> str:
    return QUOTE_RE.sub("　", DESIGN_PAREN_RE.sub("　", text))


def extract_must_block(design_text: str) -> str:
    match = MUST_HEADING_RE.search(design_text)
    if not match:
        return ""
    rest = design_text[match.start() :]
    parts = [p for p in re.split(r"(?=^##\s+)", rest, flags=re.MULTILINE) if p.strip()]
    return parts[0] if parts else rest


def check_design_text(
    design_text: str,
    rel: str,
    chapters: set[int] | None = None,
) -> list[Finding]:
    """章項・深度行・必須構成要素で、括弧と台詞の外に残る欠如を助言として返す。"""
    findings: list[Finding] = []
    numbers = [int(match.group(1)) for match in CHAPTER_HEADING_RE.finditer(design_text)]
    for chapter in numbers:
        if chapters and chapter not in chapters:
            continue
        block = extract_chapter_block(design_text, chapter)
        scene_id = f"ch{chapter:02d}"
        for line in block.splitlines():
            item = DESIGN_ITEM_RE.match(line)
            if item:
                findings.extend(
                    _design_outer_findings(scene_id, item.group(1), item.group(2), rel)
                )
                continue
            meta = DESIGN_META_RE.match(line)
            if meta:
                findings.extend(
                    _design_outer_findings(scene_id, meta.group(1), meta.group(2), rel)
                )
    if chapters:
        return findings
    for line in extract_must_block(design_text).splitlines():
        row = TABLE_ROW_RE.match(line)
        if not row:
            continue
        name = row.group(1).strip()
        body = row.group(2).strip()
        if not name or name == "要素" or set(name) <= set("-: "):
            continue
        findings.extend(_design_outer_findings("must", name, body, rel))
    return findings


def _design_outer_findings(scene_id: str, loc: str, text: str, rel: str) -> list[Finding]:
    outer = strip_notes_and_quotes(text)
    hits = find_absence_hits(outer, strip_quotes=False)
    if not hits:
        return []
    return [_finding(scene_id, loc, "、".join(hits), outer.strip(), rel, KIND_DESIGN_OUTER, "advice")]


def extract_design_notes(design_text: str, chapter: int) -> list[str]:
    """欠如の動詞を含む括弧（執筆注）だけを取る。項数と Beat 数は見ない。"""
    block = extract_chapter_block(design_text, chapter)
    notes: list[str] = []
    from fixed_dialogue import MARKER
    for match in DESIGN_PAREN_RE.finditer(MARKER.sub("", block)):
        inner = (match.group(1) or match.group(2) or "").strip()
        if not inner or not find_absence_hits(inner):
            continue
        notes.append(inner)
        for clause in re.split(r"[。．]", inner):
            clause = clause.strip()
            if clause and clause != inner and find_absence_hits(clause):
                notes.append(clause)
    return notes


def notes_leaking_into_intent(notes: list[str], intent: str) -> list[str]:
    intent_norm = _norm(intent)
    if not intent_norm:
        return []
    leaked: list[str] = []
    seen: set[str] = set()
    for note in notes:
        note_norm = _norm(note)
        if len(note_norm) < 3 or note_norm in seen:
            continue
        if note_norm in intent_norm:
            seen.add(note_norm)
            leaked.append(note)
    return leaked


def _finding(
    scene_id: str,
    beat_id: str,
    word: str,
    intent: str,
    rel: str,
    kind: str,
    severity: str,
) -> Finding:
    return Finding(scene_id, beat_id, word, intent, rel, kind=kind, severity=severity)


def load_forbidden(path: Path) -> list[str]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    scene = data.get("scene") if isinstance(data.get("scene"), dict) else {}
    items = scene.get("forbidden") if scene else None
    if items is None:
        items = data.get("forbidden") or []
    if not isinstance(items, list):
        return []
    return [str(item) for item in items if str(item).strip()]


def check_beats_file(
    path: Path,
    scene_id: str,
    work: Path,
    ignore: set[str],
    paren_check: bool = False,
    design_notes: list[str] | None = None,
) -> tuple[int, list[Finding], list[str]]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    beats = data.get("beats") or []
    findings: list[Finding] = []
    ignored: list[str] = []
    rel = path.relative_to(work).as_posix()
    notes = design_notes or []
    for beat in beats:
        if not isinstance(beat, dict):
            continue
        beat_id = str(beat.get("id", ""))
        intent = str(beat.get("intent", ""))
        skipped = beat_id in ignore or f"{scene_id}/{beat_id}" in ignore
        words = find_cognitive_verbs(intent)
        if words:
            if skipped:
                ignored.append(f"{scene_id}/{beat_id}")
            else:
                findings.extend(
                    _finding(scene_id, beat_id, w, intent, rel, KIND_COGNITIVE, "advice")
                    for w in words
                )
        if not paren_check:
            continue
        if has_paren(intent):
            findings.append(
                _finding(scene_id, beat_id, "丸括弧", intent, rel, KIND_PAREN, "error")
            )
        for hit in find_absence_hits(intent, strip_quotes=True):
            findings.append(
                _finding(scene_id, beat_id, hit, intent, rel, KIND_ABSENCE, "error")
            )
        for note in notes_leaking_into_intent(notes, intent):
            findings.append(
                _finding(scene_id, beat_id, note, intent, rel, KIND_DESIGN_LEAK, "error")
            )
    return len(beats), findings, ignored


def check_forbidden_file(
    path: Path,
    scene_id: str,
    work: Path,
) -> list[Finding]:
    rel = path.relative_to(work).as_posix()
    findings: list[Finding] = []
    try:
        items = load_forbidden(path)
    except (OSError, yaml.YAMLError) as error:
        raise error
    for item in items:
        if forbidden_is_canonical(item):
            continue
        findings.append(
            _finding(scene_id, "(forbidden)", "定型外", item, rel, KIND_FORBIDDEN, "error")
        )
    return findings


def check_novel(
    work: Path,
    scenes: list[str] | None = None,
    ignore: set[str] | None = None,
    paren_check: bool = False,
    design_path: Path | None = None,
    match_design: bool = True,
    design_check: bool = False,
    chapters: set[int] | None = None,
) -> Report:
    report = Report(
        str(work), [], 0, [], [], [], paren_check=paren_check, design_check=design_check
    )
    if not work.is_dir():
        report.errors.append(f"作品フォルダがない: {work}")
        return report
    ignore = ignore or set()
    design_text = ""
    need_design = design_check or (paren_check and match_design)
    if need_design:
        path = design_path or (work / "design_specification.md")
        if path.is_file():
            try:
                design_text = path.read_text(encoding="utf-8")
                report.design_path = str(path)
            except OSError as error:
                report.errors.append(f"設計書を読めない: {error}")
        elif design_check:
            report.errors.append(f"設計書がない: {path}")
    if design_check and design_text:
        rel = Path(report.design_path).name
        try:
            rel = Path(report.design_path).resolve().relative_to(work.resolve()).as_posix()
        except ValueError:
            rel = Path(report.design_path).as_posix()
        report.findings.extend(check_design_text(design_text, rel, chapters))
    scene_ids = scenes or work_paths.iter_unit_ids(work, "metron")
    for scene_id in scene_ids:
        try:
            location = work_paths.resolve_unit(work, "metron", scene_id)
        except work_paths.WorkPathError as error:
            report.errors.append(f"{scene_id}: {error}")
            continue
        path = location.path("beats.yaml")
        if not path.is_file():
            continue
        chapter = chapter_from_scene(scene_id)
        notes = extract_design_notes(design_text, chapter) if design_text and chapter else []
        try:
            count, findings, ignored = check_beats_file(
                path, scene_id, work, ignore, paren_check=paren_check, design_notes=notes
            )
        except (OSError, yaml.YAMLError) as error:
            report.errors.append(f"{scene_id}: beats.yaml を読めない: {error}")
            continue
        if paren_check:
            contract = location.path("contract.yaml")
            if contract.is_file():
                try:
                    findings.extend(check_forbidden_file(contract, scene_id, work))
                except (OSError, yaml.YAMLError) as error:
                    report.errors.append(f"{scene_id}: contract.yaml を読めない: {error}")
        report.scenes.append(scene_id)
        report.beat_count += count
        report.findings.extend(findings)
        report.ignored.extend(ignored)
    report.paren_error_count = sum(1 for f in report.findings if f.severity == "error")
    report.design_outer_count = sum(1 for f in report.findings if f.kind == KIND_DESIGN_OUTER)
    return report


def render_text(report: Report) -> str:
    lines = [f"作品: {report.novel}"]
    for error in report.errors:
        lines.append(f"[ERROR] {error}")
    lines.append(f"対象: 場面 {len(report.scenes)} / Beat {report.beat_count}")
    cognitive = [f for f in report.findings if f.kind == KIND_COGNITIVE]
    errors = [f for f in report.findings if f.severity == "error"]
    beats_hit = {(f.scene_id, f.beat_id) for f in cognitive}
    lines.append(f"intent の認識の動詞（助言）: {len(beats_hit)} Beat")
    for finding in cognitive:
        lines.append(f"  - {finding.scene_id}/{finding.beat_id}「{finding.word}」｜{finding.intent}")
    if cognitive:
        lines.append(f"直し方: {ADVICE}")
    if report.paren_check:
        lines.append(f"括弧検査の error: {report.paren_error_count} 件")
        for finding in errors:
            lines.append(
                f"  - [{finding.kind}] {finding.scene_id}/{finding.beat_id}"
                f"「{finding.word}」｜{finding.intent}"
            )
        if report.design_path:
            lines.append(f"設計書照合: {report.design_path}（項数一致は見ない）")
    if report.design_check:
        outer = [f for f in report.findings if f.kind == KIND_DESIGN_OUTER]
        lines.append(f"設計書の括弧外の欠如（助言）: {len(outer)} 件")
        for finding in outer:
            lines.append(
                f"  - {finding.scene_id}/{finding.beat_id}「{finding.word}」｜{finding.intent}"
            )
        if outer:
            lines.append(f"直し方: {DESIGN_ADVICE}")
    if report.ignored:
        lines.append("指定で外した Beat: " + "、".join(report.ignored))
    if report.paren_check and errors:
        lines.append("括弧検査のエラーがある。prepare の前に直す。")
    elif report.paren_check:
        lines.append("括弧検査は通過。認識の動詞は助言であり、これだけでは prepare を止めない。")
    elif report.design_check:
        lines.append("設計書の括弧外の欠如は助言。核なら外に残し、約束は括弧へ。prepare は止めない。")
    else:
        lines.append("助言であり、prepare や保存を止めない。意図して使う Beat は --ignore で外す。")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    from console_io import configure_stdio_utf8

    configure_stdio_utf8()
    parser = argparse.ArgumentParser(
        description="Beat の intent の認識の動詞を調べる（助言）。"
        "`--paren-check` で括弧・欠如動詞・forbidden 定型も調べ、error なら終了コード 1。"
        "`--design-check` で設計書の括弧外の欠如を一覧する（助言）。"
    )
    parser.add_argument("novel", type=Path, help="作品フォルダ")
    parser.add_argument("--scene", nargs="+", help="対象の場面 ID（既定: METRON の全場面）")
    parser.add_argument(
        "--ignore",
        nargs="+",
        default=[],
        help="外す Beat（beat_id または scene_id/beat_id）。意図して認識の動詞を使う Beat に使う",
    )
    parser.add_argument(
        "--paren-check",
        action="store_true",
        help="intent の丸括弧・欠如の動詞と forbidden の定型外を検査する（error なら終了コード 1）",
    )
    parser.add_argument(
        "--design",
        type=Path,
        default=None,
        help="設計書のパス（省略時は作品の design_specification.md。項数一致は見ない）",
    )
    parser.add_argument(
        "--no-design",
        action="store_true",
        help="設計書の括弧照合をしない",
    )
    parser.add_argument(
        "--design-check",
        action="store_true",
        help="設計書の章項で、括弧と台詞の外に残る欠如を一覧する（助言。核と約束の区別は人がする）",
    )
    parser.add_argument(
        "--chapter",
        nargs="+",
        type=int,
        default=None,
        help="設計書の章番号（--design-check 用。既定: 全章と必須構成要素）",
    )
    parser.add_argument("--json", action="store_true", help="JSON で出す")
    args = parser.parse_args(argv)

    report = check_novel(
        args.novel,
        args.scene,
        set(args.ignore),
        paren_check=args.paren_check,
        design_path=args.design,
        match_design=not args.no_design,
        design_check=args.design_check,
        chapters=set(args.chapter) if args.chapter else None,
    )
    if args.json:
        payload = asdict(report)
        payload["advice"] = ADVICE
        payload["design_advice"] = DESIGN_ADVICE
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(render_text(report))
    inspected = bool(report.scenes) or bool(report.design_path)
    if not Path(args.novel).is_dir() or (report.errors and not inspected):
        return 2
    if args.paren_check and report.paren_error_count:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
