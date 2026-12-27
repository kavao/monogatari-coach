from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
FIXTURE = ROOT / "tools" / "fixtures" / "writing_bridge"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from writing_bridge import context_build
from writing_bridge.commands import inspect, prepare, receive, status
from writing_bridge.context_build import extract_usage_notes, load_selected_usage
from writing_bridge.errors import BridgeError
from writing_bridge.hashes import EMPTY_RAW_SHA256, read_normalized, text_sha256, raw_sha256
from writing_bridge.models import ItemStatus, RequestKind, Selector, SelectorKind
from writing_bridge.storage import load_json_model, load_model, read_journal
from metron.models import instruction_target_chars
from metron.storage import load_yaml
from chronos.models import Character, CharacterFile, Event, EventSource, ExtractGate, SceneFile
from chronos.storage import atomic_write_model
from chronos.store import load_store, write_character_file, write_config, write_event_file
from writing_bridge.models import (
    ArtifactRefsDocument,
    ContextDocument,
    JournalAction,
    ObservationsDocument,
    ReportDocument,
    RequestDocument,
)

CLI = TOOLS / "writing_bridge_cli.py"


def _run_cli(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        cwd=cwd or ROOT,
    )


def _copy_ok(tmp_path: Path) -> Path:
    dest = tmp_path / "000_neutral_trip"
    shutil.copytree(FIXTURE / "ok_ch01_001" / "work", dest)
    writing = dest / "_writing"
    if writing.exists():
        shutil.rmtree(writing)
    return dest


def test_both_off_does_not_create_run(tmp_path: Path) -> None:
    work = tmp_path / "off"
    (work / "_novel_text").mkdir(parents=True)
    (work / "_novel_text" / "novel_text01.md").write_text("　本文\n", encoding="utf-8")
    (work / "config.md").write_text(
        "# x\n\n## 基本情報\n\n| 項目 | 内容 |\n|------|------|\n| METRON | OFF |\n| CHRONOS | OFF |\n",
        encoding="utf-8",
    )
    code, message = prepare(
        work,
        scene_id="ch01-001",
        text_path="_novel_text/novel_text01.md",
        request_kind=RequestKind.NEW,
        model_id="local-writer",
        selector=None,
        links_path=None,
        repo_root=ROOT,
    )
    assert code == 0
    assert "skipped" in message
    assert not (work / "_work" / "writing").exists()


def test_prepare_inspect_ok_does_not_rewrite_text(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    text = work / "_novel_text" / "novel_text01.md"
    before = text.read_bytes()
    code, message = prepare(
        work,
        scene_id="ch01-001",
        text_path="_novel_text/novel_text01.md",
        request_kind=RequestKind.NEW,
        model_id="local-writer",
        selector=Selector(kind=SelectorKind.HEADING, value="第一章　駅までの道"),
        links_path=None,
        repo_root=ROOT,
    )
    assert code == 0
    run = work / "_work" / "writing" / "ch01-001" / "run-0001"
    request = load_model(run / "request.yaml", RequestDocument)
    context = load_json_model(run / "context.json", ContextDocument)
    assert request.flags.metron.value == "ON"
    assert request.flags.chronos.value == "ON"
    assert context.expected_checks
    assert context.prose_start_end is not None
    assert "LOC-home" not in str(context.prose_start_end.get("start_location"))
    receive_code, _ = receive(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        candidate=work / "_metron" / "ch01-001" / "marked.md",
        request_id=request.request_id,
    )
    assert receive_code == 0
    observations = FIXTURE / "ok_ch01_001" / "work" / "_writing" / "ch01-001" / "run-0001" / "observations.json"
    inspect_code, inspect_message = inspect(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        observations_path=observations,
        marked_path=None,
        repo_root=ROOT,
    )
    assert inspect_code == 0, inspect_message
    observed = load_json_model(run / "observations.json", ObservationsDocument)
    assert observed.expected_total == len(context.expected_checks)
    assert all(item.confirmation.value == "match" for item in observed.items)
    assert text.read_bytes() == before
    status_code, status_text = status(work, scene_id="ch01-001", run_id="run-0001")
    assert status_code == 0
    assert "text_state: success" in status_text
    report = load_json_model(run / "report.json", ReportDocument)
    assert report.chronos_registered is ItemStatus.SUCCESS
    assert not any(item.code == "CHRONOS_NO_SCENE_EVENTS" for item in report.findings)
    assert report.next_action == "必須なし → 保存へ"


def test_stale_hash_is_detected(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    prepare(
        work,
        scene_id="ch01-001",
        text_path="_novel_text/novel_text01.md",
        request_kind=RequestKind.NEW,
        model_id="local-writer",
        selector=Selector(kind=SelectorKind.HEADING, value="第一章　駅までの道"),
        links_path=None,
        repo_root=ROOT,
    )
    text = work / "_novel_text" / "novel_text01.md"
    text.write_text(text.read_text(encoding="utf-8") + "\n追記\n", encoding="utf-8")
    with pytest.raises(BridgeError) as caught:
        inspect(
            work,
            scene_id="ch01-001",
            run_id="run-0001",
            observations_path=None,
            marked_path=None,
            repo_root=ROOT,
        )
    assert caught.value.code == "STALE_EVIDENCE"


def test_missing_observations_are_unverified(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    prepare(
        work,
        scene_id="ch01-001",
        text_path="_novel_text/novel_text01.md",
        request_kind=RequestKind.NEW,
        model_id="local-writer",
        selector=Selector(kind=SelectorKind.HEADING, value="第一章　駅までの道"),
        links_path=None,
        repo_root=ROOT,
    )
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        candidate=work / "_metron" / "ch01-001" / "marked.md",
        request_id=None,
    )
    code, _ = inspect(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        observations_path=None,
        marked_path=None,
        repo_root=ROOT,
    )
    assert code == 1
    report_path = work / "_work" / "writing" / "ch01-001" / "run-0001" / "report.json"
    report = report_path.read_text(encoding="utf-8")
    assert "TEXT_STATE_UNVERIFIED" in report
    parsed = load_json_model(report_path, ReportDocument)
    assert parsed.next_action is None


def test_invalid_request_unknown_key() -> None:
    with pytest.raises(ValidationError):
        RequestDocument.model_validate(
            {
                "schema": 1,
                "request_id": "WRQ-0001",
                "run_id": "run-0001",
                "work_rel": "x",
                "scene_id": "ch01-001",
                "request_kind": "Yes",
                "extra_flag": True,
                "target": {
                    "text_path": "_novel_text/novel_text01.md",
                    "base_raw_sha256": "sha256:" + ("a" * 64),
                    "base_text_sha256": "sha256:" + ("b" * 64),
                },
                "model": {"id": "local-writer", "calibrated": True},
                "permissions": {
                    "draft": True,
                    "repair": False,
                    "publish": False,
                    "event_patch": False,
                },
                "flags": {"metron": "ON", "chronos": "ON"},
            }
        )


def test_cli_prepare_dry_run(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    result = _run_cli(
        "prepare",
        str(work),
        "--scene-id",
        "ch01-001",
        "--text-path",
        "_novel_text/novel_text01.md",
        "--selector-kind",
        "heading",
        "--selector-value",
        "第一章　駅までの道",
        "--dry-run",
        "--repo-root",
        str(ROOT),
    )
    assert result.returncode == 0
    assert "would prepare" in result.stdout
    assert not (work / "_work" / "writing").exists()


@pytest.mark.parametrize("missing_name", ["contract.yaml", "beats.yaml"])
def test_prepare_dry_run_reports_missing_metron_artifact_like_prepare(
    tmp_path: Path, missing_name: str
) -> None:
    work = _copy_ok(tmp_path)
    (work / "_metron" / "ch01-001" / missing_name).unlink()
    kwargs = dict(
        scene_id="ch01-001",
        text_path="_novel_text/novel_text01.md",
        request_kind=RequestKind.NEW,
        model_id="local-writer",
        selector=Selector(kind=SelectorKind.HEADING, value="第一章　駅までの道"),
        links_path=None,
        repo_root=ROOT,
    )

    with pytest.raises(BridgeError) as dry_error:
        prepare(work, **kwargs, dry_run=True)
    assert dry_error.value.code == "UNKNOWN_REF"
    assert not (work / "_work" / "writing").exists()

    with pytest.raises(BridgeError) as normal_error:
        prepare(work, **kwargs)
    assert normal_error.value.code == dry_error.value.code
    assert str(normal_error.value) == str(dry_error.value)
    assert normal_error.value.refs == dry_error.value.refs


def test_cli_receive_after_prepare_dry_run_fails(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    dry = _run_cli(
        "prepare",
        str(work),
        "--scene-id",
        "ch01-001",
        "--text-path",
        "_novel_text/novel_text01.md",
        "--selector-kind",
        "heading",
        "--selector-value",
        "第一章　駅までの道",
        "--dry-run",
        "--repo-root",
        str(ROOT),
    )
    assert dry.returncode == 0
    assert not (work / "_work" / "writing").exists()
    received = _run_cli(
        "receive",
        str(work),
        "--scene-id",
        "ch01-001",
        "--run-id",
        "run-0001",
        "--candidate",
        str(work / "_metron" / "ch01-001" / "marked.md"),
    )
    assert received.returncode != 0
    assert not (work / "_work" / "writing" / "ch01-001" / "run-0001" / "request.yaml").exists()


def test_cli_allow_publish_new_without_selector_fails(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    result = _run_cli(
        "prepare",
        str(work),
        "--scene-id",
        "ch01-001",
        "--text-path",
        "_novel_text/novel_text01.md",
        "--request-kind",
        "new",
        "--allow-publish",
        "--repo-root",
        str(ROOT),
    )
    assert result.returncode != 0
    assert "MISSING_FIELD" in result.stderr
    assert not (work / "_work" / "writing").exists()


def test_metron_only_skips_c1(tmp_path: Path) -> None:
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
    )
    assert not (work / "_work" / "writing" / "ch01-001" / "run-0001" / "links.yaml").exists()
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        candidate=work / "_metron" / "ch01-001" / "marked.md",
        request_id=None,
    )
    code, _ = inspect(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        observations_path=None,
        marked_path=None,
        repo_root=ROOT,
    )
    assert code == 0
    report = (work / "_work" / "writing" / "ch01-001" / "run-0001" / "report.json").read_text(encoding="utf-8")
    assert '"text_state": "skipped"' in report
    assert '"chronos_registered": "skipped"' in report


def test_chronos_only_skips_metron(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    config = work / "config.md"
    config.write_text(
        config.read_text(encoding="utf-8").replace("| METRON | ON |", "| METRON | OFF |"),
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
    )
    observations = (
        FIXTURE / "ok_ch01_001" / "work" / "_writing" / "ch01-001" / "run-0001" / "observations.json"
    )
    code, _ = inspect(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        observations_path=observations,
        marked_path=None,
        repo_root=ROOT,
    )
    assert code == 0
    report = (work / "_work" / "writing" / "ch01-001" / "run-0001" / "report.json").read_text(encoding="utf-8")
    assert '"metron": "skipped"' in report


def test_chronos_without_scene_events_is_nonblocking_finding(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    events_dir = work / "chronos" / "events"
    for path in events_dir.glob("*.yaml"):
        path.write_text("events: []\n", encoding="utf-8")
    (work / "chronos" / "scenes.yaml").write_text("scenes: []\n", encoding="utf-8")

    prepare(
        work,
        scene_id="ch01-001",
        text_path="_novel_text/novel_text01.md",
        request_kind=RequestKind.NEW,
        model_id="local-writer",
        selector=Selector(kind=SelectorKind.HEADING, value="第一章　駅までの道"),
        links_path=None,
        repo_root=ROOT,
    )
    run = work / "_work" / "writing" / "ch01-001" / "run-0001"
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        candidate=work / "_metron" / "ch01-001" / "marked.md",
        request_id=None,
    )
    code, message = inspect(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        observations_path=None,
        marked_path=None,
        repo_root=ROOT,
    )
    assert code == 0, message
    report = load_json_model(run / "report.json", ReportDocument)
    assert report.chronos_registered is ItemStatus.FINDINGS
    assert any(item.code == "CHRONOS_NO_SCENE_EVENTS" for item in report.findings)
    assert report.next_action == "必須なし → 保存へ"
    status_code, status_text = status(work, scene_id="ch01-001", run_id="run-0001")
    assert status_code == 0
    assert "chronos_findings: CHRONOS_NO_SCENE_EVENTS" in status_text


def test_chronos_events_in_other_scene_do_not_suppress_warning(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    events_dir = work / "chronos" / "events"
    (events_dir / "ch01.yaml").write_text("events: []\n", encoding="utf-8")
    (events_dir / "ch02.yaml").write_text(
        "events:\n"
        "  - id: EVT-0099\n"
        "    title: 別場面の出来事\n"
        "    type: state_change\n"
        "    actors: [CHR-a]\n"
        "    location: LOC-home\n"
        "    time:\n"
        "      after: []\n"
        "    origin: authored\n"
        "    source:\n"
        "      scene: ch02-001\n"
        "    effects_on:\n"
        "      CHR-a:\n"
        "        outfit: home\n",
        encoding="utf-8",
    )
    (work / "chronos" / "scenes.yaml").write_text(
        "scenes:\n"
        "  - id: ch02-001\n"
        "    chapter: 2\n"
        "    order: 1\n"
        "    mode: present\n"
        "    refs: [EVT-0099]\n"
        "    metron_scene_id: ch02-001\n",
        encoding="utf-8",
    )

    _prepare_ok(work)
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        candidate=work / "_metron" / "ch01-001" / "marked.md",
        request_id=None,
    )
    code, message = inspect(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        observations_path=None,
        marked_path=None,
        repo_root=ROOT,
    )
    assert code == 0, message
    report = load_json_model(
        work / "_work" / "writing" / "ch01-001" / "run-0001" / "report.json", ReportDocument
    )
    assert report.chronos_registered is ItemStatus.FINDINGS
    assert any(item.code == "CHRONOS_NO_SCENE_EVENTS" for item in report.findings)


def test_normalized_hash_matches_fixture() -> None:
    novel = FIXTURE / "ok_ch01_001" / "work" / "_novel_text" / "novel_text01.md"
    marked = FIXTURE / "ok_ch01_001" / "work" / "_metron" / "ch01-001" / "marked.md"
    body = read_normalized(novel)
    assert "旅行用の上着" in body
    assert text_sha256(novel.read_text(encoding="utf-8")) == text_sha256(
        marked.read_text(encoding="utf-8")
    )


def _prepare_ok(work: Path, **kwargs) -> Path:
    defaults = dict(
        scene_id="ch01-001",
        text_path="_novel_text/novel_text01.md",
        request_kind=RequestKind.NEW,
        model_id="local-writer",
        selector=Selector(kind=SelectorKind.HEADING, value="第一章　駅までの道"),
        links_path=None,
        repo_root=ROOT,
    )
    defaults.update(kwargs)
    code, message = prepare(work, **defaults)
    assert code == 0, message
    return work / "_work" / "writing" / "ch01-001" / "run-0001"


def test_inspect_uses_received_candidate_not_novel(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    run = _prepare_ok(work)
    marked = (work / "_metron" / "ch01-001" / "marked.md").read_text(encoding="utf-8")
    junk = tmp_path / "unrelated.md"
    junk.write_text(marked.replace("旅行用の上着", "通学用の上着"), encoding="utf-8")
    receive(work, scene_id="ch01-001", run_id="run-0001", candidate=junk, request_id=None)
    observations = (
        FIXTURE / "ok_ch01_001" / "work" / "_writing" / "ch01-001" / "run-0001" / "observations.json"
    )
    with pytest.raises(BridgeError) as caught:
        inspect(
            work,
            scene_id="ch01-001",
            run_id="run-0001",
            observations_path=observations,
            marked_path=None,
            repo_root=ROOT,
        )
    assert caught.value.code == "STALE_EVIDENCE"
    inspect(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        observations_path=None,
        marked_path=None,
        repo_root=ROOT,
    )
    report = load_json_model(run / "report.json", ReportDocument)
    assert report.target_text_sha256 == text_sha256(junk.read_text(encoding="utf-8"))
    novel = work / "_novel_text" / "novel_text01.md"
    assert report.target_text_sha256 != text_sha256(novel.read_text(encoding="utf-8"))


def test_inspect_rebuilds_context_when_chronos_input_changes(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    run = _prepare_ok(work)
    before = load_json_model(run / "context.json", ContextDocument)
    assert any(
        item.dimension == "outfit" and item.expected_value == "travel"
        for item in before.expected_checks
    )
    events = work / "chronos" / "events" / "ch01.yaml"
    events.write_text(
        events.read_text(encoding="utf-8").replace("outfit: travel", "outfit: school"),
        encoding="utf-8",
    )
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        candidate=work / "_metron" / "ch01-001" / "marked.md",
        request_id=None,
    )
    observations = (
        FIXTURE / "ok_ch01_001" / "work" / "_writing" / "ch01-001" / "run-0001" / "observations.json"
    )
    code, _ = inspect(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        observations_path=observations,
        marked_path=None,
        repo_root=ROOT,
    )
    assert code == 1
    after = load_json_model(run / "context.json", ContextDocument)
    assert any(
        item.dimension == "outfit" and item.expected_value == "school"
        for item in after.expected_checks
    )
    report = load_json_model(run / "report.json", ReportDocument)
    assert report.text_state.value == "failed"
    journal = (run / "journal.jsonl").read_text(encoding="utf-8")
    assert "context rebuilt: input_hashes changed" in journal


def test_range_mismatch_does_not_count_as_text_state_success(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    run = _prepare_ok(work)
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        candidate=work / "_metron" / "ch01-001" / "marked.md",
        request_id=None,
    )
    source = (
        FIXTURE / "ok_ch01_001" / "work" / "_writing" / "ch01-001" / "run-0001" / "observations.json"
    )
    payload = json.loads(source.read_text(encoding="utf-8"))
    payload["items"][0]["quote"] = "違う引用"
    bad = tmp_path / "bad_observations.json"
    bad.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    code, _ = inspect(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        observations_path=bad,
        marked_path=None,
        repo_root=ROOT,
    )
    assert code == 1
    report = load_json_model(run / "report.json", ReportDocument)
    assert report.text_state.value != "success"
    observed = load_json_model(run / "observations.json", ObservationsDocument)
    first = next(item for item in observed.items if item.dimension == "outfit")
    assert first.confirmation.value != "match"


@pytest.mark.parametrize("text_path", [
    "novels/000_neutral_trip/_novel_text/novel_text01.md",
])
def test_prepare_rejects_wrong_relative_text_path(tmp_path: Path, text_path: str) -> None:
    work = _copy_ok(tmp_path)
    with pytest.raises(BridgeError, match="relative to the work folder"):
        _prepare_ok(work, text_path=text_path, selector=None)
    assert not (work / "_work" / "writing" / "ch01-001" / "run-0001").exists()


def test_prepare_new_allows_missing_text_file(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    run = _prepare_ok(
        work,
        text_path="_novel_text/novel_text11.md",
        selector=None,
    )
    request = load_model(run / "request.yaml", RequestDocument)
    assert request.target.base_raw_sha256 == EMPTY_RAW_SHA256
    assert request.target.base_exists is False
    assert not (work / "_novel_text" / "novel_text11.md").exists()
    context = load_json_model(run / "context.json", ContextDocument)
    assert all(item.path != "_novel_text/novel_text11.md" for item in context.input_hashes)
    with pytest.raises(BridgeError) as inspect_error:
        inspect(
            work,
            scene_id="ch01-001",
            run_id="run-0001",
            observations_path=None,
            marked_path=None,
            repo_root=ROOT,
        )
    assert inspect_error.value.code == "UNKNOWN_REF"
    with pytest.raises(BridgeError) as append_error:
        prepare(
            work,
            scene_id="ch01-001",
            text_path="_novel_text/novel_text12.md",
            request_kind=RequestKind.APPEND,
            model_id="local-writer",
            selector=None,
            links_path=None,
            repo_root=ROOT,
        )
    assert append_error.value.code == "UNKNOWN_REF"


def test_receive_keeps_versioned_candidates(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    run = _prepare_ok(work)
    first = work / "_metron" / "ch01-001" / "marked.md"
    second = tmp_path / "second.md"
    second.write_text(
        first.read_text(encoding="utf-8").replace("旅行用の上着", "通学用の上着"),
        encoding="utf-8",
    )
    receive(work, scene_id="ch01-001", run_id="run-0001", candidate=first, request_id=None)
    receive(work, scene_id="ch01-001", run_id="run-0001", candidate=second, request_id=None)
    receive(work, scene_id="ch01-001", run_id="run-0001", candidate=first, request_id=None)
    marked_one = work / "_metron" / "ch01-001" / "marked.001.md"
    marked_two = work / "_metron" / "ch01-001" / "marked.002.md"
    assert marked_one.is_file()
    assert marked_two.is_file()
    assert first.is_file()
    assert not (work / "_metron" / "ch01-001" / "marked.003.md").exists()
    refs = load_json_model(run / "artifact_refs.json", ArtifactRefsDocument)
    assert len(refs.candidates) == 2
    assert refs.candidate is not None
    assert refs.candidate.path.endswith("marked.001.md")
    off = _copy_ok(tmp_path / "off")
    off_config = off / "config.md"
    off_config.write_text(
        off_config.read_text(encoding="utf-8").replace("| METRON | ON |", "| METRON | OFF |"),
        encoding="utf-8",
    )
    off_run = _prepare_ok(off)
    receive(off, scene_id="ch01-001", run_id="run-0001", candidate=first, request_id=None)
    receive(off, scene_id="ch01-001", run_id="run-0001", candidate=second, request_id=None)
    assert (off_run / "candidates" / "candidate.001.md").is_file()
    assert (off_run / "candidates" / "candidate.002.md").is_file()


def test_prepare_records_state_and_link_inputs(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    run = _prepare_ok(work)
    context = load_json_model(run / "context.json", ContextDocument)
    paths = {item.path for item in context.input_hashes}
    assert "chronos/entities/characters.yaml" in paths
    assert "chronos/entities/locations.yaml" in paths
    assert "chronos/scenes.yaml" in paths
    assert "_work/writing/ch01-001/run-0001/links.yaml" in paths


def test_inspect_rebuilds_context_when_character_initial_changes(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    run = _prepare_ok(work)
    before = load_json_model(run / "context.json", ContextDocument)
    assert any(
        row.get("actor_id") == "CHR-a" and row.get("before", {}).get("outfit") == "home"
        for row in before.states
    )
    characters = work / "chronos" / "entities" / "characters.yaml"
    characters.write_text(
        characters.read_text(encoding="utf-8").replace(
            "  - id: CHR-a\n    name: 兄\n    initial_state:\n      outfit: home",
            "  - id: CHR-a\n    name: 兄\n    initial_state:\n      outfit: school",
            1,
        ),
        encoding="utf-8",
    )
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        candidate=work / "_metron" / "ch01-001" / "marked.md",
        request_id=None,
    )
    inspect(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        observations_path=(
            FIXTURE
            / "ok_ch01_001"
            / "work"
            / "_writing"
            / "ch01-001"
            / "run-0001"
            / "observations.json"
        ),
        marked_path=None,
        repo_root=ROOT,
    )
    after = load_json_model(run / "context.json", ContextDocument)
    assert any(
        row.get("actor_id") == "CHR-a" and row.get("before", {}).get("outfit") == "school"
        for row in after.states
    )
    journal = (run / "journal.jsonl").read_text(encoding="utf-8")
    assert "context rebuilt: input_hashes changed" in journal


def test_inspect_detects_new_text_created_after_prepare(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    _prepare_ok(work, text_path="_novel_text/novel_text11.md", selector=None)
    created = work / "_novel_text" / "novel_text11.md"
    created.write_text("# 第十一章\n　本文\n", encoding="utf-8")
    with pytest.raises(BridgeError) as caught:
        inspect(
            work,
            scene_id="ch01-001",
            run_id="run-0001",
            observations_path=None,
            marked_path=None,
            repo_root=ROOT,
        )
    assert caught.value.code == "STALE_EVIDENCE"


def test_prepare_empty_file_is_not_missing(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    empty = work / "_novel_text" / "novel_text11.md"
    empty.write_text("", encoding="utf-8")
    run = _prepare_ok(work, text_path="_novel_text/novel_text11.md", selector=None)
    request = load_model(run / "request.yaml", RequestDocument)
    assert request.target.base_exists is True
    assert request.target.base_raw_sha256 == EMPTY_RAW_SHA256
    empty.write_text("# 第十一章\n　本文\n", encoding="utf-8")
    with pytest.raises(BridgeError) as caught:
        inspect(
            work,
            scene_id="ch01-001",
            run_id="run-0001",
            observations_path=None,
            marked_path=None,
            repo_root=ROOT,
        )
    assert caught.value.code == "STALE_EVIDENCE"


def test_inspect_rejects_rewritten_received_candidate(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    run = _prepare_ok(work)
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        candidate=work / "_metron" / "ch01-001" / "marked.md",
        request_id=None,
    )
    stored = work / "_metron" / "ch01-001" / "marked.001.md"
    stored.write_text(
        stored.read_text(encoding="utf-8").replace("旅行用の上着", "通学用の上着"),
        encoding="utf-8",
    )
    with pytest.raises(BridgeError) as rewritten:
        inspect(
            work,
            scene_id="ch01-001",
            run_id="run-0001",
            observations_path=None,
            marked_path=None,
            repo_root=ROOT,
        )
    assert rewritten.value.code == "STALE_EVIDENCE"
    stored.unlink()
    with pytest.raises(BridgeError) as missing:
        inspect(
            work,
            scene_id="ch01-001",
            run_id="run-0001",
            observations_path=None,
            marked_path=None,
            repo_root=ROOT,
        )
    assert missing.value.code == "STALE_EVIDENCE"
    assert "receive" in str(missing.value).lower() or "missing" in str(missing.value).lower()


def test_inspect_revalidates_links_on_rebuild(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    run = _prepare_ok(work)
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        candidate=work / "_metron" / "ch01-001" / "marked.md",
        request_id=None,
    )
    links = run / "links.yaml"
    links.write_text(
        links.read_text(encoding="utf-8").replace(
            "scene_id: ch01-001",
            "scene_id: ch99-001",
            1,
        ),
        encoding="utf-8",
    )
    with pytest.raises(BridgeError) as caught:
        inspect(
            work,
            scene_id="ch01-001",
            run_id="run-0001",
            observations_path=(
                FIXTURE
                / "ok_ch01_001"
                / "work"
                / "_writing"
                / "ch01-001"
                / "run-0001"
                / "observations.json"
            ),
            marked_path=None,
            repo_root=ROOT,
        )
    assert caught.value.code == "LINK_CONFLICT"


def test_receive_recovers_from_corrupted_candidate_history(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    run = _prepare_ok(work)
    original = work / "_metron" / "ch01-001" / "marked.md"
    receive(work, scene_id="ch01-001", run_id="run-0001", candidate=original, request_id=None)
    first = work / "_metron" / "ch01-001" / "marked.001.md"
    first.write_text(
        first.read_text(encoding="utf-8").replace("旅行用の上着", "通学用の上着"),
        encoding="utf-8",
    )
    receive(work, scene_id="ch01-001", run_id="run-0001", candidate=original, request_id=None)
    second = work / "_metron" / "ch01-001" / "marked.002.md"
    assert first.is_file()
    assert "通学用の上着" in first.read_text(encoding="utf-8")
    assert second.is_file()
    refs = load_json_model(run / "artifact_refs.json", ArtifactRefsDocument)
    assert refs.candidate is not None
    assert refs.candidate.path.endswith("marked.002.md")
    assert len(refs.candidates) == 2
    code, message = inspect(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        observations_path=(
            FIXTURE
            / "ok_ch01_001"
            / "work"
            / "_writing"
            / "ch01-001"
            / "run-0001"
            / "observations.json"
        ),
        marked_path=None,
        repo_root=ROOT,
    )
    assert code == 0, message
    report = load_json_model(run / "report.json", ReportDocument)
    assert report.text_state.value == "success"


def _ok_observations() -> Path:
    return (
        FIXTURE
        / "ok_ch01_001"
        / "work"
        / "_writing"
        / "ch01-001"
        / "run-0001"
        / "observations.json"
    )


def test_inspect_reuses_metrics_for_same_source(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    run = _prepare_ok(work)
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        candidate=work / "_metron" / "ch01-001" / "marked.md",
        request_id=None,
    )
    metron = work / "_metron" / "ch01-001"
    inspect(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        observations_path=_ok_observations(),
        marked_path=None,
        repo_root=ROOT,
    )
    first = sorted(path.name for path in metron.glob("metrics.*.yaml"))
    inspect(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        observations_path=_ok_observations(),
        marked_path=None,
        repo_root=ROOT,
    )
    second = sorted(path.name for path in metron.glob("metrics.*.yaml"))
    assert first == second
    status_code, status_text = status(work, scene_id="ch01-001", run_id="run-0001")
    assert status_code == 0
    report = load_json_model(run / "report.json", ReportDocument)
    auto_flags = [item.auto_repair for item in report.findings if item.auto_repair is not None]
    if auto_flags:
        expected = "metron_auto_repair: pending" if any(auto_flags) else "metron_auto_repair: none"
        assert expected in status_text


def test_inspect_from_run_reuses_matching_observations(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    _prepare_ok(work)
    marked = work / "_metron" / "ch01-001" / "marked.md"
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        candidate=marked,
        request_id=None,
    )
    inspect(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        observations_path=_ok_observations(),
        marked_path=None,
        repo_root=ROOT,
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
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0002",
        candidate=marked,
        request_id=None,
    )
    code, message = inspect(
        work,
        scene_id="ch01-001",
        run_id="run-0002",
        observations_path=None,
        marked_path=None,
        repo_root=ROOT,
        from_run="run-0001",
    )
    assert code == 0, message
    report = load_json_model(
        work / "_work" / "writing" / "ch01-001" / "run-0002" / "report.json",
        ReportDocument,
    )
    assert report.text_state.value == "success"


def test_inspect_from_run_stale_when_text_differs(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    _prepare_ok(work)
    marked = work / "_metron" / "ch01-001" / "marked.md"
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        candidate=marked,
        request_id=None,
    )
    inspect(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        observations_path=_ok_observations(),
        marked_path=None,
        repo_root=ROOT,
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
    other = tmp_path / "other.md"
    other.write_text(
        marked.read_text(encoding="utf-8").replace("旅行用の上着", "通学用の上着"),
        encoding="utf-8",
    )
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0002",
        candidate=other,
        request_id=None,
    )
    with pytest.raises(BridgeError) as caught:
        inspect(
            work,
            scene_id="ch01-001",
            run_id="run-0002",
            observations_path=None,
            marked_path=None,
            repo_root=ROOT,
            from_run="run-0001",
        )
    assert caught.value.code == "STALE_EVIDENCE"


def test_inspect_from_run_missing_observations_is_unknown_ref(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    _prepare_ok(work)
    marked = work / "_metron" / "ch01-001" / "marked.md"
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        candidate=marked,
        request_id=None,
    )
    inspect(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        observations_path=_ok_observations(),
        marked_path=None,
        repo_root=ROOT,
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
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0002",
        candidate=marked,
        request_id=None,
    )
    inspect(
        work,
        scene_id="ch01-001",
        run_id="run-0002",
        observations_path=_ok_observations(),
        marked_path=None,
        repo_root=ROOT,
    )
    (work / "_work" / "writing" / "ch01-001" / "run-0001" / "observations.json").unlink()
    with pytest.raises(BridgeError) as caught:
        inspect(
            work,
            scene_id="ch01-001",
            run_id="run-0002",
            observations_path=None,
            marked_path=None,
            repo_root=ROOT,
            from_run="run-0001",
        )
    assert caught.value.code == "UNKNOWN_REF"
    report = load_json_model(
        work / "_work" / "writing" / "ch01-001" / "run-0002" / "report.json",
        ReportDocument,
    )
    assert report.text_state.value == "success"


def test_inspect_from_run_rejects_invalid_id(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    _prepare_ok(work)
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        candidate=work / "_metron" / "ch01-001" / "marked.md",
        request_id=None,
    )
    with pytest.raises(BridgeError) as caught:
        inspect(
            work,
            scene_id="ch01-001",
            run_id="run-0001",
            observations_path=None,
            marked_path=None,
            repo_root=ROOT,
            from_run="..\\..\\..\\outside",
        )
    assert caught.value.code == "BAD_ID"


def test_prepare_context_shows_advisory_targets(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    run = _prepare_ok(work)
    context = load_json_model(run / "context.json", ContextDocument)
    md = (run / "context.md").read_text(encoding="utf-8")
    assert context.chars_floor == 80
    assert context.instruction_chars == instruction_target_chars(80) == 112
    by_id = {item["id"]: item for item in context.beats}
    pack = by_id["pack_bag"]
    assert pack["chars_hint"] == pack["chars_floor"] == 40
    assert pack["chars_instruction"] == instruction_target_chars(40) == 56
    assert pack["paragraphs"] == [1, 2]
    assert pack["advisory"] is True
    assert pack["sensory"] == 1
    assert pack["interiority"] == 0
    assert by_id["say_goodbye"]["dialogue_turns"] == [1, 2]
    assert "助言" in md
    assert "配分の目安40字" in md and "下限40" not in md
    assert "場面全体の床" in md and "欠落判定" in md
    assert "目標56（助言）" in md
    assert "感覚1" in md
    assert "内面0" in md
    assert "床ちょうどは狙わない" in md
    beats_hash = next(
        item.raw_sha256 for item in context.input_hashes if item.path.endswith("beats.yaml")
    )
    assert beats_hash == raw_sha256(work / "_metron" / "ch01-001" / "beats.yaml")
    assert all("overshoot" not in item.path.lower() for item in context.input_hashes)


SHOWING_META = """# meta

## 3.7 見せ方軸
- **プリセット**: relation_slice_style
- **実効方針**（口語）:
  - 情報: 内心の独白は短く、手の動きで見せる（INTERIORITY -）
  - 距離: 読者は兄の目で駅を見る（POV_DISTANCE -）
- **執筆方針への訳**: 内心の独白は短く、手の動きで見せる。読者は兄の目で駅を見る
"""


def test_prepare_watchlist(tmp_path, monkeypatch):
    import writing_watchlist as wl
    work = _copy_ok(tmp_path)
    monkeypatch.setattr(wl, "ROOT", tmp_path)
    monkeypatch.setattr(context_build, "howto_root", lambda: tmp_path)
    for level, cue in [("多用注意", "間の連発"), ("文脈確認", "確認例")]:
        wl.main(["put", "--level", level, "--cue", cue, "--condition", "試験", "--reason", "履歴例"])
    run = _prepare_ok(work)
    for name in ["context.json", "context.md"]:
        text = (run / name).read_text(encoding="utf-8")
        assert "間の連発" in text and "確認例" not in text and "履歴例" not in text
        assert text.count("間の連発") == 1
    context = json.loads((run / "context.json").read_text(encoding="utf-8"))
    assert "間の連発" in context["watchlist_notes"][0]
    assert not any("間の連発" in s for s in context.get("craft_notes", []))


def test_prepare_context_carries_showing_policy_without_axis_ids(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    (work / "_meta.md").write_text(SHOWING_META, encoding="utf-8")
    run = _prepare_ok(work)
    context = load_json_model(run / "context.json", ContextDocument)
    md = (run / "context.md").read_text(encoding="utf-8")
    assert context.showing_policy == ["内心の独白は短く、手の動きで見せる。読者は兄の目で駅を見る"]
    assert "見せ方（作品の約束" in md and "手の動きで見せる" in md
    assert "外の動作・物・相手の反応で書く" in md
    assert "足せなければ清書待ち" in md
    for token in ("INTERIORITY", "POV_DISTANCE", "relation_slice_style", "見せ方軸"):
        assert token not in md, token


def test_prepare_context_without_showing_section_has_no_policy(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    run = _prepare_ok(work)
    context = load_json_model(run / "context.json", ContextDocument)
    assert context.showing_policy == []
    assert "見せ方（作品の約束" not in (run / "context.md").read_text(encoding="utf-8")


def test_old_context_without_chars_floor_still_loads() -> None:
    context = load_json_model(
        FIXTURE / "ok_ch01_001" / "work" / "_writing" / "ch01-001" / "run-0001" / "context.json",
        ContextDocument,
    )
    assert context.chars_floor is None
    assert context.instruction_chars == 92
    assert context.showing_policy == []


def test_inspect_floor_met_below_instruction_is_not_tooshort(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    run = _prepare_ok(work)
    context = load_json_model(run / "context.json", ContextDocument)
    marked = tmp_path / "floor_met.md"
    marked.write_text(
        "<!--beat:pack_bag-->\n"
        "　朝の玄関で、兄は旅行用の上着に袖を通した。母が時刻表を一度だけ確かめてうなずく。\n"
        "<!--/beat:pack_bag-->\n"
        "\n"
        "<!--beat:say_goodbye-->\n"
        "「定期は入れた？」\n"
        "\n"
        "「入れた。改札の前で切符を買うよ」\n"
        "<!--/beat:say_goodbye-->\n"
        "\n"
        "<!--beat:reach_station-->\n"
        "　二人は家を出て、駅の券売機の前に立った。改札側へ進む。\n"
        "<!--/beat:reach_station-->\n",
        encoding="utf-8",
    )
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        candidate=marked,
        request_id=None,
    )
    inspect(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        observations_path=None,
        marked_path=None,
        repo_root=ROOT,
    )
    journal = read_journal(run / "journal.jsonl")
    assert sum(1 for item in journal if item.action is JournalAction.RECEIVE) == 1
    report = load_json_model(run / "report.json", ReportDocument)
    assert all(item.code != "TooShort" for item in report.findings)
    refs = load_json_model(run / "artifact_refs.json", ArtifactRefsDocument)
    assert refs.metron is not None
    metrics = load_yaml(work / refs.metron["metrics"].path)
    scene_chars = metrics["metrics"]["scene"]["chars"]
    hints = {"pack_bag": 40, "say_goodbye": 30, "reach_station": 30}
    by_id = {item["id"]: item for item in metrics["metrics"]["beats"]}
    assert scene_chars >= 80
    assert scene_chars < context.instruction_chars
    for beat_id, hint in hints.items():
        assert by_id[beat_id]["chars"] >= hint


def test_extract_gate_order_note_is_reported_without_blocking_inspect(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    store = load_store(work)
    store.config.extract_gate = ExtractGate(
        profile="night-step",
        unit="scene event",
        include=["decision", "state_change"],
        exclude="repetition",
    )
    write_config(store.root / "chronos.config.yaml", store.config)
    write_character_file(
        store.root / "entities" / "characters.yaml",
        [*store.characters, Character(id="CHR-c", name="姉")],
    )
    events = list(store.events)
    events.append(
        Event(
            id="EVT-0003",
            title="母が支度を整える",
            type="state_change",
            actors=["CHR-c"],
            location="LOC-home",
            origin="authored",
            source=EventSource(scene="ch01-001"),
        )
    )
    write_event_file(store.root / "events" / "ch01.yaml", events)
    store.scenes[0].refs.append("EVT-0003")
    atomic_write_model(store.root / "scenes.yaml", SceneFile(scenes=store.scenes))
    run = _prepare_ok(work)
    receive(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        candidate=work / "_metron" / "ch01-001" / "marked.md",
        request_id=None,
    )
    code, message = inspect(
        work,
        scene_id="ch01-001",
        run_id="run-0001",
        observations_path=(
            FIXTURE / "ok_ch01_001" / "work" / "_writing" / "ch01-001" / "run-0001" / "observations.json"
        ),
        marked_path=None,
        repo_root=ROOT,
    )
    assert code == 0, message
    report = load_json_model(run / "report.json", ReportDocument)
    assert report.chronos_registered is ItemStatus.FINDINGS
    notes = [item for item in report.findings if item.code == "CHRONOS_ORDER_UNCONFIRMED"]
    assert len(notes) == 1
    assert "1 confirmed order edge(s)" in notes[0].note
    assert not any(item.code == "CHRONOS_NO_SCENE_EVENTS" for item in report.findings)


USAGE_LEAF_REL = "episode/general/sample_usage.md"


def _write_usage_leaf(root: Path, *, marked: bool = True) -> None:
    leaf = root.joinpath("_how_to", *USAGE_LEAF_REL.split("/"))
    leaf.parent.mkdir(parents=True, exist_ok=True)
    mark = "context_usage:\n" if marked else ""
    leaf.write_text(
        "# 拍の置き方\n"
        f"{mark}"
        "主: 地の文に織り交ぜる。\n"
        "出した拍では着地と吹き出しの例を開く。\n"
        "- 例の見出し\n"
        "\tチュ、チュ\n",
        encoding="utf-8",
    )
    (root / "_how_to.example").mkdir(parents=True, exist_ok=True)


def _write_usage_meta(work: Path) -> None:
    (work / "_meta.md").write_text(
        "## 3.5 Plan Mode Gate B 記録\n"
        "- **創作技法契約**:\n"
        "  - **selected**:\n"
        f"    - relative_id: {USAGE_LEAF_REL}\n"
        f"      - working_path: _how_to/{USAGE_LEAF_REL}\n"
        f"      - effective_path: _how_to/{USAGE_LEAF_REL}\n",
        encoding="utf-8",
    )


def test_extract_usage_notes_stops_before_examples() -> None:
    text = (
        "# 拍の置き方\n"
        "context_usage:\n"
        "主: 地の文に織り交ぜる。\n"
        "従: 独立行。\n"
        "出した拍では着地と吹き出しの例を開く。\n"
        "\n"
        "- 例の見出し\n"
        "\tチュ、チュ\n"
        "\tくちゅくちゅ\n"
    )
    notes = extract_usage_notes(text)
    assert notes == [
        "主: 地の文に織り交ぜる。",
        "従: 独立行。",
        "出した拍では着地と吹き出しの例を開く。",
    ]
    assert "チュ、チュ" not in notes
    assert not any(item.startswith("-") for item in notes)


def test_extract_usage_notes_skips_old_name_line() -> None:
    text = "# 拍の置き方\ncontext_usage:\n旧称: 別名。\n主: 地の文に織り交ぜる。\n"
    assert extract_usage_notes(text) == ["主: 地の文に織り交ぜる。"]


def test_extract_usage_notes_keeps_bullets_before_examples() -> None:
    text = (
        "# 拍の置き方\n"
        "context_usage:\n"
        "主: 地の文に織り交ぜる。\n"
        "- 出した拍では着地と吹き出しの例を開く。\n"
        "- 口・掌だけの出すは吹き出しを開かない。\n"
        "- 例の見出し\n"
        "\tチュ、チュ\n"
    )
    notes = extract_usage_notes(text)
    assert notes == [
        "主: 地の文に織り交ぜる。",
        "- 出した拍では着地と吹き出しの例を開く。",
        "- 口・掌だけの出すは吹き出しを開かない。",
    ]


def test_extract_usage_notes_rewrites_leaf_relative_reference() -> None:
    text = "# 拍の置き方\ncontext_usage:\n下の例から、その拍のラベルに合う語を選ぶ。\n"
    notes = extract_usage_notes(text)
    assert notes == ["技法葉の「拍の置き方」の例から、その拍のラベルに合う語を選ぶ。"]


def test_extract_usage_notes_uses_marked_subheading_not_title() -> None:
    text = (
        "# 地の文の現場音\n"
        "導入。\n"
        "\n"
        "## 0. 住み分け\n"
        "見出しの直後の `context_usage:` は印である。\n"
        "\n"
        "## 1. 置き方\n"
        "context_usage:\n"
        "既定は独立行である。\n"
        "\n"
        "## 2. 剣戟\n"
        "- 剣戟の例\n"
        "\tキンッ\n"
    )
    notes = extract_usage_notes(text)
    assert notes == ["既定は独立行である。"]
    assert "導入。" not in notes
    assert "キンッ" not in notes


def test_extract_usage_notes_strips_links_and_fences() -> None:
    text = (
        "# 拍の置き方\n"
        "context_usage:\n"
        "既定は独立行である。[novelcore.md](../../novelcore.md) の「擬音」に従う。\n"
        "```text\n"
        "コード例\n"
        "```\n"
        "音のあとに当たった先を返す。\n"
    )
    notes = extract_usage_notes(text)
    assert notes == [
        "既定は独立行である。novelcore.md の「擬音」に従う。",
        "音のあとに当たった先を返す。",
    ]


def test_extract_usage_notes_ignores_heading_and_mark_inside_fence() -> None:
    text = (
        "# 本物\n"
        "context_usage:\n"
        "本物の使い方。\n"
        "\n"
        "## 説明\n"
        "次のコード例:\n"
        "```md\n"
        "# 偽見出し\n"
        "context_usage:\n"
        "コード例の中の使い方。\n"
        "```\n"
        "説明の続き。\n"
    )
    notes = extract_usage_notes(text)
    assert notes == ["本物の使い方。"]
    assert "コード例の中の使い方。" not in notes


def test_extract_usage_notes_unmarked_heading_does_not_take_fence_mark() -> None:
    text = (
        "## 0. 住み分け\n"
        "見出しの直後の `context_usage:` は印である。\n"
        "\n"
        "```md\n"
        "# 偽見出し\n"
        "context_usage:\n"
        "コード例の中の使い方。\n"
        "```\n"
    )
    assert extract_usage_notes(text) == []


def test_extract_usage_notes_skips_multiline_html_comment() -> None:
    text = (
        "# 本物\n"
        "context_usage:\n"
        "本物の使い方。\n"
        "<!--\n"
        "コメント内の行。\n"
        "context_usage:\n"
        "コメント内の使い方。\n"
        "-->\n"
        "本物の続き。\n"
    )
    notes = extract_usage_notes(text)
    assert notes == ["本物の使い方。", "本物の続き。"]
    assert "コメント内の行。" not in notes
    assert "コメント内の使い方。" not in notes
    assert "-->" not in notes


def test_extract_usage_notes_ignores_heading_inside_tilde_fence() -> None:
    text = (
        "# 本物\n"
        "context_usage:\n"
        "本物の使い方。\n"
        "~~~md\n"
        "# 偽見出し\n"
        "context_usage:\n"
        "コード例の中の使い方。\n"
        "~~~\n"
        "本物の続き。\n"
    )
    notes = extract_usage_notes(text)
    assert notes == ["本物の使い方。", "本物の続き。"]
    assert "コード例の中の使い方。" not in notes


def test_extract_usage_notes_inner_shorter_backticks_do_not_close_fence() -> None:
    text = (
        "# 本物\n"
        "context_usage:\n"
        "本物の使い方。\n"
        "````md\n"
        "```\n"
        "# 偽見出し\n"
        "context_usage:\n"
        "コード例の中の使い方。\n"
        "```\n"
        "````\n"
        "本物の続き。\n"
    )
    notes = extract_usage_notes(text)
    assert notes == ["本物の使い方。", "本物の続き。"]
    assert "コード例の中の使い方。" not in notes


def test_extract_usage_notes_skips_comment_starting_mid_line() -> None:
    text = (
        "# 本物\n"
        "context_usage:\n"
        "本物の使い方。<!--\n"
        "コメント内の行。\n"
        "context_usage:\n"
        "コメント内の使い方。\n"
        "-->\n"
        "本物の続き。\n"
    )
    notes = extract_usage_notes(text)
    assert notes == ["本物の使い方。", "本物の続き。"]
    assert "コメント内の行。" not in notes
    assert "コメント内の使い方。" not in notes


def test_extract_usage_notes_without_mark_is_empty() -> None:
    text = (
        "# 接触音と声\n"
        "主: 地の文に織り交ぜる。\n"
        "- 例の見出し\n"
        "\tチュ、チュ\n"
    )
    assert extract_usage_notes(text) == []
    assert extract_usage_notes("# ほかの節\n本文。\n") == []


def test_load_selected_usage_when_marked_leaf_selected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    catalogs = tmp_path / "repo"
    _write_usage_leaf(catalogs)
    monkeypatch.setattr(context_build, "howto_root", lambda: catalogs)
    work = tmp_path / "work"
    work.mkdir()
    _write_usage_meta(work)
    notes = load_selected_usage(work)
    joined = "\n".join(notes)
    assert "出した拍" in joined
    assert "例の見出し" not in joined
    assert not any(item.startswith("-") for item in notes)


def test_load_selected_usage_without_selected_is_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    catalogs = tmp_path / "repo"
    _write_usage_leaf(catalogs)
    monkeypatch.setattr(context_build, "howto_root", lambda: catalogs)
    work = tmp_path / "work"
    work.mkdir()
    (work / "_meta.md").write_text(
        "## 3.5 Plan Mode Gate B 記録\n"
        "- **創作技法契約**:\n"
        "  - **selected**:\n"
        "    - relative_id: naming.md\n"
        "      - working_path: _how_to/naming.md\n",
        encoding="utf-8",
    )
    assert load_selected_usage(work) == []


def test_load_selected_usage_without_leaf_file_is_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    catalogs = tmp_path / "repo"
    (catalogs / "_how_to.example").mkdir(parents=True)
    monkeypatch.setattr(context_build, "howto_root", lambda: catalogs)
    work = tmp_path / "work"
    work.mkdir()
    _write_usage_meta(work)
    assert load_selected_usage(work) == []


def test_load_selected_usage_unmarked_selected_is_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    catalogs = tmp_path / "repo"
    _write_usage_leaf(catalogs, marked=False)
    monkeypatch.setattr(context_build, "howto_root", lambda: catalogs)
    work = tmp_path / "work"
    work.mkdir()
    _write_usage_meta(work)
    assert load_selected_usage(work) == []


def test_prepare_injects_usage_notes_when_marked_leaf_selected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    catalogs = tmp_path / "repo"
    _write_usage_leaf(catalogs)
    monkeypatch.setattr(context_build, "howto_root", lambda: catalogs)
    work = _copy_ok(tmp_path)
    _write_usage_meta(work)
    run = _prepare_ok(work)
    context = load_json_model(run / "context.json", ContextDocument)
    md = (run / "context.md").read_text(encoding="utf-8")
    assert context.craft_notes
    assert any("出した拍" in item for item in context.craft_notes)
    assert "技法の使い方:" in md
    assert "地の文・台詞に写さない" in md
    assert "出した拍" in md
    assert "例の見出し" not in md
    assert "チュ、チュ" not in md


def test_prepare_skips_expression_notes_when_mix_off(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    catalogs = tmp_path / "repo"
    _write_usage_leaf(catalogs)
    expr = catalogs / "_how_to" / "expression.md"
    expr.write_text(
        "# expression\n"
        "context_usage:\n"
        "状態が ON のとき、実効の表現ミックスに従う。\n",
        encoding="utf-8",
    )
    (catalogs / "_how_to.example").mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(context_build, "howto_root", lambda: catalogs)
    work = _copy_ok(tmp_path)
    (work / "_meta.md").write_text(
        "## 3.5 Plan Mode Gate B 記録\n"
        "- **創作技法契約**:\n"
        "  - **selected**:\n"
        f"    - relative_id: {USAGE_LEAF_REL}\n"
        f"      - working_path: _how_to/{USAGE_LEAF_REL}\n"
        f"      - effective_path: _how_to/{USAGE_LEAF_REL}\n"
        "    - relative_id: expression.md\n"
        "      - working_path: _how_to/expression.md\n"
        "      - effective_path: _how_to/expression.md\n"
        "## 3.8 表現ミックス\n"
        "- **状態**: OFF\n",
        encoding="utf-8",
    )
    run = _prepare_ok(work)
    context = load_json_model(run / "context.json", ContextDocument)
    md = (run / "context.md").read_text(encoding="utf-8")
    assert any("出した拍" in item for item in context.craft_notes)
    assert not any("表現ミックス" in item for item in context.craft_notes)
    assert "出した拍" in md
    assert "実効の表現ミックス" not in md


def test_prepare_without_marked_usage_does_not_inject(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    catalogs = tmp_path / "repo"
    _write_usage_leaf(catalogs)
    monkeypatch.setattr(context_build, "howto_root", lambda: catalogs)
    work = _copy_ok(tmp_path)
    run = _prepare_ok(work)
    context = load_json_model(run / "context.json", ContextDocument)
    md = (run / "context.md").read_text(encoding="utf-8")
    assert context.craft_notes == []
    assert "技法の使い方:" not in md


def test_prepare_stops_when_config_genre_lacks_chapter_fields(tmp_path: Path) -> None:
    work = tmp_path / "177_test"
    (work / "_novel_text").mkdir(parents=True)
    (work / "config.md").write_text(
        "## 基本情報\n\n| 項目 | 内容 |\n|------|------|\n"
        "| METRON | ON |\n| CHRONOS | OFF |\n| ジャンル | body_therapy |\n",
        encoding="utf-8",
    )
    (work / "design_specification.md").write_text(
        "### 第1章 はじまり\n**手当て**: 肩から背\n",
        encoding="utf-8",
    )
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
        )
    assert caught.value.code == "CHAPTER_FIELDS"
    assert "深度" in str(caught.value)
    assert not (work / "_work" / "writing").exists()


def test_prepare_refine_skips_chapter_field_guard(tmp_path: Path) -> None:
    work = _copy_ok(tmp_path)
    config = (work / "config.md").read_text(encoding="utf-8")
    if "| ジャンル |" not in config:
        config = config.replace(
            "| AUDIT_LOG | OFF |",
            "| AUDIT_LOG | OFF |\n| ジャンル | body_therapy |",
        )
        (work / "config.md").write_text(config, encoding="utf-8")
    code, message = prepare(
        work,
        scene_id="ch01-001",
        text_path="_novel_text/novel_text01.md",
        request_kind=RequestKind.REFINE,
        model_id="local-writer",
        selector=Selector(kind=SelectorKind.HEADING, value="第一章　駅までの道"),
        links_path=None,
        repo_root=ROOT,
    )
    assert code == 0, message
    assert "prepared" in message


def test_prepare_allows_filled_fields_and_declined_and_stops_on_depth_trigger(tmp_path: Path) -> None:
    # 1. config_genre 発火で必須欄が揃っていれば通る
    work = _copy_ok(tmp_path)
    config = (work / "config.md").read_text(encoding="utf-8")
    if "| ジャンル |" not in config:
        config = config.replace(
            "| AUDIT_LOG | OFF |",
            "| AUDIT_LOG | OFF |\n| ジャンル | body_therapy |",
        )
        (work / "config.md").write_text(config, encoding="utf-8")
    (work / "design_specification.md").write_text(
        "### 第1章 はじまり\n**深度**: 深度Lv.1\n**越え方**: 越え方①\n",
        encoding="utf-8",
    )
    code, message = prepare(
        work,
        scene_id="ch01-001",
        text_path="_novel_text/novel_text01.md",
        request_kind=RequestKind.NEW,
        model_id="local-writer",
        selector=Selector(kind=SelectorKind.HEADING, value="第一章　駅までの道"),
        links_path=None,
        repo_root=ROOT,
        dry_run=True,
    )
    assert code == 0, message

    # 2. design_chapter_fields_any（深度行）だけで発火し、越え方欠落で止める
    work2 = tmp_path / "depth_only"
    (work2 / "_novel_text").mkdir(parents=True)
    (work2 / "config.md").write_text(
        "## 基本情報\n\n| 項目 | 内容 |\n|------|------|\n| METRON | ON |\n| CHRONOS | OFF |\n",
        encoding="utf-8",
    )
    (work2 / "design_specification.md").write_text(
        "### 第1章 はじまり\n**深度**: 深度Lv.1\n",
        encoding="utf-8",
    )
    with pytest.raises(BridgeError) as caught:
        prepare(
            work2,
            scene_id="ch01-001",
            text_path="_novel_text/novel_text01.md",
            request_kind=RequestKind.NEW,
            model_id="local-writer",
            selector=None,
            links_path=None,
            repo_root=ROOT,
        )
    assert caught.value.code == "CHAPTER_FIELDS"
    assert "越え方" in str(caught.value)

    # 3. 契約見送りならスキップして進む
    (work2 / "_meta.md").write_text("- **現行化**: 契約見送り（2026-12-27）\n", encoding="utf-8")
    (work2 / "_work" / "metron" / "ch01-001").mkdir(parents=True)
    (work2 / "_work" / "metron" / "ch01-001" / "beats.yaml").write_text(
        "schema: 1\nscene_id: ch01-001\nbeats:\n  - id: b1\n    type: action\n    intent: 動く\n    chars_hint: 100\n",
        encoding="utf-8",
    )
    try:
        prepare(
            work2,
            scene_id="ch01-001",
            text_path="_novel_text/novel_text01.md",
            request_kind=RequestKind.NEW,
            model_id="local-writer",
            selector=None,
            links_path=None,
            repo_root=ROOT,
            dry_run=True,
        )
    except BridgeError as error:
        assert error.code != "CHAPTER_FIELDS"


def test_prepare_raises_on_invalid_format_manifest(tmp_path: Path) -> None:
    fake_repo = tmp_path / "repo"
    (fake_repo / "_how_to").mkdir(parents=True)
    (fake_repo / "_how_to" / "format_manifest.yaml").write_text("schema_version: 99\n", encoding="utf-8")
    work = tmp_path / "work"
    (work / "_novel_text").mkdir(parents=True)
    (work / "config.md").write_text(
        "## 基本情報\n\n| 項目 | 内容 |\n|------|------|\n| METRON | ON |\n| CHRONOS | OFF |\n",
        encoding="utf-8",
    )
    with pytest.raises(BridgeError) as caught:
        prepare(
            work,
            scene_id="ch01-001",
            text_path="_novel_text/novel_text01.md",
            request_kind=RequestKind.NEW,
            model_id="local-writer",
            selector=None,
            links_path=None,
            repo_root=fake_repo,
        )
    assert caught.value.code == "FORMAT_MANIFEST_INVALID"
