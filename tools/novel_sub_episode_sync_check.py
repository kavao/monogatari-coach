#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""子エピソードを足したあとの同期を確かめる（計画 20261216_friendly-sub-episode-proposal D5・P2・P2.1）。

    uv run python tools/novel_sub_episode_sync_check.py novels/<作品> --chapter 3
    uv run python tools/novel_sub_episode_sync_check.py novels/<作品> --chapter 3 --episode ep-eliza-cloth --require-complete
    uv run python tools/novel_sub_episode_sync_check.py novels/<作品> --chapter 3 --expect-eol design_specification.md=crlf

読むだけ。設計・YAML・本文は書き換えない（書き込みはエージェントが行う）。見るもの:

- 設計書の第N章の番号つきの項: 1 から連番か、同じ文の項が二つないか（二重に足していないか）。
- METRON ON の第N章の場面（``beats.yaml``）:
  - Beat の直前の ``# 章項 …`` の注: 各場面の番号が設計の項数を超えないか。章の全場面を合わせて全項を覆うか。
  - ``episodes.yaml``: METRON の書式で読めるか（ID の重複を含む）、``scene_id`` と ``beat_id`` が場面の
    ``beats.yaml`` と合うか（``validate_against_plan()``）。章の中の別の場面に同じ ID が無いか。
  - 子エピソードの ID が、その Beat の注に書いてあるか（無ければ注意）。
  - 範囲: ``span_pending`` は範囲待ち。``span`` は、今の本文と同じ版を保存した run の場面の稿
    （保存時の候補とハッシュ・中身が一致するもの）で、対象 Beat の中に両引用が一度ずつ順どおりにあるか
    （``locate_span()``）。``span`` も ``span_pending`` も無いものは METRON では Beat 全体の意味なので、
    ``--episode`` で渡した子エピソード（今回足したもの）だけ「範囲が未記入」とし、ほかは注意に留める。
- 改行: 設計書・``_meta.md``・本文・``beats.yaml``・``episodes.yaml`` の CRLF と LF の混在。
  ``--expect-eol 相対パス=crlf|lf`` で編集前の種類を渡すと、全行が入れ替わったことも拾う。

結果の ``ok`` は食い違いが無いこと、``complete`` は同期が終わったこと（食い違い・範囲待ち・範囲未記入・
未登録・確かめられない範囲のどれも無い）。途中の確認は ``ok``、完了の判定は ``--require-complete`` で見る。

終了コード: 0 食い違いなし（``--require-complete`` のときは同期完了）、1 引数の誤り、2 それ以外。
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
import re
import sys

_TOOLS = Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

_ITEM_RE = re.compile(r"^\s*([0-9０-９]+)[.．]\s*(.+?)\s*$")
_HEADING_RE = re.compile(r"^(#{1,6})\s")
_COMMENT_RE = re.compile(r"^\s*#\s*章項\s*([0-9０-９・、,，〜~～\-－\s]+)")
_BEAT_ID_RE = re.compile(r"^\s*-\s*id:\s*([A-Za-z][A-Za-z0-9_-]*)")
_BEATS_LIST_RE = re.compile(r"^beats\s*:")


def _to_int(text: str) -> int:
    return int(text.translate(str.maketrans("０１２３４５６７８９", "0123456789")))


@dataclass
class Finding:
    # error（食い違い）/ pending（範囲待ち・範囲未記入・未登録。途中の段）/
    # unverified（範囲を確かめられない）/ warn（注意。完了を妨げない）
    level: str
    where: str
    message: str


@dataclass
class EpisodeState:
    episode_id: str
    scene_id: str | None
    registered: bool
    span_kind: str | None = None  # quote（引用で範囲）/ pending（範囲待ち）/ whole_beat（span 省略＝Beat 全体）
    span_ok: bool | None = None  # None は確かめていない
    detail: str = ""


@dataclass
class SyncReport:
    novel: str
    chapter: int
    metron: bool
    design_items: int | None = None
    scenes: list[str] = field(default_factory=list)
    episodes: list[EpisodeState] = field(default_factory=list)
    eol: dict[str, str] = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)

    def count(self, level: str) -> int:
        return sum(1 for f in self.findings if f.level == level)

    @property
    def ok(self) -> bool:
        """食い違いが無い（途中の段は許す）。"""
        return self.count("error") == 0

    @property
    def complete(self) -> bool:
        """同期が終わった（食い違い・範囲待ち・範囲未記入・未登録・確かめられない範囲のどれも無い）。"""
        return self.ok and self.count("pending") == 0 and self.count("unverified") == 0


# ---------------------------------------------------------------------------
# 部品


def eol_kind(data: bytes) -> str:
    """crlf / lf / mixed / none。"""

    crlf = data.count(b"\r\n")
    lf_only = data.count(b"\n") - crlf
    if crlf and lf_only:
        return "mixed"
    if crlf:
        return "crlf"
    return "lf" if lf_only else "none"


def chapter_items(design_text: str, chapter: int) -> list[tuple[int, str]] | None:
    """設計書の第N章の見出しの下にある番号つきの項（番号, 文）。見出しが無ければ None。"""

    anchor = re.compile(rf"^(#{{2,4}})\s*第\s*{chapter}\s*章(?!\s*第?\s*\d+\s*項)(?![0-9])")
    lines = design_text.splitlines()
    for index, line in enumerate(lines):
        match = anchor.match(line)
        if not match:
            continue
        level = len(match.group(1))
        items: list[tuple[int, str]] = []
        for following in lines[index + 1:]:
            heading = _HEADING_RE.match(following)
            if heading and len(heading.group(1)) <= level:
                break
            item = _ITEM_RE.match(following)
            if item:
                items.append((_to_int(item.group(1)), item.group(2)))
        return items
    return None


def check_items(items: list[tuple[int, str]]) -> list[Finding]:
    findings: list[Finding] = []
    numbers = [number for number, _ in items]
    if numbers != list(range(1, len(numbers) + 1)):
        findings.append(Finding("error", "設計書", f"項番号が 1 からの連番でない: {numbers}"))
    seen: dict[str, int] = {}
    for number, text in items:
        if text in seen:
            findings.append(Finding("error", "設計書", f"項{seen[text]}と項{number}が同じ文（二重に足した疑い）: {text[:40]}"))
        else:
            seen[text] = number
    return findings


def _numbers(spec: str) -> set[int]:
    result: set[int] = set()
    for part in re.split(r"[・、,，\s]+", spec.strip()):
        if not part:
            continue
        bounds = re.split(r"[〜~～\-－]", part)
        values = [_to_int(b) for b in bounds if b.strip()]
        if len(values) == 2 and values[0] <= values[1]:
            result.update(range(values[0], values[1] + 1))
        elif values:
            result.update(values)
    return result


def beat_comments(beats_text: str) -> dict[str, tuple[set[int], str]]:
    """beats の並びの中で、Beat の直前の ``# 章項 …`` の注（番号, 注の全文）を Beat ID ごとに返す。"""

    result: dict[str, tuple[set[int], str]] = {}
    in_list = False
    pending: tuple[set[int], str] | None = None
    for line in beats_text.splitlines():
        if _BEATS_LIST_RE.match(line):
            in_list = True
            continue
        if not in_list:
            continue
        comment = _COMMENT_RE.match(line)
        if comment:
            pending = (_numbers(comment.group(1)), line.strip())
            continue
        beat = _BEAT_ID_RE.match(line)
        if beat:
            result[beat.group(1)] = pending if pending else (set(), "")
            pending = None
    return result


def _saved_scene_spans(work: Path, scene_id: str) -> tuple[dict[str, str] | None, str, bool]:
    """今の本文と同じ版を保存した run の場面の稿を、Beat ごとの本文にして返す。

    場面の稿は、保存時の候補（``publish_state.json`` の ``candidate_path``・``candidate_hash``）と中身が一致する
    ときだけ使う。返り値は (Beat ごとの本文 | None, 版または理由, 食い違いか)。
    """

    from metron.markers import parse_markers
    from novel_sub_episode_need import RecordError, SceneNeed, _choose_run, _read_json
    from work_paths import resolve_reference, resolve_unit
    from writing_bridge.hashes import raw_sha256

    scene_dir = resolve_unit(work, "writing", scene_id).base
    if not scene_dir.is_dir():
        return None, "執筆接続の記録が無い", False
    try:
        run = _choose_run(work, scene_dir, None, SceneNeed(scene_id=scene_id, status="", reason=""))
        state = _read_json(run / "publish_state.json")
    except RecordError as error:
        return None, str(error), False
    adopted_ref, candidate_ref, candidate_hash = (
        state.get("adopted_marked_path"), state.get("candidate_path"), state.get("candidate_hash"))
    if not (isinstance(adopted_ref, str) and adopted_ref
            and isinstance(candidate_ref, str) and candidate_ref
            and isinstance(candidate_hash, str) and candidate_hash):
        return None, f"{run.name} の保存記録に場面の稿・候補の欄が無い", False
    adopted, candidate = resolve_reference(work, adopted_ref), resolve_reference(work, candidate_ref)
    if not adopted.is_file():
        return None, f"{run.name} の場面の稿が無い", False
    if not candidate.is_file():
        return None, f"{run.name} の保存時の候補が無い（場面の稿の版を確かめられない）", False
    if raw_sha256(candidate) != candidate_hash:
        return None, f"{run.name} の保存時の候補が保存後に変わっている", True
    marked = adopted.read_text(encoding="utf-8")
    if marked != candidate.read_text(encoding="utf-8"):  # publish と同じく改行を揃えて比べる
        return None, f"{run.name} の場面の稿が保存時の候補と違う（保存後に書き換えられた）", True
    parsed = parse_markers(marked)
    if parsed.errors:
        return None, f"{run.name} の場面の稿の印が崩れている", True
    return {span.beat: parsed.clean_text[span.start:span.end] for span in parsed.spans}, run.name, False


# ---------------------------------------------------------------------------
# 本体


def _check_scene(work: Path, report: SyncReport, scene_id: str, targeted: set[str],
                 states: dict[str, list[EpisodeState]], covered_all: set[int], eol_files: list[Path]) -> None:
    from metron.contract import load_beat_plan
    from metron.episodes import EpisodeError, load_episodes, locate_span, validate_against_plan
    from work_paths import resolve_unit

    base = resolve_unit(work, "metron", scene_id).base
    beats_path, episodes_path = base / "beats.yaml", base / "episodes.yaml"
    report.scenes.append(scene_id)
    eol_files.append(beats_path)
    where = f"{scene_id}/beats.yaml"
    try:
        plan = load_beat_plan(beats_path)
    except Exception as error:  # noqa: BLE001 - 読めない理由を残す
        report.findings.append(Finding("error", where, f"読めない（{error.__class__.__name__}）"))
        return
    comments = beat_comments(beats_path.read_text(encoding="utf-8"))
    covered = set().union(*(numbers for numbers, _ in comments.values())) if comments else set()
    covered_all.update(covered)
    if not covered:
        report.findings.append(Finding("warn", where, "Beat の前に「# 章項 …」の注が無い（章項との対応を確かめられない）"))
    elif report.design_items is not None:
        extra = sorted(n for n in covered if n > report.design_items or n < 1)
        if extra:
            report.findings.append(Finding("error", where, f"注の章項番号が設計の項（1〜{report.design_items}）の外: {extra}"))
    if not episodes_path.is_file():
        return
    eol_files.append(episodes_path)
    ewhere = f"{scene_id}/episodes.yaml"
    try:
        document = load_episodes(episodes_path)
        validate_against_plan(document, plan, scene_id=scene_id)
    except Exception as error:  # noqa: BLE001 - 書式の誤り・ID の重複・場面違いをそのまま返す
        first = str(error).splitlines()
        report.findings.append(Finding("error", ewhere, "METRON の書式・場面と合わない: " + " / ".join(first[:3])))
        return
    spans: dict[str, str] | None = None
    span_note, span_error, loaded = "", False, False
    for episode in document.episodes:
        state = EpisodeState(episode.id, scene_id, True)
        states.setdefault(episode.id, []).append(state)
        if episode.id not in comments.get(episode.beat_id, (set(), ""))[1]:
            report.findings.append(Finding("warn", where, f"{episode.beat_id} の注に {episode.id} が無い"))
        if episode.span_pending:
            state.span_kind, state.detail = "pending", "範囲待ち"
            report.findings.append(Finding("pending", ewhere, f"{episode.id}: 範囲待ち（span_pending）"))
            continue
        if episode.span is None:
            state.span_kind, state.detail = "whole_beat", "span 省略（Beat 全体）"
            if episode.id in targeted:
                report.findings.append(Finding("pending", ewhere, f"{episode.id}: 範囲が未記入（span も span_pending も無い）"))
            else:
                report.findings.append(Finding("warn", ewhere, f"{episode.id}: span 省略（METRON では Beat 全体）"))
            continue
        state.span_kind = "quote"
        if not loaded:
            spans, span_note, span_error = _saved_scene_spans(work, scene_id)
            loaded = True
        if spans is None:
            state.detail = span_note
            if span_error:
                state.span_ok = False
                report.findings.append(Finding("error", ewhere, f"{episode.id}: 範囲の照合先が使えない（{span_note}）"))
            else:
                report.findings.append(Finding("unverified", ewhere, f"{episode.id}: 範囲を確かめられない（{span_note}）"))
            continue
        text = spans.get(episode.beat_id)
        if text is None:
            state.span_ok, state.detail = False, f"{span_note} に Beat {episode.beat_id} が無い"
            report.findings.append(Finding("error", ewhere, f"{episode.id}: 保存した稿に Beat {episode.beat_id} が無い"))
            continue
        try:
            locate_span(text, episode)
            state.span_ok, state.detail = True, f"{span_note} の {episode.beat_id} で確かめた"
        except EpisodeError as error:
            state.span_ok, state.detail = False, str(error)
            report.findings.append(Finding("error", ewhere, f"{episode.id}: 範囲が決まらない（{error}）"))


def check(work: Path, chapter: int, *, episode_ids: list[str] | None = None,
          expect_eol: dict[str, str] | None = None) -> SyncReport:
    import inspection_flags as iflags
    from novel_length_judge import chapter_text_files
    from work_paths import iter_unit_ids, resolve_unit

    flags = iflags.load_inspection_flags(work / "config.md")
    report = SyncReport(novel=work.name, chapter=chapter, metron=flags.metron == iflags.InspectionFlag.ON)

    eol_files = [work / "design_specification.md", work / "_meta.md", *chapter_text_files(work, chapter)]
    design = work / "design_specification.md"
    if not design.is_file():
        report.findings.append(Finding("error", "設計書", "design_specification.md が無い"))
    else:
        items = chapter_items(design.read_text(encoding="utf-8"), chapter)
        if items is None:
            report.findings.append(Finding("error", "設計書", f"第{chapter}章の見出しが無い"))
        else:
            report.design_items = len(items)
            report.findings.extend(check_items(items))

    wanted = list(dict.fromkeys(episode_ids or []))
    states: dict[str, list[EpisodeState]] = {}
    if report.metron:
        prefix = f"ch{chapter:02d}-"
        covered_all: set[int] = set()
        scene_ids = [s for s in iter_unit_ids(work, "metron")
                     if s.startswith(prefix) and (resolve_unit(work, "metron", s).base / "beats.yaml").is_file()]
        for scene_id in scene_ids:
            _check_scene(work, report, scene_id, set(wanted), states, covered_all, eol_files)
        if covered_all and report.design_items is not None:
            missing = sorted(set(range(1, report.design_items + 1)) - covered_all)
            if missing:
                report.findings.append(Finding("error", f"第{chapter}章の beats.yaml",
                                               f"どの場面の注にも無い設計の項: {missing}"))
        for episode_id, found in states.items():
            if len(found) > 1:
                report.findings.append(Finding("error", f"第{chapter}章の episodes.yaml",
                                               f"{episode_id} が複数の場面にある: "
                                               + "、".join(str(s.scene_id) for s in found)))

    if wanted:
        for episode_id in wanted:
            found = states.get(episode_id)
            if not found:
                report.episodes.append(EpisodeState(episode_id, None, False, detail="未登録"))
                report.findings.append(Finding("pending", "episodes.yaml", f"{episode_id}: 未登録"))
            else:
                report.episodes.extend(found)
    else:
        report.episodes = [state for found in states.values() for state in found]

    for path in eol_files:
        if not path.is_file():
            continue
        rel = path.relative_to(work).as_posix()
        kind = eol_kind(path.read_bytes())
        report.eol[rel] = kind
        if kind == "mixed":
            report.findings.append(Finding("error", rel, "CRLF と LF が混ざっている（足した行の改行が元と違う）"))
    for rel, expected in (expect_eol or {}).items():
        path = work / rel
        if not path.is_file():
            report.findings.append(Finding("error", rel, "改行を照らすファイルが無い"))
            continue
        kind = report.eol.get(rel) or eol_kind(path.read_bytes())
        report.eol[rel] = kind
        if kind not in (expected, "none") and kind != "mixed":
            report.findings.append(Finding("error", rel, f"改行が編集前（{expected}）から {kind} に変わった"))
    return report


def render(report: SyncReport) -> str:
    if not report.ok:
        head = f"食い違い {report.count('error')}件"
    elif report.complete:
        head = "同期完了"
    else:
        head = (f"食い違いなし・途中（範囲待ちなど {report.count('pending')}件、"
                f"確かめられない {report.count('unverified')}件）")
    lines = [f"第{report.chapter}章（METRON {'ON' if report.metron else 'OFF'}）: " + head
             + (f" / 設計の項 {report.design_items}" if report.design_items is not None else "")]
    for state in report.episodes:
        if not state.registered:
            mark = "未登録"
        elif state.span_kind == "pending":
            mark = "範囲待ち"
        elif state.span_kind == "whole_beat":
            mark = "Beat 全体"
        else:
            mark = "未確認" if state.span_ok is None else ("範囲OK" if state.span_ok else "範囲NG")
        lines.append(f"  {state.episode_id} [{state.scene_id or '—'}]: {mark}" + (f"（{state.detail}）" if state.detail else ""))
    for finding in report.findings:
        lines.append(f"  {finding.level}: {finding.where}: {finding.message}")
    if report.eol:
        lines.append("  改行: " + "、".join(f"{path}={kind}" for path, kind in report.eol.items()))
    return "\n".join(lines)


def _parse_expect_eol(values: list[str] | None) -> dict[str, str] | None:
    result: dict[str, str] = {}
    for value in values or []:
        rel, sep, kind = value.rpartition("=")
        if not sep or kind not in ("crlf", "lf") or not rel:
            return None
        result[rel.replace("\\", "/")] = kind
    return result


def main(argv: list[str] | None = None) -> int:
    from console_io import configure_stdio_utf8

    configure_stdio_utf8()
    parser = argparse.ArgumentParser(description="子エピソードを足したあとの同期を確かめる（読み取り専用）")
    parser.add_argument("novel", help="作品フォルダ（novels/NNN_作品名）")
    parser.add_argument("--chapter", type=int, required=True, help="章番号")
    parser.add_argument("--episode", action="append", help="今回足した子エピソードの ID（繰り返し可。範囲の未記入と未登録を途中の段に数える）")
    parser.add_argument("--require-complete", action="store_true", help="同期が終わっていなければ終了コード 2")
    parser.add_argument("--expect-eol", action="append", metavar="PATH=crlf|lf", help="編集前の改行の種類（作品フォルダからの相対パス）")
    parser.add_argument("--json", action="store_true", help="JSON で出す")
    args = parser.parse_args(argv)
    work = Path(args.novel).resolve()
    if not work.is_dir():
        print(f"作品フォルダが無い: {args.novel}", file=sys.stderr)
        return 1
    expect = _parse_expect_eol(args.expect_eol)
    if expect is None:
        print("--expect-eol は 相対パス=crlf か 相対パス=lf", file=sys.stderr)
        return 1
    report = check(work, args.chapter, episode_ids=args.episode, expect_eol=expect)
    if args.json:
        payload = asdict(report)
        payload.update(ok=report.ok, complete=report.complete, pending_count=report.count("pending"),
                       unverified_count=report.count("unverified"))
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(render(report))
    if not report.ok:
        return 2
    return 2 if args.require_complete and not report.complete else 0


if __name__ == "__main__":
    raise SystemExit(main())
