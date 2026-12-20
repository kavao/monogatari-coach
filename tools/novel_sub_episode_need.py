#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""起草の保存後、床（OFF は必須下限・明示調整の許容下限）に届かない章で、子エピソードの案を何件・どこへ出すかを計算する。

計画 _workingspace/plans/20261216_friendly-sub-episode-proposal.md の D1・D3・D6（P1・P1.1）。

    uv run python tools/novel_sub_episode_need.py novels/<作品> --chapter 3
    uv run python tools/novel_sub_episode_need.py novels/<作品> --chapter 3 --json
    uv run python tools/novel_sub_episode_need.py novels/<作品> --chapter 3 --scene ch03-001 --run run-0002

読むだけ。本文・設計・機械の記録・採否表は書き換えない。provider を呼ばない。案の中身は作らない
（出すのは件数と、置き場所を決める材料だけ。中身は書き手が書く）。

METRON ON の場面ごと:

- 使う run は**保存済みの run** だけ: report.json の ``text_save`` が ``success``、``publish_state.json`` の
  ``status`` が ``completed``、``open_issues`` が空で、必須の指摘（BeatMissing・GenerationTruncated）が無い。
  ふだんは、そのうち report.json の ``target_text_sha256`` が今の本文と一致し、番号が最大のものを使う。
  ``--run`` を付けたときはその run を使い、本文との一致だけを見ない（過去の版の試験用。保存済みの条件は同じ）。
- run の ``artifact_refs.json`` に残る ``beats.yaml`` と計測ファイルのハッシュが、今のファイルと一致するかを
  確かめる。合わなければ、その場面は保留（古い計測で判定しない）。
- 不足字数 = max(0, 床 − 計測字数)、不足率 = 不足字数 ÷ 床。床は ``beats.yaml`` の
  ``generation.chars_floor``、計測字数は計測ファイルの ``metrics.scene.chars``。
- report.json の ``length_status`` と計測が食い違うとき（``ok`` なのに床未満、``refine_pending`` なのに床以上）、
  欄が無い・知らない値のときは保留（記録の対応を先に直す）。
- 案を出す: 不足率が ``SUB_EPISODE_PROPOSAL_RATIO`` 以上。または ``SUB_EPISODE_TRIAL_RATIO`` 以上で、
  EndingRush が残るか、padding の候補が異なる行に ``SUB_EPISODE_PADDING_MIN`` 件以上（「迷ったら出す」の試行）。
  padding は、その run で保存した**この場面の稿だけ**（``publish_state.json`` の ``adopted_marked_path`` から
  印を外した本文）を数える。同じ本文ファイルのほかの場面は数えない。数えられなければ保留。
- 必要数 = ceil(不足字数 ÷ 見込み字数)。Beat ごとの字数と下限の差、山の位置、末尾と冒頭の比、置き場所の順を出す。
  山は、Beat の直前の章項の注に「（章の山）」がある Beat（場面表で決めた山）。無いときだけ weight: heavy の
  最後の Beat にし、それが場面の最後の Beat なら確かめるよう注記する。

METRON OFF の章: ``novel_length_judge.py`` と同じ章合計と目標を使い、設計の目安だけなら提案しない。
目標が無い・読めないときは保留。padding は章の本文ファイルで数える。Beat の欄は出さない。

採否表（goal の ``triage.md`` と、評価ループの ``loop_*/triage_r*.md``）から、その章の子エピソードの行を、
日付・ファイル・行の順に読む:

- 行の「どこ」の欄に ``第N章 提案<回>-<番号>``（例 ``第3章 提案1-2``）と書く。
- 区分が ``保留（子エピソード・承認待ち）`` の未返答があれば、新しい案は出さない（返答が先）。
- ``却下（子エピソード）`` でメモに「足さない」がある行のあと、自動の案を止める。
- ``再提案（子エピソード）`` の行（作者が再提案を明示した記録。「どこ」は ``第N章``）があれば、それより前の
  「足さない」を解き、提案の回数もそこから数え直す。却下の履歴は残る。
- ``増量開始（子エピソード）`` の行（既稿の増量の新しい依頼の記録。「どこ」は ``第N章``）があれば、提案の回数だけ
  そこから数え直す。「足さない」は解かない。
- 数え直したあとの提案の回が ``SUB_EPISODE_MAX_ROUNDS`` に達していれば、自動の案は出さない。
- 止めるときは、章と場面の提示数を 0 にする（必要数は診断として残す）。

見込み字数（D6）: ``--per-episode`` を付けなければ、採否表で採った案（``承認（子エピソード）`` /
``反映（お任せ採用）``）のうち、``[段] 保存: run-NNNN`` のある最後の回から、その回の保存 run の場面の字数と、
同じ場面の一つ前の保存 run の字数の差を、その回に採った件数で割る。算出できない・正でないときは初回の値。

数値の正は tools/metron/length.py。終了コード: 0 判定した（案なし・保留を含む）、1 引数の誤り、
2 読めない記録がある（「案なし」と扱わない）。
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field
import json
import math
from pathlib import Path
import re
import sys
import tempfile

_TOOLS = Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

from metron.length import (  # noqa: E402
    SUB_EPISODE_EST_CHARS, SUB_EPISODE_MAX_PRESENTED, SUB_EPISODE_MAX_ROUNDS, SUB_EPISODE_PADDING_MIN,
    SUB_EPISODE_PROPOSAL_RATIO, SUB_EPISODE_TRIAL_RATIO,
)

CATEGORY_HELD = "保留（子エピソード・承認待ち）"
CATEGORY_APPROVED = "承認（子エピソード）"
CATEGORY_DECLINED = "却下（子エピソード）"
CATEGORY_REOPEN = "再提案（子エピソード）"
CATEGORY_EXPAND = "増量開始（子エピソード）"
CATEGORY_DELEGATED = "反映（お任せ採用）"
CATEGORY_GOAL_AUTO = "反映（goal 自動採用）"
AUTO_ADOPT_CATEGORIES = (CATEGORY_DELEGATED, CATEGORY_GOAL_AUTO)
DECLINE_WORD = "足さない"
REQUIRED_CODES = frozenset({"BeatMissing", "GenerationTruncated"})
_ROUND_RE = re.compile(r"提案\s*([0-9０-９]+)")
_BASE_ROUND_RE = re.compile(r"開始前の最大提案番号\s*[:：]\s*([0-9０-９]+)")
_CHAPTER_RE = re.compile(r"第\s*([0-9０-９]+)\s*章")
_RUN_RE = re.compile(r"run-(\d+)")
# 保存の印の値: 新しい書き方は `<場面>/run-NNNN`（run の番号は場面ごとに振られるので場面と組にする）。
# 古い書き方の `run-NNNN` だけのときは、章の中でその番号の run が一つの場面にしか無いときだけ使う。
_SAVE_RE = re.compile(r"\[段\]\s*保存\s*[:：]\s*`?(?:(ch\d{2,}-\d{3,})/)?(run-\d+)")

STATUS_PROPOSE = "案を出す"
STATUS_NONE = "案なし"
STATUS_HOLD = "保留"
STATUS_STOP = "止める"


def _to_int(text: str) -> int:
    return int(text.translate(str.maketrans("０１２３４５６７８９", "0123456789")))


# ---------------------------------------------------------------------------
# 計算（記録に依らない部分。試験はここを直に呼ぶ）


def shortage(floor: int, chars: int) -> tuple[int, float]:
    """床（または章の目標）と字数から、不足字数と不足率（丸めない）を返す。"""

    if floor <= 0:
        raise ValueError("床・目標は正の整数")
    missing = max(0, floor - chars)
    return missing, missing / floor


def decide(ratio: float, *, ending_rush: bool, padding_lines: int | None) -> tuple[bool, str]:
    """案を出すかと、その理由を返す（D1）。padding_lines が None なら数えていない。"""

    if ratio <= 0:
        return False, "床に届いている"
    if ratio >= SUB_EPISODE_PROPOSAL_RATIO:
        return True, f"不足率 {ratio:.2%} が {SUB_EPISODE_PROPOSAL_RATIO:.0%} 以上"
    if ratio >= SUB_EPISODE_TRIAL_RATIO:
        if ending_rush:
            return True, f"不足率 {ratio:.2%}（{SUB_EPISODE_TRIAL_RATIO:.0%} 以上）で EndingRush が残る（迷ったら出す）"
        if padding_lines is not None and padding_lines >= SUB_EPISODE_PADDING_MIN:
            return True, (f"不足率 {ratio:.2%}（{SUB_EPISODE_TRIAL_RATIO:.0%} 以上）で padding の候補が"
                          f" {padding_lines} 行（迷ったら出す）")
        return False, f"不足率 {ratio:.2%} は {SUB_EPISODE_PROPOSAL_RATIO:.0%} 未満で、例外にも当たらない"
    return False, f"不足率 {ratio:.2%} は {SUB_EPISODE_TRIAL_RATIO:.0%} 未満"


def needs_padding(ratio: float, *, ending_rush: bool) -> bool:
    """padding を数えないと決まらない帯か（試行の帯で、EndingRush が無い）。"""

    return SUB_EPISODE_TRIAL_RATIO <= ratio < SUB_EPISODE_PROPOSAL_RATIO and not ending_rush


def needed(missing: int, per_episode: int = SUB_EPISODE_EST_CHARS) -> int:
    """不足字数を見込み字数で割って切り上げる（D3）。"""

    if per_episode <= 0:
        per_episode = SUB_EPISODE_EST_CHARS
    return math.ceil(missing / per_episode) if missing > 0 else 0


def presented_total(need_total: int) -> int:
    """章の提示数: 必要数の合計が正なら「合計 + 1」と上限の小さい方（D3）。"""

    return min(need_total + 1, SUB_EPISODE_MAX_PRESENTED) if need_total > 0 else 0


def allocate(scenes: list[tuple[str, float, int]]) -> dict[str, int]:
    """場面（ID, 不足率, 必要数）へ提示枠を配る（D3）。

    不足率の高い順（同率なら渡した順）に1案ずつ、必要数まで繰り返す。枠が余れば（予備の1枠）、
    いちばん不足率の高い場面に足す。場面間で過不足は相殺しない。
    """

    order = sorted(range(len(scenes)), key=lambda i: (-scenes[i][1], i))
    order = [i for i in order if scenes[i][2] > 0]
    slots = presented_total(sum(scenes[i][2] for i in order))
    given = {scenes[i][0]: 0 for i in order}
    while slots > 0:
        progressed = False
        for i in order:
            scene_id, _, need = scenes[i]
            if slots == 0:
                break
            if given[scene_id] < need:
                given[scene_id] += 1
                slots -= 1
                progressed = True
        if not progressed:
            break
    if slots > 0 and order:
        given[scenes[order[0]][0]] += slots
    return given


@dataclass
class BeatRow:
    beat_id: str
    weight: str | None
    chars: int
    chars_hint: int | None
    gap: int  # 下限まで足りない字数（届いていれば 0）
    after_peak: bool


PEAK_MARK = "章の山"
_PEAK_COMMENT_RE = re.compile(r"^\s*#.*(章の山|（山）|\(山\))")
_BEATS_LIST_RE = re.compile(r"^beats\s*:")
_BEAT_ID_LINE_RE = re.compile(r"^\s*-\s*id\s*:\s*['\"]?([^'\"\s#]+)")


def marked_peaks(beats_text: str) -> list[str]:
    """``beats:`` の並びで、直前の注に「（章の山）」がある Beat の ID を並び順に返す。"""

    marked: list[str] = []
    in_list = False
    pending = False
    for line in beats_text.splitlines():
        if _BEATS_LIST_RE.match(line):
            in_list = True
            continue
        if not in_list:
            continue
        if line.lstrip().startswith("#"):
            pending = pending or bool(_PEAK_COMMENT_RE.match(line))
            continue
        if not line.strip():
            continue
        beat = _BEAT_ID_LINE_RE.match(line)
        if beat and pending:
            marked.append(beat.group(1))
        # 直前（空行と注だけを挟む）の注だけを印にする。前の Beat の欄の中の注は次の Beat へ持ち越さない
        pending = False
    return marked


def find_peak(beats, beats_text: str) -> tuple[int | None, str | None, list[str]]:
    """山の Beat（位置・決め方・注記）。

    場面表で決めた山を、``beats.yaml`` の Beat の直前の章項の注に「（章の山）」と書く（新しい YAML 欄は作らない）。
    印があればそれを使う。無いときだけ weight: heavy の最後の Beat にし、それが場面の最後の Beat なら
    山の後に置けないと決めつけず、山を確かめるよう注記する。
    """

    ids = [beat.id for beat in beats]
    notes: list[str] = []
    marked = [beat_id for beat_id in marked_peaks(beats_text) if beat_id in ids]
    if marked:
        if len(marked) > 1:
            notes.append(f"「（{PEAK_MARK}）」の注が複数ある（{', '.join(marked)}）。最初の {marked[0]} を山とする")
        return ids.index(marked[0]), f"注（{PEAK_MARK}）", notes
    heavy = [index for index, beat in enumerate(beats) if beat.weight == "heavy"]
    if not heavy:
        return None, None, notes
    index = heavy[-1]
    if index == len(beats) - 1 and len(heavy) > 1:
        notes.append(f"山の印（章項の注の「（{PEAK_MARK}）」）が無く、最後の heavy（{ids[index]}）は場面の最後の Beat。"
                     "場面表の山と合っているか確かめる（違えば beats.yaml の章項の注に印を書く）")
    return index, "最後の heavy", notes


def placement(beats: list[BeatRow], *, ending_rush: bool, has_peak: bool | None = None) -> tuple[list[str], list[str]]:
    """置き場所の順（Beat ID）と注記を返す（D3）。

    EndingRush が残る場面は、山の後の Beat を先に（下限との差の大きい順）、そのあと残りを差の大きい順。
    それ以外は差の大きい順（同じなら後ろの Beat を先）。``has_peak`` を省くと heavy の有無で決める。
    """

    notes: list[str] = []
    indexed = list(enumerate(beats))
    by_gap = sorted(indexed, key=lambda item: (-item[1].gap, -item[0]))
    if not ending_rush:
        return [beat.beat_id for _, beat in by_gap], notes
    after = [item for item in by_gap if item[1].after_peak]
    before = [item for item in by_gap if not item[1].after_peak]
    if has_peak is None:
        has_peak = any(beat.weight == "heavy" for beat in beats)
    if not has_peak:
        notes.append("山（章項の注の「（章の山）」か weight: heavy の Beat）が無い。EndingRush の後半配置は場面の言葉で決める")
        return [beat.beat_id for _, beat in by_gap], notes
    if not after:
        notes.append("山の後に Beat が無い。持ち帰りを置く先が無いので、後半に置く案を数合わせで作らない")
        return [beat.beat_id for _, beat in by_gap], notes
    if len(after) == 1:
        notes.append("山の後の Beat は一つ（持ち帰りは同じ Beat の後ろの段落か、次の章で使う）")
    notes.append("EndingRush が残る: 案の半数以上を山の後に置く")
    return [beat.beat_id for _, beat in after + before], notes


# ---------------------------------------------------------------------------
# 記録を読む


class RecordError(Exception):
    """記録を判定に使えない（保留の理由）。"""


@dataclass
class SceneNeed:
    scene_id: str
    status: str  # 案を出す / 案なし / 保留 / 止める
    reason: str
    run_id: str | None = None
    chars: int | None = None
    floor: int | None = None
    missing: int | None = None
    ratio: float | None = None
    length_status: str | None = None
    ending_rush: bool | None = None
    head_tail_ratio: float | None = None
    padding_lines: int | None = None
    padding_error: str | None = None
    need: int = 0
    presented: int = 0
    peak_beat: str | None = None
    peak_source: str | None = None  # 注（章の山） / 最後の heavy
    beats: list[BeatRow] = field(default_factory=list)
    placement: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class AdoptedRow:
    round: int | None
    save_run: str | None
    source: str
    save_scene: str | None = None


@dataclass
class TriageState:
    rounds: int = 0  # 再提案のあとで数えた提案の回
    max_round: int = 0  # 採否表にある最大の回（再提案の前も含む）
    held: int = 0
    declined: bool = False
    reopened: bool = False
    adopted: int = 0
    adopted_rows: list[AdoptedRow] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)


@dataclass
class ChapterNeed:
    novel: str
    chapter: int
    metron: bool
    per_episode: int
    per_episode_source: str  # 指定 / 実績 / 初回の値
    status: str  # 案を出す / 案なし / 保留 / 止める
    reason: str
    presented: int = 0
    need_total: int = 0
    over_cap: int = 0  # 上限を超えて今回扱えない必要数
    scenes: list[SceneNeed] = field(default_factory=list)
    chapter_chars: int | None = None
    chapter_target: int | None = None
    chapter_target_source: str | None = None
    chapter_status: str | None = None
    coverage: str | None = None
    length_reason: str | None = None
    missing: int | None = None
    ratio: float | None = None
    padding_lines: int | None = None
    padding_error: str | None = None
    triage: TriageState = field(default_factory=TriageState)
    errors: list[str] = field(default_factory=list)


def lint_padding_lines(work: Path, text: str) -> int:
    """作品の lint 設定で、text の padding の候補がある異なる行の数を返す。数えられなければ例外。"""

    import novel_text_rewrite_lint as lint

    config, _ = lint.resolve_config(lint.repo_root(), work)
    defaults = config.get("defaults") or {}
    skip = [lint._compile(str(p)) for p in (defaults.get("skip_line_patterns") or [])]
    allow = [lint._compile(str(p)) for p in (config.get("allowlist_patterns") or [])]
    rules = lint.build_all_rules(config)
    active = [rules[rule_id] for rule_id in lint.resolve_profile(config, "padding") if rule_id in rules]
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "scene.md"
        path.write_text(text, encoding="utf-8", newline="")
        issues = lint.lint_file(path, active_rules=active, skip_patterns=skip, allowlist=allow, rel_path="scene.md")
    failed = [issue for issue in issues if issue.rule_id == "file_read"]
    if failed:
        raise OSError(failed[0].message)
    return len({issue.line for issue in issues if issue.level != "error"})


def _padding_for_files(work: Path, files: list[Path]) -> tuple[int | None, str | None]:
    try:
        return sum(lint_padding_lines(work, path.read_text(encoding="utf-8")) for path in files), None
    except Exception as error:  # noqa: BLE001 - 数えられない理由をそのまま返す（案なしと扱わない）
        return None, f"padding を数えられない（{error.__class__.__name__}: {error}）"


def _read_json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise RecordError(f"{path.name} の形が違う")
    return data


def _runs(scene_dir: Path) -> list[Path]:
    runs = [p for p in scene_dir.iterdir() if p.is_dir() and _RUN_RE.fullmatch(p.name)]
    return sorted(runs, key=lambda p: int(_RUN_RE.fullmatch(p.name).group(1)), reverse=True)  # type: ignore[union-attr]


def saved_problem(run: Path) -> str | None:
    """保存済みの run の条件に当たらない理由（当たれば None）。"""

    if not (run / "report.json").is_file():
        return "report.json が無い"
    report = _read_json(run / "report.json")
    if report.get("text_save") != "success":
        return f"保存が終わっていない（text_save: {report.get('text_save')}）"
    state_path = run / "publish_state.json"
    if not state_path.is_file():
        return "publish_state.json が無い（保存用の run ではない）"
    if _read_json(state_path).get("status") != "completed":
        return "publish が completed でない"
    if report.get("open_issues"):
        return "未解決の検査が残る（open_issues）"
    codes = {f.get("code") for f in report.get("findings", []) if isinstance(f, dict)}
    if codes & REQUIRED_CODES:
        return "必須の指摘が残る（" + "、".join(sorted(codes & REQUIRED_CODES)) + "）"
    return None


def _measured(work: Path, run: Path) -> tuple[dict, dict, Path]:
    """run の計測ファイルと beats.yaml を、記録したハッシュと照らしてから返す（metrics, refs, beats のパス）。"""

    import yaml

    from work_paths import resolve_reference
    from writing_bridge.hashes import raw_sha256

    refs_path = run / "artifact_refs.json"
    if not refs_path.is_file():
        raise RecordError("artifact_refs.json が無い（測った版を確かめられない）")
    refs = _read_json(refs_path).get("metron") or {}
    beats_ref, metrics_ref = refs.get("beats") or {}, refs.get("metrics") or {}
    if not beats_ref.get("path") or not metrics_ref.get("path"):
        raise RecordError("artifact_refs.json に beats / metrics の記録が無い")
    beats_path = resolve_reference(work, beats_ref["path"])
    metrics_path = resolve_reference(work, metrics_ref["path"])
    if not metrics_path.is_file() or raw_sha256(metrics_path) != metrics_ref.get("raw_sha256"):
        raise RecordError("計測ファイルが測ったときと違う。古い計測で判定しない")
    metrics = (yaml.safe_load(metrics_path.read_text(encoding="utf-8")) or {}).get("metrics") or {}
    if not isinstance(metrics, dict):
        raise RecordError("計測ファイルの形が違う")
    return metrics, {"beats": beats_ref, "beats_path": beats_path}, beats_path


def scene_chars(work: Path, run: Path) -> int:
    metrics, _, _ = _measured(work, run)
    chars = (metrics.get("scene") or {}).get("chars")
    if not isinstance(chars, int):
        raise RecordError("計測ファイルに場面の字数が無い")
    return chars


def _scene_text(work: Path, run: Path) -> str:
    """その run で保存した、この場面だけの稿（印を外した本文）。"""

    from metron.markers import parse_markers
    from work_paths import resolve_reference

    state = _read_json(run / "publish_state.json")
    adopted = state.get("adopted_marked_path")
    if not isinstance(adopted, str):
        raise RecordError("publish_state.json に場面の稿（adopted_marked_path）が無い")
    path = resolve_reference(work, adopted)
    if not path.is_file():
        raise RecordError(f"場面の稿が無い: {adopted}")
    return parse_markers(path.read_text(encoding="utf-8")).clean_text


def _choose_run(work: Path, scene_dir: Path, run_name: str | None, need: SceneNeed) -> Path:
    import yaml

    from writing_bridge.hashes import text_sha256

    if run_name:
        run = scene_dir / run_name
        problem = saved_problem(run) if run.is_dir() else f"{run_name} が無い"
        if problem:
            raise RecordError(f"{run_name}: {problem}")
        need.notes.append("--run 指定: 今の本文との一致は見ない（過去の版の判定。保存済みの条件は同じ）")
        return run
    skipped: list[str] = []
    for run in _runs(scene_dir):
        problem = saved_problem(run)
        if problem:
            skipped.append(f"{run.name}: {problem}")
            continue
        request = yaml.safe_load((run / "request.yaml").read_text(encoding="utf-8")) or {}
        text_rel = (request.get("target") or {}).get("text_path")
        if not isinstance(text_rel, str) or not (work / text_rel).is_file():
            continue
        report = _read_json(run / "report.json")
        if report.get("target_text_sha256") == text_sha256((work / text_rel).read_text(encoding="utf-8")):
            return run
    raise RecordError("今の本文と同じ版を保存した run が無い（計測が古いか、保存が終わっていない）")


def _scene_need(work: Path, scene_id: str, *, run_name: str | None, per_episode: int,
                expansion: bool = False) -> SceneNeed:
    from metron.contract import load_beat_plan
    from work_paths import resolve_unit
    from writing_bridge.hashes import raw_sha256

    need = SceneNeed(scene_id=scene_id, status=STATUS_HOLD, reason="")
    scene_dir = resolve_unit(work, "writing", scene_id).base
    if not scene_dir.is_dir():
        need.reason = "執筆接続の記録が無い（未計測）"
        return need
    try:
        run = _choose_run(work, scene_dir, run_name, need)
        need.run_id = run.name
        metrics, refs, beats_path = _measured(work, run)
        if not beats_path.is_file() or raw_sha256(beats_path) != refs["beats"].get("raw_sha256"):
            raise RecordError("beats.yaml が測ったときと違う（今の版しか無い）。古い計測で判定しない")
    except RecordError as error:
        need.reason = str(error)
        return need
    plan = load_beat_plan(beats_path)
    report = _read_json(run / "report.json")
    chars = (metrics.get("scene") or {}).get("chars")
    if not isinstance(chars, int):
        need.reason = "計測ファイルに場面の字数が無い"
        return need
    need.chars, need.floor = chars, plan.generation.chars_floor
    need.head_tail_ratio = (metrics.get("scene") or {}).get("head_tail_ratio")
    need.missing, need.ratio = shortage(need.floor, chars)
    need.length_status = report.get("length_status")
    codes = {finding.get("code") for finding in report.get("findings", []) if isinstance(finding, dict)}
    need.ending_rush = "EndingRush" in codes

    measured = {item.get("id"): item.get("chars") for item in metrics.get("beats") or [] if isinstance(item, dict)}
    peak_index, need.peak_source, peak_notes = find_peak(plan.beats, beats_path.read_text(encoding="utf-8"))
    need.peak_beat = plan.beats[peak_index].id if peak_index is not None else None
    for index, beat in enumerate(plan.beats):
        hint = beat.budget.chars_hint if beat.budget else None
        got = measured.get(beat.id)
        got = got if isinstance(got, int) else 0
        need.beats.append(BeatRow(beat.id, beat.weight, got, hint, max(0, (hint or 0) - got),
                                  peak_index is not None and index > peak_index))

    # length_status と計測の対応（食い違えば保留。記録の対応を先に直す）
    below = need.missing > 0
    if need.length_status not in ("ok", "refine_pending"):
        need.reason = f"length_status が無い・知らない値（{need.length_status}）"
        return need
    if (need.length_status == "ok") == below:
        need.reason = (f"記録が食い違う（length_status: {need.length_status}、計測 {chars} / 床 {need.floor}）。"
                       "版の対応を先に直す")
        return need

    if expansion:
        need.status, need.reason = STATUS_NONE, "章の増量候補"
        need.placement, notes = placement(need.beats, ending_rush=need.ending_rush,
                                          has_peak=need.peak_beat is not None)
        need.notes.extend(peak_notes + notes)
        return need
    if not below:
        need.status, need.reason = STATUS_NONE, "床に届いている"
        return need
    if needs_padding(need.ratio, ending_rush=need.ending_rush):
        try:
            need.padding_lines = lint_padding_lines(work, _scene_text(work, run))
        except Exception as error:  # noqa: BLE001 - 数えられない理由を残して保留にする
            need.padding_error = f"padding を数えられない（{error.__class__.__name__}: {error}）"
            need.reason = need.padding_error
            return need
    propose, need.reason = decide(need.ratio, ending_rush=need.ending_rush, padding_lines=need.padding_lines)
    need.status = STATUS_PROPOSE if propose else STATUS_NONE
    if propose:
        need.need = needed(need.missing, per_episode)
        need.placement, notes = placement(need.beats, ending_rush=need.ending_rush,
                                          has_peak=need.peak_beat is not None)
        need.notes.extend(peak_notes + notes)
    return need


def _triage_files(work: Path) -> tuple[list[Path], list[str]]:
    from work_paths import WorkPathError, iter_unit_ids, resolve_unit

    files: list[Path] = []
    errors: list[str] = []
    for day in sorted(set(iter_unit_ids(work, "reader"))):
        try:
            base = resolve_unit(work, "reader", day).base
        except WorkPathError as error:
            errors.append(f"{error.code}: reader/{day} {error}")
            continue
        day_files = sorted(base.glob("loop_*/triage_r*.md"))
        if (base / "triage.md").is_file():
            day_files.append(base / "triage.md")
        files.extend(sorted(day_files, key=lambda p: p.relative_to(base).as_posix()))
    return files, errors


def read_triage(work: Path, chapter: int) -> tuple[TriageState, list[str]]:
    """採否表から、その章の子エピソードの行を日付・ファイル・行の順に読む。"""

    from novel_pending_work import _cells

    state = TriageState()
    files, errors = _triage_files(work)
    base_round = 0
    for path in files:
        try:
            text = path.read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError) as error:
            errors.append(f"読めない: {path.relative_to(work).as_posix()} ({error.__class__.__name__})")
            continue
        heading_chapter: int | None = None
        found = False
        for line in text.splitlines():
            if line.startswith("#"):
                match = _CHAPTER_RE.search(line)
                if match:
                    heading_chapter = _to_int(match.group(1))
                continue
            cells = _cells(line)
            if not cells or len(cells) < 2:
                continue
            category, where = cells[0], cells[1]
            auto_adopt = any(category.startswith(name) for name in AUTO_ADOPT_CATEGORIES)
            if "子エピソード" not in category and not (auto_adopt and "提案" in where):
                continue
            match = _CHAPTER_RE.search(where)
            row_chapter = _to_int(match.group(1)) if match else heading_chapter
            if row_chapter != chapter:
                continue
            found = True
            rest = " ".join(cells[2:])
            if category.startswith(CATEGORY_REOPEN):
                # 作者が再提案を明示した: 前の「足さない」を解き、回数をここから数え直す
                state.declined, state.reopened = False, True
                base_round = max(base_round, state.max_round)
                continue
            if category.startswith(CATEGORY_EXPAND):
                # 同日の goal と通常ループは読み順が前後する。旧形式だけ読取時の最大値を使う。
                marker = _BASE_ROUND_RE.search(cells[-1]) if len(cells) >= 4 else None
                start = _to_int(marker.group(1)) if marker else state.max_round
                base_round = max(base_round, start)
                continue
            round_match = _ROUND_RE.search(where)
            row_round = _to_int(round_match.group(1)) if round_match else None
            if row_round is not None:
                state.max_round = max(state.max_round, row_round)
            if category.startswith(CATEGORY_HELD):
                state.held += 1
            elif category.startswith(CATEGORY_DECLINED):
                if DECLINE_WORD in rest:
                    state.declined = True
            elif category.startswith(CATEGORY_APPROVED) or auto_adopt:
                state.adopted += 1
                save = _SAVE_RE.search(rest)
                state.adopted_rows.append(AdoptedRow(row_round, save.group(2) if save else None,
                                                     path.relative_to(work).as_posix(),
                                                     save.group(1) if save else None))
        if found:
            state.sources.append(path.relative_to(work).as_posix())
    if base_round > state.max_round and not errors:
        errors.append(f"第{chapter}章の開始前の最大提案番号 {base_round} が採否表の最大 {state.max_round} を超える")
    state.rounds = max(0, state.max_round - base_round)
    return state, errors


def estimate_per_episode(work: Path, chapter: int, triage: TriageState) -> tuple[int | None, str]:
    """採った案の実績から1件あたりの字数を出す（D6）。出せなければ (None, 理由)。"""

    from work_paths import iter_unit_ids, resolve_unit

    rows = [row for row in triage.adopted_rows if row.round is not None and row.save_run]
    if not rows:
        return None, "採った案に保存の記録（[段] 保存: run-NNNN）が無い"
    last = max(row.round for row in rows)  # type: ignore[type-var]
    in_round = [row for row in triage.adopted_rows if row.round == last]
    prefix = f"ch{chapter:02d}-"
    chapter_scenes = [s for s in iter_unit_ids(work, "writing") if s.startswith(prefix)]
    saves: set[tuple[str, str]] = set()
    for row in in_round:
        if not row.save_run:
            continue
        if row.save_scene:
            if row.save_scene not in chapter_scenes:
                return None, f"{row.save_scene} が第{chapter}章の場面に無い"
            saves.add((row.save_scene, row.save_run))
            continue
        # 古い書き方（番号だけ）。同じ番号の run が二つ以上の場面にあれば、どの場面か決められない
        owners = [s for s in chapter_scenes if (resolve_unit(work, "writing", s).base / row.save_run).is_dir()]
        if not owners:
            return None, f"{row.save_run} が第{chapter}章の場面に無い"
        if len(owners) > 1:
            return None, (f"{row.save_run} が複数の場面（{'、'.join(owners)}）にあり、どの場面の保存か決められない"
                          "（`[段] 保存: <場面>/run-NNNN` と書く）")
        saves.add((owners[0], row.save_run))
    increase = 0
    for scene_id, save_run in sorted(saves):
        scene_dir = resolve_unit(work, "writing", scene_id).base
        run = scene_dir / save_run
        if not run.is_dir():
            return None, f"{scene_id}/{save_run} が無い"
        earlier = [r for r in _runs(scene_dir)
                   if int(_RUN_RE.fullmatch(r.name).group(1)) < int(_RUN_RE.fullmatch(save_run).group(1))  # type: ignore[union-attr]
                   and saved_problem(r) is None]
        if not earlier:
            return None, f"{scene_id} に {save_run} より前の保存 run が無い"
        increase += scene_chars(work, run) - scene_chars(work, earlier[0])
    per = increase / len(in_round)
    if per <= 0:
        return None, f"提案{last}回目の増加が正でない（{increase}字 / {len(in_round)}件）"
    return round(per), f"提案{last}回目の実績（{increase}字 / {len(in_round)}件）"


def _expand_chapter(work: Path, result: ChapterNeed, goal: int, increment: bool) -> None:
    """後からの増量は章全体で一度だけ不足を計算する。場面の床は変更しない。"""
    from novel_length_judge import judge_chapter

    current = judge_chapter(work, result.chapter, target=goal).chars
    result.chapter_chars = current
    result.chapter_target = current + goal if increment else goal
    result.chapter_target_source = "増量依頼"
    result.missing, result.ratio = shortage(result.chapter_target, current)
    if result.errors or any(s.status == STATUS_HOLD for s in result.scenes):
        result.status, result.reason = STATUS_HOLD, "増量前に場面の版と計測を確認する"
        return
    if not result.missing:
        result.status, result.reason = STATUS_NONE, "指定の仕上がり字数に到達"
        return
    result.status, result.reason = STATUS_PROPOSE, "指定の仕上がり字数までの増量"
    result.need_total = needed(result.missing, result.per_episode)
    result.presented = presented_total(result.need_total)
    result.over_cap = max(0, result.need_total - SUB_EPISODE_MAX_PRESENTED)
    if result.scenes:
        # 不足率の高い場面から順に配る。余分な選択肢は最初の場面へ。
        order = sorted(result.scenes, key=lambda s: -(s.ratio or 0))
        for i, s in enumerate(order):
            s.need = (result.need_total + len(order) - 1 - i) // len(order)
        given = allocate([(s.scene_id, s.ratio or 0, s.need) for s in order])
        for s in order:
            s.presented = given.get(s.scene_id, 0)
            if s.presented:
                s.status, s.reason = STATUS_PROPOSE, result.reason


def judge(work: Path, chapter: int, *, expand_to: int | None = None, add_chars: int | None = None,
          target: int | None = None, scene: str | None = None,
          story_reason: str | None = None,
          required: int | None = None, loop: Path | None = None, request: str | None = None,
          run: str | None = None, per_episode: int | None = None) -> ChapterNeed:
    import inspection_flags as iflags
    from work_paths import WorkPathError, iter_unit_ids

    if story_reason is not None and (not story_reason.strip() or expand_to or add_chars or scene or run):
        raise ValueError("物語上の不足は章全体で、増量依頼と分けて指定してください")
    expansion = expand_to if expand_to is not None else add_chars
    if expansion is not None and (expansion <= 0 or scene or run or target is not None
                                  or required is not None or loop or request
                                  or (expand_to is not None and add_chars is not None)):
        raise ValueError("章の増量は正の字数を一つだけ指定してください")
    flags = iflags.load_inspection_flags(work / "config.md")
    metron = flags.metron == iflags.InspectionFlag.ON
    result = ChapterNeed(novel=work.name, chapter=chapter, metron=metron, per_episode=SUB_EPISODE_EST_CHARS,
                         per_episode_source="初回の値", status=STATUS_HOLD, reason="")
    result.triage, triage_errors = read_triage(work, chapter)
    result.errors.extend(triage_errors)
    if per_episode is not None:
        result.per_episode, result.per_episode_source = per_episode, "指定"
    elif result.triage.adopted_rows:
        try:
            estimate, why = estimate_per_episode(work, chapter, result.triage)
        except Exception as error:  # noqa: BLE001 - 実績が読めなければ初回の値で進め、理由を残す
            estimate, why = None, f"実績を読めない（{error.__class__.__name__}: {error}）"
        if estimate is not None:
            result.per_episode, result.per_episode_source = estimate, why
        else:
            result.per_episode_source = f"初回の値（{why}）"

    if metron:
        prefix = f"ch{chapter:02d}-"
        scene_ids = [s for s in iter_unit_ids(work, "writing") if s.startswith(prefix)]
        if scene:
            scene_ids = [s for s in scene_ids if s == scene]
        if not scene_ids:
            result.reason = "この章の執筆接続の場面が無い（未計測）"
            return result
        for scene_id in scene_ids:
            try:
                result.scenes.append(_scene_need(work, scene_id, run_name=run if scene else None,
                                                 per_episode=result.per_episode, expansion=expansion is not None))
            except WorkPathError as error:
                result.errors.append(f"{error.code}: writing/{scene_id} {error}")
            except Exception as error:  # noqa: BLE001 - 壊れた YAML・型の違いなど。理由を残して「案なし」にしない
                result.errors.append(f"{scene_id}: 記録を読めない（{error.__class__.__name__}: {error}）")
        held = [s.scene_id for s in result.scenes if s.status == STATUS_HOLD]
        proposing = [s for s in result.scenes if s.status == STATUS_PROPOSE]
        given = allocate([(s.scene_id, s.ratio or 0.0, s.need) for s in proposing])
        for s in proposing:
            s.presented = given.get(s.scene_id, 0)
        result.need_total = sum(s.need for s in proposing)
        # 章の不足は案を出す場面の不足の和（床を超えた場面の余りで相殺しない）。案内の「約M字」に使う
        result.missing = sum(s.missing or 0 for s in proposing)
        result.presented = sum(given.values())
        result.over_cap = max(0, result.need_total - SUB_EPISODE_MAX_PRESENTED)
        if proposing:
            result.status, result.reason = STATUS_PROPOSE, "床に届かない場面がある"
            if held:
                result.reason += "（ほかに保留の場面: " + "、".join(held) + "）"
        elif held:
            result.status, result.reason = STATUS_HOLD, "判定できない場面: " + "、".join(held)
        else:
            result.status, result.reason = STATUS_NONE, "どの場面も案を出す条件に当たらない"
    if expansion is not None:
        _expand_chapter(work, result, expansion, add_chars is not None)
    elif not metron:
        from novel_length_judge import chapter_text_files, judge_chapter

        length = judge_chapter(work, chapter, target=target, required=required, loop=loop, request=request)
        result.chapter_status, result.coverage = length.target_status, length.coverage
        result.length_reason = length.reason
        result.chapter_chars = length.chars
        result.chapter_target, result.chapter_target_source = length.target, length.target_source
        if not length.target or length.target <= 0:
            result.reason = f"章の目標が無い・読めない（{length.target_source}）"
        elif length.target_source == "設計の分量目安" or length.complete:
            result.missing, result.ratio = shortage(length.target, length.chars)
            result.status = STATUS_NONE
            result.reason = length.reason + "。分量由来の案なし"
        else:
            result.missing, result.ratio = shortage(length.target, length.chars)
            if needs_padding(result.ratio, ending_rush=False) and result.missing:
                result.padding_lines, result.padding_error = _padding_for_files(
                    work, chapter_text_files(work, chapter))
            if result.padding_error:
                result.reason = result.padding_error
            else:
                propose, result.reason = decide(result.ratio, ending_rush=False, padding_lines=result.padding_lines)
                result.status = STATUS_PROPOSE if propose else STATUS_NONE
                if propose:
                    result.need_total = needed(result.missing, result.per_episode)
                    result.presented = presented_total(result.need_total)
                    result.over_cap = max(0, result.need_total - SUB_EPISODE_MAX_PRESENTED)

    # 描写だけでは伝わらない行動の不足。字数から件数を算出しない。
    if story_reason and not result.errors and result.coverage in (None, "不要", "ok"):
        if result.status == STATUS_NONE or (not metron and result.chapter_target_source == "なし"):
            result.status = STATUS_PROPOSE
            result.reason = "人物の行動が必要: " + story_reason.strip()
            result.need_total = result.presented = 1

    # 採否表の状態で止める（D1 の「足さない」、D6 の回数、未返答が先）。
    if result.status == STATUS_PROPOSE:
        stop = None
        if result.triage.declined:
            stop = "作者が「足さない」と返した章（『再提案（子エピソード）』の行があるまで自動の案を出さない）"
        elif result.triage.held:
            stop = f"未返答の子エピソードの案が {result.triage.held} 件ある（返答が先）"
        elif result.triage.rounds >= SUB_EPISODE_MAX_ROUNDS:
            stop = (f"提案は既に {result.triage.rounds} 回（上限 {SUB_EPISODE_MAX_ROUNDS} 回）。"
                    "分量は清書待ちとし、不足と設計密度の見直しを報告する")
        if stop:
            result.status, result.reason = STATUS_STOP, stop
            result.presented = 0
            for s in result.scenes:
                if s.status == STATUS_PROPOSE:
                    s.status, s.presented = STATUS_STOP, 0
    if result.errors and result.status != STATUS_STOP:
        result.status = STATUS_HOLD
        result.presented = 0
        for s in result.scenes:
            if s.status == STATUS_PROPOSE:
                s.status, s.presented = STATUS_HOLD, 0
        result.reason = (result.reason + "。" if result.reason else "") + "読めない記録がある（案なしと扱わない）"
    return result


def render(result: ChapterNeed) -> str:
    lines = [f"第{result.chapter}章（METRON {'ON' if result.metron else 'OFF'}）: {result.status} — {result.reason}"]
    if result.need_total:
        lines.append(f"  必要数 {result.need_total} / 提示数 {result.presented}（見込み {result.per_episode}字/件:"
                     f" {result.per_episode_source}"
                     + (f"、上限を超える必要数 {result.over_cap}" if result.over_cap else "") + "）")
    if result.chapter_chars is not None:
        lines.append(f"  章合計 {result.chapter_chars}字 / 目標 {result.chapter_target or '—'}"
                     f"（{result.chapter_target_source}）"
                     + (f" / 不足 {result.missing}字（{result.ratio:.2%}）" if result.ratio is not None else "")
                     + (f" / padding {result.padding_lines}行" if result.padding_lines is not None else ""))
    if result.padding_error:
        lines.append(f"  注: {result.padding_error}")
    for s in result.scenes:
        lines.append(f"  場面 {s.scene_id} [{s.run_id or '—'}]: {s.status} — {s.reason}")
        if s.chars is not None:
            lines.append(f"    字数 {s.chars} / 床 {s.floor} / 不足 {s.missing}字（{s.ratio:.2%}）"
                         f" / length_status {s.length_status}"
                         f" / EndingRush {'あり' if s.ending_rush else 'なし'}"
                         + (f" / 末尾と冒頭の比 {s.head_tail_ratio:.2f}" if isinstance(s.head_tail_ratio, float) else "")
                         + (f" / padding {s.padding_lines}行" if s.padding_lines is not None else ""))
        if s.need:
            lines.append(f"    必要数 {s.need} / この場面への提示 {s.presented} / 山 {s.peak_beat or '—'}"
                         + (f"（{s.peak_source}）" if s.peak_source else ""))
            lines.append("    | Beat | 重み | 字数 | 下限 | 差 | 山の後 |")
            lines.append("    | --- | --- | --- | --- | --- | --- |")
            for beat in s.beats:
                lines.append(f"    | {beat.beat_id} | {beat.weight or '—'} | {beat.chars} | {beat.chars_hint or '—'}"
                             f" | {beat.gap} | {'○' if beat.after_peak else ''} |")
            lines.append("    置き場所の順: " + " → ".join(s.placement))
        for note in s.notes:
            lines.append(f"    注: {note}")
    t = result.triage
    if t.sources:
        lines.append(f"  採否表: 提案 {t.rounds} 回（最大の回 {t.max_round}）/ 未返答 {t.held} / 採用 {t.adopted}"
                     + (" / 「足さない」あり" if t.declined else "") + (" / 再提案あり" if t.reopened else "")
                     + f"（{'、'.join(t.sources)}）")
    for error in result.errors:
        lines.append(f"  エラー: {error}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    from console_io import configure_stdio_utf8

    configure_stdio_utf8()
    parser = argparse.ArgumentParser(description="子エピソードの案を何件・どこへ出すかを計算する（読み取り専用）")
    parser.add_argument("novel", help="作品フォルダ（novels/NNN_作品名）")
    parser.add_argument("--chapter", type=int, required=True, help="章番号")
    targets = parser.add_mutually_exclusive_group()
    parser.add_argument("--loop", type=Path)
    parser.add_argument("--request")
    parser.add_argument("--story-reason", help="描写の改善だけでは伝わらず、人物の行動が必要な理由")
    targets.add_argument("--required", type=int)
    targets.add_argument("--target", type=int, help="METRON OFF の章の目標字数（明示）")
    targets.add_argument("--expand-to", type=int, help="既稿を増やす仕上がり字数（章全体）")
    targets.add_argument("--add-chars", type=int, help="既稿に足す字数（初回のみ。再開は --expand-to）")
    parser.add_argument("--scene", help="場面を一つに絞る（例 ch03-001）")
    parser.add_argument("--run", help="--scene と一緒に、判定に使う run を指定する（過去の版の試験用）")
    parser.add_argument("--per-episode", type=int,
                        help=f"子エピソード1つの見込み字数（省略時は採った案の実績、無ければ {SUB_EPISODE_EST_CHARS}）")
    parser.add_argument("--json", action="store_true", help="JSON で出す")
    args = parser.parse_args(argv)
    if any(n is not None and (n <= 0 or args.scene or args.run) for n in (args.expand_to, args.add_chars)):
        parser.error("増量は章全体に正の字数で指定してください")
    if args.run and not args.scene:
        parser.error("--run は --scene と一緒に指定する")
    if args.per_episode is not None and args.per_episode <= 0:
        parser.error("--per-episode は正の整数")
    work = Path(args.novel).resolve()
    if not work.is_dir():
        print(f"作品フォルダが無い: {args.novel}", file=sys.stderr)
        return 1
    try:
        result = judge(work, args.chapter, target=args.target, scene=args.scene, run=args.run,
                       required=args.required, loop=args.loop, request=args.request,
                       story_reason=args.story_reason,
                       per_episode=args.per_episode, expand_to=args.expand_to, add_chars=args.add_chars)
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    else:
        print(render(result))
    return 2 if result.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
