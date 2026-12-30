"""子エピソードを足したあとの同期の確認（計画 20261216_friendly-sub-episode-proposal P2）。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "tests"))

from novel_sub_episode_sync_check import (  # noqa: E402
    beat_comments, chapter_items, check, eol_kind, main,
)
from test_novel_sub_episode_need import BEAT, BEATS, PLAN, _novel, _run  # noqa: E402
from writing_bridge.hashes import raw_sha256  # noqa: E402


def _put(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    return path


DESIGN = "# 設計\n\n### 第3章 屋根\n\n**確定**:\n{items}\n**状態変化**:\n- なし\n\n## 4. 次\n\n1. 別の番号\n"
ITEMS = ["ノアが板を打つ。", "姉が帳簿を閉じる。", "エイミーが皿を置く。"]
COMMENTS = {"open": "# 章項 1・2（子エピソード ep-a）", "peak": "# 章項 3"}
SCENE = {
    "open": "釘を立てる。板が裂けた。打ち直した。",
    "peak": "姉が帳簿を閉じた。",
    "close": "皿を置いた。",
}
EPISODE = """  - id: {id}
    beat_id: {beat}
{span}    summary: 板を打ち直す
    state_change:
      - kind: {kind}
        who: 屋根
        before: 隙間
        after: 塞がる
    est_chars: 120
    chronos: false
"""
SPAN = "    span:\n      start: {start}\n      end: {end}\n"


def _beats_text(comments: dict[str, str]) -> str:
    body = ""
    for beat_id, weight, hint in PLAN:
        if beat_id in comments:
            body += f"  {comments[beat_id]}\n"
        body += BEAT.format(id=beat_id, weight=weight, hint=hint)
    return BEATS.format(beats=body)


def _episode(eid="ep-a", beat="open", start="板が裂けた。", end="打ち直した。", kind="item", pending=False) -> str:
    span = "    span_pending: true\n" if pending else SPAN.format(start=start, end=end)
    return EPISODE.format(id=eid, beat=beat, span=span, kind=kind)


def _marked(scene: dict[str, str]) -> str:
    return "".join(f"<!--beat:{b}-->\n{t}\n<!--/beat:{b}-->\n" for b, t in scene.items())


def _save_scene(work, scene_id: str, number: int, scene: dict[str, str], *, candidate: bool = True) -> None:
    """場面の稿と、保存時の候補（publish_state の candidate_path・candidate_hash）を置く。"""

    metron = work / "_work" / "metron" / scene_id
    _put(metron / f"adopted.run-{number:04d}.md", _marked(scene))
    state_path = work / "_work" / "writing" / scene_id / f"run-{number:04d}" / "publish_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    if candidate:
        cand = _put(metron / f"marked.{number:03d}.md", _marked(scene))
        state.update(candidate_path=f"_work/metron/{scene_id}/{cand.name}", candidate_hash=raw_sha256(cand))
    state_path.write_text(json.dumps(state), encoding="utf-8")


def _work(tmp_path, *, items=ITEMS, comments=COMMENTS, episodes: list[str] | None = None, scene=SCENE,
          candidate: bool = True):
    work = _novel(tmp_path)
    numbered = "".join(f"{n}. {text}\n" for n, text in items) if items and isinstance(items[0], tuple) \
        else "".join(f"{i}. {text}\n" for i, text in enumerate(items, 1))
    _put(work / "design_specification.md", DESIGN.format(items=numbered))
    _put(work / "_meta.md", "# meta\n")
    _put(work / "_work" / "metron" / "ch03-001" / "beats.yaml", _beats_text(comments))
    _run(work, 1, {"open": 400, "peak": 400, "close": 400})
    _save_scene(work, "ch03-001", 1, scene, candidate=candidate)
    if episodes is not None:
        _put(work / "_work" / "metron" / "ch03-001" / "episodes.yaml",
             "scene_id: ch03-001\nepisodes:\n" + "".join(episodes))
    return work


def _messages(report, level="error") -> list[str]:
    return [f.message for f in report.findings if f.level == level]


# ---------------------------------------------------------------------------
# 部品


def test_chapter_items_stop_at_the_next_heading_and_skip_other_chapters():
    text = DESIGN.format(items="1. A\n2. B\n")
    assert chapter_items(text, 3) == [(1, "A"), (2, "B")]
    assert chapter_items(text, 13) is None
    assert chapter_items("### 第3章1項\n1. 項\n", 3) is None


def test_beat_comments_read_ranges_and_only_comments_right_before_a_beat():
    text = _beats_text({"open": "# 章項 1〜3、5（子 ep-a）", "close": "# 章項 6"})
    found = beat_comments("# 章項 99 ファイル先頭の注\n" + text)
    assert found["open"][0] == {1, 2, 3, 5} and "ep-a" in found["open"][1]
    assert found["peak"][0] == set() and found["close"][0] == {6}


def test_eol_kind():
    assert eol_kind(b"a\r\nb\r\n") == "crlf"
    assert eol_kind(b"a\nb\n") == "lf"
    assert eol_kind(b"a\r\nb\n") == "mixed"
    assert eol_kind(b"a") == "none"


# ---------------------------------------------------------------------------
# 作品から


def test_synced_chapter_is_ok_and_span_is_found_in_its_beat(tmp_path):
    report = check(_work(tmp_path, episodes=[_episode()]), 3)
    assert report.ok, report.findings
    assert report.design_items == 3
    (state,) = report.episodes
    assert state.span_ok is True and "run-0001" in state.detail


def test_numbering_gap_and_double_added_item_are_errors(tmp_path):
    report = check(_work(tmp_path, items=[(1, "A。"), (2, "B。"), (4, "C。")], comments={"open": "# 章項 1・2・4"}), 3)
    assert any("連番でない" in m for m in _messages(report))
    report = check(_work(tmp_path / "b", items=["A。", "B。", "A。"]), 3)
    assert any("同じ文" in m for m in _messages(report))


def test_beat_comments_must_cover_items_without_going_past_them(tmp_path):
    report = check(_work(tmp_path, comments={"open": "# 章項 1・2・3・4"}), 3)
    assert any("設計の項（1〜3）の外: [4]" in m for m in _messages(report))
    report = check(_work(tmp_path / "b", comments={"open": "# 章項 1"}), 3)
    assert any("どの場面の注にも無い設計の項: [2, 3]" in m for m in _messages(report))


def test_comment_without_the_episode_id_is_a_warning_only(tmp_path):
    report = check(_work(tmp_path, comments={"open": "# 章項 1・2", "peak": "# 章項 3"}, episodes=[_episode()]), 3)
    assert report.ok and any("ep-a" in m for m in _messages(report, "warn"))


def test_pending_span_is_reported_but_not_an_error(tmp_path):
    report = check(_work(tmp_path, episodes=[_episode(pending=True)]), 3, episode_ids=["ep-a", "ep-new"])
    assert report.ok and not report.complete
    assert _messages(report, "pending")
    first, second = report.episodes
    assert first.span_kind == "pending" and first.span_ok is None
    assert second.registered is False


def test_duplicate_quote_in_the_same_beat_is_an_error(tmp_path):
    scene = dict(SCENE, open="板が裂けた。打ち直した。板が裂けた。")
    report = check(_work(tmp_path, episodes=[_episode()], scene=scene), 3)
    assert not report.ok and report.episodes[0].span_ok is False


def test_quote_that_lives_only_in_another_beat_is_an_error(tmp_path):
    # 引用が peak にしか無い（Beat を取り違えて登録した）
    report = check(_work(tmp_path, episodes=[_episode(start="姉が帳簿", end="閉じた。")]), 3)
    assert not report.ok and report.episodes[0].span_ok is False


def test_same_quote_in_another_beat_does_not_make_it_ambiguous(tmp_path):
    scene = dict(SCENE, close="板が裂けた。打ち直した。")
    report = check(_work(tmp_path, episodes=[_episode()], scene=scene), 3)
    assert report.ok and report.episodes[0].span_ok is True


def test_schema_errors_duplicate_ids_and_unknown_beats_are_errors(tmp_path):
    report = check(_work(tmp_path, episodes=[_episode(kind="object")]), 3)
    assert any("書式・場面と合わない" in m for m in _messages(report))
    report = check(_work(tmp_path / "b", episodes=[_episode(), _episode()]), 3)
    assert any("書式・場面と合わない" in m for m in _messages(report))
    report = check(_work(tmp_path / "c", episodes=[_episode(beat="nowhere")]), 3)
    assert any("unknown beat_id" in m for m in _messages(report))


def test_mixed_line_endings_are_errors(tmp_path):
    work = _work(tmp_path)
    design = work / "design_specification.md"
    design.write_bytes(design.read_bytes().replace(b"1. ", b"\r\n1. ", 1))
    report = check(work, 3)
    assert any("混ざって" in m for m in _messages(report))
    assert report.eol["design_specification.md"] == "mixed"


def test_metron_off_checks_the_design_only(tmp_path):
    work = _novel(tmp_path, metron=False)
    _put(work / "design_specification.md", DESIGN.format(items="1. A\n2. B\n"))
    report = check(work, 3)
    assert report.ok and report.metron is False and report.scenes == []


def test_missing_chapter_heading_is_an_error(tmp_path):
    report = check(_work(tmp_path), 7)
    assert any("見出しが無い" in m for m in _messages(report))


def test_check_writes_nothing(tmp_path):
    work = _work(tmp_path, episodes=[_episode(pending=True)])
    before = {p: p.read_bytes() for p in work.rglob("*") if p.is_file()}
    check(work, 3)
    assert {p: p.read_bytes() for p in work.rglob("*") if p.is_file()} == before


def test_cli_exit_codes_and_json(tmp_path, capsys):
    work = _work(tmp_path, episodes=[_episode()])
    assert main([str(work), "--chapter", "3", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True and payload["episodes"][0]["span_ok"] is True
    assert main([str(work), "--chapter", "7"]) == 2
    assert main([str(tmp_path / "none"), "--chapter", "3"]) == 1


# ---------------------------------------------------------------------------
# P2.1（2026-12-17 のレビュー指摘）


def test_synced_chapter_is_complete(tmp_path):
    report = check(_work(tmp_path, episodes=[_episode()]), 3, episode_ids=["ep-a"])
    assert report.ok and report.complete


def test_omitted_span_is_unrecorded_for_an_added_episode_and_only_a_warning_otherwise(tmp_path):
    work = _work(tmp_path, episodes=[_episode(start=None)
                                     .replace("    span:\n      start: None\n      end: 打ち直した。\n", "")])
    added = check(work, 3, episode_ids=["ep-a"])
    assert added.ok and not added.complete
    assert added.episodes[0].span_kind == "whole_beat" and added.episodes[0].span_ok is None
    assert any("範囲が未記入" in m for m in _messages(added, "pending"))
    legacy = check(work, 3)
    assert legacy.complete and any("Beat 全体" in m for m in _messages(legacy, "warn"))


def test_scene_draft_changed_after_saving_is_an_error(tmp_path):
    work = _work(tmp_path, episodes=[_episode(start="無い引用。", end="打ち直した。")])
    assert not check(work, 3).ok
    # 本文はそのままで、場面の稿だけを引用に合わせて書き換える
    adopted = work / "_work" / "metron" / "ch03-001" / "adopted.run-0001.md"
    adopted.write_bytes(adopted.read_bytes().replace("釘を立てる。".encode(), "無い引用。".encode()))
    report = check(work, 3)
    assert not report.ok and report.episodes[0].span_ok is False
    assert any("保存時の候補と違う" in m for m in _messages(report))


def test_candidate_changed_after_saving_is_an_error(tmp_path):
    work = _work(tmp_path, episodes=[_episode()])
    cand = work / "_work" / "metron" / "ch03-001" / "marked.001.md"
    cand.write_bytes(cand.read_bytes() + b"\n")
    assert any("候補が保存後に変わっている" in m for m in _messages(check(work, 3)))


def test_missing_candidate_or_saved_run_cannot_complete(tmp_path):
    report = check(_work(tmp_path, episodes=[_episode()], candidate=False), 3)
    assert report.ok and not report.complete and _messages(report, "unverified")
    work = _work(tmp_path / "b", episodes=[_episode()])
    (work / "_novel_text" / "novel_text03.md").write_text("# 第3章\n\n書き換えた。\n", encoding="utf-8")
    report = check(work, 3)
    assert report.ok and not report.complete and _messages(report, "unverified")


def _second_scene(work, comments: dict[str, str], episodes: list[str] | None = None) -> None:
    metron = work / "_work" / "metron" / "ch03-002"
    _put(metron / "beats.yaml", _beats_text(comments))
    _run(work, 2, {"open": 400, "peak": 400, "close": 400}, scene="ch03-002")
    _save_scene(work, "ch03-002", 2, SCENE)
    if episodes is not None:
        _put(metron / "episodes.yaml", "scene_id: ch03-002\nepisodes:\n" + "".join(episodes))


def test_two_scenes_that_together_cover_all_items_are_ok(tmp_path):
    work = _work(tmp_path, comments={"open": "# 章項 1・2"})
    _second_scene(work, {"open": "# 章項 3"})
    report = check(work, 3)
    assert report.ok, report.findings
    assert report.scenes == ["ch03-001", "ch03-002"]


def test_two_scenes_that_still_miss_an_item_are_an_error(tmp_path):
    work = _work(tmp_path, comments={"open": "# 章項 1"})
    _second_scene(work, {"open": "# 章項 3"})
    assert any("どの場面の注にも無い設計の項: [2]" in m for m in _messages(check(work, 3)))


def test_episodes_of_another_scene_are_an_error(tmp_path):
    work = _work(tmp_path, episodes=[_episode()])
    path = work / "_work" / "metron" / "ch03-001" / "episodes.yaml"
    path.write_bytes(path.read_bytes().replace(b"scene_id: ch03-001", b"scene_id: ch07-002"))
    report = check(work, 3)
    assert any("does not match" in m for m in _messages(report))


def test_same_id_in_two_scenes_is_an_error_and_both_states_are_kept(tmp_path):
    work = _work(tmp_path, comments={"open": "# 章項 1・2（ep-a）"}, episodes=[_episode(pending=True)])
    _second_scene(work, {"open": "# 章項 3（ep-a）"}, episodes=[_episode()])
    report = check(work, 3, episode_ids=["ep-a"])
    assert any("複数の場面" in m for m in _messages(report))
    assert [(s.scene_id, s.span_kind) for s in report.episodes] == [("ch03-001", "pending"), ("ch03-002", "quote")]


def test_unregistered_episode_cannot_complete(tmp_path):
    report = check(_work(tmp_path, episodes=[_episode()]), 3, episode_ids=["ep-a", "ep-new"])
    assert report.ok and not report.complete
    assert any("ep-new: 未登録" in m for m in _messages(report, "pending"))


def test_whole_file_line_ending_change_is_found_with_the_before_kind(tmp_path):
    work = _work(tmp_path)
    design = work / "design_specification.md"
    design.write_bytes(design.read_bytes().replace(b"\n", b"\r\n"))
    assert check(work, 3).ok  # 編集前を知らなければ拾えない
    report = check(work, 3, expect_eol={"design_specification.md": "lf"})
    assert any("lf）から crlf に変わった" in m for m in _messages(report))
    assert check(work, 3, expect_eol={"design_specification.md": "crlf"}).ok


def test_cli_require_complete_and_expect_eol(tmp_path, capsys):
    work = _work(tmp_path, episodes=[_episode(pending=True)])
    assert main([str(work), "--chapter", "3"]) == 0
    assert main([str(work), "--chapter", "3", "--require-complete"]) == 2
    capsys.readouterr()
    assert main([str(work), "--chapter", "3", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True and payload["complete"] is False and payload["pending_count"] == 1
    assert main([str(work), "--chapter", "3", "--expect-eol", "design_specification.md=cr"]) == 1
    assert main([str(work), "--chapter", "3", "--expect-eol", "design_specification.md=crlf"]) == 2
