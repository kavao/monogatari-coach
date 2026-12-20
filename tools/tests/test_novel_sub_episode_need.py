"""子エピソードの案の件数と置き場所（計画 20261216_friendly-sub-episode-proposal P1）。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from novel_sub_episode_need import (  # noqa: E402
    BeatRow, allocate, decide, find_peak, judge, main, marked_peaks, needed, placement, presented_total, shortage,
)
from metron.length import SUB_EPISODE_MAX_PRESENTED, SUB_EPISODE_PROPOSAL_RATIO  # noqa: E402
from writing_bridge.hashes import raw_sha256, text_sha256  # noqa: E402


# ---------------------------------------------------------------------------
# 計算だけ（167d 第3章の保存字数を固定した例。見込み 220字）


@pytest.mark.parametrize(("chars", "need", "shown"), [(3201, 4, 4), (3644, 2, 3), (4126, 0, 0)])
def test_167d_saved_lengths_give_4_2_0_needed_and_4_3_0_presented(chars, need, shown):
    missing, ratio = shortage(4000, chars)
    propose, _ = decide(ratio, ending_rush=True, padding_lines=None)
    count = needed(missing) if propose else 0
    assert count == need
    assert presented_total(count) == shown


def test_threshold_is_compared_before_rounding():
    # 6.99% は例外が無ければ出さず、7.00% は出す
    _, below = shortage(10000, 9301)
    _, at = shortage(10000, 9300)
    assert below < SUB_EPISODE_PROPOSAL_RATIO <= at
    assert decide(below, ending_rush=False, padding_lines=0)[0] is False
    assert decide(at, ending_rush=False, padding_lines=0)[0] is True


@pytest.mark.parametrize(("ratio", "rush", "padding", "expected"), [
    (0.06, True, None, True),     # 迷ったら出す: EndingRush が残る
    (0.06, False, 3, True),       # 迷ったら出す: padding が3行
    (0.06, False, 2, False),
    (0.06, False, None, False),   # 数えていない
    (0.0499, True, 9, False),     # 試行の下限より下
    (0.0, True, 9, False),        # 床に届いた場面では発動しない
])
def test_trial_band_exceptions(ratio, rush, padding, expected):
    assert decide(ratio, ending_rush=rush, padding_lines=padding)[0] is expected


def test_allocation_goes_by_ratio_without_offsetting_and_gives_the_spare_to_the_worst_scene():
    # 必要数の合計 3 → 提示 4。高い不足率の b から1つずつ、余りの1枠は b へ
    assert allocate([("a", 0.10, 2), ("b", 0.20, 1)]) == {"b": 2, "a": 2}
    # 合計 5 は上限 4 で切る（予備なし）。扱えない分は次回の再判定に残る
    given = allocate([("a", 0.30, 3), ("b", 0.20, 2)])
    assert given == {"a": 2, "b": 2} and sum(given.values()) == SUB_EPISODE_MAX_PRESENTED
    # 同率は渡した順
    assert allocate([("a", 0.1, 1), ("b", 0.1, 1)]) == {"a": 2, "b": 1}
    assert allocate([("a", 0.0, 0)]) == {}


def _beats(after: list[bool], gaps: list[int], heavy_at: int | None = 1) -> list[BeatRow]:
    return [BeatRow(f"b{i}", "heavy" if i == heavy_at else "normal", 100, 100 + gap, gap, a)
            for i, (a, gap) in enumerate(zip(after, gaps))]


def test_placement_puts_after_peak_first_when_ending_rush_remains():
    beats = _beats([False, False, True, True], [300, 0, 50, 120])
    order, notes = placement(beats, ending_rush=True)
    assert order[:2] == ["b3", "b2"] and order[2:] == ["b0", "b1"]
    assert any("半数以上を山の後" in note for note in notes)
    order, _ = placement(beats, ending_rush=False)
    assert order[0] == "b0"


def test_placement_reports_why_it_cannot_place_after_the_peak():
    _, notes = placement(_beats([False, False], [10, 0], heavy_at=1), ending_rush=True)
    assert any("山の後に Beat が無い" in note for note in notes)
    _, notes = placement(_beats([False, False], [10, 0], heavy_at=None), ending_rush=True)
    assert any("山（章項の注" in note for note in notes)


PEAK_BEATS = """generation:
  chars_floor: 1000
beats:
  # 章項1
  - id: open
    weight: heavy
  # 章項2（章の山）
  - id: middle
    weight: heavy
  # 章項3
  - id: close
    weight: heavy
"""


class _B:
    def __init__(self, id_: str, weight: str = "heavy") -> None:
        self.id, self.weight = id_, weight


def test_peak_comes_from_the_scene_table_mark_before_the_last_heavy():
    beats = [_B("open"), _B("middle"), _B("close")]
    index, source, notes = find_peak(beats, PEAK_BEATS)
    assert (index, source, notes) == (1, "注（章の山）", [])
    # 印が無ければ最後の heavy。それが場面の最後の Beat なら確かめるよう注記する
    index, source, notes = find_peak(beats, PEAK_BEATS.replace("（章の山）", ""))
    assert (index, source) == (2, "最後の heavy") and any("確かめる" in note for note in notes)
    # 印が二つなら最初を使い、注記する
    index, _, notes = find_peak(beats, PEAK_BEATS.replace("# 章項3", "# 章項3（章の山）"))
    assert index == 1 and any("複数" in note for note in notes)
    # beats: より前の注（ファイル冒頭の説明）は印にしない
    assert marked_peaks("# 山は章の山の Beat\n" + PEAK_BEATS.replace("（章の山）", "")) == []
    # 空行を挟んだ直前の注は印。前の Beat の欄の中の注は次の Beat へ持ち越さない
    assert marked_peaks("beats:\n  # 章項2（章の山）\n\n  - id: b\n") == ["b"]
    inner = "beats:\n  - id: a\n    weight: heavy\n    # 章の山の前振り\n    isolated: false\n  - id: b\n"
    assert marked_peaks(inner) == []


def test_marked_peak_moves_the_after_peak_column_and_placement(tmp_path):
    work = _novel(tmp_path)
    plan = [("open", "normal", 250), ("peak", "heavy", 300), ("close", "heavy", 300)]
    scene = work / "_work/metron/ch03-001"
    scene.mkdir(parents=True, exist_ok=True)
    body = "".join(("  # 章項2（章の山）\n" if beat_id == "peak" else "") + BEAT.format(id=beat_id, weight=w, hint=h)
                   for beat_id, w, h in plan)
    (scene / "beats.yaml").write_text(BEATS.format(beats=body), encoding="utf-8")
    _run(work, 1, SHORT, ending_rush=True)
    result = judge(work, 3, per_episode=220)
    s = result.scenes[0]
    assert s.peak_beat == "peak" and s.peak_source == "注（章の山）"
    assert [b.beat_id for b in s.beats if b.after_peak] == ["close"]
    assert s.placement[0] == "close"


# ---------------------------------------------------------------------------
# 記録から（作品フォルダを小さく作る）

BEATS = """generation:
  granularity: auto
  chars_floor: 1000
beats:
{beats}"""
BEAT = """  - id: {id}
    type: action
    intent: 台所で湯を沸かす
    weight: {weight}
    isolated: false
    budget:
      paragraphs: [1, 3]
      dialogue_turns: [0, 0]
      sensory: 1
      interiority: 0
      new_facts: 1
      chars_hint: {hint}
"""
PLAN = [("open", "normal", 250), ("peak", "heavy", 300), ("close", "normal", 300)]
SHORT = {"open": 250, "peak": 300, "close": 250}  # 800 / 床 1000 → 20% 不足
TEXT = "# 第3章\n\n本文。\n"


def _novel(tmp_path, *, metron: bool = True, text: str = TEXT):
    work = tmp_path / "900_test"
    (work / "_novel_text").mkdir(parents=True)
    (work / "config.md").write_text(
        "## 基本情報\n\n| 項目 | 値 |\n| --- | --- |\n| METRON | " + ("ON" if metron else "OFF") + " |\n",
        encoding="utf-8")
    (work / "_novel_text" / "novel_text03.md").write_text(text, encoding="utf-8")
    if metron:
        metron_dir = work / "_work" / "metron" / "ch03-001"
        metron_dir.mkdir(parents=True)
        (metron_dir / "beats.yaml").write_text(
            BEATS.format(beats="".join(BEAT.format(id=i, weight=w, hint=h) for i, w, h in PLAN)), encoding="utf-8")
    return work


def _run(work, number: int, chars: dict[str, int], *, scene: str = "ch03-001", current: bool = True,
         ending_rush: bool = False, length_status: str | None = "auto", text_save: str = "success",
         publish: str | None = "completed", scene_text: str = "場面の稿。\n"):
    """保存用の run を一つ置く。current なら report の本文ハッシュを今の本文に合わせる。"""

    metron_dir = work / "_work" / "metron" / scene
    metron_dir.mkdir(parents=True, exist_ok=True)
    if not (metron_dir / "beats.yaml").is_file():
        (metron_dir / "beats.yaml").write_text(
            (work / "_work" / "metron" / "ch03-001" / "beats.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    metrics = metron_dir / f"metrics.{number:03d}.yaml"
    metrics.write_text(
        f"metrics:\n  run: {number}\n  beats:\n" + "".join(f"  - id: {b}\n    chars: {c}\n" for b, c in chars.items())
        + f"  scene:\n    chars: {sum(chars.values())}\n    head_tail_ratio: 0.8\n", encoding="utf-8")
    adopted = metron_dir / f"adopted.run-{number:04d}.md"
    adopted.write_text("<!--beat:open-->\n" + scene_text + "<!--/beat:open-->\n", encoding="utf-8")
    run = work / "_work" / "writing" / scene / f"run-{number:04d}"
    run.mkdir(parents=True)
    (run / "request.yaml").write_text("target:\n  text_path: _novel_text/novel_text03.md\n", encoding="utf-8")
    text = (work / "_novel_text" / "novel_text03.md").read_text(encoding="utf-8")
    floor_reached = sum(chars.values()) >= 1000
    report = {
        "target_text_sha256": text_sha256(text) if current else "sha256:" + "0" * 64,
        "text_save": text_save, "open_issues": [],
        "findings": [{"code": "EndingRush", "note": "tail"}] if ending_rush else [],
    }
    if length_status == "auto":
        report["length_status"] = "ok" if floor_reached else "refine_pending"
    elif length_status is not None:
        report["length_status"] = length_status
    (run / "report.json").write_text(json.dumps(report), encoding="utf-8")
    if publish is not None:
        (run / "publish_state.json").write_text(json.dumps({
            "status": publish, "adopted_marked_path": f"_work/metron/{scene}/adopted.run-{number:04d}.md",
        }), encoding="utf-8")
    (run / "artifact_refs.json").write_text(json.dumps({"metron": {
        "beats": {"path": f"_work/metron/{scene}/beats.yaml", "raw_sha256": raw_sha256(metron_dir / "beats.yaml")},
        "metrics": {"path": f"_work/metron/{scene}/{metrics.name}", "raw_sha256": raw_sha256(metrics)},
    }}), encoding="utf-8")
    return run


def _triage(work, rows: list[str], *, day: str = "20261217", loop: str = "loop_1200") -> None:
    folder = work / "_work" / "reader" / day / loop
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "triage_r1.md").write_text(
        "# 第3章 採否表\n\n| 区分 | どこ | 内容 | メモ |\n| --- | --- | --- | --- |\n" + "\n".join(rows) + "\n",
        encoding="utf-8")


@pytest.fixture
def no_padding(monkeypatch):
    import novel_sub_episode_need as module
    monkeypatch.setattr(module, "lint_padding_lines", lambda work, text: text.count("冗"))


def test_scene_below_floor_proposes_with_beat_table_and_after_peak_first(tmp_path):
    work = _novel(tmp_path)
    _run(work, 1, SHORT, ending_rush=True)
    result = judge(work, 3)
    assert result.status == "案を出す"
    scene = result.scenes[0]
    assert (scene.chars, scene.floor, scene.missing) == (800, 1000, 200)
    assert scene.need == 1 and result.presented == 2 and scene.presented == 2
    assert scene.peak_beat == "peak" and scene.placement[0] == "close"
    assert [b.gap for b in scene.beats] == [0, 0, 50]


def test_floor_reached_gives_no_proposal(tmp_path):
    work = _novel(tmp_path)
    _run(work, 1, {"open": 300, "peak": 400, "close": 300})
    result = judge(work, 3)
    assert result.status == "案なし" and result.presented == 0


@pytest.mark.parametrize(("kwargs", "reason"), [
    ({"text_save": "unresolved"}, "保存が終わっていない"),
    ({"publish": None}, "保存が終わっていない"),       # inspect だけの run（publish_state が無い）
    ({"publish": "failed"}, "保存が終わっていない"),
])
def test_unsaved_runs_are_not_used(tmp_path, kwargs, reason):
    work = _novel(tmp_path)
    _run(work, 1, SHORT, **kwargs)
    result = judge(work, 3)
    assert result.status == "保留" and result.presented == 0
    assert "保存" in result.scenes[0].reason
    # --run で名指ししても、保存済みの条件は同じ
    named = judge(work, 3, scene="ch03-001", run="run-0001")
    assert named.status == "保留"


def test_open_issues_or_required_findings_block_the_run(tmp_path):
    work = _novel(tmp_path)
    run = _run(work, 1, SHORT)
    report = json.loads((run / "report.json").read_text(encoding="utf-8"))
    report["findings"].append({"code": "BeatMissing"})
    (run / "report.json").write_text(json.dumps(report), encoding="utf-8")
    assert judge(work, 3).status == "保留"


@pytest.mark.parametrize(("chars", "length_status"), [
    (SHORT, "ok"),                                         # ok なのに床未満
    ({"open": 300, "peak": 400, "close": 300}, "refine_pending"),  # 清書待ちなのに床以上
    (SHORT, None),                                         # 欄が無い
    (SHORT, "unknown"),
])
def test_length_status_must_agree_with_the_measurement(tmp_path, chars, length_status):
    work = _novel(tmp_path)
    _run(work, 1, chars, length_status=length_status)
    result = judge(work, 3)
    assert result.status == "保留" and result.presented == 0


def test_changed_beats_or_text_puts_the_scene_on_hold(tmp_path):
    work = _novel(tmp_path)
    _run(work, 1, SHORT)
    beats = work / "_work" / "metron" / "ch03-001" / "beats.yaml"
    beats.write_text(beats.read_text(encoding="utf-8").replace("chars_floor: 1000", "chars_floor: 1200"),
                     encoding="utf-8")
    assert judge(work, 3).status == "保留"
    work2 = _novel(tmp_path / "b")
    _run(work2, 1, SHORT)
    (work2 / "_novel_text" / "novel_text03.md").write_text("# 第3章\n\n書き換えた。\n", encoding="utf-8")
    held = judge(work2, 3)
    assert held.status == "保留" and "計測が古い" in held.scenes[0].reason


TRIAL = {"open": 250, "peak": 300, "close": 390}  # 940 / 1000 → 6% 不足（試行の帯）


def test_padding_counts_only_this_scene_and_normal_and_named_runs_agree(tmp_path, no_padding):
    # 同じ本文ファイルに、床に届いた別の場面があり、そちらにだけ padding の候補がある
    work = _novel(tmp_path, text=TEXT + "冗冗冗冗\n")
    _run(work, 1, TRIAL, scene="ch03-001", scene_text="この場面の稿。\n")
    _run(work, 1, {"open": 400, "peak": 400, "close": 300}, scene="ch03-002", scene_text="冗冗冗冗\n")
    normal = judge(work, 3)
    first = next(s for s in normal.scenes if s.scene_id == "ch03-001")
    assert first.padding_lines == 0 and first.status == "案なし"
    named = judge(work, 3, scene="ch03-001", run="run-0001")
    assert named.scenes[0].padding_lines == 0 and named.scenes[0].status == first.status


def test_padding_in_this_scene_triggers_the_trial_band(tmp_path, no_padding):
    work = _novel(tmp_path)
    _run(work, 1, TRIAL, scene_text="冗\n冗\n冗\n")
    result = judge(work, 3)
    assert result.status == "案を出す" and result.scenes[0].padding_lines == 3


def test_padding_failure_is_reported_as_hold_not_as_zero(tmp_path, monkeypatch):
    import novel_sub_episode_need as module

    def broken(work, text):
        raise RuntimeError("lint の設定が壊れている")

    monkeypatch.setattr(module, "lint_padding_lines", broken)
    work = _novel(tmp_path)
    _run(work, 1, TRIAL)
    result = judge(work, 3)
    scene = result.scenes[0]
    assert result.status == "保留" and scene.padding_lines is None
    assert scene.padding_error and "RuntimeError" in scene.padding_error


def test_broken_yaml_is_an_error_with_exit_code_2(tmp_path, capsys):
    work = _novel(tmp_path)
    run = _run(work, 1, SHORT)
    beats = work / "_work" / "metron" / "ch03-001" / "beats.yaml"
    beats.write_text("generation: [壊れた\n", encoding="utf-8")
    refs = json.loads((run / "artifact_refs.json").read_text(encoding="utf-8"))
    refs["metron"]["beats"]["raw_sha256"] = raw_sha256(beats)  # 版は合っているが中身が読めない
    (run / "artifact_refs.json").write_text(json.dumps(refs), encoding="utf-8")
    result = judge(work, 3)
    assert result.status == "保留" and result.errors and "記録を読めない" in result.errors[0]
    assert main([str(work), "--chapter", "3"]) == 2
    assert "エラー" in capsys.readouterr().out


@pytest.mark.parametrize(("rows", "reason"), [
    (["| 却下（子エピソード） | 第3章 提案1-1 | 門の前で | 2026-12-17 足さない（自動提案を止める） |"], "足さない"),
    (["| 保留（子エピソード・承認待ち） | 第3章 提案1-1 | 門の前で | |"], "未返答"),
    (["| 承認（子エピソード） | 第3章 提案1-1 | a | |",
      "| 承認（子エピソード） | 第3章 提案2-1 | b | |"], "上限"),
])
def test_triage_rows_stop_proposals_and_zero_every_presented_count(tmp_path, rows, reason):
    work = _novel(tmp_path)
    _run(work, 1, SHORT)
    _triage(work, rows)
    result = judge(work, 3, per_episode=220)
    assert result.status == "止める" and reason in result.reason
    assert result.presented == 0 and all(s.presented == 0 for s in result.scenes)
    assert all(s.status == "止める" for s in result.scenes)
    assert result.need_total == 1  # 必要数は診断として残す


def test_explicit_reproposal_lifts_the_decline_and_restarts_the_round_count(tmp_path):
    work = _novel(tmp_path)
    _run(work, 1, SHORT)
    _triage(work, ["| 承認（子エピソード） | 第3章 提案1-1 | a | |",
                   "| 却下（子エピソード） | 第3章 提案2-1 | b | 足さない |"], day="20261217")
    assert judge(work, 3, per_episode=220).status == "止める"
    _triage(work, ["| 再提案（子エピソード） | 第3章 | 作者「やっぱり案を出して」 | 2026-12-18 |"],
            day="20261218")
    result = judge(work, 3, per_episode=220)
    assert result.status == "案を出す"
    assert result.triage.reopened and not result.triage.declined and result.triage.rounds == 0
    assert result.triage.max_round == 2  # 却下の履歴は残る


def test_rows_of_other_chapters_and_plain_rejections_do_not_stop(tmp_path):
    work = _novel(tmp_path)
    _run(work, 1, SHORT)
    _triage(work, ["| 却下（子エピソード） | 第4章 提案1-1 | x | 足さない |",
                   "| 却下（子エピソード） | 第3章 提案1-2 | y | 番号で選ばなかった |"])
    result = judge(work, 3)
    assert result.status == "案を出す" and result.triage.rounds == 1


def test_per_episode_is_updated_from_the_last_adopted_round(tmp_path):
    work = _novel(tmp_path)
    _run(work, 1, {"open": 250, "peak": 300, "close": 150}, current=False)  # 700（前の保存）
    _run(work, 2, SHORT)                                                    # 800（2件採って +100）
    _triage(work, [
        "| 承認（子エピソード） | 第3章 提案1-1 | a | [段] 保存: run-0002 [段] 検証: OK [段] 同期: sr-1 [反映済み] |",
        "| 承認（子エピソード） | 第3章 提案1-2 | b | [段] 保存: run-0002 [段] 検証: OK [段] 同期: sr-1 [反映済み] |",
    ])
    result = judge(work, 3)
    assert result.per_episode == 50 and "実績" in result.per_episode_source
    assert result.scenes[0].need == 4  # 不足 200 ÷ 50
    # 明示の指定が優先
    assert judge(work, 3, per_episode=220).per_episode == 220


def test_per_episode_falls_back_when_the_history_cannot_be_read(tmp_path):
    work = _novel(tmp_path)
    _run(work, 1, SHORT)
    _triage(work, ["| 承認（子エピソード） | 第3章 提案1-1 | a | [段] 保存: run-0001 |"])
    result = judge(work, 3)
    assert result.per_episode == 220 and result.per_episode_source.startswith("初回の値")


def test_off_uses_the_chapter_target_and_holds_without_one(tmp_path):
    work = _novel(tmp_path, metron=False, text="# 第3章\n\n" + "あ" * 900 + "\n")
    assert judge(work, 3, target=1000).status == "案なし"  # 許容帯内
    result = judge(work, 3, required=1000)
    assert result.status == "案を出す" and result.scenes == []
    assert result.missing is not None and result.need_total == needed(result.missing)
    assert judge(work, 3).status == "保留"


def test_cli_json_and_run_requires_scene(tmp_path, capsys):
    work = _novel(tmp_path)
    _run(work, 1, SHORT)
    assert main([str(work), "--chapter", "3", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "案を出す"
    with pytest.raises(SystemExit):
        main([str(work), "--chapter", "3", "--run", "run-0001"])


# ---------------------------------------------------------------------------
# P3.1（2026-12-17 のレビュー指摘）: run の番号は場面ごとに振られる


def _two_scenes_same_run_numbers(tmp_path):
    work = _novel(tmp_path)
    _run(work, 1, {"open": 250, "peak": 300, "close": 150}, current=False)            # ch03-001: 700
    _run(work, 2, SHORT)                                                               # ch03-001: 800（+100）
    _run(work, 1, {"open": 100, "peak": 100, "close": 100}, scene="ch03-002", current=False)  # ch03-002: 300
    _run(work, 2, {"open": 200, "peak": 200, "close": 200}, scene="ch03-002")          # ch03-002: 600（+300、対象外）
    return work


@pytest.mark.parametrize("on", [True, False])
def test_expand_existing_chapter_above_floor(tmp_path, on, capsys):
    work = _novel(tmp_path, metron=on, text="あ" * 1200)
    if on:
        _run(work, 1, {"open": 400, "peak": 400, "close": 400})
    assert main([str(work), "--chapter", "3", "--add-chars", "450", "--json"]) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["chapter_target"] == 1650 and first["need_total"] == 3
    assert first["presented"] == 4 and first["missing"] == 450
    if on:
        assert first["scenes"][0]["placement"]
    assert judge(work, 3, expand_to=1200).status == "案なし"
    _triage(work, ["| 保留（子エピソード・承認待ち） | 第3章 提案1-1 | A | |"])
    assert judge(work, 3, expand_to=1650).presented == 0


def test_expansion_start_resets_rounds_but_keeps_decline(tmp_path):
    work = _novel(tmp_path, metron=False, text="あ" * 1200)
    old = ["| 承認（子エピソード） | 第3章 提案1-1 | A | |", "| 承認（子エピソード） | 第3章 提案2-1 | B | |"]
    _triage(work, old, day="20261101")
    assert judge(work, 3, add_chars=1000).status == "止める"
    _triage(work, ["| 増量開始（子エピソード） | 第3章 | あと1000字 | |"])
    r = judge(work, 3, add_chars=1000)
    assert r.status == "案を出す" and r.triage.rounds == 0 and r.triage.max_round == 2
    _triage(work, ["| 却下（子エピソード） | 第3章 提案1-1 | A | 足さない |"], day="20261101")
    assert judge(work, 3, add_chars=1000).status == "止める"


@pytest.mark.parametrize("old_in_goal", [True, False])
def test_same_day_expansion_uses_recorded_round_not_path_order(tmp_path, old_in_goal):
    work = _novel(tmp_path, metron=False, text="あ" * 1200)
    day = work / "_work/reader/20261217"
    old, new = day / "triage.md", day / "loop_1200/triage_r1.md"
    new.parent.mkdir(parents=True)
    if not old_in_goal:
        old, new = new, old
    old.write_text("| 却下（子エピソード） | 第3章 提案1-1 | A | |\n"
                   "| 却下（子エピソード） | 第3章 提案2-1 | B | |\n", encoding="utf-8")
    rows = "| 増量開始（子エピソード） | 第3章 | あと1000字 | 開始前の最大提案番号: 2 |\n"
    for count in range(3):
        new.write_text(rows, encoding="utf-8")
        result = judge(work, 3, add_chars=1000)
        assert (result.triage.max_round, result.triage.rounds) == (2 + count, count)
        assert result.status == ("止める" if count == 2 else "案を出す")
        rows += f"| 却下（子エピソード） | 第3章 提案{3 + count}-1 | C | |\n"


def test_expansion_rejects_start_beyond_recorded_rounds(tmp_path):
    work = _novel(tmp_path, metron=False, text="あ" * 1200)
    day = work / "_work/reader/20261217"
    day.mkdir(parents=True)
    (day / "triage.md").write_text(
        "| 増量開始（子エピソード） | 第3章 | あと1000字 | 開始前の最大提案番号: 2 |\n", encoding="utf-8")
    result = judge(work, 3, add_chars=1000)
    assert any("開始前の最大提案番号" in error for error in result.errors)
    assert result.presented == 0


def test_expansion_shared_across_scenes_and_stale_text_holds(tmp_path):
    work = _two_scenes_same_run_numbers(tmp_path)
    r = judge(work, 3, add_chars=440)
    assert r.need_total == sum(s.need for s in r.scenes) == 2
    assert r.presented == sum(s.presented for s in r.scenes) == 3
    (work / "_novel_text/novel_text03.md").write_text("別の版", encoding="utf-8")
    assert judge(work, 3, add_chars=440).status == "保留"


def test_saved_run_with_scene_uses_only_that_scene(tmp_path):
    work = _two_scenes_same_run_numbers(tmp_path)
    _triage(work, ["| 承認（子エピソード） | 第3章 提案1-1 | a | "
                   "[段] 保存: ch03-001/run-0002 [段] 検証: OK [段] 同期: sr-1 [反映済み] |"])
    result = judge(work, 3)
    assert result.per_episode == 100, result.per_episode_source
    assert result.triage.adopted_rows[0].save_scene == "ch03-001"


def test_bare_run_number_shared_by_two_scenes_falls_back_instead_of_mixing(tmp_path):
    work = _two_scenes_same_run_numbers(tmp_path)
    _triage(work, ["| 承認（子エピソード） | 第3章 提案1-1 | a | [段] 保存: run-0002 [段] 検証: OK |"])
    result = judge(work, 3)
    assert result.per_episode == 220  # 400 を混ぜない
    assert "複数の場面" in result.per_episode_source


def test_bare_run_number_in_one_scene_still_works(tmp_path):
    work = _novel(tmp_path)
    _run(work, 1, {"open": 250, "peak": 300, "close": 150}, current=False)
    _run(work, 2, SHORT)
    _run(work, 1, {"open": 100, "peak": 100, "close": 100}, scene="ch03-002")
    _triage(work, ["| 承認（子エピソード） | 第3章 提案1-1 | a | [段] 保存: run-0002 |"])
    assert judge(work, 3).per_episode == 100


def test_chapter_missing_is_the_sum_of_proposing_scenes_without_offsetting(tmp_path):
    work = _novel(tmp_path)
    _run(work, 1, SHORT)                                                    # ch03-001: 800 / 1000 → 200 不足
    _run(work, 1, {"open": 400, "peak": 400, "close": 400}, scene="ch03-002")  # ch03-002: 1200（余り 200）
    result = judge(work, 3)
    assert result.status == "案を出す" and result.missing == 200


def test_goal_auto_adopt_rows_count_toward_the_two_round_cap(tmp_path):
    work = _novel(tmp_path)
    _run(work, 1, SHORT)
    _triage(work, [
        "| 反映（goal 自動採用） | 第3章 提案1-1 | a | |",
        "| 反映（goal 自動採用） | 第3章 提案2-1 | b | |",
    ])
    result = judge(work, 3, per_episode=220)
    assert result.status == "止める" and "上限" in result.reason
    assert result.triage.max_round == 2 and result.triage.adopted == 2
