#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""goal の状況: 場面単位で「できている／作っている／保留／未着手」を判定し、章に畳む。

Usage:
    python tools/goal_status.py novels/066_作品名
    python tools/goal_status.py novels/066_作品名 --chapter 3 --chars 4000
    python tools/goal_status.py novels/066_作品名 --chapter 3 --require-fair-copy
    python tools/goal_status.py novels/066_作品名 --json
    python tools/goal_status.py novels/066_作品名 --write-meta

METRON ON の場面の状態は writing_bridge の run（`_writing/<scene>/run-NNNN/`）と、いまの本文のハッシュで決める。
METRON OFF（行なしの暗黙 OFF を含む）で場面フォルダが無い章は、ストーリー反映の done と本文の生バイト列ハッシュで決める。
確認できないものは「判定不能」とし、「できている」に入れない。CHRONOS は見ない。
既定は表示のみ。`--write-meta` を付けたときだけ、`_meta.md` の自動生成ブロックを書き換える。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import uuid
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

from work_paths import (  # noqa: E402
    STORY_REFLECTION_UNIT,
    WorkPathError,
    kind_roots,
    resolve_unit,
)

DONE = "done"
IN_PROGRESS = "in_progress"
HELD = "held"
NOT_STARTED = "not_started"
UNDETERMINED = "undetermined"
EXCLUDED = "excluded"

STATE_LABEL = {
    DONE: "できている",
    IN_PROGRESS: "作っている",
    HELD: "保留",
    NOT_STARTED: "未着手",
    UNDETERMINED: "判定不能",
    EXCLUDED: "対象外",
}

MET = "met"
UNMET = "unmet"

BLOCK_BEGIN = "<!-- goal-status:begin -->"
BLOCK_END = "<!-- goal-status:end -->"

_RE_SCENE = re.compile(r"^ch(\d{2,})-\d{3,}$")
_RE_RUN = re.compile(r"^run-(\d+)$")
_RE_NOVEL_TEXT = re.compile(r"^novel_text(\d+)(?:_(\d+))?\.md$")
_RE_NEXT_TASK = re.compile(r"\*\*次回のタスク\*\*\s*[:：]\s*(.*)")
_RE_CHAPTER_REF = re.compile(r"第\s*(\d+)\s*章")
_RE_CURRENT_CHAPTER_ITEM = re.compile(
    r"\*\*現在の章・項\*\*\s*[:：]\s*第\s*(\d+)\s*章(?:[ \t]+(.+))?"
)
_FAIR_COPY_UNMET = frozenset({"初稿", "清書中"})
_RE_REFLECT_TARGET = re.compile(r"^第\s*(\d+)\s*章")
_RE_META_SECTION2 = re.compile(r"^## 2\. 執筆用コンテキスト", re.MULTILINE)
_RE_BLOCK = re.compile(re.escape(BLOCK_BEGIN) + r".*?" + re.escape(BLOCK_END), re.DOTALL)

ROUTE_METRON = "metron"
ROUTE_CONVENTIONAL = "conventional"
ROUTE_LABEL = {
    ROUTE_METRON: "METRON 記録",
    ROUTE_CONVENTIONAL: "従来経路（METRON OFF）",
}


@dataclass
class SceneStatus:
    scene_id: str
    chapter: int
    state: str
    detail: str = ""
    run_id: str | None = None


@dataclass
class ChapterStatus:
    chapter: int
    state: str
    scenes: list[SceneStatus] = field(default_factory=list)
    detail: str = ""
    route: str = ROUTE_METRON

    @property
    def done_count(self) -> int:
        return sum(1 for s in self.scenes if s.state == DONE)


@dataclass
class Check:
    name: str
    status: str  # met / unmet / undetermined
    detail: str = ""


@dataclass
class GoalStatus:
    chapters: list[ChapterStatus]
    excluded: list[int]
    reconcile: list[str]
    checks: list[Check] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(c.status == UNMET for c in self.checks)


# ── 場面の判定 ───────────────────────────────────────────────────────


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _read_yaml(path: Path) -> dict:
    import yaml

    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError, yaml.YAMLError):
        return {}
    return data if isinstance(data, dict) else {}


def _journal_actions(path: Path) -> list[str]:
    actions: list[str] = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return actions
    for line in lines:
        if not line.strip():
            continue
        try:
            action = json.loads(line).get("action")
        except ValueError:
            continue
        if isinstance(action, str):
            actions.append(action)
    return actions


def _current_hash(text_path: Path) -> str | None:
    from writing_bridge.hashes import text_sha256

    try:
        return text_sha256(text_path.read_text(encoding="utf-8"))
    except OSError:
        return None


def _runs(scene_dir: Path) -> list[Path]:
    runs = [p for p in scene_dir.iterdir() if p.is_dir() and _RE_RUN.match(p.name)]
    return sorted(runs, key=lambda p: int(_RE_RUN.match(p.name).group(1)))  # type: ignore[union-attr]


def _publish_record(run: Path) -> tuple[str, str] | None:
    """この run の publish が済んでいれば (本文の相対パス, 保存後の本文ハッシュ) を返す。"""
    if "publish" not in _journal_actions(run / "journal.jsonl"):
        return None
    report = _read_json(run / "report.json")
    if report.get("text_save") != "success":
        return None
    digest = report.get("target_text_sha256")
    target = _read_yaml(run / "request.yaml").get("target") or {}
    text_rel = target.get("text_path") if isinstance(target, dict) else None
    if not (isinstance(digest, str) and isinstance(text_rel, str)):
        return None
    return text_rel.replace("\\", "/"), digest


def published_digests(work: Path, scene_ids: list[str]) -> dict[str, set[str]]:
    """場面群の publish 済み run が保存した本文ハッシュを、本文ファイルごとに集める。

    target_text_sha256 は保存後のファイル全体のハッシュなので、同じ章ファイルへ後の場面を
    保存すると先の場面のハッシュは古くなる。章ファイル単位でどれかと一致すれば現行とみなす。
    """
    digests: dict[str, set[str]] = {}
    for scene_id in scene_ids:
        try:
            scene_dir = _writing_scene_dir(work, scene_id)
        except WorkPathError:
            continue
        if not scene_dir.is_dir():
            continue
        for run in _runs(scene_dir):
            record = _publish_record(run)
            if record:
                digests.setdefault(record[0], set()).add(record[1])
    return digests


def _writing_scene_dir(work: Path, scene_id: str) -> Path:
    """執筆接続の場面フォルダ（古い _writing/ か新しい _work/writing/。tools/work_paths.py の組の規則）。"""
    return resolve_unit(work, "writing", scene_id).base


def judge_scene(
    work: Path,
    scene_id: str,
    chapter: int,
    digests: dict[str, set[str]] | None = None,
) -> SceneStatus:
    """場面の状態。digests は同じ章の全場面の保存ハッシュ（省略時はこの場面だけ）。"""
    try:
        scene_dir = _writing_scene_dir(work, scene_id)
    except WorkPathError as error:
        return SceneStatus(scene_id, chapter, HELD, f"場面の置き場を決められない（{error.code}）")
    runs = _runs(scene_dir) if scene_dir.is_dir() else []
    if not runs:
        return SceneStatus(scene_id, chapter, NOT_STARTED, "run なし")

    if digests is None:
        digests = published_digests(work, [scene_id])
    latest = runs[-1]
    published = []
    for r in runs:
        record = _publish_record(r)
        if record and _current_hash(work / record[0]) in digests.get(record[0], set()):
            published.append(r)
    if published:
        if latest is not published[-1] and "publish" not in _journal_actions(
            latest / "journal.jsonl"
        ):
            return SceneStatus(
                scene_id, chapter, IN_PROGRESS,
                f"保存済みだが後続の {latest.name} が未保存", latest.name,
            )
        return SceneStatus(scene_id, chapter, DONE, "保存済み・本文と一致", published[-1].name)

    repair = _read_json(latest / "repair_state.json")
    if repair.get("status") == "escalated":
        return SceneStatus(scene_id, chapter, HELD, "修復が escalated（報告待ち）", latest.name)

    actions = _journal_actions(latest / "journal.jsonl")
    if "publish" in actions:
        return SceneStatus(
            scene_id, chapter, IN_PROGRESS, "保存後に本文が変わった（計測が古い）", latest.name
        )
    last = actions[-1] if actions else "準備のみ"
    note = "修復が active" if repair.get("status") == "active" else f"最後の工程: {last}"
    return SceneStatus(scene_id, chapter, IN_PROGRESS, note, latest.name)


# ── 章への畳み込み ───────────────────────────────────────────────────


def _chapter_text_files(work: Path) -> dict[int, list[Path]]:
    text_dir = work / "_novel_text"
    out: dict[int, list[Path]] = {}
    if not text_dir.is_dir():
        return out
    for f in sorted(text_dir.glob("novel_text*.md")):
        m = _RE_NOVEL_TEXT.match(f.name)
        if m:
            out.setdefault(int(m.group(1)), []).append(f)
    return out


def _scene_ids(work: Path) -> dict[int, set[str]]:
    found: dict[int, set[str]] = {}
    for root in (*kind_roots(work, "metron"), *kind_roots(work, "writing")):
        for d in root.iterdir():
            m = _RE_SCENE.match(d.name)
            if d.is_dir() and m:
                found.setdefault(int(m.group(1)), set()).add(d.name)
    return found


def fold_chapter(chapter: int, scenes: list[SceneStatus], has_text: bool) -> ChapterStatus:
    if not scenes:
        if has_text:
            return ChapterStatus(
                chapter,
                UNDETERMINED,
                [],
                "本文はあるが場面の記録（METRON・執筆接続の場面フォルダ）がない",
                ROUTE_METRON,
            )
        return ChapterStatus(chapter, NOT_STARTED, [], "", ROUTE_METRON)
    states = {s.state for s in scenes}
    if HELD in states:
        state = HELD
    elif states == {DONE}:
        state = DONE
    elif states == {NOT_STARTED}:
        state = NOT_STARTED
    else:
        state = IN_PROGRESS
    return ChapterStatus(chapter, state, scenes, route=ROUTE_METRON)


def _metron_off(work: Path) -> bool:
    from inspection_flags import InspectionConfigError, InspectionFlag, load_inspection_flags

    try:
        flags = load_inspection_flags(work / "config.md")
    except InspectionConfigError:
        return False
    return flags.metron is InspectionFlag.OFF


def _reflection_journal(work: Path) -> Path | None:
    try:
        location = resolve_unit(work, "story_reflection", STORY_REFLECTION_UNIT)
    except WorkPathError:
        return None
    path = location.file("journal")
    return path if path.is_file() else None


def last_done_reflection(work: Path, chapter: int) -> dict | None:
    """その章の、最後の done なストーリー反映。無ければ None。"""
    journal = _reflection_journal(work)
    if journal is None:
        return None
    try:
        lines = journal.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return None
    last: dict | None = None
    for raw in lines:
        if not raw.strip():
            continue
        try:
            row = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if not isinstance(row, dict):
            continue
        if row.get("record_kind") != "transition":
            continue
        if row.get("status") != "done":
            continue
        target = row.get("target")
        if not isinstance(target, str):
            continue
        match = _RE_REFLECT_TARGET.match(target.strip())
        if match and int(match.group(1)) == chapter:
            last = row
    return last


def _chapter_relpaths(work: Path, chapter: int) -> list[str]:
    return [path.relative_to(work).as_posix() for path in _chapter_text_files(work).get(chapter, [])]


def judge_conventional_chapter(work: Path, chapter: int, has_text: bool) -> ChapterStatus:
    """METRON OFF で場面フォルダが無い章。反映の done と生バイト列ハッシュで決める。"""
    if not has_text:
        return ChapterStatus(chapter, NOT_STARTED, [], "", ROUTE_CONVENTIONAL)
    last = last_done_reflection(work, chapter)
    if last is None:
        return ChapterStatus(
            chapter,
            UNDETERMINED,
            [],
            "本文はあるがストーリー反映の記録（done）がない",
            ROUTE_CONVENTIONAL,
        )
    texts = last.get("input_text_sha256")
    if not isinstance(texts, dict) or not texts:
        return ChapterStatus(
            chapter,
            UNDETERMINED,
            [],
            "ストーリー反映の本文ハッシュが読めない",
            ROUTE_CONVENTIONAL,
        )
    from story_reflection_op import sha256_file

    current = _chapter_relpaths(work, chapter)
    recorded = [rel.replace("\\", "/") for rel in texts if isinstance(rel, str)]
    if sorted(current) != sorted(recorded):
        return ChapterStatus(
            chapter,
            IN_PROGRESS,
            [],
            "反映の記録と今の本文ファイルが一致しない",
            ROUTE_CONVENTIONAL,
        )
    for rel in recorded:
        path = work / rel
        digest = texts.get(rel)
        if not isinstance(digest, str) or not path.is_file():
            return ChapterStatus(
                chapter,
                IN_PROGRESS,
                [],
                "反映の記録にある本文が無い",
                ROUTE_CONVENTIONAL,
            )
        try:
            actual = sha256_file(path)
        except OSError:
            return ChapterStatus(
                chapter,
                UNDETERMINED,
                [],
                "本文のハッシュが取れない",
                ROUTE_CONVENTIONAL,
            )
        if actual != digest:
            return ChapterStatus(
                chapter,
                IN_PROGRESS,
                [],
                "反映後に本文が変わった",
                ROUTE_CONVENTIONAL,
            )
    return ChapterStatus(
        chapter,
        DONE,
        [],
        "反映済み・本文と一致",
        ROUTE_CONVENTIONAL,
    )


def _measure_from(work: Path) -> int | None:
    from inspection_flags import InspectionConfigError, load_inspection_flags

    try:
        return load_inspection_flags(work / "config.md").measure_from
    except InspectionConfigError:
        return None


def collect_chapters(work: Path) -> tuple[list[ChapterStatus], list[int]]:
    texts = _chapter_text_files(work)
    scene_map = _scene_ids(work)
    measure_from = _measure_from(work)
    metron_off = _metron_off(work)
    chapters: list[ChapterStatus] = []
    excluded: list[int] = []
    for chapter in sorted(set(texts) | set(scene_map)):
        if measure_from is not None and chapter < measure_from:
            excluded.append(chapter)
            continue
        scene_ids = sorted(scene_map.get(chapter, ()))
        has_text = chapter in texts
        if scene_ids:
            digests = published_digests(work, scene_ids)
            scenes = [judge_scene(work, sid, chapter, digests) for sid in scene_ids]
            chapters.append(fold_chapter(chapter, scenes, has_text))
            continue
        if metron_off:
            chapters.append(judge_conventional_chapter(work, chapter, has_text))
            continue
        chapters.append(fold_chapter(chapter, [], has_text))
    return chapters, excluded


# ── _meta.md との突合 ────────────────────────────────────────────────


def read_next_task(meta_text: str) -> str | None:
    m = _RE_NEXT_TASK.search(meta_text)
    return m.group(1).strip() if m else None


def reconcile_with_meta(meta_text: str, chapters: list[ChapterStatus]) -> list[str]:
    """`_meta.md` の「次回のタスク」と、実際の章の状態の食い違いを文にして返す。"""
    if not meta_text:
        return ["_meta.md がありません"]
    task = read_next_task(meta_text)
    if task is None:
        return ["_meta.md に「次回のタスク」の行がありません"]
    if not task or task.startswith(("(", "（")):
        return ["「次回のタスク」が未記入です"]

    by_chapter = {c.chapter: c for c in chapters}
    mentioned = sorted({int(n) for n in _RE_CHAPTER_REF.findall(task)})
    notes: list[str] = []
    for n in mentioned:
        c = by_chapter.get(n)
        if c is not None and c.state == DONE:
            notes.append(f"次回タスクは第{n}章を指していますが、第{n}章は「できている」です")
    pending = [c for c in chapters if c.state in (IN_PROGRESS, HELD, NOT_STARTED)]
    if pending and not mentioned:
        first = pending[0]
        notes.append(
            f"次に手を付ける章は第{first.chapter}章（{STATE_LABEL[first.state]}）ですが、"
            "次回タスクに章の記載がありません"
        )
    elif pending and mentioned and all(n not in {c.chapter for c in pending} for n in mentioned):
        first = pending[0]
        notes.append(
            f"次回タスクが指す章に未完了がありません。未完了は第{first.chapter}章"
            f"（{STATE_LABEL[first.state]}）です"
        )
    return notes


# ── 達成判定 ─────────────────────────────────────────────────────────


def _chapter_chars(files: list[Path]) -> int:
    from novel_char_count import count_chars

    return sum(count_chars(f.read_text(encoding="utf-8"), strip_fm=True) for f in files)


def _fair_copy_token(raw: str) -> str:
    """括弧の前で区切った、現在の章・項の状態語。"""
    text = raw.strip()
    cuts = [i for i in (text.find("（"), text.find("(")) if i != -1]
    if cuts:
        text = text[: min(cuts)]
    return text.strip()


def read_fair_copy_status(meta_text: str, chapter: int) -> str:
    """章の清書済が安定して読めるとき met / unmet。読めないときは undetermined。

    根拠は `_meta.md` の「現在の章・項」だけ（章別表は作品によって無い）。
    最新章以外は判定不能にする。括弧の前で区切り、`清書済` は達成、
    `初稿` / `清書中` は未達、それ以外は判定不能。
    """
    if not meta_text:
        return UNDETERMINED
    match = _RE_CURRENT_CHAPTER_ITEM.search(meta_text)
    if match is None:
        return UNDETERMINED
    current = int(match.group(1))
    if current != chapter:
        return UNDETERMINED
    status = (match.group(2) or "").strip()
    if not status:
        return UNDETERMINED
    token = _fair_copy_token(status)
    if token == "清書済":
        return MET
    if token in _FAIR_COPY_UNMET:
        return UNMET
    return UNDETERMINED


def evaluate(
    work: Path,
    *,
    chapter: int | None = None,
    chars: int | None = None,
    tolerance: tuple[float, float] = (0.97, 1.03),
    project_check: bool = True,
    require_fair_copy: bool = False,
    chapter_range: range | None = None,
) -> GoalStatus:
    chapters, excluded = collect_chapters(work)
    meta_path = work / "_meta.md"
    meta_text = meta_path.read_text(encoding="utf-8") if meta_path.is_file() else ""
    status = GoalStatus(chapters, excluded, reconcile_with_meta(meta_text, chapters))

    if project_check:
        from novel_status import _run_project_check

        res = _run_project_check(work)
        status.checks.append(
            Check(
                "プロジェクト検査",
                MET if res.get("ok") else UNMET,
                "" if res.get("ok") else "; ".join(str(i) for i in res.get("issues", []))[:200],
            )
        )

    scoped = [c for c in chapters if chapter is None or c.chapter == chapter]
    if chapter_range is not None:
        scoped = [c for c in scoped if c.chapter in chapter_range]
        found = {c.chapter for c in scoped}
        for n in chapter_range:
            if n not in found:
                status.checks.append(Check(f"第{n}章", UNMET, "達成を確認できる章の記録がない"))
    if chapter is not None and not scoped:
        status.checks.append(Check(f"第{chapter}章", UNMET, "本文も場面の記録もない"))
    for c in scoped:
        route = "従来経路" if c.route == ROUTE_CONVENTIONAL else "METRON 記録"
        name = f"第{c.chapter}章の保存（{route}）"
        if c.state == DONE:
            detail = c.detail if c.route == ROUTE_CONVENTIONAL else f"{c.done_count}場面すべて保存済み"
            status.checks.append(Check(name, MET, detail))
        elif c.state == UNDETERMINED:
            status.checks.append(Check(name, "undetermined", c.detail))
        else:
            extra = (
                c.detail
                if c.route == ROUTE_CONVENTIONAL and c.detail
                else f"{STATE_LABEL[c.state]}（{_scene_summary(c)}）"
            )
            status.checks.append(Check(name, UNMET, extra))

    if chars is not None:
        if chapter is None:
            status.checks.append(Check("字数", "undetermined", "--chars には --chapter が必要です"))
        else:
            files = _chapter_text_files(work).get(chapter, [])
            if not files:
                status.checks.append(Check(f"第{chapter}章の字数", UNMET, "本文ファイルがない"))
            else:
                total = _chapter_chars(files)
                lo, hi = int(chars * tolerance[0]), int(chars * tolerance[1])
                status.checks.append(
                    Check(
                        f"第{chapter}章の字数",
                        MET if lo <= total <= hi else UNMET,
                        f"{total}字（許容 {lo}〜{hi}字）",
                    )
                )
    if require_fair_copy:
        targets = [chapter] if chapter is not None else [c.chapter for c in scoped]
        if not targets:
            status.checks.append(Check("清書済", UNDETERMINED, "対象章が無い"))
        for n in targets:
            result = read_fair_copy_status(meta_text, n)
            if result == MET:
                status.checks.append(Check(f"第{n}章の清書済", MET, "現在の章・項が清書済"))
            elif result == UNMET:
                status.checks.append(Check(f"第{n}章の清書済", UNMET, "現在の章・項が清書済ではない"))
            else:
                status.checks.append(Check(f"第{n}章の清書済", UNDETERMINED, "章の清書済が読めない"))
    return status


def _scene_summary(c: ChapterStatus) -> str:
    return f"{c.done_count}/{len(c.scenes)}場面が保存済み" if c.scenes else "場面なし"


# ── 出力 ─────────────────────────────────────────────────────────────


def render_meta_block(status: GoalStatus, today: date | None = None) -> str:
    today = today or date.today()
    lines = [
        BLOCK_BEGIN,
        "### goal の状況（自動生成: tools/goal_status.py）",
        f"更新: {today.isoformat()}。この枠の中は書き換わります。手書きのメモは枠の外へ書いてください。",
        "",
        "| 章 | 状態 | 保存済み場面 | 備考 |",
        "|---|---|---|---|",
    ]
    for c in status.chapters:
        route = ROUTE_LABEL.get(c.route, ROUTE_LABEL[ROUTE_METRON])
        note = c.detail or "; ".join(
            f"{s.scene_id}: {s.detail}" for s in c.scenes if s.state != DONE
        )
        note = route if not note else f"{route}。{note}"
        lines.append(
            f"| 第{c.chapter}章 | {STATE_LABEL[c.state]} | {_scene_summary(c)} | {note} |"
        )
    if not status.chapters:
        lines.append("| — | — | — | 章の記録がありません |")
    if status.excluded:
        lines.append("")
        lines.append("計測対象外（下書き期）: " + "、".join(f"第{n}章" for n in status.excluded))
    held = [s for c in status.chapters for s in c.scenes if s.state == HELD]
    if held:
        lines.append("")
        lines.append("保留: " + "、".join(f"{s.scene_id}（{s.detail}）" for s in held))
    if status.reconcile:
        lines.append("")
        lines.append("突合（次回のタスクと実際の状態）:")
        lines.extend(f"- {n}" for n in status.reconcile)
    lines.append(BLOCK_END)
    return "\n".join(lines)


REVIEW_PREFIX = "章構成相談: "


HISTORY_PREFIX = "章構成相談履歴: "


def review_line(text: str) -> str | None:
    block = _RE_BLOCK.search(text)
    if block:
        return next((line for line in block[0].splitlines() if line.startswith(REVIEW_PREFIX)), None)
    return None


def apply_meta_block(meta_text: str, block: str) -> str:
    """自動生成ブロックだけを置き換える。枠が無ければ「## 2.」の前（無ければ末尾）に足す。"""
    # 通常の進捗更新や日をまたいだ再開で、作者の依頼を消さない。
    previous = _RE_BLOCK.search(meta_text)
    if previous and not review_line(block):
        records = [row for row in previous[0].splitlines() if row.startswith((REVIEW_PREFIX, HISTORY_PREFIX))]
        if records:
            block = block.replace(BLOCK_END, "\n".join(records) + "\n" + BLOCK_END)
    if _RE_BLOCK.search(meta_text):
        return _RE_BLOCK.sub(lambda _m: block, meta_text, count=1)
    m = _RE_META_SECTION2.search(meta_text)
    if m:
        return meta_text[: m.start()] + block + "\n\n" + meta_text[m.start():]
    sep = "" if meta_text.endswith("\n\n") else ("\n" if meta_text.endswith("\n") else "\n\n")
    return meta_text + sep + block + "\n"


def write_meta(work: Path, status: GoalStatus, today: date | None = None) -> bool:
    path = work / "_meta.md"
    if not path.is_file():
        return False
    old = path.read_text(encoding="utf-8")
    new = apply_meta_block(old, render_meta_block(status, today))
    if new == old:
        return True
    tmp = path.with_suffix(".md.tmp")
    tmp.write_text(new, encoding="utf-8", newline="\n")
    os.replace(tmp, path)
    return True


def render_text(status: GoalStatus) -> str:
    out: list[str] = []
    out.append("章の状態")
    for c in status.chapters:
        route = ROUTE_LABEL.get(c.route, ROUTE_LABEL[ROUTE_METRON])
        extra = "" if c.route == ROUTE_CONVENTIONAL else f"  {_scene_summary(c)}"
        out.append(f"  第{c.chapter}章  {STATE_LABEL[c.state]}  {route}{extra}")
        for s in c.scenes:
            if s.state != DONE:
                out.append(f"      {s.scene_id}: {STATE_LABEL[s.state]}（{s.detail}）")
        if c.detail:
            out.append(f"      {c.detail}")
    if not status.chapters:
        out.append("  （章の記録がありません）")
    if status.excluded:
        out.append("  計測対象外: " + "、".join(f"第{n}章" for n in status.excluded))
    if status.reconcile:
        out.append("突合")
        out.extend(f"  ! {n}" for n in status.reconcile)
    if status.checks:
        out.append("達成判定")
        mark = {MET: "OK ", UNMET: "NG ", "undetermined": "?? "}
        for chk in status.checks:
            out.append(f"  [{mark[chk.status]}] {chk.name}  {chk.detail}".rstrip())
    return "\n".join(out)


def review_blockers(work: Path, request: dict) -> dict[str, list[str]]:
    """通常の goal の終了コードとは独立して、対象章を漏れなく確認する。"""
    import novel_pending_work as pending

    first, last = request["first"], request["last"]
    if not 1 <= first <= last:
        raise ValueError("登録済みの章範囲が不正")
    result = pending.collect(work)
    reasons = []
    project = list(result.errors)
    records = []
    for item in result.chapter_items:
        if item.chapter is None or first <= item.chapter <= last:
            reasons.append(item.source)
    project.extend(item.source for item in result.work_items if item.kind == "chapter_arrange")
    scope = range(first, last + 1)
    status = evaluate(work, chapter_range=scope)
    for check in status.checks:
        if check.status != MET:
            bucket = project if check.name == "プロジェクト検査" else reasons
            bucket.append(check.name + " " + check.detail)
    if request["fair_copy"]:
        from novel_meta_char_table import extract_table_section, parse_status_map

        text = (work / "_meta.md").read_text(encoding="utf-8-sig")
        states = parse_status_map(extract_table_section(text) or "")
        current = _RE_CURRENT_CHAPTER_ITEM.search(text)
        for n in scope:
            # 従来の単章判定は最新章のみ。範囲の過去章は章別表を使う。
            is_current = current and int(current[1]) == n
            if is_current:
                state = read_fair_copy_status(text, n)
                if state == UNMET:
                    reasons.append(f"第{n}章は清書未完了")
                elif state != MET:
                    records.append(f"第{n}章の清書済を判定不能。現在の章・項の状態を確認")
            if n in states:
                token = _fair_copy_token(states[n])
                if token in _FAIR_COPY_UNMET:
                    reasons.append(f"第{n}章の章別文字数表は清書未完了")
                elif token not in {"清書済", "清書"}:
                    records.append(f"第{n}章の清書済を判定不能。章別文字数表の状態を確認")
            elif not is_current:
                records.append(f"第{n}章の清書済を判定不能。清書の実績を確認し、章別文字数表に状態を記録")
    if request["chars"] is not None:
        lo, hi = request["tolerance"]
        files = _chapter_text_files(work)
        for n in scope:
            total = _chapter_chars(files.get(n, []))
            if not int(request["chars"] * lo) <= total <= int(request["chars"] * hi):
                reasons.append(f"第{n}章の字数 {total}字")
    return dict(blockers=reasons, project_blockers=project, record_issues=records)


def chapter_review(work: Path, args, tolerance) -> int:
    """完了後の相談の受付・確認・終了。比較と採否はスキルで扱う。"""
    from contextlib import nullcontext
    from novel_meta_check import _StoryReflectionGuard, MetaError
    from story_reflection_op import atomic_write_bytes

    path = work / "_meta.md"
    try:
        with _StoryReflectionGuard(work) if args.write_meta else nullcontext():
            raw = path.read_bytes()
            text = raw.decode("utf-8")
            if (text.count(BLOCK_BEGIN) != text.count(BLOCK_END) or text.count(BLOCK_BEGIN) > 1
                    or (BLOCK_BEGIN in text and not _RE_BLOCK.search(text))):
                raise ValueError("goal の状況枠の欠落・重複を確認")
            line = review_line(text)
            entries = [row for row in text.splitlines() if row.startswith(REVIEW_PREFIX + "{")]
            if entries != ([line] if line else []):
                raise ValueError("章構成相談の記録が重複または goal 枠の外にあります")
            request = json.loads(line[len(REVIEW_PREFIX):]) if line else None
            if line and (not isinstance(request, dict) or request.get("state") not in {"待機中", "提示済み", "取消済み"}):
                raise ValueError("章構成相談の状態が不明")
            if args.review_request:
                first, last = args.review_request
                focus = (args.review_focus or "").strip()
                if not 1 <= first <= last or len(focus.splitlines()) != 1 or "<!--" in focus:
                    raise ValueError("執筆する章の範囲と一行の相談内容を指定してください")
                if args.chars is not None and not (args.chars > 0 and 0 < tolerance[0] <= tolerance[1] < float("inf")):
                    raise ValueError("字数と許容帯を確認してください")
                if request and request["state"] == "待機中":
                    raise ValueError("待機中の相談があります。既存の依頼を確認してください")
                design = work / "design_specification.md"
                if design.is_file():
                    from novel_migration_audit import parse_chapter_blocks
                    from work_format import visible_markdown

                    chapters, _ = parse_chapter_blocks(visible_markdown(design.read_text(encoding="utf-8-sig")))
                    if chapters and last > max(chapters):
                        raise ValueError(f"執筆範囲が設計の最終章（第{max(chapters)}章）を超えています")
                request = dict(id=uuid.uuid4().hex[:12], state="待機中", first=first, last=last,
                               focus=focus, fair_copy=args.require_fair_copy, chars=args.chars,
                               tolerance=tolerance)
            else:
                key = args.review_check or args.review_done or args.review_cancel
                if not request or request["id"] != key or request["state"] != "待機中":
                    raise ValueError("このIDで待機中の相談はありません")
                if args.review_cancel:
                    request["state"] = "取消済み"
                else:
                    reasons = review_blockers(work, request)
                    if any(reasons.values()):
                        print(json.dumps(dict(request=request, **reasons), ensure_ascii=False))
                        return 2 if reasons["record_issues"] else 1
                    if args.review_done:
                        request["state"] = "提示済み"
            if args.write_meta:
                entry = REVIEW_PREFIX + json.dumps(request, ensure_ascii=False)
                existing = _RE_BLOCK.search(text)
                if line:
                    if args.review_request:
                        entry = HISTORY_PREFIX + line[len(REVIEW_PREFIX):] + "\n" + entry
                    if existing is None:
                        raise ValueError("goal の状況枠の欠落・重複を確認")
                    block = existing[0].replace(line, entry, 1)
                else:
                    block = existing[0] if existing else render_meta_block(evaluate(work, project_check=False))
                    block = block.replace(BLOCK_END, entry + "\n" + BLOCK_END)
                if "\r\n" in text:
                    block = block.replace("\r\n", "\n").replace("\n", "\r\n")
                updated = apply_meta_block(text, block)
                if path.read_bytes() != raw:
                    raise ValueError("進捗の外部変更を確認してください")
                atomic_write_bytes(path, updated.encode("utf-8"))
            print(json.dumps(request, ensure_ascii=False))
            return 0
    except (OSError, ValueError, KeyError, TypeError, MetaError) as exc:
        print(f"章構成相談の記録を確認してください {exc}", file=sys.stderr)
        return 2


def main(argv: list[str] | None = None) -> int:
    from console_io import configure_stdio_utf8

    configure_stdio_utf8()
    p = argparse.ArgumentParser(description="goal の状況（場面単位で判定し章に畳む）")
    p.add_argument("work_dir", help="novels/NNN_作品名")
    p.add_argument("--chapter", type=int, help="達成判定の対象章（省略時は全章）")
    p.add_argument("--chars", type=int, help="仕上がり目標字数（--chapter と併用）")
    p.add_argument(
        "--require-fair-copy",
        action="store_true",
        help="清書済を達成条件に足す（章の清書済が読めないときは判定不能）",
    )
    p.add_argument("--tolerance", default="0.97,1.03", help="字数の許容帯（下限,上限の倍率）")
    p.add_argument("--no-project-check", action="store_true", help="プロジェクト検査を省く")
    p.add_argument("--json", action="store_true", help="JSON で出力")
    p.add_argument("--write-meta", action="store_true", help="_meta.md の自動生成ブロックを更新する")
    review = p.add_mutually_exclusive_group()
    review.add_argument("--review-request", type=int, nargs=2, metavar=("FIRST", "LAST"), help="完了後の相談を登録する執筆範囲")
    review.add_argument("--review-check", metavar="ID", help="相談前に対象章の達成を読み取り確認")
    review.add_argument("--review-done", metavar="ID", help="比較の提示済みを記録")
    review.add_argument("--review-cancel", metavar="ID", help="相談の取消を記録")
    p.add_argument("--review-focus", help="比較する範囲と観点")
    args = p.parse_args(argv)
    review_mode = any((args.review_request, args.review_check, args.review_done, args.review_cancel))
    if args.review_focus and not args.review_request:
        p.error("--review-focus は --review-request と併用してください")
    if review_mode:
        if args.write_meta == bool(args.review_check):
            p.error("相談の記録は --write-meta が必要です。--review-check は読み取り専用です")
        if args.chapter is not None or args.no_project_check:
            p.error("相談では登録した範囲とプロジェクト検査を使います")
        if not args.review_request and (args.chars is not None or args.require_fair_copy or args.tolerance != "0.97,1.03"):
            p.error("完了条件は相談の登録時に指定してください")
    if args.chars is not None and args.chapter is None and not args.review_request:
        p.error("--chars には --chapter が必要です")

    work = Path(args.work_dir)
    if not work.is_dir():
        print(f"ERROR: {work} が見つかりません", file=sys.stderr)
        return 2
    try:
        lo, hi = (float(x) for x in args.tolerance.split(","))
    except ValueError:
        print("ERROR: --tolerance は 0.97,1.03 の形で指定してください", file=sys.stderr)
        return 2

    if review_mode:
        return chapter_review(work, args, (lo, hi))

    status = evaluate(
        work,
        chapter=args.chapter,
        chars=args.chars,
        tolerance=(lo, hi),
        project_check=not args.no_project_check,
        require_fair_copy=args.require_fair_copy,
    )
    if args.write_meta:
        if not write_meta(work, status):
            print("ERROR: _meta.md がありません", file=sys.stderr)
            return 2
    if args.json:
        print(json.dumps(asdict(status) | {"ok": status.ok}, ensure_ascii=False, indent=2))
    else:
        print(render_text(status))
        if args.write_meta:
            print("_meta.md の自動生成ブロックを更新しました")
    return 0 if status.ok else 1


if __name__ == "__main__":
    sys.exit(main())
