#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from novel_project_check import check_novel_project  # noqa: E402
from novel_project_check import main  # noqa: E402

_REQUIRED_FILES = (
    "proposal.md",
    "design_specification.md",
    "config.md",
    "character.md",
    "world.md",
    "_meta.md",
)

_MIN_BYTES = 48
_DUMMY_CONTENT = "x" * _MIN_BYTES

_VALID_CHARACTER_MD = """# 登場人物

## テスト太郎（てすと たろう）
- **名前**: テスト太郎
- **身長**: 約170cm
- **外見**: 黒髪で普通の体格の青年。目は茶色で穏やかな印象を与える。
- **外見の個性**:
  - 黒髪と茶色の瞳で、穏やかな第一印象を与える
  - 慎重な態度と、観察する前に一度目を細める癖
  - 古い町並みに馴染む、地味めの服装の好み
- **性格**: 慎重で観察力があり、信頼した相手には少し冗談を見せる。
- **一人称**: 僕
- **口調**: 丁寧で落ち着いた話し方。「そうかも」「確かめたい」がよく出る。
- **目標**: 町の古い噂の正体を確かめたい。
"""


def _make_valid_project(tmp_path: Path) -> Path:
    """_meta.yaml なしで readiness check が通る最小作品フォルダを作る。"""
    work = tmp_path / "001_test_novel"
    work.mkdir()
    # config.md は novel_code_allocate.verify_work_dir に通るよう novel_ID を入れる
    (work / "config.md").write_text(
        "novel_ID: 001\n" + _DUMMY_CONTENT, encoding="utf-8"
    )
    for name in _REQUIRED_FILES:
        if name == "config.md":
            continue
        content = _VALID_CHARACTER_MD if name == "character.md" else _DUMMY_CONTENT
        (work / name).write_text(content, encoding="utf-8")
    (work / "_novel_text").mkdir()
    (work / "_reader").mkdir()
    return work


def test_meta_yaml_absent_does_not_fail_default_check(tmp_path: Path) -> None:
    """_meta.yaml がなくても通常 readiness check は _meta.yaml 理由では落ちない。"""
    work = _make_valid_project(tmp_path)
    assert not (work / "_meta.yaml").exists()

    result = check_novel_project(
        work,
        min_file_bytes=_MIN_BYTES,
        require_tag_md=False,
        require_manga_dir=False,
        require_meta_yaml=False,
    )
    meta_yaml_issues = [i for i in result["issues"] if "_meta.yaml" in i]
    assert meta_yaml_issues == [], f"_meta.yaml 由来のエラーが出ている: {meta_yaml_issues}"
    assert result["optional"]["meta_yaml_exists"] is False


def test_inspection_layers_read_flags_and_warn_only_for_missing_enabled_dirs(
    tmp_path: Path,
) -> None:
    work = _make_valid_project(tmp_path)
    (work / "config.md").write_text(
        "# config.md\n\n"
        "## 基本情報\n\n"
        "| 項目 | 内容 |\n"
        "|------|------|\n"
        "| novel_ID | 001 |\n"
        "| METRON | ON |\n"
        "| CHRONOS | ON |\n",
        encoding="utf-8",
    )
    (work / "chronos").mkdir()

    result = check_novel_project(
        work,
        min_file_bytes=_MIN_BYTES,
        require_tag_md=False,
        require_manga_dir=False,
        require_character_structure=False,
        check_inspection_layers=True,
    )

    inspection = result["optional"]["inspection_layers"]
    assert inspection["ok"] is True
    assert inspection["flags"]["METRON"] == "ON"
    assert inspection["flags"]["CHRONOS"] == "ON"
    assert inspection["flags"]["AUDIT_LOG"] == "ON"
    assert len(result["warnings"]) == 1
    assert "_metron/" in result["warnings"][0]
    assert result["ok"] is True  # WARN のみでは readiness check を失敗させない


@pytest.mark.parametrize(
    "rows",
    [
        "| METRON | OFF |\n| CHRONOS | ON |\n",
        "| CHRONOS | ON |\n",
    ],
)
def test_inspection_layer_unlinked_flags_are_a_config_error(
    tmp_path: Path, rows: str
) -> None:
    work = _make_valid_project(tmp_path)
    (work / "config.md").write_text(
        "# config.md\n\n## 基本情報\n\n"
        "| 項目 | 内容 |\n|------|------|\n"
        f"| novel_ID | 001 |\n{rows}",
        encoding="utf-8",
    )

    result = check_novel_project(
        work,
        min_file_bytes=_MIN_BYTES,
        require_tag_md=False,
        require_manga_dir=False,
        require_character_structure=False,
        check_inspection_layers=True,
    )

    inspection = result["optional"]["inspection_layers"]
    assert inspection["ok"] is False
    assert "CHRONOS ON requires METRON ON" in inspection["error"]
    assert any("検査レイヤ設定" in issue for issue in result["issues"])


def test_inspection_layer_metron_only_is_accepted(tmp_path: Path) -> None:
    """CHRONOS は休止中。METRON だけ ON は設定エラーにしない。"""
    work = _make_valid_project(tmp_path)
    (work / "config.md").write_text(
        "# config.md\n\n## 基本情報\n\n"
        "| 項目 | 内容 |\n|------|------|\n"
        "| novel_ID | 001 |\n| METRON | ON |\n| CHRONOS | OFF |\n",
        encoding="utf-8",
    )
    (work / "_work" / "metron").mkdir(parents=True)

    result = check_novel_project(
        work,
        min_file_bytes=_MIN_BYTES,
        require_tag_md=False,
        require_manga_dir=False,
        require_character_structure=False,
        check_inspection_layers=True,
    )

    inspection = result["optional"]["inspection_layers"]
    assert inspection.get("error") is None
    assert not any("検査レイヤ設定" in issue for issue in result["issues"])


def test_inspection_layer_single_off_row_stays_linked(tmp_path: Path) -> None:
    work = _make_valid_project(tmp_path)
    (work / "config.md").write_text(
        "# config.md\n\n## 基本情報\n\n"
        "| 項目 | 内容 |\n|------|------|\n"
        "| novel_ID | 001 |\n| METRON | OFF |\n",
        encoding="utf-8",
    )

    result = check_novel_project(
        work,
        min_file_bytes=_MIN_BYTES,
        require_tag_md=False,
        require_manga_dir=False,
        require_character_structure=False,
        check_inspection_layers=True,
    )

    assert result["optional"]["inspection_layers"]["ok"] is True


def test_inspection_layer_config_error_is_an_issue(tmp_path: Path) -> None:
    work = _make_valid_project(tmp_path)
    (work / "config.md").write_text(
        "# config.md\n\n"
        "## 基本情報\n\n"
        "| 項目 | 内容 |\n"
        "|------|------|\n"
        "| novel_ID | 001 |\n"
        "| METRON | yes |\n",
        encoding="utf-8",
    )

    result = check_novel_project(
        work,
        min_file_bytes=_MIN_BYTES,
        require_tag_md=False,
        require_manga_dir=False,
        require_character_structure=False,
        check_inspection_layers=True,
    )

    inspection = result["optional"]["inspection_layers"]
    assert inspection["ok"] is False
    assert any("検査レイヤ設定" in issue for issue in result["issues"])


def test_inspection_layer_warning_exit_code_is_zero(tmp_path: Path) -> None:
    work = _make_valid_project(tmp_path)
    (work / "config.md").write_text(
        "# config.md\n\n## 基本情報\n\n"
        "| 項目 | 内容 |\n|------|------|\n"
        "| novel_ID | 001 |\n| METRON | ON |\n| CHRONOS | ON |\n",
        encoding="utf-8",
    )

    assert main([str(work), "--no-character-structure", "--check-inspection-layers"]) == 0


def test_inspection_layers_warn_for_empty_metron_and_unmeasured_chapter(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    work = _make_valid_project(tmp_path)
    (work / "config.md").write_text(
        "# config.md\n\n## 基本情報\n\n"
        "| 項目 | 内容 |\n|------|------|\n"
        "| novel_ID | 001 |\n| METRON | ON |\n| CHRONOS | ON |\n",
        encoding="utf-8",
    )
    (work / "_novel_text" / "novel_text01.md").write_text(
        "# 第一章\n\n本文があります。\n", encoding="utf-8"
    )
    (work / "_metron").mkdir()

    result = check_novel_project(
        work,
        min_file_bytes=_MIN_BYTES,
        require_tag_md=False,
        require_manga_dir=False,
        require_character_structure=False,
        check_inspection_layers=True,
    )

    inspection = result["optional"]["inspection_layers"]
    assert result["ok"] is True
    assert any("_metron/ が空です" in warning for warning in result["warnings"])
    rows = inspection["unmeasured_chapters"]
    assert len(rows) == 1
    assert rows[0]["chapter"] == 1
    assert rows[0]["text_path"].endswith("_novel_text\\novel_text01.md") or rows[0][
        "text_path"
    ].endswith("_novel_text/novel_text01.md")
    assert rows[0]["missing"] == ["contract.yaml", "beats.yaml", "run"]
    assert any("contract.yaml" in warning for warning in result["warnings"])
    assert any("最初の未計測章で停止" in warning for warning in result["warnings"])
    assert any("単一章の依頼でも" in warning for warning in result["warnings"])
    assert any("次章遷移のゲート" in warning for warning in result["warnings"])
    assert main([str(work), "--no-character-structure", "--check-inspection-layers"]) == 0
    output = capsys.readouterr().out
    assert "未計測 第1章" in output
    assert "contract.yaml, beats.yaml, run" in output
    assert "最初の未計測章で停止" in output
    assert "_novel_text へ直接追記しないでください" in output


def test_inspection_layers_do_not_mark_chapter_with_contract_beats_and_run(
    tmp_path: Path,
) -> None:
    work = _make_valid_project(tmp_path)
    (work / "config.md").write_text(
        "# config.md\n\n## 基本情報\n\n"
        "| 項目 | 内容 |\n|------|------|\n"
        "| novel_ID | 001 |\n| METRON | ON |\n| CHRONOS | ON |\n",
        encoding="utf-8",
    )
    (work / "_novel_text" / "novel_text01.md").write_text(
        "# 第一章\n\n本文があります。\n", encoding="utf-8"
    )
    _measure(work, 1, "_novel_text/novel_text01.md")
    (work / "chronos").mkdir()

    result = check_novel_project(
        work,
        min_file_bytes=_MIN_BYTES,
        require_tag_md=False,
        require_manga_dir=False,
        require_character_structure=False,
        check_inspection_layers=True,
    )

    inspection = result["optional"]["inspection_layers"]
    assert inspection["unmeasured_chapters"] == []
    assert result["warnings"] == []


def test_inspection_layer_config_error_exit_code_is_one(tmp_path: Path) -> None:
    work = _make_valid_project(tmp_path)
    (work / "config.md").write_text(
        "# config.md\n\n## 基本情報\n\n"
        "| 項目 | 内容 |\n|------|------|\n"
        "| novel_ID | 001 |\n| CHRONOS | maybe |\n",
        encoding="utf-8",
    )

    assert main([str(work), "--no-character-structure", "--check-inspection-layers"]) == 1

def test_require_meta_yaml_fails_when_absent(tmp_path: Path) -> None:
    """--require-meta-yaml 指定時、_meta.yaml がなければ NG になる。"""
    work = _make_valid_project(tmp_path)

    result = check_novel_project(
        work,
        min_file_bytes=_MIN_BYTES,
        require_tag_md=False,
        require_manga_dir=False,
        require_meta_yaml=True,
    )
    assert result["ok"] is False
    assert any("_meta.yaml" in i for i in result["issues"])


def test_require_meta_yaml_passes_when_present(tmp_path: Path) -> None:
    """--require-meta-yaml 指定時、_meta.yaml があれば OK になる。"""
    work = _make_valid_project(tmp_path)
    (work / "_meta.yaml").write_text(_DUMMY_CONTENT, encoding="utf-8")

    result = check_novel_project(
        work,
        min_file_bytes=_MIN_BYTES,
        require_tag_md=False,
        require_manga_dir=False,
        require_meta_yaml=True,
    )
    meta_yaml_issues = [i for i in result["issues"] if "_meta.yaml" in i]
    assert meta_yaml_issues == [], f"_meta.yaml 由来のエラーが残っている: {meta_yaml_issues}"
    assert result["optional"]["meta_yaml_exists"] is True


def test_bootstrap_new_project_uses_inspection_defaults(tmp_path: Path) -> None:
    """未作成フォルダの --bootstrap は、省略時に METRON 未応答・既定 ON、CHRONOS 休止中・既定 OFF を記録する。"""
    work = tmp_path / "123_新規"

    assert main([str(work), "--bootstrap", "--no-character-structure"]) == 1

    config = (work / "config.md").read_text(encoding="utf-8")
    assert "METRON=未応答・既定 ON" in config
    assert "CHRONOS=休止中・既定 OFF" in config
    assert "| METRON | ON |" in config
    assert "| CHRONOS | OFF |" in config
    assert (work / "_work" / "metron").is_dir()
    assert not (work / "chronos").exists()


def test_bootstrap_new_project_accepts_explicit_inspection_off(tmp_path: Path) -> None:
    work = tmp_path / "124_停止"

    assert (
        main(
            [
                str(work),
                "--bootstrap",
                "--no-character-structure",
                "--metron",
                "OFF",
                "--chronos",
                "OFF",
            ]
        )
        == 1
    )

    config = (work / "config.md").read_text(encoding="utf-8")
    assert "METRON=ユーザー明示 OFF" in config
    assert not (work / "_metron").exists() and not (work / "_work" / "metron").exists()
    assert not (work / "chronos").exists()


def test_bootstrap_rejects_unlinked_inspection_flags(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    work = tmp_path / "125_片側"

    assert (
        main(
            [
                str(work),
                "--bootstrap",
                "--no-character-structure",
                "--metron",
                "OFF",
                "--chronos",
                "ON",
            ]
        )
        == 2
    )

    assert "METRON も ON" in capsys.readouterr().err
    assert not work.exists()


def test_require_illustration_plan_fails_without_chapter_plan(tmp_path: Path) -> None:
    work = _make_valid_project(tmp_path)
    result = check_novel_project(
        work,
        min_file_bytes=_MIN_BYTES,
        require_tag_md=False,
        require_manga_dir=False,
        require_illustration_plan=True,
    )
    assert result["ok"] is False
    assert any("chapter_plan.md" in i for i in result["issues"])


def _illustration_plan_issues(issues: list[str]) -> list[str]:
    return [i for i in issues if "illustrations/plans/" in i]


def test_require_illustration_plan_passes_with_chapter_plan(tmp_path: Path) -> None:
    work = _make_valid_project(tmp_path)
    plans = work / "illustrations" / "plans"
    plans.mkdir(parents=True)
    (plans / "chapter_plan.md").write_text(_DUMMY_CONTENT, encoding="utf-8")

    result = check_novel_project(
        work,
        min_file_bytes=_MIN_BYTES,
        require_tag_md=False,
        require_manga_dir=False,
        require_illustration_plan=True,
    )
    assert _illustration_plan_issues(result["issues"]) == []
    assert result["optional"]["illustration_plan"]["chapter_plan_ok"] is True


def test_require_illustration_plan_requires_cover_when_illustration_00_yaml(tmp_path: Path) -> None:
    work = _make_valid_project(tmp_path)
    plans = work / "illustrations" / "plans"
    pages = work / "illustrations" / "pages"
    plans.mkdir(parents=True)
    pages.mkdir(parents=True)
    (plans / "chapter_plan.md").write_text(_DUMMY_CONTENT, encoding="utf-8")
    (pages / "illustration_00_p01.yaml").write_text("meta:\n  intent: illustration\n", encoding="utf-8")

    result = check_novel_project(
        work,
        min_file_bytes=_MIN_BYTES,
        require_tag_md=False,
        require_manga_dir=False,
        require_illustration_plan=True,
    )
    assert result["ok"] is False
    assert any("cover_plan.md" in i for i in result["issues"])

    (plans / "cover_plan.md").write_text(_DUMMY_CONTENT, encoding="utf-8")
    result2 = check_novel_project(
        work,
        min_file_bytes=_MIN_BYTES,
        require_tag_md=False,
        require_manga_dir=False,
        require_illustration_plan=True,
    )
    assert _illustration_plan_issues(result2["issues"]) == []
    assert result2["optional"]["illustration_plan"]["cover_plan_ok"] is True


def test_character_structure_checked_by_default(tmp_path: Path) -> None:
    """既定では character.md 構造 lint が走り、不正な character.md では NG。"""
    work = _make_valid_project(tmp_path)
    (work / "character.md").write_text(_DUMMY_CONTENT, encoding="utf-8")

    result = check_novel_project(
        work,
        min_file_bytes=_MIN_BYTES,
        require_tag_md=False,
        require_manga_dir=False,
    )
    ch = result["optional"].get("character_structure") or {}
    assert ch != {}
    assert ch.get("profile") == "plan"
    assert result["ok"] is False
    assert any("character.md" in i for i in result["issues"])


def test_no_character_structure_skips_lint(tmp_path: Path) -> None:
    """require_character_structure=False で構造 lint をスキップできる。"""
    work = _make_valid_project(tmp_path)
    (work / "character.md").write_text(_DUMMY_CONTENT, encoding="utf-8")

    result = check_novel_project(
        work,
        min_file_bytes=_MIN_BYTES,
        require_tag_md=False,
        require_manga_dir=False,
        require_character_structure=False,
    )
    assert "character_structure" not in result["optional"]
    char_issues = [i for i in result["issues"] if "character.md" in i and "構造" in i]
    assert char_issues == []


def _write_design_schedule(work: Path, schedule_lines: str) -> None:
    """design_specification.md に汎用的な執筆スケジュール節を書き込む。"""
    (work / "design_specification.md").write_text(
        "# 設計書\n\n## 執筆スケジュール\n" + schedule_lines + "\n",
        encoding="utf-8",
    )


def _write_chapter(work: Path, filename: str) -> None:
    (work / "_novel_text" / filename).write_text(_DUMMY_CONTENT, encoding="utf-8")


def test_story_sync_warns_when_chapter_written_but_schedule_not_started(tmp_path: Path) -> None:
    """本文があるのにスケジュールが未着手なら WARNING（既定では NG にしない）。"""
    work = _make_valid_project(tmp_path)
    _write_design_schedule(work, "- 第1章：完了\n- 第2章：未着手")
    _write_chapter(work, "novel_text01.md")
    _write_chapter(work, "novel_text02.md")

    result = check_novel_project(
        work,
        min_file_bytes=_MIN_BYTES,
        require_tag_md=False,
        require_manga_dir=False,
        require_character_structure=False,
        check_story_sync=True,
    )
    # WARNING は issues（NG）に入れない
    assert not any("本文・設計書同期" in i for i in result["issues"])
    warns = result["warnings"]
    assert any("第2章" in w and "未着手" in w for w in warns)
    assert not any("第1章" in w for w in warns)
    assert result["optional"]["story_sync"]["ok"] is False


def test_story_sync_warns_when_chapter_written_but_schedule_unwritten(tmp_path: Path) -> None:
    """本文があるのにスケジュールが未執筆でも WARNING（未着手と同じ扱い）。"""
    work = _make_valid_project(tmp_path)
    _write_design_schedule(work, "- 第1章：完了\n- 第2章：未執筆")
    _write_chapter(work, "novel_text01.md")
    _write_chapter(work, "novel_text02.md")

    result = check_novel_project(
        work,
        min_file_bytes=_MIN_BYTES,
        require_tag_md=False,
        require_manga_dir=False,
        require_character_structure=False,
        check_story_sync=True,
    )
    assert not any("本文・設計書同期" in i for i in result["issues"])
    warns = result["warnings"]
    assert any("第2章" in w and "未執筆" in w for w in warns)
    assert not any("第1章" in w for w in warns)
    assert result["optional"]["story_sync"]["ok"] is False


def test_story_sync_strict_marks_ng(tmp_path: Path) -> None:
    """--strict-story-sync 相当では食い違いを NG（失敗）扱いにする。"""
    work = _make_valid_project(tmp_path)
    _write_design_schedule(work, "- 第1章：未着手")
    _write_chapter(work, "novel_text01.md")

    result = check_novel_project(
        work,
        min_file_bytes=_MIN_BYTES,
        require_tag_md=False,
        require_manga_dir=False,
        require_character_structure=False,
        check_story_sync=True,
        strict_story_sync=True,
    )
    assert result["ok"] is False
    assert any("本文・設計書同期" in i for i in result["issues"])


def test_story_sync_warns_when_split_files_missing_in_design(tmp_path: Path) -> None:
    """前後半（項）ファイルがあるのに設計書に分割記載がなければ WARNING。"""
    work = _make_valid_project(tmp_path)
    _write_design_schedule(work, "- 第1章：完了")
    _write_chapter(work, "novel_text01_1.md")
    _write_chapter(work, "novel_text01_2.md")

    result = check_novel_project(
        work,
        min_file_bytes=_MIN_BYTES,
        require_tag_md=False,
        require_manga_dir=False,
        require_character_structure=False,
        check_story_sync=True,
    )
    assert any("分割" in w for w in result["warnings"])


def test_story_sync_no_warning_when_synced(tmp_path: Path) -> None:
    """スケジュールが本文の実在状況と整合していれば WARNING は出ない。"""
    work = _make_valid_project(tmp_path)
    _write_design_schedule(work, "- 第1章（前半・後半に分割）：完了")
    _write_chapter(work, "novel_text01_1.md")
    _write_chapter(work, "novel_text01_2.md")

    result = check_novel_project(
        work,
        min_file_bytes=_MIN_BYTES,
        require_tag_md=False,
        require_manga_dir=False,
        require_character_structure=False,
        check_story_sync=True,
    )
    sync = result["optional"]["story_sync"]
    assert sync["ok"] is True
    assert sync["warnings"] == []


def test_story_sync_skipped_when_no_text_files(tmp_path: Path) -> None:
    """本文ファイルが無ければ同期チェックはスキップ扱い（WARNING なし）。"""
    work = _make_valid_project(tmp_path)
    _write_design_schedule(work, "- 第1章：未着手")

    result = check_novel_project(
        work,
        min_file_bytes=_MIN_BYTES,
        require_tag_md=False,
        require_manga_dir=False,
        require_character_structure=False,
        check_story_sync=True,
    )
    assert result["warnings"] == []
    assert result["optional"]["story_sync"]["ok"] is True


def _measure(work: Path, chapter: int, text_rel: str, *, text: str | None = None) -> None:
    """章の契約・Beat と、report.json に今の本文ハッシュを持つ run を置く。"""
    import json

    from writing_bridge.hashes import text_sha256

    scene = work / "_metron" / f"ch{chapter:02d}-001"
    scene.mkdir(parents=True, exist_ok=True)
    (scene / "contract.yaml").write_text("scene: {}\n", encoding="utf-8")
    (scene / "beats.yaml").write_text("beats: []\n", encoding="utf-8")
    run = work / "_writing" / f"ch{chapter:02d}-001" / "run-0001"
    run.mkdir(parents=True, exist_ok=True)
    body = text if text is not None else (work / text_rel).read_text(encoding="utf-8")
    (run / "request.yaml").write_text(f"target:\n  text_path: {text_rel}\n", encoding="utf-8")
    (run / "report.json").write_text(
        json.dumps({"target_text_sha256": text_sha256(body)}), encoding="utf-8"
    )


def _on_config(work: Path, extra: str = "") -> None:
    (work / "config.md").write_text(
        "# config.md\n\n## 基本情報\n\n"
        "| 項目 | 内容 |\n|------|------|\n"
        "| novel_ID | 001 |\n| METRON | ON |\n| CHRONOS | ON |\n" + extra,
        encoding="utf-8",
    )
    (work / "_metron").mkdir(exist_ok=True)
    (work / "chronos").mkdir(exist_ok=True)


def _inspect(work: Path) -> dict:
    return check_novel_project(
        work,
        min_file_bytes=_MIN_BYTES,
        require_tag_md=False,
        require_manga_dir=False,
        require_character_structure=False,
        check_inspection_layers=True,
    )["optional"]["inspection_layers"]


def test_inspection_layers_mark_chapter_stale_after_text_edit(tmp_path: Path) -> None:
    work = _make_valid_project(tmp_path)
    _on_config(work)
    text = work / "_novel_text" / "novel_text01.md"
    text.write_text("# 第一章\n\n計測した本文。\n", encoding="utf-8")
    _measure(work, 1, "_novel_text/novel_text01.md")
    assert _inspect(work)["unmeasured_chapters"] == []

    text.write_text("# 第一章\n\n清書で直した本文。\n", encoding="utf-8")
    rows = _inspect(work)["unmeasured_chapters"]
    assert [row["chapter"] for row in rows] == [1]
    assert rows[0]["missing"] == ["最新本文の計測"]
    assert rows[0]["stale"] is True


def test_inspection_layers_ignore_line_endings(tmp_path: Path) -> None:
    work = _make_valid_project(tmp_path)
    _on_config(work)
    text = work / "_novel_text" / "novel_text01.md"
    text.write_bytes("# 第一章\r\n\r\n本文。\r\n".encode("utf-8"))
    _measure(work, 1, "_novel_text/novel_text01.md", text="# 第一章\n\n本文。\n")
    assert _inspect(work)["unmeasured_chapters"] == []


def test_inspection_layers_check_every_section_file(tmp_path: Path) -> None:
    work = _make_valid_project(tmp_path)
    _on_config(work)
    (work / "_novel_text" / "novel_text01_1.md").write_text("前半。\n", encoding="utf-8")
    (work / "_novel_text" / "novel_text01_2.md").write_text("後半。\n", encoding="utf-8")
    _measure(work, 1, "_novel_text/novel_text01_1.md")
    rows = _inspect(work)["unmeasured_chapters"]
    assert rows and rows[0]["stale_files"] == ["novel_text01_2.md"]


def test_metron_from_excludes_draft_chapters(tmp_path: Path) -> None:
    work = _make_valid_project(tmp_path)
    _on_config(work, "| METRON_FROM | 3 |\n")
    for chapter in (1, 2, 3):
        (work / "_novel_text" / f"novel_text{chapter:02d}.md").write_text(
            f"第{chapter}章。\n", encoding="utf-8"
        )
    inspection = _inspect(work)
    assert inspection["excluded_chapters"] == [1, 2]
    assert [row["chapter"] for row in inspection["unmeasured_chapters"]] == [3]
    assert inspection["flags"]["METRON_FROM"] == 3


def test_metron_from_rejects_invalid_value(tmp_path: Path) -> None:
    work = _make_valid_project(tmp_path)
    _on_config(work, "| METRON_FROM | 第3章 |\n")
    inspection = _inspect(work)
    assert inspection["ok"] is False
    assert "METRON_FROM" in inspection["error"]


def test_bootstrap_new_project_accepts_explicit_inspection_on(tmp_path: Path) -> None:
    work = tmp_path / "125_検査"

    assert (
        main([str(work), "--bootstrap", "--no-character-structure", "--metron", "ON", "--chronos", "ON"])
        == 1
    )

    config = (work / "config.md").read_text(encoding="utf-8")
    assert "ユーザー明示 ON" in config
    assert "| METRON | ON |" in config
    assert (work / "_work" / "metron").is_dir()
    assert (work / "chronos").is_dir()


def _write_off_config(work: Path) -> None:
    (work / "config.md").write_text(
        "# config.md\n\n## 基本情報\n\n"
        "| 項目 | 内容 |\n|------|------|\n| novel_ID | 001 |\n",
        encoding="utf-8",
    )


def test_next_steps_without_text_suggests_first_draft(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    work = _make_valid_project(tmp_path)
    _write_off_config(work)

    assert main([str(work), "--no-character-structure"]) == 0
    output = capsys.readouterr().out
    assert "novel_text01.md（または novel_text01_1.md）の初稿執筆" in output


def test_next_steps_with_text_suggests_next_chapter(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    work = _make_valid_project(tmp_path)
    _write_off_config(work)
    for chapter in (1, 2):
        (work / "_novel_text" / f"novel_text0{chapter}.md").write_text(
            f"# 第{chapter}章\n\n本文があります。\n", encoding="utf-8"
        )

    assert main([str(work), "--no-character-structure"]) == 0
    output = capsys.readouterr().out
    assert "初稿執筆" not in output
    assert "第3章（novel_text03.md）の執筆" in output


def test_next_steps_with_unmeasured_chapter_suggests_measurement(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    work = _make_valid_project(tmp_path)
    (work / "config.md").write_text(
        "# config.md\n\n## 基本情報\n\n"
        "| 項目 | 内容 |\n|------|------|\n"
        "| novel_ID | 001 |\n| METRON | ON |\n| CHRONOS | ON |\n",
        encoding="utf-8",
    )
    (work / "_novel_text" / "novel_text01.md").write_text(
        "# 第1章\n\n本文があります。\n", encoding="utf-8"
    )

    assert (
        main([str(work), "--no-character-structure", "--check-inspection-layers"])
        == 0
    )
    output = capsys.readouterr().out
    assert "初稿執筆" not in output
    assert "第1章（未計測）の後追い計測" in output
