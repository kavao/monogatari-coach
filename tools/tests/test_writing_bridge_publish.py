from __future__ import annotations

from pathlib import Path

import pytest

from test_writing_bridge import FIXTURE, ROOT, _copy_ok, _run_cli
from writing_bridge.commands import inspect, prepare, receive
from writing_bridge.errors import BridgeError
from writing_bridge.hashes import raw_sha256, text_sha256
from writing_bridge.models import (
    ArtifactRefsDocument,
    RequestKind,
    Selector,
    SelectorKind,
    ReportDocument,
    RequestDocument,
)
from writing_bridge.publish import (
    _clean_scene_body,
    compose_published,
    publish,
    read_publish_state,
    replacement_span,
)
from writing_bridge.storage import load_json_model, load_model


AUTH = "test-only fixture publish"
OBS = FIXTURE / "ok_ch01_001" / "work" / "_writing" / "ch01-001" / "run-0001" / "observations.json"


def test_clean_scene_body_collapses_beat_boundary_blanks() -> None:
    marked = (
        "# 第十二章　題\n\n"
        "<!--beat:one-->\n"
        "　一段。\n"
        "<!--/beat:one-->\n"
        "\n\n\n"
        "<!--beat:two-->\n"
        "　二段。\n"
        "<!--/beat:two-->\n"
    )
    cleaned = _clean_scene_body(marked)
    assert "<!--beat:" not in cleaned
    assert "\n\n\n" not in cleaned
    assert cleaned == "# 第十二章　題\n\n　一段。\n\n　二段。\n"


def _ready(tmp_path: Path, *, allow_publish: bool = True, manual_edit: bool = False):
    work = _copy_ok(tmp_path)
    if manual_edit:
        import chapter_baseline as baseline
        chapter = work / "_novel_text" / "novel_text01.md"
        baseline.record(chapter, baseline.digest(chapter.read_bytes()), "publish")
        body = chapter.read_text(encoding="utf8")
        assert "旅行用の上着" in body
        chapter.write_text(body.replace("旅行用の上着", "作者が直した上着"), encoding="utf8")
    prepare(
        work,
        scene_id="ch01-001",
        text_path="_novel_text/novel_text01.md",
        request_kind=RequestKind.NEW,
        model_id="local-writer",
        selector=Selector(kind=SelectorKind.HEADING, value="第一章　駅までの道"),
        links_path=None,
        repo_root=ROOT,
        allow_publish=allow_publish,
    )
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        candidate=work / "_metron" / "ch01-001" / "marked.md",
        request_id=None,
    )
    return work


def test_publish_requires_permission(tmp_path: Path) -> None:
    work = _ready(tmp_path, allow_publish=False)
    with pytest.raises(BridgeError) as caught:
        publish(
            work,
            scene_id="ch01-001",
            run_id="run-0001",
            authorization=AUTH,
            repo_root=ROOT,
        )
    assert caught.value.code == "PERMISSION_DENIED"
    assert (work / "_novel_text" / "novel_text01.md").read_text(encoding="utf-8").count("旅行用の上着") == 1


def test_publish_does_not_follow_draft_run_into_empty_save_run(tmp_path: Path) -> None:
    work = _ready(tmp_path, allow_publish=False)
    prepare(
        work,
        scene_id="ch01-001",
        text_path="_novel_text/novel_text01.md",
        request_kind=RequestKind.NEW,
        model_id="local-writer",
        selector=Selector(kind=SelectorKind.HEADING, value="第一章　駅までの道"),
        links_path=None,
        repo_root=ROOT,
        allow_publish=True,
    )
    with pytest.raises(BridgeError) as denied:
        publish(
            work,
            scene_id="ch01-001",
            run_id="run-0001",
            authorization=AUTH,
            repo_root=ROOT,
        )
    assert denied.value.code == "PERMISSION_DENIED"
    with pytest.raises(BridgeError) as missing:
        publish(
            work,
            scene_id="ch01-001",
            run_id="run-0002",
            authorization=AUTH,
            repo_root=ROOT,
        )
    assert missing.value.code == "UNKNOWN_REF"
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0002",
        candidate=work / "_metron" / "ch01-001" / "marked.md",
        request_id=None,
    )
    code, _message = publish(
        work,
        scene_id="ch01-001",
        run_id="run-0002",
        authorization=AUTH,
        repo_root=ROOT,
        dry_run=True,
    )
    assert code == 0


def test_publish_dry_run_does_not_write(tmp_path: Path) -> None:
    work = _ready(tmp_path)
    before = (work / "_novel_text" / "novel_text01.md").read_bytes()
    code, message = publish(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        authorization=AUTH,
        repo_root=ROOT,
        dry_run=True,
    )
    assert code == 0
    assert "would publish" in message
    assert "scope=full_text" in message
    assert "intended_text_sha256=" in message
    assert "intended_raw_sha256=" in message
    assert (work / "_novel_text" / "novel_text01.md").read_bytes() == before
    assert not (work / "_work" / "writing" / "ch01-001" / "run-0001" / "publish_state.json").exists()


def _dense_marked() -> str:
    blob = "あ、あ、あ。" * 140
    return (
        "<!--beat:pack_bag-->\n"
        f"　{blob}\n"
        "<!--/beat:pack_bag-->\n"
        "<!--beat:say_goodbye-->\n"
        "「定期は入れた？」\n\n「入れた」\n"
        "<!--/beat:say_goodbye-->\n"
        "<!--beat:reach_station-->\n"
        "　二人は家を出た。\n"
        "<!--/beat:reach_station-->\n"
    )


def test_c_dry_run_punctuation_fail_keeps_missing_target(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    target = work / "_novel_text" / "novel_text99.md"
    assert not target.exists()
    prepare(
        work,
        scene_id="ch01-001",
        text_path="_novel_text/novel_text99.md",
        request_kind=RequestKind.NEW,
        model_id="local-writer",
        selector=None,
        links_path=None,
        repo_root=ROOT,
        allow_publish=True,
    )
    marked = tmp_path / "dense.md"
    marked.write_text(_dense_marked(), encoding="utf-8")
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        candidate=marked,
        request_id=None,
    )
    code, message = publish(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        authorization=AUTH,
        repo_root=ROOT,
        dry_run=True,
    )
    assert code == 1
    assert "punctuation_gate=fail" in message
    assert "scope=full_text" in message
    assert "intended_text_sha256=" in message
    assert "intended_raw_sha256=" in message
    assert "not published" in message
    assert not target.exists()
    run = work / "_work" / "writing" / "ch01-001" / "run-0001"
    assert not (run / "publish_state.json").exists()
    assert not (work / "_novel_text_backup").exists()


def test_c_dry_run_punctuation_fail_keeps_old_bytes(tmp_path: Path) -> None:
    work = _ready(tmp_path)
    original = work / "_novel_text" / "novel_text01.md"
    before = original.read_bytes()
    marked = tmp_path / "dense.md"
    marked.write_text(_dense_marked(), encoding="utf-8")
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        candidate=marked,
        request_id=None,
    )
    code, message = publish(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        authorization=AUTH,
        repo_root=ROOT,
        dry_run=True,
    )
    assert code == 1
    assert "punctuation_gate=fail" in message
    assert "scope=full_text" in message
    assert original.read_bytes() == before
    run = work / "_work" / "writing" / "ch01-001" / "run-0001"
    assert not (run / "publish_state.json").exists()
    backup = work / "_novel_text_backup"
    assert not backup.exists() or not list(backup.glob("novel_text01_v*.md"))


def test_c_live_publish_still_writes_on_punctuation_fail(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    config = work / "config.md"
    config.write_text(
        config.read_text(encoding="utf-8").replace("| CHRONOS | ON |", "| CHRONOS | OFF |"),
        encoding="utf-8",
    )
    prepare(
        work,
        scene_id="ch01-001",
        text_path="_novel_text/novel_text01.md",
        request_kind=RequestKind.NEW,
        model_id="local-writer",
        selector=Selector(kind=SelectorKind.HEADING, value="第一章　駅までの道"),
        links_path=None,
        repo_root=ROOT,
        allow_publish=True,
    )
    marked = tmp_path / "dense.md"
    marked.write_text(_dense_marked(), encoding="utf-8")
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        candidate=marked,
        request_id=None,
    )
    original = work / "_novel_text" / "novel_text01.md"
    code, message = publish(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        authorization=AUTH,
        repo_root=ROOT,
    )
    assert code == 1
    assert "published with punctuation findings" in message
    assert "あ、あ、あ。" in original.read_text(encoding="utf-8")
    state = read_publish_state(work / "_work" / "writing" / "ch01-001" / "run-0001" / "publish_state.json")
    assert state.status == "completed"
    assert state.punctuation_status == "fail"


def test_publish_writes_canonical_and_backup(tmp_path: Path) -> None:
    work = _ready(tmp_path)
    original = work / "_novel_text" / "novel_text01.md"
    before = original.read_text(encoding="utf-8")
    inspect(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        observations_path=OBS,
        marked_path=None,
        repo_root=ROOT,
    )
    code, message = publish(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        authorization=AUTH,
        repo_root=ROOT,
        observations_path=OBS,
    )
    assert code == 0
    assert "published:" in message
    body = original.read_text(encoding="utf-8")
    assert "<!--beat:" not in body
    assert "旅行用の上着" in body
    backups = list((work / "_novel_text_backup").glob("novel_text01_v*.md"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == before
    assert not (work / "_metron" / "ch01-001" / "FINAL.md").exists()
    adopted = work / "_metron" / "ch01-001" / "adopted.run-0001.md"
    assert adopted.is_file()
    run = work / "_work" / "writing" / "ch01-001" / "run-0001"
    report = load_json_model(run / "report.json", ReportDocument)
    assert report.text_save.value == "success"
    assert report.target_text_sha256 == text_sha256(body)
    assert any("char_count=" in item.note for item in report.findings)
    assert any("punctuation_gate=" in item.note for item in report.findings)
    assert any("story_sync skipped" in item.note for item in report.findings)
    request = load_model(run / "request.yaml", RequestDocument)
    assert request.target.base_raw_sha256 == raw_sha256(original)
    import chapter_baseline as baseline
    # This fixture republishes the same chapter for measurement only.
    assert before == body
    assert baseline.compare(original)["source"] == "unknown"
    assert baseline.reference(original, run) == ("reference_only", body)
    again, again_message = publish(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        authorization=AUTH,
        repo_root=ROOT,
    )
    assert again == 0
    assert "already published" in again_message
    assert len(list((work / "_novel_text_backup").glob("novel_text01_v*.md"))) == 1


def test_publish_stale_base_hash(tmp_path: Path) -> None:
    work = _ready(tmp_path)
    target = work / "_novel_text" / "novel_text01.md"
    target.write_text(target.read_text(encoding="utf-8") + "　追記。\n", encoding="utf-8")
    with pytest.raises(BridgeError) as caught:
        publish(
            work,
            scene_id="ch01-001",
            run_id="run-0001",
            authorization=AUTH,
            repo_root=ROOT,
        )
    assert caught.value.code == "STALE_EVIDENCE"


def test_publish_keeps_other_scene(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    text = work / "_novel_text" / "novel_text01.md"
    other = "　後の場面では駅の時計だけが動いている。\n"
    text.write_text(
        "<!-- scene: ch01-001 -->\n"
        + text.read_text(encoding="utf-8").rstrip()
        + "\n\n<!-- scene: ch01-002 -->\n"
        + other,
        encoding="utf-8",
    )
    prepare(
        work,
        scene_id="ch01-001",
        text_path="_novel_text/novel_text01.md",
        request_kind=RequestKind.LOCAL_EXPAND,
        model_id="local-writer",
        selector=Selector(kind=SelectorKind.HTML_COMMENT, value="<!-- scene: ch01-001 -->"),
        links_path=None,
        repo_root=ROOT,
        allow_publish=True,
    )
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        candidate=work / "_metron" / "ch01-001" / "marked.md",
        request_id=None,
    )
    publish(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        authorization=AUTH,
        repo_root=ROOT,
        observations_path=OBS,
    )
    body = text.read_text(encoding="utf-8")
    assert "<!-- scene: ch01-002 -->" in body
    assert other.strip() in body
    assert "<!--beat:" not in body
    assert body.split("<!-- scene: ch01-002 -->", 1)[1].lstrip("\n") == other


def test_replacement_span_offset() -> None:
    text = "AAAA\nBBBB\nCCCC\n"
    start, end = replacement_span(
        text,
        scene_id="ch01-001",
        selector=Selector(kind=SelectorKind.OFFSET, value="5:10"),
        request_kind=RequestKind.LOCAL_EXPAND,
    )
    assert (start, end) == (5, 10)
    composed, prefix, suffix = compose_published(
        text,
        "XXXX\n",
        scene_id="ch01-001",
        selector=Selector(kind=SelectorKind.OFFSET, value="5:10"),
        request_kind=RequestKind.LOCAL_EXPAND,
    )
    assert prefix == "AAAA\n"
    assert suffix == "CCCC\n"
    assert composed == "AAAA\nXXXX\nCCCC\n"


def test_publish_resume_after_inspect_crash(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    work = _ready(tmp_path)
    original = (work / "_novel_text" / "novel_text01.md").read_text(encoding="utf-8")
    from writing_bridge import publish as module

    calls = {"n": 0}
    real = module.commands.inspect

    def boom(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 2:
            raise OSError("simulated crash")
        return real(*args, **kwargs)

    monkeypatch.setattr(module.commands, "inspect", boom)
    with pytest.raises(OSError, match="simulated crash"):
        publish(
            work,
            scene_id="ch01-001",
            run_id="run-0001",
            authorization=AUTH,
            repo_root=ROOT,
            observations_path=OBS,
        )
    written = (work / "_novel_text" / "novel_text01.md").read_text(encoding="utf-8")
    assert "<!--beat:" not in written
    backups = list((work / "_novel_text_backup").glob("novel_text01_v*.md"))
    assert backups and backups[0].read_text(encoding="utf-8") == original
    monkeypatch.setattr(module.commands, "inspect", real)
    code, message = publish(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        authorization=AUTH,
        repo_root=ROOT,
        observations_path=OBS,
    )
    assert code == 0
    assert "published:" in message
    assert len(list((work / "_novel_text_backup").glob("novel_text01_v*.md"))) == 1


def test_cli_publish_permission_and_status(tmp_path: Path) -> None:
    work = _ready(tmp_path)
    result = _run_cli(
        "publish",
        str(work),
        "--scene-id",
        "ch01-001",
        "--run-id",
        "run-0001",
        "--authorization",
        AUTH,
        "--repo-root",
        str(ROOT),
        "--observations",
        str(OBS),
    )
    assert result.returncode == 0, result.stderr
    status = _run_cli(
        "status",
        str(work),
        "--scene-id",
        "ch01-001",
        "--run-id",
        "run-0001",
    )
    assert "publish: completed" in status.stdout
    assert "text_save: success" in status.stdout


def test_compose_refuses_candidate_with_scene_anchor() -> None:
    text = "<!-- scene: ch01-001 -->\n# 第1章\n\n　旧本文。\n"
    with pytest.raises(BridgeError) as caught:
        compose_published(
            text,
            "<!-- scene: ch01-001 -->\n# 第1章\n\n　新本文。\n",
            scene_id="ch01-001",
            selector=Selector(kind=SelectorKind.HTML_COMMENT, value="scene: ch01-001"),
            request_kind=RequestKind.REFINE,
        )
    assert caught.value.code == "JOB_CONFLICT"
    composed, _, _ = compose_published(
        text,
        "# 第1章\n\n　新本文。\n",
        scene_id="ch01-001",
        selector=Selector(kind=SelectorKind.HTML_COMMENT, value="scene: ch01-001"),
        request_kind=RequestKind.REFINE,
    )
    assert composed == "<!-- scene: ch01-001 -->\n# 第1章\n\n　新本文。\n"


def test_replacement_span_refuses_duplicate_scene_anchor() -> None:
    text = "<!-- scene: ch01-001 -->\n　一つ目。\n<!-- scene: ch01-001 -->\n　二つ目。\n"
    with pytest.raises(BridgeError) as caught:
        replacement_span(
            text,
            scene_id="ch01-001",
            selector=Selector(kind=SelectorKind.HTML_COMMENT, value="scene: ch01-001"),
            request_kind=RequestKind.REFINE,
        )
    assert caught.value.code == "UNKNOWN_REF"
    assert caught.value.refs["count"] == 2


def test_new_without_selector_does_not_replace_other_scenes(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    text = work / "_novel_text" / "novel_text01.md"
    other = "　後の場面では駅の時計だけが動いている。\n"
    text.write_text(text.read_text(encoding="utf-8").rstrip() + "\n\n" + other, encoding="utf-8")
    with pytest.raises(BridgeError) as caught:
        prepare(
            work,
            scene_id="ch01-001",
            text_path="_novel_text/novel_text01.md",
            request_kind=RequestKind.NEW,
            model_id="local-writer",
            selector=None,
            links_path=None,
            repo_root=ROOT,
            allow_publish=True,
        )
    assert caught.value.code == "MISSING_FIELD"
    with pytest.raises(BridgeError) as span_error:
        replacement_span(
            text.read_text(encoding="utf-8"),
            scene_id="ch01-001",
            selector=None,
            request_kind=RequestKind.NEW,
        )
    assert span_error.value.code == "MISSING_FIELD"
    assert other.strip() in text.read_text(encoding="utf-8")


def test_publish_detects_created_and_deleted_canonical(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from writing_bridge import publish as module

    work = _copy_ok(tmp_path)
    text = work / "_novel_text" / "novel_text01.md"
    text.unlink()
    prepare(
        work,
        scene_id="ch01-001",
        text_path="_novel_text/novel_text01.md",
        request_kind=RequestKind.NEW,
        model_id="local-writer",
        selector=None,
        links_path=None,
        repo_root=ROOT,
        allow_publish=True,
    )
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        candidate=work / "_metron" / "ch01-001" / "marked.md",
        request_id=None,
    )
    real_save = module._save

    def create_after_save(dest, state):
        real_save(dest, state)
        if not text.exists():
            text.write_text("外部で作られた本文。\n", encoding="utf-8")

    monkeypatch.setattr(module, "_save", create_after_save)
    with pytest.raises(BridgeError) as created:
        publish(
            work,
            scene_id="ch01-001",
            run_id="run-0001",
            authorization=AUTH,
            repo_root=ROOT,
            observations_path=OBS,
        )
    assert created.value.code == "STALE_EVIDENCE"
    assert text.read_text(encoding="utf-8") == "外部で作られた本文。\n"

    work2 = _ready(tmp_path / "deleted")
    target = work2 / "_novel_text" / "novel_text01.md"
    real_save2 = module._save

    def delete_after_save(dest, state):
        real_save2(dest, state)
        if target.exists() and state.stage == "backup" and state.backup_path is None:
            target.unlink()

    monkeypatch.setattr(module, "_save", delete_after_save)
    with pytest.raises(BridgeError) as deleted:
        # C1 は publish_state.json を作る前に確かめるので、観察を渡して C1 を通し、
        # 保存の直後に消えた正本の検出まで届かせる。
        publish(
            work2,
            scene_id="ch01-001",
            run_id="run-0001",
            authorization=AUTH,
            repo_root=ROOT,
            observations_path=OBS,
        )
    assert deleted.value.code == "STALE_EVIDENCE"
    assert not target.exists()


def test_receive_after_publish_does_not_mix_editions(tmp_path: Path) -> None:
    work = _ready(tmp_path)
    publish(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        authorization=AUTH,
        repo_root=ROOT,
        observations_path=OBS,
    )
    other = tmp_path / "other.md"
    other.write_text(
        (work / "_metron" / "ch01-001" / "marked.md")
        .read_text(encoding="utf-8")
        .replace("旅行用の上着", "通学用の上着"),
        encoding="utf-8",
    )
    with pytest.raises(BridgeError) as caught:
        receive(
            work,
            scene_id="ch01-001",
            run_id="run-0001",
            candidate=other,
            request_id=None,
        )
    assert caught.value.code == "JOB_CONFLICT"
    run = work / "_work" / "writing" / "ch01-001" / "run-0001"
    refs = load_json_model(run / "artifact_refs.json", ArtifactRefsDocument)
    stored = work / refs.candidate.path
    stored.write_text(other.read_text(encoding="utf-8"), encoding="utf-8")
    refs.candidate.raw_sha256 = raw_sha256(stored)
    from writing_bridge.storage import write_model
    write_model(run / "artifact_refs.json", refs, json_format=True)
    (run / "observations.json").unlink(missing_ok=True)
    inspect(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        observations_path=None,
        marked_path=None,
        repo_root=ROOT,
    )
    report = load_json_model(run / "report.json", ReportDocument)
    assert report.text_save.value == "unresolved"
    assert any(item.code == "STALE_EVIDENCE" for item in report.findings)


def test_inspect_marked_must_match_received_candidate(tmp_path: Path) -> None:
    work = _ready(tmp_path)
    publish(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        authorization=AUTH,
        repo_root=ROOT,
        observations_path=OBS,
    )
    run = work / "_work" / "writing" / "ch01-001" / "run-0001"
    refs = load_json_model(run / "artifact_refs.json", ArtifactRefsDocument)
    received = work / refs.candidate.path
    other = tmp_path / "other.md"
    other.write_text(
        received.read_text(encoding="utf-8").replace("旅行用の上着", "通学用の上着"),
        encoding="utf-8",
    )
    with pytest.raises(BridgeError) as caught:
        inspect(
            work,
            scene_id="ch01-001",
            run_id="run-0001",
            observations_path=OBS,
            marked_path=other,
            repo_root=ROOT,
        )
    assert caught.value.code == "STALE_EVIDENCE"
    report = load_json_model(run / "report.json", ReportDocument)
    assert report.text_save.value == "success"

    copy = tmp_path / "same-bytes.md"
    copy.write_bytes(received.read_bytes())
    inspect(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        observations_path=OBS,
        marked_path=copy,
        repo_root=ROOT,
    )
    report = load_json_model(run / "report.json", ReportDocument)
    assert report.text_save.value == "success"


def test_publish_refuses_unverified_c1(tmp_path: Path) -> None:
    work = _ready(tmp_path)
    original = (work / "_novel_text" / "novel_text01.md").read_bytes()
    with pytest.raises(BridgeError) as caught:
        publish(
            work,
            scene_id="ch01-001",
            run_id="run-0001",
            authorization=AUTH,
            repo_root=ROOT,
        )
    assert caught.value.code == "TEXT_STATE_UNVERIFIED"
    assert (work / "_novel_text" / "novel_text01.md").read_bytes() == original
    run = work / "_work" / "writing" / "ch01-001" / "run-0001"
    state_path = run / "publish_state.json"
    if state_path.is_file():
        assert read_publish_state(state_path).status != "completed"
    if (run / "report.json").is_file():
        report = load_json_model(run / "report.json", ReportDocument)
        assert report.text_save.value != "success"


def test_publish_blocks_reverting_manual_edit(tmp_path: Path) -> None:
    import chapter_baseline as baseline
    from writing_bridge.errors import BridgeError
    work = _ready(tmp_path, manual_edit=True)
    chapter = work / "_novel_text" / "novel_text01.md"
    options = dict(scene_id="ch01-001", run_id="run-0001", authorization=AUTH,
                   repo_root=ROOT, observations_path=OBS)
    for dry in (True, False):
        with pytest.raises(BridgeError, match="重なります"):
            publish(work, dry_run=dry, **options)
        assert "作者が直した上着" in chapter.read_text(encoding="utf8")
    code, _ = publish(work, approved_overlap=True, **options)
    assert code == 0
    assert baseline.compare(chapter)["changed"] is False
    assert not baseline.compare(chapter)["protected"]
