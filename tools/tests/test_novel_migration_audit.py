#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import novel_migration_audit as nma  # noqa: E402

_DUMMY = "x" * 48


def _work(tmp_path: Path, name: str = "001_test") -> Path:
    novels = tmp_path / "novels"
    novels.mkdir(exist_ok=True)
    work = novels / name
    work.mkdir()
    (work / "config.md").write_text(
        "## 基本情報\n\n| 項目 | 内容 |\n|------|------|\n| novel_ID | 001 |\n",
        encoding="utf-8",
    )
    (work / "proposal.md").write_text(
        "# 企画書\n\nターゲット層: 一般\n## あらすじ\n" + _DUMMY + "\n## 作品の魅力\n読みどころ\n",
        encoding="utf-8",
    )
    (work / "design_specification.md").write_text("# 設計書\n\n## 執筆スケジュール\n- 第1章：完了\n", encoding="utf-8")
    (work / "character.md").write_text(
        "# 登場人物プロフィール\n\n## 試験 太郎（しけん たろう）\n- **名前**: 試験 太郎\n",
        encoding="utf-8",
    )
    (work / "world.md").write_text("# 世界観\n\n## 用語\n\n（なし）\n", encoding="utf-8")
    (work / "_meta.md").write_text(
        "# I. 内部メタ情報\n\n## 1. 執筆フェーズ・ステータス\n- x\n\n"
        "## 3.5 Plan Mode Gate B 記録\n- **創作技法契約**:\n  - **selected**:\n    - relative_id: naming.md\n"
        "      - standard_path: _how_to.example/naming.md\n      - working_path: なし\n"
        "      - effective_path: _how_to.example/naming.md\n\n"
        "## 3.7 見せ方軸\n- プリセット: なし\n\n## 3.8 表現ミックス\n- 状態: OFF\n",
        encoding="utf-8",
    )
    (work / "_novel_text").mkdir()
    (work / "_reader").mkdir()
    return work


def _findings(payload: dict, finding_id: str) -> list[dict]:
    return [item for item in payload["findings"] if item["id"] == finding_id]


def _selected_meta(*relative_ids: str) -> str:
    leaves: list[str] = []
    for rid in relative_ids:
        leaves.append(
            f"    - relative_id: {rid}\n"
            f"      - standard_path: _how_to.example/{rid}\n"
            f"      - working_path: なし\n"
            f"      - effective_path: _how_to.example/{rid}\n"
        )
    return (
        "# I. 内部メタ情報\n\n## 1. 執筆フェーズ・ステータス\n- x\n\n"
        "## 3.5 Plan Mode Gate B 記録\n- **創作技法契約**:\n  - **selected**:\n"
        + "".join(leaves)
        + "## 3.7 見せ方軸\n- プリセット: なし\n\n## 3.8 表現ミックス\n- 状態: OFF\n"
    )


def _therapy_design(
    *,
    depth_ch2: bool = True,
    extra_ch1: bool = True,
    ch1_depth: str = "深度Lv.0",
) -> str:
    ch2_depth = "**深度**: 深度Lv.2\n**越え方**: 越え方①\n" if depth_ch2 else "**視点**: 太郎\n"
    extra = (
        "**治療欲**: なし\n**治療器**: なし\n**体位**: なし\n**ZENGI**: なし\n" if extra_ch1 else ""
    )
    return (
        "# 設計書\n\n## 3. 章構成\n\n"
        f"### 第1章 はじまり\n**深度**: {ch1_depth}\n**越え方**: 越え方①\n"
        f"{extra}**分量目安**：4000字\n**状態変化**: 変わる\n\n"
        f"### 第2章 つづき\n{ch2_depth}**分量目安**：4000字\n**状態変化**: 変わる\n"
        "**治療欲**: なし\n**治療器**: なし\n**体位**: なし\n**ZENGI**: なし\n"
    )


def test_inspect_schedule_table_is_unreadable_not_missing() -> None:
    design = (
        "# 設計書\n\n## 6. 執筆スケジュール\n\n"
        "| 章 | 状態 |\n|---|---|\n| 第1章 | 清書済 |\n| 第2章 | 清書済 |\n"
    )
    result = nma.inspect_schedule(design, [1, 2])
    assert result["kind"] == "table"
    ids = [item.id for item in result["findings"]]
    assert "schedule_unreadable" in ids
    assert "schedule_missing_entry" not in ids


def test_inspect_schedule_missing_entry_on_list() -> None:
    design = "# 設計書\n\n## 執筆スケジュール\n- 第1章：完了\n"
    result = nma.inspect_schedule(design, [1, 2])
    assert result["kind"] == "list"
    missing = [item for item in result["findings"] if item.id == "schedule_missing_entry"]
    assert any("第2章" in item.message for item in missing)
    assert not any("第1章" in item.message and item.id == "schedule_missing_entry" for item in result["findings"])


def test_inspect_schedule_no_done_token_is_confirm() -> None:
    design = "# 設計書\n\n## 執筆スケジュール\n- 第1章：次回着手候補\n- 第2章：約3,000字\n"
    result = nma.inspect_schedule(design, [1, 2])
    rows = [item for item in result["findings"] if item.id == "schedule_no_done"]
    assert len(rows) == 1
    assert "第1章" in rows[0].message and "第2章" in rows[0].message
    assert not any(item.id == "schedule_not_started" for item in result["findings"])


def test_inspect_schedule_incomplete_is_not_done() -> None:
    design = (
        "# 設計書\n\n## 執筆スケジュール\n- 第1章：未完了\n- 第2章：初稿待ち\n"
        "- 第3章：執筆済み\n- 第4章：未初稿\n- 第5章：初稿前\n"
    )
    result = nma.inspect_schedule(design, [1, 2, 3, 4, 5])
    kinds = {item.id for item in result["findings"]}
    assert "schedule_not_started" in kinds
    assert any("未完了" in item.message or "初稿待ち" in item.message for item in result["findings"])
    assert any("未初稿" in item.message for item in result["findings"])
    assert any("初稿前" in item.message for item in result["findings"])
    assert not any(item.id == "schedule_no_done" for item in result["findings"])
    assert nma.classify_status("執筆済み") == "done"
    assert nma.classify_status("未初稿") == "not_started"
    assert nma.classify_status("初稿前") == "not_started"


def test_inspect_schedule_keeps_subheadings() -> None:
    design = "# 設計書\n\n## 執筆スケジュール\n### 第一部\n- 第1章：完了\n"
    result = nma.inspect_schedule(design, [1])
    assert result["kind"] == "list"
    assert result["findings"] == []


def test_inspect_schedule_unwritten_token() -> None:
    design = "# 設計書\n\n## 執筆スケジュール\n- 第1章：未執筆\n"
    result = nma.inspect_schedule(design, [1])
    assert any(item.id == "schedule_not_started" and "未執筆" in item.message for item in result["findings"])


def test_inspect_schedule_done_has_no_finding() -> None:
    design = "# 設計書\n\n## 執筆スケジュール\n- 第1章：清書済\n"
    result = nma.inspect_schedule(design, [1])
    assert result["findings"] == []


def test_audit_table_schedule_does_not_emit_missing_entry(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "design_specification.md").write_text(
        "# 設計書\n\n## 6. 執筆スケジュール\n\n| 章 | 状態 |\n|---|---|\n| 第1章 | 清書済 |\n",
        encoding="utf-8",
    )
    (work / "_novel_text" / "novel_text01.md").write_text(_DUMMY, encoding="utf-8")
    payload = nma.audit_work(work, novels_root=work.parent)
    assert payload["schedule_kind"] == "table"
    assert _findings(payload, "schedule_unreadable")
    assert not _findings(payload, "schedule_missing_entry")
    assert not any("記載がありません" in item["message"] for item in payload["findings"])


def test_audit_duplicate_trunks(tmp_path: Path) -> None:
    first = _work(tmp_path, "001_one")
    second = first.parent / "001_two"
    second.mkdir()
    (second / "config.md").write_text("| novel_ID | 001 |\n", encoding="utf-8")
    payload = nma.audit_work(first, novels_root=first.parent)
    rows = _findings(payload, "duplicate_code")
    assert rows
    assert "001_one" in rows[0]["message"] and "001_two" in rows[0]["message"]


def test_audit_config_line_form(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "config.md").write_text("novel_ID: 001\n", encoding="utf-8")
    payload = nma.audit_work(work, novels_root=work.parent)
    assert len(_findings(payload, "config_table")) == 1


def test_audit_leftover_phrase(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "world.md").write_text("# 世界観\n\n人間中心、若妖精少数\n\n## 用語\n\n（なし）\n", encoding="utf-8")
    payload = nma.audit_work(work, novels_root=work.parent)
    rows = _findings(payload, "leftover_phrase")
    assert len(rows) == 1
    assert "若妖精少数" in rows[0]["message"]


def test_audit_valid_yousei_is_not_leftover(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "world.md").write_text("# 世界観\n\n莉子は女若妖精\n\n## 用語\n\n（なし）\n", encoding="utf-8")
    payload = nma.audit_work(work, novels_root=work.parent)
    assert not _findings(payload, "leftover_phrase")


def test_audit_contract_gaps_and_decline(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "_meta.md").write_text("# I. 内部メタ情報\n\n## 1. 執筆フェーズ・ステータス\n- x\n", encoding="utf-8")
    payload = nma.audit_work(work, novels_root=work.parent)
    assert _findings(payload, "contract_selected")
    assert _findings(payload, "contract_showing")
    assert _findings(payload, "contract_mix")

    (work / "_meta.md").write_text(
        "# I. 内部メタ情報\n\n## 1. 執筆フェーズ・ステータス\n- x\n\n"
        "## 3.5 Plan Mode Gate B 記録\n- **現行化**: 契約見送り（2026-12-19）\n",
        encoding="utf-8",
    )
    declined = nma.audit_work(work, novels_root=work.parent)
    assert _findings(declined, "contract_declined")
    assert not _findings(declined, "contract_selected")
    assert not _findings(declined, "contract_showing")

    (work / "_meta.md").write_text(
        "# I. 内部メタ情報\n\n## 1. 執筆フェーズ・ステータス\n- 契約見送りのメモ\n\n"
        "## 3.5 Plan Mode Gate B 記録\n- **創作技法契約**:\n  - **selected**:\n    - relative_id: naming.md\n"
        "      - standard_path: _how_to.example/naming.md\n      - working_path: なし\n"
        "      - effective_path: _how_to.example/naming.md\n",
        encoding="utf-8",
    )
    stray = nma.audit_work(work, novels_root=work.parent)
    assert not _findings(stray, "contract_declined")
    assert _findings(stray, "contract_showing")

    (work / "_meta.md").write_text(
        "# I. 内部メタ情報\n\n## 1. 執筆フェーズ・ステータス\n- x\n\n"
        "## 3.5 Plan Mode Gate B 記録\n- **現行化**: 契約見送り（2026-12-19）\n"
        "- **創作技法契約**:\n  - **selected**:\n    - relative_id: naming.md\n"
        "      - standard_path: _how_to.example/naming.md\n      - working_path: なし\n"
        "      - effective_path: _how_to.example/naming.md\n",
        encoding="utf-8",
    )
    after = nma.audit_work(work, novels_root=work.parent)
    assert not _findings(after, "contract_declined")
    assert _findings(after, "contract_showing")


def test_audit_does_not_duplicate_missing_entry_from_story_sync(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "design_specification.md").write_text(
        "# 設計書\n\n## 執筆スケジュール\n- 第1章：完了\n",
        encoding="utf-8",
    )
    (work / "_novel_text" / "novel_text01.md").write_text(_DUMMY, encoding="utf-8")
    (work / "_novel_text" / "novel_text02.md").write_text(_DUMMY, encoding="utf-8")
    payload = nma.audit_work(work, novels_root=work.parent)
    assert len(_findings(payload, "schedule_missing_entry")) == 1
    assert not any("記載がありません" in item["message"] for item in payload["findings"])


def test_audit_design_common_chapter_fields(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "design_specification.md").write_text(
        "# 設計書\n\n## 3. 章構成\n\n### 第1章 はじまり\n**分量目安**：4000字\n**状態変化・関係変化**: 変わる\n\n"
        "### 第2章 つづき\n**視点**: 太郎\n",
        encoding="utf-8",
    )
    payload = nma.audit_work(work, novels_root=work.parent)
    volume = _findings(payload, "design_volume")
    state = _findings(payload, "design_state")
    assert volume and "第2章" in volume[0]["message"]
    assert not any("第1章" in item["message"] for item in volume)
    assert state and "第2章" in state[0]["message"]
    assert not _findings(payload, "design_outline")


def test_audit_missing_inspection_flag_rows_are_confirm(tmp_path: Path) -> None:
    work = _work(tmp_path)
    payload = nma.audit_work(work, novels_root=work.parent)
    rows = _findings(payload, "inspection_flags")
    assert len(rows) == 1
    assert rows[0]["severity"] == "confirm"
    assert "METRON" in rows[0]["message"] and "CHRONOS" in rows[0]["message"]
    assert "AUDIT_LOG" in rows[0]["message"]
    assert "書くかは確認" in rows[0]["message"]


def test_audit_explicit_off_inspection_flags_are_silent(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "config.md").write_text(
        "## 基本情報\n\n| 項目 | 内容 |\n|------|------|\n| novel_ID | 001 |\n"
        "| METRON | OFF |\n| CHRONOS | OFF |\n| AUDIT_LOG | ON |\n",
        encoding="utf-8",
    )
    payload = nma.audit_work(work, novels_root=work.parent)
    assert not _findings(payload, "inspection_flags")


def test_audit_missing_meta_yaml_is_a_gap(tmp_path: Path) -> None:
    work = _work(tmp_path)
    payload = nma.audit_work(work, novels_root=work.parent)
    rows = _findings(payload, "meta_yaml")
    assert len(rows) == 1
    assert rows[0]["severity"] == "gap"
    assert rows[0]["file"] == "_meta.yaml"
    assert "--meta-only" in rows[0]["message"]
    assert "_meta.yaml" in payload["missing_files"]


def test_audit_present_meta_yaml_is_not_a_gap(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "_meta.yaml").write_text("schema_version: 1\n", encoding="utf-8")
    payload = nma.audit_work(work, novels_root=work.parent)
    assert not _findings(payload, "meta_yaml")
    assert "_meta.yaml" not in payload["missing_files"]


def test_audit_legacy_meta_yml_is_confirm(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "_meta.yml").write_text("schema_version: 1\n", encoding="utf-8")
    payload = nma.audit_work(work, novels_root=work.parent)
    rows = _findings(payload, "meta_yaml")
    assert len(rows) == 1
    assert rows[0]["severity"] == "confirm"
    assert rows[0]["file"] == "_meta.yml"
    assert "_meta.yaml" not in payload["missing_files"]


def test_audit_missing_design_is_a_gap(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "design_specification.md").unlink()
    payload = nma.audit_work(work, novels_root=work.parent)
    rows = _findings(payload, "missing_file")
    assert any(item["file"] == "design_specification.md" for item in rows)
    assert payload["counts"]["gap"] >= 1


def test_audit_unreadable_file_is_not_missing(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "character.md").write_bytes("登場人物".encode("cp932"))
    (work / "world.md").write_bytes("世界観".encode("cp932"))
    payload = nma.audit_work(work, novels_root=work.parent)
    unread = _findings(payload, "unreadable_file")
    files = {item["file"] for item in unread}
    assert "character.md" in files and "world.md" in files
    assert not any(item["file"] == "character.md" for item in _findings(payload, "missing_file"))


def test_cli_json_exit_code(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    work = _work(tmp_path)
    (work / "_novel_text" / "novel_text01.md").write_text(_DUMMY, encoding="utf-8")
    (work / "design_specification.md").write_text(
        "# 設計書\n\n## 執筆スケジュール\n- 第1章：未執筆\n",
        encoding="utf-8",
    )
    code = nma.main([str(work), "--novels-dir", str(work.parent), "--json"])
    assert code == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["schedule_kind"] == "list"
    assert any(item["id"] == "schedule_not_started" for item in payload["findings"])


def test_audit_proposal_appeal_missing(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "proposal.md").write_text("# 企画書\n\nターゲット層: 一般\n## あらすじ\n" + _DUMMY, encoding="utf-8")
    payload = nma.audit_work(work, novels_root=work.parent)
    rows = _findings(payload, "proposal_appeal")
    assert rows
    assert "魅力" in rows[0]["message"]


@pytest.mark.parametrize(
    "heading",
    ("## 作品の3つの魅力", "## 魅力と想定読者", "**作品の3つの魅力**"),
)
def test_audit_proposal_appeal_heading_variants(tmp_path: Path, heading: str) -> None:
    work = _work(tmp_path)
    (work / "proposal.md").write_text(
        f"# 企画書\n\nターゲット層: 一般\n## あらすじ\n{_DUMMY}\n{heading}\n読みどころ\n",
        encoding="utf-8",
    )
    payload = nma.audit_work(work, novels_root=work.parent)
    assert not _findings(payload, "proposal_appeal")


def test_profile_human_drama_does_not_require_therapy(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "_meta.md").write_text(_selected_meta("genre/human_drama.md"), encoding="utf-8")
    (work / "design_specification.md").write_text(
        "# 設計書\n\n## 章構成\n\n### 第1章 はじまり\n**分量目安**: 4000字\n**状態変化**: 関係が少し動く\n\n## 執筆スケジュール\n- 第1章：未執筆\n",
        encoding="utf-8",
    )
    payload = nma.audit_work(work, novels_root=work.parent)
    assert "genre/human_drama.md" in payload["selected"]
    assert not _findings(payload, "profile_config")
    assert not _findings(payload, "profile_chapter")
    assert not _findings(payload, "profile_chapter_extra")
    assert not any("治療深度" in item["message"] for item in payload["findings"])
    assert not any("ZENGI" in item["message"] for item in payload["findings"])


def test_profile_human_drama_with_depth_triggers_therapy(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "_meta.md").write_text(_selected_meta("genre/human_drama.md"), encoding="utf-8")
    (work / "design_specification.md").write_text(_therapy_design(), encoding="utf-8")
    payload = nma.audit_work(work, novels_root=work.parent)
    assert "body_therapy" in payload["profile_report"]["active_profiles"]
    assert any("設計書に 深度 の行があるのに" in item["message"] for item in _findings(payload, "profile_config"))


def test_profile_body_therapy_optional_fields(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "_meta.md").write_text(_selected_meta("genre/body_therapy.md"), encoding="utf-8")
    (work / "design_specification.md").write_text(
        _therapy_design(depth_ch2=False, extra_ch1=False, ch1_depth="深度Lv.2"),
        encoding="utf-8",
    )
    payload = nma.audit_work(work, novels_root=work.parent)
    config_rows = _findings(payload, "profile_config")
    labels = {item["message"] for item in config_rows}
    assert any("治療深度" in row for row in labels)
    assert any("妊娠" in row for row in labels)
    assert all("公式の必須ではない" in item["message"] for item in config_rows)
    chapter = _findings(payload, "profile_chapter")
    assert any("第2章" in item["message"] and "深度" in item["message"] for item in chapter)
    assert any("第2章" in item["message"] and "越え方" in item["message"] for item in chapter)
    assert not any("第1章" in item["message"] and item["id"] == "profile_chapter" for item in payload["findings"])
    extra = _findings(payload, "profile_chapter_extra")
    assert extra and "第1章" in extra[0]["message"]
    assert "治療欲" in extra[0]["message"]
    assert extra[0]["severity"] == "confirm"


def test_profile_touchless_chapter_skips_extra(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "_meta.md").write_text(_selected_meta("genre/body_therapy.md"), encoding="utf-8")
    (work / "config.md").write_text(
        "## 基本情報\n\n| 項目 | 内容 |\n|------|------|\n| novel_ID | 001 |\n"
        "| 治療深度 | 深度Lv.0 |\n| 妊娠 | 出さない |\n",
        encoding="utf-8",
    )
    (work / "design_specification.md").write_text(
        _therapy_design(extra_ch1=False, ch1_depth="深度Lv.0（触れない。接触なし）"),
        encoding="utf-8",
    )
    payload = nma.audit_work(work, novels_root=work.parent)
    assert not _findings(payload, "profile_chapter_extra")
    assert not _findings(payload, "profile_chapter")


def test_profile_body_therapy_complete_has_no_profile_finding(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "_meta.md").write_text(
        _selected_meta("genre/human_drama.md", "genre/body_therapy.md"),
        encoding="utf-8",
    )
    (work / "config.md").write_text(
        "## 基本情報\n\n| 項目 | 内容 |\n|------|------|\n| novel_ID | 001 |\n"
        "| 治療深度 | 深度Lv.0 |\n| 妊娠 | 出さない |\n",
        encoding="utf-8",
    )
    (work / "design_specification.md").write_text(_therapy_design(), encoding="utf-8")
    payload = nma.audit_work(work, novels_root=work.parent)
    assert not _findings(payload, "profile_config")
    assert not _findings(payload, "profile_chapter")
    assert not _findings(payload, "profile_chapter_extra")


def test_profile_skipped_without_selected(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "_meta.md").write_text("# I. 内部メタ情報\n\n## 1. 執筆フェーズ・ステータス\n- x\n", encoding="utf-8")
    payload = nma.audit_work(work, novels_root=work.parent)
    assert payload["selected"] == []
    assert not _findings(payload, "profile_config")
    assert not _findings(payload, "profile_chapter")
    assert _findings(payload, "contract_selected")


def test_profile_declined_without_selected_skips_fields(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "_meta.md").write_text(
        "# I. 内部メタ情報\n\n## 1. 執筆フェーズ・ステータス\n- x\n\n"
        "## 3.5 Plan Mode Gate B 記録\n- **現行化**: 契約見送り（2026-12-19）\n",
        encoding="utf-8",
    )
    payload = nma.audit_work(work, novels_root=work.parent)
    assert not _findings(payload, "profile_config")
    assert _findings(payload, "contract_declined")


def test_contract_decline_plain_skill_line(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "_meta.md").write_text(
        "# I. 内部メタ情報\n\n## 1. 執筆フェーズ・ステータス\n- x\n\n"
        "## 3.5 Plan Mode Gate B 記録\n現行化: 契約見送り（2026-12-19）\n",
        encoding="utf-8",
    )
    payload = nma.audit_work(work, novels_root=work.parent)
    assert _findings(payload, "contract_declined")
    assert not _findings(payload, "contract_selected")


def test_profile_touch_note_is_not_touchless(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "_meta.md").write_text(_selected_meta("genre/body_therapy.md"), encoding="utf-8")
    (work / "config.md").write_text(
        "## 基本情報\n\n| 項目 | 内容 |\n|------|------|\n| novel_ID | 001 |\n"
        "| 治療深度 | 深度Lv.4 |\n| 妊娠 | 出さない |\n",
        encoding="utf-8",
    )
    (work / "design_specification.md").write_text(
        _therapy_design(extra_ch1=False, ch1_depth="深度Lv.4（玄関では触れない）"),
        encoding="utf-8",
    )
    payload = nma.audit_work(work, novels_root=work.parent)
    extra = _findings(payload, "profile_chapter_extra")
    assert extra and "第1章" in extra[0]["message"]


def test_profile_label_accepts_list_marker(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "_meta.md").write_text(_selected_meta("genre/body_therapy.md"), encoding="utf-8")
    (work / "config.md").write_text(
        "## 基本情報\n\n| 項目 | 内容 |\n|------|------|\n| novel_ID | 001 |\n"
        "| 治療深度 | 深度Lv.2 |\n| 妊娠 | 出さない |\n",
        encoding="utf-8",
    )
    (work / "design_specification.md").write_text(
        "# 設計書\n\n## 3. 章構成\n\n### 第1章 はじまり\n"
        "- **深度**: 深度Lv.2\n- **越え方**: 越え方①\n"
        "- **治療欲**: なし\n- **治療器**: なし\n- **体位**: なし\n- **ZENGI**: なし\n"
        "**分量目安**：4000字\n**状態変化**: 変わる\n",
        encoding="utf-8",
    )
    payload = nma.audit_work(work, novels_root=work.parent)
    assert not _findings(payload, "profile_chapter")
    assert not _findings(payload, "profile_chapter_extra")


def test_duplicate_chapter_headings_are_merged(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "design_specification.md").write_text(
        "# 設計書\n\n## 3. 章構成\n\n"
        "### 第1章 前半\n**分量目安**：4000字\n\n"
        "### 第1章 後半\n**状態変化**: 変わる\n",
        encoding="utf-8",
    )
    payload = nma.audit_work(work, novels_root=work.parent)
    dups = _findings(payload, "design_chapter_dup")
    assert dups and "第1章" in dups[0]["message"]
    assert not _findings(payload, "design_volume")
    assert not _findings(payload, "design_state")


def test_profile_progression_leaf_fires(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "_meta.md").write_text(
        _selected_meta("episode/mature/epsode_mature_progression.md"),
        encoding="utf-8",
    )
    (work / "design_specification.md").write_text(
        _therapy_design(depth_ch2=False, extra_ch1=False, ch1_depth="深度Lv.2"),
        encoding="utf-8",
    )
    payload = nma.audit_work(work, novels_root=work.parent)
    assert _findings(payload, "profile_config")
    assert _findings(payload, "profile_chapter")
    assert _findings(payload, "profile_chapter_extra")


def test_profile_blank_filler_is_confirm(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "_meta.md").write_text(_selected_meta("genre/body_therapy.md"), encoding="utf-8")
    (work / "config.md").write_text(
        "## 基本情報\n\n| 項目 | 内容 |\n|------|------|\n| novel_ID | 001 |\n"
        "| 治療深度 | （未記入・要確認） |\n| 妊娠 | （未記入・要確認） |\n",
        encoding="utf-8",
    )
    (work / "design_specification.md").write_text(
        "# 設計書\n\n## 3. 章構成\n\n### 第1章 はじまり\n"
        "**深度**: （未記入・要確認）\n**越え方**: （未記入・要確認）\n"
        "**治療欲**: （未記入・要確認）\n**治療器**: （未記入・要確認）\n"
        "**体位**: （未記入・要確認）\n**ZENGI**: （未記入・要確認）\n"
        "**分量目安**：4000字\n**状態変化**: 変わる\n",
        encoding="utf-8",
    )
    payload = nma.audit_work(work, novels_root=work.parent)
    assert _findings(payload, "profile_config_blank")
    assert _findings(payload, "profile_chapter_blank")
    assert not _findings(payload, "profile_config")
    assert not _findings(payload, "profile_chapter")
    assert not _findings(payload, "profile_chapter_extra")
    assert not _findings(payload, "profile_chapter_extra_blank")


def test_profile_config_ignores_prose_and_similar_row(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "_meta.md").write_text(_selected_meta("genre/body_therapy.md"), encoding="utf-8")
    (work / "config.md").write_text(
        "## 基本情報\n\n| 項目 | 内容 |\n|------|------|\n| novel_ID | 001 |\n"
        "| 治療深度上限 | 深度Lv.3 |\n\n妊娠は扱わない。\n",
        encoding="utf-8",
    )
    payload = nma.audit_work(work, novels_root=work.parent)
    labels = {item["message"] for item in _findings(payload, "profile_config")}
    assert any("治療深度" in row and "表の行が無い" in row for row in labels)
    assert any("妊娠" in row and "表の行が無い" in row for row in labels)


def test_profile_missing_depth_skips_extra(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "_meta.md").write_text(_selected_meta("genre/body_therapy.md"), encoding="utf-8")
    (work / "config.md").write_text(
        "## 基本情報\n\n| 項目 | 内容 |\n|------|------|\n| novel_ID | 001 |\n"
        "| 治療深度 | 深度Lv.3 |\n| 妊娠 | 出さない |\n",
        encoding="utf-8",
    )
    (work / "design_specification.md").write_text(
        "# 設計書\n\n## 3. 章構成\n\n### 第1章 はじまり\n**視点**: 太郎\n"
        "**分量目安**：4000字\n**状態変化**: 変わる\n",
        encoding="utf-8",
    )
    payload = nma.audit_work(work, novels_root=work.parent)
    chapter = _findings(payload, "profile_chapter")
    assert any("深度" in item["message"] for item in chapter)
    assert any("越え方" in item["message"] for item in chapter)
    assert not _findings(payload, "profile_chapter_extra")
    assert not _findings(payload, "profile_chapter_extra_blank")


def test_profile_filled_depth_blank_extra_is_confirm(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "_meta.md").write_text(_selected_meta("genre/body_therapy.md"), encoding="utf-8")
    (work / "config.md").write_text(
        "## 基本情報\n\n| 項目 | 内容 |\n|------|------|\n| novel_ID | 001 |\n"
        "| 治療深度 | 深度Lv.3 |\n| 妊娠 | 出さない |\n",
        encoding="utf-8",
    )
    (work / "design_specification.md").write_text(
        "# 設計書\n\n## 3. 章構成\n\n### 第1章 はじまり\n"
        "**深度**: 深度Lv.3\n**越え方**: 越え方②\n"
        "**治療欲**: （未記入・要確認）\n**治療器**: （未記入・要確認）\n"
        "**体位**: （未記入・要確認）\n**ZENGI**: （未記入・要確認）\n"
        "**分量目安**：4000字\n**状態変化**: 変わる\n",
        encoding="utf-8",
    )
    payload = nma.audit_work(work, novels_root=work.parent)
    extra_blank = _findings(payload, "profile_chapter_extra_blank")
    assert extra_blank and "治療欲" in extra_blank[0]["message"]
    assert not _findings(payload, "profile_chapter")
    assert not _findings(payload, "profile_chapter_extra")


def test_format_manifest_missing_is_info(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "_meta.md").write_text(_selected_meta("genre/body_therapy.md"), encoding="utf-8")
    payload = nma.audit_work(work, novels_root=work.parent, catalog_root=tmp_path)
    rows = _findings(payload, "format_manifest_missing")
    assert len(rows) == 1
    assert rows[0]["severity"] == "info"
    assert rows[0]["message"] == "定義がないため未検査"
    assert not _findings(payload, "profile_config")
    assert not _findings(payload, "profile_chapter")


def test_profile_report_three_buckets(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "_meta.md").write_text(_selected_meta("genre/body_therapy.md"), encoding="utf-8")
    (work / "config.md").write_text(
        "## 基本情報\n\n| 項目 | 内容 |\n|------|------|\n| novel_ID | 001 |\n"
        "| 治療深度 | （未記入・要確認） |\n",
        encoding="utf-8",
    )
    (work / "design_specification.md").write_text(
        "# 設計書\n\n## 3. 章構成\n\n"
        "### 第1章 なし\n**深度**: 深度Lv.0\n**越え方**: 越え方①\n\n"
        "### 第2章 未決\n**視点**: 太郎\n",
        encoding="utf-8",
    )
    payload = nma.audit_work(work, novels_root=work.parent)
    report = payload["profile_report"]
    assert report["manifest"]["updated_at"]
    assert any("妊娠" in item for item in report["missing"])
    assert any("治療深度" in item for item in report["blank"])
    assert any("第1章" in item and "深度0" in item for item in report["skipped"])
    assert any("第2章" in item and "未決" in item for item in report["skipped"])


def test_scan_all_works_read_only(tmp_path: Path) -> None:
    work = _work(tmp_path, "001_one")
    (work / "_meta.md").write_text(_selected_meta("episode/mature/epsode_mature_progression.md"), encoding="utf-8")
    (work / "design_specification.md").write_text(_therapy_design(extra_ch1=False, ch1_depth="深度Lv.2"), encoding="utf-8")
    summary = nma.scan_all_works(work.parent)
    assert summary["total_works"] == 1
    assert summary["matched_works"] == 1
    assert summary["with_issues"] == 1
    row = summary["rows"][0]
    assert row["work"] == "001_one"
    assert row["missing"] >= 1


def test_cli_scan_all_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    work = _work(tmp_path, "001_one")
    (work / "_meta.md").write_text(_selected_meta("genre/body_therapy.md"), encoding="utf-8")
    code = nma.main(["--scan-all", "--novels-dir", str(work.parent), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["total_works"] == 1
    assert payload["rows"][0]["work"] == "001_one"


def test_profile_declined_with_selected_skips_all_profile_findings(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "_meta.md").write_text(
        "# I. 内部メタ情報\n\n## 1. 執筆フェーズ・ステータス\n- x\n\n"
        "## 3.5 Plan Mode Gate B 記録\n"
        "- **現行化**: 契約見送り（2026-12-19）\n"
        "- **創作技法契約**:\n  - **selected**:\n"
        "    - relative_id: genre/body_therapy.md\n"
        "      - standard_path: なし\n      - working_path: _how_to/genre/body_therapy.md\n"
        "      - effective_path: _how_to/genre/body_therapy.md\n",
        encoding="utf-8",
    )
    payload = nma.audit_work(work, novels_root=work.parent)
    assert not _findings(payload, "profile_config")
    assert not _findings(payload, "profile_chapter")
    assert not _findings(payload, "profile_chapter_extra")
    assert any("契約見送り" in item for item in payload["profile_report"]["skipped"])


def test_profile_fires_from_config_genre_without_selected_or_depth(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "config.md").write_text(
        "## 基本情報\n\n| 項目 | 内容 |\n|------|------|\n| novel_ID | 001 |\n"
        "| ジャンル | body_therapy |\n",
        encoding="utf-8",
    )
    (work / "design_specification.md").write_text(
        "# 設計書\n\n## 3. 章構成\n\n### 第1章 はじまり\n**手当て**: 肩から背\n"
        "**分量目安**：4000字\n**状態変化**: 変わる\n",
        encoding="utf-8",
    )
    payload = nma.audit_work(work, novels_root=work.parent)
    chapter = _findings(payload, "profile_chapter")
    assert any("深度" in item["message"] for item in chapter)
    assert any("越え方" in item["message"] for item in chapter)
    assert any("ジャンルが body_therapy" in item["message"] for item in chapter)


def test_profile_depth_alias_counts_as_filled(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "_meta.md").write_text(_selected_meta("genre/body_therapy.md"), encoding="utf-8")
    (work / "config.md").write_text(
        "## 基本情報\n\n| 項目 | 内容 |\n|------|------|\n| novel_ID | 001 |\n"
        "| 治療深度 | 深度Lv.2 |\n| 妊娠 | 出さない |\n",
        encoding="utf-8",
    )
    (work / "design_specification.md").write_text(
        "# 設計書\n\n## 3. 章構成\n\n### 第1章 はじまり\n"
        "**治療深度**: 深度Lv.2\n**越え方**: 越え方①\n"
        "**治療欲**: 平熱\n**治療器**: 平常\n**体位**: 座位\n**ZENGI**: 素式\n"
        "**分量目安**：4000字\n**状態変化**: 変わる\n",
        encoding="utf-8",
    )
    payload = nma.audit_work(work, novels_root=work.parent)
    assert not _findings(payload, "profile_chapter")
    assert not _findings(payload, "profile_chapter_extra")
