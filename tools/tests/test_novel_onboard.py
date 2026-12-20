from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import novel_onboard  # noqa: E402
from inspection_flags import InspectionFlag, load_inspection_flags  # noqa: E402


def test_dry_run_reports_default_decision_without_creating(tmp_path: Path, monkeypatch, capsys) -> None:
    root = tmp_path
    (root / "novels").mkdir()
    monkeypatch.setattr(novel_onboard, "repo_root", lambda: root)

    assert novel_onboard.main(["試験作品", "--dry-run"]) == 0

    output = capsys.readouterr().out
    assert "未応答・既定 ON" in output
    assert not (root / "novels" / "001_試験作品").exists()


def test_unlinked_flags_are_rejected_before_creating(tmp_path: Path, monkeypatch, capsys) -> None:
    root = tmp_path
    (root / "novels").mkdir()
    monkeypatch.setattr(novel_onboard, "repo_root", lambda: root)

    assert novel_onboard.main(["片側作品", "--metron", "OFF", "--chronos", "ON"]) == 2

    assert "METRON も ON" in capsys.readouterr().err
    assert not (root / "novels" / "001_片側作品").exists()


def test_new_onboard_writes_flags_and_layers(tmp_path: Path, monkeypatch) -> None:
    root = tmp_path
    (root / "novels").mkdir()
    monkeypatch.setattr(novel_onboard, "repo_root", lambda: root)

    def fake_bootstrap(novel_dir: Path, _root: Path):
        novel_dir.mkdir(parents=True, exist_ok=True)
        return []

    monkeypatch.setattr(novel_onboard, "bootstrap_novel", fake_bootstrap)
    monkeypatch.setattr(
        novel_onboard,
        "determine_next_step",
        lambda _work: ("Plan Mode", "次へ"),
    )

    assert novel_onboard.main(["試験作品"]) == 0

    work = root / "novels" / "001_試験作品"
    from work_format import parse_record, load_versions
    record = parse_record((work / "_meta.md").read_text(encoding="utf-8"))
    assert record["作成時の版"] == next(reversed(load_versions()))
    assert record["適合確認済みの版"] == "—"
    flags = load_inspection_flags(work / "config.md")
    assert flags.metron is InspectionFlag.ON
    assert flags.chronos is InspectionFlag.OFF  # CHRONOS は休止中で既定 OFF
    assert (work / "_work" / "metron").is_dir()
    assert not (work / "chronos").exists()

    assert novel_onboard.main(["検査作品", "--metron", "ON", "--chronos", "ON"]) == 0
    work_on = root / "novels" / "002_検査作品"
    flags_on = load_inspection_flags(work_on / "config.md")
    assert flags_on.metron is InspectionFlag.ON
    assert (work_on / "_work" / "metron").is_dir()
    assert (work_on / "chronos").is_dir()


def test_new_onboard_explicit_off_does_not_prepare_layers(tmp_path: Path, monkeypatch) -> None:
    root = tmp_path
    (root / "novels").mkdir()
    monkeypatch.setattr(novel_onboard, "repo_root", lambda: root)
    monkeypatch.setattr(
        novel_onboard,
        "bootstrap_novel",
        lambda novel_dir, _root: novel_dir.mkdir(parents=True, exist_ok=True) or [],
    )
    monkeypatch.setattr(
        novel_onboard,
        "determine_next_step",
        lambda _work: ("Plan Mode", "次へ"),
    )

    assert novel_onboard.main(["停止作品", "--metron", "OFF", "--chronos", "OFF"]) == 0

    work = root / "novels" / "001_停止作品"
    flags = load_inspection_flags(work / "config.md")
    assert flags.metron is InspectionFlag.OFF
    assert flags.chronos is InspectionFlag.OFF
    assert not (work / "_metron").exists() and not (work / "_work" / "metron").exists()
    assert not (work / "chronos").exists()
    config = (work / "config.md").read_text(encoding="utf-8")
    assert "| CHARACTER_PREVIEW | OFF |" in config
    assert "CHARACTER_PREVIEW_SCOPE" not in config


def test_new_onboard_character_preview_image(
    tmp_path: Path, monkeypatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path
    (root / "novels").mkdir()
    monkeypatch.setattr(novel_onboard, "repo_root", lambda: root)
    monkeypatch.setattr(
        novel_onboard,
        "bootstrap_novel",
        lambda novel_dir, _root: novel_dir.mkdir(parents=True, exist_ok=True) or [],
    )
    monkeypatch.setattr(
        novel_onboard,
        "determine_next_step",
        lambda _work: ("Plan Mode", "次へ"),
    )

    assert novel_onboard.main(
        ["絵確認", "--character-preview", "IMAGE", "--character-preview-scope", "ALL"]
    ) == 0

    out = capsys.readouterr().out
    assert "CHARACTER_PREVIEW=IMAGE, SCOPE=ALL" in out

    from character_preview import load_character_preview

    work = root / "novels" / "001_絵確認"
    settings = load_character_preview(work / "config.md")
    assert settings.mode == "IMAGE"
    assert settings.scope == "ALL"


def test_new_onboard_off_with_scope_is_rejected(
    tmp_path: Path, monkeypatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path
    (root / "novels").mkdir()
    monkeypatch.setattr(novel_onboard, "repo_root", lambda: root)
    rc = novel_onboard.main(
        ["矛盾作品", "--character-preview", "OFF", "--character-preview-scope", "ALL", "--dry-run"]
    )
    assert rc == 2
    assert "CHARACTER_PREVIEW" in capsys.readouterr().err
    assert not (root / "novels" / "001_矛盾作品").exists()

    rc2 = novel_onboard.main(["矛盾作品2", "--character-preview-scope", "MAIN", "--dry-run"])
    assert rc2 == 2
    assert "CHARACTER_PREVIEW" in capsys.readouterr().err


def test_existing_onboard_does_not_turn_missing_flags_on(tmp_path: Path, monkeypatch) -> None:
    root = tmp_path
    novels = root / "novels"
    novels.mkdir()
    work = novels / "001_既存"
    work.mkdir()
    monkeypatch.setattr(novel_onboard, "repo_root", lambda: root)
    monkeypatch.setattr(novel_onboard, "bootstrap_novel", lambda novel_dir, _root: [])
    monkeypatch.setattr(
        novel_onboard,
        "determine_next_step",
        lambda _work: ("Plan Mode", "次へ"),
    )

    assert novel_onboard.main([str(work)]) == 0

    assert not (work / "config.md").exists()
    assert not (work / "_metron").exists() and not (work / "_work" / "metron").exists()
    assert not (work / "chronos").exists()
