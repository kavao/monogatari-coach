"""同じ設計から通常の発話を言い換え、確定台詞を保つ。"""

import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_metron import _beat, _plan
from test_novel_beat_draft import FakeWriter, _work
from fixed_dialogue import MARKER, preserves_dialogue
from metron.analyze import analyze_marked_text
from metron.markers import embed_beat_markers
from metron.models import Beat
from metron.prompt import build_beat_prompt
from novel_beat_draft import BeatDraftError, draft
from novel_beat_intent_check import extract_design_notes
from story_reflection_op import NovelPaths, OpError, cmd_apply_design, cmd_apply_meta, cmd_begin, cmd_evidence
from writing_bridge.context_build import _beat_context_entry, render_context_md
from writing_bridge.models import ContextDocument
from writing_bridge.repair import required_repair_reasons


LINE = "燕はまだ帰らない"
MARK = f"（確定台詞「{LINE}」）"


def test_design_to_draft_and_redraft(tmp_path):
    work = _work(tmp_path)
    design = work / "design_specification.md"
    source = design.read_text(encoding="utf-8").replace(
        "ノラが桶を貸す。", "ノラが桶を貸し、悠希に合言葉を教える。" + MARK)
    design.write_text(source, encoding="utf-8")
    assert extract_design_notes(source, 1) == []
    beat = _beat("lend")
    beat.intent = "ノラが悠希に桶を貸し、合言葉を教える"
    beat.fixed_dialogue = MARKER.findall(source)
    assert beat.fixed_dialogue == [LINE]
    assert LINE in build_beat_prompt(beat)
    entry = _beat_context_entry(beat)
    context = ContextDocument(schema=1, request_id="WRQ-0001", run_id="run-0001",
                              input_hashes=[], beats=[entry])
    assert LINE in render_context_md(context)
    (work / "_novel_text").mkdir()
    meta = work / "_meta.md"
    meta.write_text("# meta", encoding="utf-8")
    for number, ordinary in enumerate(["使ってください", "お貸ししますよ"], 1):
        beat.fixed_dialogue = MARKER.findall(design.read_text(encoding="utf-8"))
        assert beat.fixed_dialogue == [LINE]
        entry = _beat_context_entry(beat)
        run_id = f"run-{number:04d}"
        run = work / "_work/writing/ch01-001" / run_id
        run.mkdir(exist_ok=True)
        (run / "request.yaml").write_text(f"run_id: {run_id}\nmodel:\n  id: local-writer\n", encoding="utf-8")
        (run / "context.json").write_text(json.dumps({"beats": [entry]}), encoding="utf-8")
        valid = f"「{ordinary}」\n　ノラは声を落とした。\n「{LINE}」"
        writer = FakeWriter(["「燕は帰らない」", valid])
        path = draft(work, "ch01-001", run_id, writer=writer, candidates=2, log=lambda _: None)
        assert "原文を守る台詞" in writer.prompts[0]
        assert valid in path.read_text(encoding="utf-8")
        if number == 1:
            (work / "_novel_text/novel_text01.md").write_text(valid, encoding="utf-8")
            intended = tmp_path / "reflected.md"
            intended.write_text(source.replace("ノラが桶を貸し", "ノラが悠希に桶を貸し"), encoding="utf-8")
            updated_meta = tmp_path / "meta.md"
            updated_meta.write_text("# meta\n同期済み", encoding="utf-8")
            paths = NovelPaths(work)
            payload = cmd_evidence(paths, ["novel_text01.md"], intended_design=intended, intended_meta=updated_meta)
            cmd_begin(paths, payload["evidence"])
            cmd_apply_design(paths, intended)
            cmd_apply_meta(paths, updated_meta)
            assert design.read_bytes() == intended.read_bytes()
        assert ordinary not in design.read_text(encoding="utf-8")
    assert not preserves_dialogue(MARK, [LINE])
    assert preserves_dialogue("「甲」「乙」「甲」", ["甲", "乙", "甲"])
    assert not preserves_dialogue("「甲」「乙」", ["甲", "乙", "甲"])


def test_fixed_line_cannot_move_to_another_beat():
    beat = _beat("a")
    beat.fixed_dialogue = [LINE]
    plan = _plan(beat, _beat("b"))
    for position in ("a", "b"):
        marked = embed_beat_markers([(b.id, f"「{LINE}」" if b.id == position else "「普通の台詞」")
                                     for b in plan.beats])
        result = analyze_marked_text(marked, plan, run=1)
        reasons = required_repair_reasons(result.metrics, plan, None, result.clean_text, result.spans)
        assert ("FixedDialogueMismatch" in reasons) == (position == "b")


def test_legacy_quotes_not_promoted_and_marker_not_lost(tmp_path):
    work = _work(tmp_path)
    (work / "_novel_text").mkdir()
    (work / "_novel_text/novel_text01.md").write_text(f"「お貸しします」「{LINE}」", encoding="utf-8")
    meta = work / "_meta.md"
    meta.write_text("# meta", encoding="utf-8")
    design = work / "design_specification.md"
    original = '### 第1章\n1. ノラは「どうぞ」と桶を貸す。合言葉を教える。' + MARK
    design.write_text(original, encoding="utf-8")
    intended = tmp_path / "intended.md"
    candidate = original.replace("「どうぞ」と", "")
    intended.write_text(candidate, encoding="utf-8")
    paths = NovelPaths(work)
    cmd_evidence(paths, ["novel_text01.md"], intended_design=intended, intended_meta=meta)
    intended.write_text(candidate.replace(MARK, ""), encoding="utf-8")
    with pytest.raises(OpError, match="確定台詞"):
        cmd_evidence(paths, ["novel_text01.md"], intended_design=intended, intended_meta=meta)
    assert design.read_text(encoding="utf-8") == original


def test_missing_line_does_not_fall_back_to_an_invalid_candidate(tmp_path):
    work = _work(tmp_path)
    run = work / "_work/writing/ch01-001/run-0001"
    beat = _beat("a")
    assert "fixed_dialogue" not in _beat_context_entry(beat)
    with pytest.raises(ValueError):
        Beat.model_validate({**beat.model_dump(), "fixed_dialogue": ["「誤指定」"]})
    beat.fixed_dialogue = [LINE]
    (run / "context.json").write_text(json.dumps({"beats": [_beat_context_entry(beat)]}), encoding="utf-8")
    with pytest.raises(BeatDraftError, match="FIXED_DIALOGUE"):
        draft(work, "ch01-001", "run-0001", writer=FakeWriter(["「燕は帰った」"]),
              candidates=1, log=lambda _: None)


def test_other_chapters_survive_reflection_and_appendix_is_outside(tmp_path):
    from story_reflection_op import fixed_dialogue_by_chapter
    work = _work(tmp_path)
    (work / "_novel_text").mkdir()
    (work / "_novel_text/novel_text01.md").write_text("本文", encoding="utf-8")
    meta = work / "_meta.md"
    meta.write_text("# meta", encoding="utf-8")
    source = ("### 第1章\n本文\n### 第2章\n#### 確定\n" + MARK +
              "\n#### 第2章1項\n" + MARK + "\n## 伏線一覧\n" + MARK)
    assert fixed_dialogue_by_chapter(source) == {2: [LINE, LINE]}
    (work / "design_specification.md").write_text(source, encoding="utf-8")
    intended = tmp_path / "intended.md"
    intended.write_text(source.replace(MARK, "", 1), encoding="utf-8")
    with pytest.raises(OpError, match="第2章"):
        cmd_evidence(NovelPaths(work), ["novel_text01.md"], intended_design=intended, intended_meta=meta)
    intended.write_text(source.rsplit(MARK, 1)[0], encoding="utf-8")
    cmd_evidence(NovelPaths(work), ["novel_text01.md"], intended_design=intended, intended_meta=meta)


def test_formatter_changes_only_in_forward_direction():
    from novel_text_rewrite_lint import _FIXERS
    line = "燕は...まだ,帰らない。"
    text = f"「{line}」"
    for rule in ("ellipsis_ascii", "ascii_comma_in_prose", "dialogue_trailing_period"):
        text = _FIXERS[rule](text)
    assert text == "「燕は……まだ、帰らない」"
    assert preserves_dialogue(text, [line])
    assert not preserves_dialogue(text.replace("まだ", "もう"), [line])
    assert not preserves_dialogue("「燕は帰った。」", ["燕は帰った"])


@pytest.mark.parametrize("operation", ["deepen", "tighten", "regenerate", "condense"])
def test_submission_rejects_loss_before_replay(operation):
    from metron.repair_steps import next_job, submit_result
    from metron.length import LengthSpec, LengthTarget
    from test_length_phase4 import _state
    from test_metron_length_phase3 import _episode
    original = f"「{LINE}」\n　兄は上着を手に取って外へ出た。" * 4
    beat = _beat("a")
    beat.fixed_dialogue = [LINE]
    opts = {}
    if operation == "regenerate":
        opts["force_ending_rush"] = True
    elif operation == "deepen":
        opts["force_deepen_ids"] = ["a"]
    else:
        opts["length"] = LengthSpec(target=LengthTarget(target_chars=30, max_passes=5),
                                    episodes=[_episode("E1")] if operation == "condense" else [])
    state = _state({"a": original}, [beat], **opts)
    job = next_job(state)
    if operation == "condense":
        while getattr(job, "operation", "") == "tighten":
            submit_result(state, job_id=job.job_id, model="m", candidate="", review="rejected")
            job = next_job(state)
    assert job.operation == operation
    before = dict(state.working_texts)
    submit_result(state, job_id=job.job_id, model="m", candidate="　兄は上着を着た。", review="confirmed")
    assert state.history[-1].rejection == "FixedDialogueMismatch"
    next_job(state)
    assert state.working_texts == before


def test_seam_and_direct_repairs_keep_previous_text():
    from metron.repair import run_marked_seam_correction, run_expand_loop, _repair_scene_impl
    from test_metron import _calibration
    beat = _beat("a")
    beat.fixed_dialogue = [LINE]
    plan = _plan(beat)
    original = f"「{LINE}」"
    result = run_marked_seam_correction(plan, {"a": original},
        lambda _: embed_beat_markers([("a", "「燕はもう帰ってきた」")]))
    assert not result.accepted and result.reason == "FixedDialogueMismatch"
    assert result.beat_texts == {"a": original}
    expanded = run_expand_loop(beat, original, lambda _: "燕はもう帰ってきた。", retention_threshold=0)
    assert not expanded.accepted and expanded.final_text == original
    analyzed = analyze_marked_text(embed_beat_markers([("a", original)]), plan, run=1)
    repaired = _repair_scene_impl(analyzed.metrics, plan, _calibration(), clean_text=analyzed.clean_text,
        spans=analyzed.spans, force_ending_rush=True, regenerator=lambda _: "「燕は帰った」")
    assert original in repaired.beat_texts["a"]


def test_prepare_warns_for_missing_occurrences_across_scenes(tmp_path):
    import yaml
    from test_writing_bridge import _copy_ok, ROOT, RequestKind, Selector, SelectorKind, prepare
    work = _copy_ok(tmp_path)
    (work / "design_specification.md").write_text(
        "### 第1章\n" + MARK * 2 + "\n### 第2章\n" + MARK, encoding="utf-8")
    first = work / "_metron/ch01-001/beats.yaml"
    data = yaml.safe_load(first.read_text(encoding="utf-8"))
    data["beats"][0]["fixed_dialogue"] = [LINE]
    first.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    kwargs = dict(scene_id="ch01-001", text_path="_novel_text/novel_text01.md",
                  request_kind=RequestKind.NEW, model_id="local-writer",
                  selector=Selector(kind=SelectorKind.HEADING, value="第一章　駅までの道"),
                  links_path=None, repo_root=ROOT)
    code, msg = prepare(work, dry_run=True, **kwargs)
    assert code == 0 and "確定台詞が1件" in msg
    second = work / "_metron/ch01-002/beats.yaml"
    second.parent.mkdir()
    second.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    code, msg = prepare(work, **kwargs)
    assert code == 0 and "警告" not in msg
