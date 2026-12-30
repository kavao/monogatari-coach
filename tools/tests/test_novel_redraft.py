"""比較枝の章差し替えとストーリー反映を、実作品に触れずに検証する。"""
from shutil import copyfile, copytree

import pytest

from test_novel_branch import nb, _trunk
from test_writing_bridge_publish import (
    FIXTURE, ROOT, OBS, AUTH, RequestKind, Selector, SelectorKind,
    prepare, receive, inspect, publish,
)
from writing_bridge.paths import metron_scene_dir, writing_scene_dir
from test_story_reflection_op import _run_json, _evidence, sha256_file, resolve_target
from writing_bridge.hashes import text_sha256
from writing_bridge.models import ReportDocument
from writing_bridge.storage import load_json_model
from metron.episodes import EpisodesDocument, load_episodes, locate_span

S = "ch01-001"
TEXT = "_novel_text/novel_text01.md"
SRC = FIXTURE / "ok_ch01_001" / "work"
DATA = metron_scene_dir(SRC, S)


def register(path, beat, span=None):
    document = EpisodesDocument(scene_id=S, episodes=[
        dict(id="mother", beat_id=beat, span=span, span_pending=span is None,
             summary="母が時刻表を確かめる", carry_back=[dict(what="時刻表", used_at="reach_station")]),
        dict(id="child", beat_id=beat, parent="mother", depth=2, span=span,
             span_pending=span is None, summary="一度だけ確かめる"),
    ])
    path.write_text(document.model_dump_json(exclude_none=True), encoding="utf-8")
    return load_episodes(path)


@pytest.mark.parametrize("kind", [RequestKind.NEW, RequestKind.REFINE])
@pytest.mark.parametrize("episodes", [False, True])
def test_branch(tmp_path, kind, episodes, capsys):
    trunk = _trunk(tmp_path)
    (trunk / "config.md").write_text((SRC / "config.md").read_text(encoding="utf-8").replace("000", "051"), encoding="utf-8")
    original = (SRC / TEXT).read_text(encoding="utf-8").replace("一度だけ", "一度")
    (trunk / TEXT).write_text(original, encoding="utf-8")
    sibling = "_novel_text/novel_text02.md"
    (trunk / sibling).write_text("次章。", encoding="utf-8")
    (trunk / "design_specification.md").write_text(
        "## 第1章\n\n1. 兄が上着を着る。母は時刻表を一度確かめる。\n2. 二人で駅へ行く。\n", encoding="utf-8")
    old = metron_scene_dir(trunk, S) / "episodes.yaml"
    if episodes:
        old.parent.mkdir(parents=True, exist_ok=True)
        register(old, "old_pack", dict(start="母が", end="一度確かめる。"))
        snapshot = old.read_bytes()
    copytree(SRC / "chronos", trunk / "chronos", dirs_exist_ok=True)
    plan = nb.build_fork_plan(trunk, novels_root=tmp_path, reason="compare", includes=["chronos"])
    result = nb.apply_fork(plan, novels_root=tmp_path, note="fixture", today="2026-12-15")
    assert result["verify"]["ok"]
    branch = tmp_path / "051a_元"
    target = branch / TEXT
    dest = metron_scene_dir(branch, S)
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("contract.yaml", "beats.yaml"):
        copyfile(DATA / name, dest / name)
    ep = dest / "episodes.yaml"
    assert not ep.exists()
    if episodes:
        pending = register(ep, "pack_bag")
        assert all(e.span_pending and e.span is None for e in pending.episodes)
        final = register(ep, "pack_bag", dict(start="母が", end="一度だけ確かめる。"))
        assert final.episodes[1].parent == final.episodes[0].id
        assert final.episodes[0].carry_back[0].used_at == "reach_station"
        for e in final.episodes:
            assert not e.span_pending and locate_span((DATA / "marked.md").read_text(encoding="utf-8"), e)
    prepare(branch, scene_id=S, text_path=TEXT, request_kind=kind, model_id="local-writer",
            selector=Selector(kind=SelectorKind.HEADING, value="第一章　駅までの道"),
            links_path=None, repo_root=ROOT, allow_publish=True)
    args = dict(scene_id=S, run_id="run-0001")
    receive(branch, **args, candidate=DATA / "marked.md", request_id=None)
    inspect(branch, **args, observations_path=OBS, marked_path=None, repo_root=ROOT)
    before = target.read_bytes()
    for dry in (True, False):
        code, message = publish(branch, **args, authorization=AUTH, repo_root=ROOT, dry_run=dry, observations_path=OBS)
        assert code == 0, message
        assert (target.read_bytes() == before) == dry
    assert "一度だけ" in target.read_text(encoding="utf-8")
    assert (branch / sibling).read_text(encoding="utf-8") == "次章。"
    assert (trunk / sibling).read_bytes() == (branch / sibling).read_bytes()
    report = load_json_model(writing_scene_dir(branch, S) / "run-0001/report.json", ReportDocument)
    assert report.text_save.value == "success"
    assert report.target_text_sha256 == text_sha256(target.read_text(encoding="utf-8"))
    assert any("punctuation_gate=" in item.note for item in report.findings)
    assert (dest / "adopted.run-0001.md").is_file()
    assert any(f.read_bytes() == before for f in (branch / "_novel_text_backup").glob("novel_text01_v*.md"))
    design = branch / "design_specification.md"
    assert resolve_target(design.read_text(encoding="utf-8"), target.name)["ok"]
    meta = branch / "_meta.md"
    new_meta = tmp_path / "sync.md"
    new_meta.write_text(meta.read_text(encoding="utf-8") + "\n- 第1章 出来事同期 差分なし\n", encoding="utf-8")
    ev = _evidence(tmp_path, branch, dict(target="第1章", input_design_sha256=sha256_file(design),
        input_meta_sha256=sha256_file(meta), input_text_sha256={TEXT: sha256_file(target)},
        intended_design_sha256=sha256_file(design), intended_chapter_sha256=sha256_file(design),
        intended_meta_sha256=sha256_file(new_meta)))
    capsys.readouterr()
    for cmd, flag, path in [("begin", "--evidence", ev), ("apply-design", "--file", design),
                            ("apply-meta", "--file", new_meta)]:
        status, payload = _run_json(tmp_path, capsys, cmd, str(branch), flag, str(path))
        assert status == 0, payload
    assert payload["current"]["status"] == "done"
    assert design.read_bytes() == (trunk / "design_specification.md").read_bytes()
    assert (trunk / TEXT).read_text(encoding="utf-8") == original
    if episodes:
        assert old.read_bytes() == snapshot
    else:
        assert not ep.exists()
    diff = nb.diff_works(trunk, branch, ["text"])["layers"]["text"]
    assert diff["changed"] == [TEXT]
    assert not diff["added"] and not diff["removed"]
    assert diff["same"] == 1
