#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import format_manifest as nfm  # noqa: E402
import novel_beat_draft as nbd  # noqa: E402
import novel_format_sync as nfs  # noqa: E402

_MANIFEST = """
schema_version: 1
updated_at: "2026-12-20"
profiles:
  - id: body_therapy
    source: working
    match:
      selected_any:
        - genre/body_therapy.md
        - episode/mature/epsode_mature_progression.md
    config_rows:
      - 治療深度
      - 妊娠
    chapter_fields:
      - 深度
      - 越え方
    chapter_extra_fields:
      - 治療欲
      - 治療器
      - 体位
      - ZENGI
    aliases:
      深度:
        - 治療深度
    skip_when:
      field: 深度
      extra: depth_all_zero
    filler: "（未記入・要確認）"
"""


def _catalog(tmp_path: Path) -> Path:
    root = tmp_path / "catalog"
    (root / "_how_to.example").mkdir(parents=True)
    (root / "_how_to.example" / "format_manifest.yaml").write_text(_MANIFEST.strip() + "\n", encoding="utf-8")
    return root


def _work(tmp_path: Path, *, meta_extra: str = "", design: str | None = None, config: str | None = None) -> Path:
    work = tmp_path / "novels" / "001_test"
    work.mkdir(parents=True)
    (work / "config.md").write_text(
        config
        or "## 基本情報\n\n| 項目 | 内容 |\n|------|------|\n| novel_ID | 001 |\n",
        encoding="utf-8",
    )
    (work / "design_specification.md").write_text(
        design
        or (
            "# 設計書\n\n## 3. 章構成\n\n"
            "### 第1章 未決\n**状態**: 未稿\n**分量目安**：3000字\n\n**確定**:\n1. 太郎が立つ。\n\n"
            "### 第2章 深度あり\n**深度**: 深度Lv.3\n**越え方**: 越え方②\n**状態**: 未稿\n\n"
            "### 第3章 深度0\n**深度**: 深度Lv.0\n**越え方**: 越え方③\n**状態**: 未稿\n"
        ),
        encoding="utf-8",
    )
    (work / "_meta.md").write_text(
        "# I. 内部メタ情報\n\n## 3.5 Plan Mode Gate B 記録\n"
        f"{meta_extra}"
        "- **創作技法契約**:\n  - **selected**:\n"
        "    - relative_id: episode/mature/epsode_mature_progression.md\n"
        "      - standard_path: なし\n      - working_path: _how_to/episode/mature/epsode_mature_progression.md\n"
        "      - effective_path: _how_to/episode/mature/epsode_mature_progression.md\n",
        encoding="utf-8",
    )
    return work


def test_review_fields_independent_of_depth(tmp_path: Path) -> None:
    import novel_beat_draft as beat
    import novel_migration_audit as audit
    import format_manifest as manifest

    catalog = _catalog(tmp_path)
    path = catalog / "_how_to.example" / "format_manifest.yaml"
    path.write_text(_MANIFEST.replace("    chapter_extra_fields:",
                    "    chapter_review_fields: [衣装・露出, シチュエーション]\n    chapter_extra_fields:"),
                    encoding="utf-8")
    work = _work(tmp_path)
    profile = manifest.resolve_work_profiles(work, catalog).active_profiles[0]
    assert nfs.sync_work(work, apply=True, catalog_root=catalog)["applied"]
    design = (work / "design_specification.md").read_text(encoding="utf-8")
    blocks, _ = manifest.parse_chapter_blocks(design)
    assert len(audit._review_chapters(blocks, profile)) == 6
    assert all("衣装・露出" in b and "シチュエーション" in b for b in blocks.values())
    assert not nfs.sync_work(work, apply=True, catalog_root=catalog)["applied"]
    body = blocks[3].replace(profile.filler, "対象外（不在）", 1)
    materials = beat.check_and_filter_chapter_section(work, 3, body, profiles=[profile])
    assert "対象外" not in materials and profile.filler not in materials
    notes = audit._review_chapters({
        1: "衣装・露出: A E2／B E1\nシチュエーション: 朝",
        2: "衣装・露出: B E2／A E1（役割変更）\nシチュエーション: 朝",
        3: "衣装・露出: 対象外（不在）\nシチュエーション: 対象外",
    }, profile)
    assert len(notes) == 3
    assert any("A 第1章 E2→E1" in note for note in notes)
    assert any("欄全体" in note for note in notes)
    assert any("対象外の理由" in note for note in notes)


def test_situation_overlap_groups_and_normalizes_roles() -> None:
    from chapter_situation import repeated_situations

    values = {
        1: "居室（入口）／夕方・帰宅直後／立つ／待つ側と訪れる側",
        2: "役割: 待つ側／姿勢: 座る／場所: 居室（窓際）／時間帯: 夕方",
        3: "居室 / 夕方 / 歩く / 案内役",
        4: "居室／夕方／歩く／見学者",
    }
    note, = repeated_situations(values)
    assert "第1〜4章" in note and "場所・時間帯・姿勢・役割" in note


def test_situation_overlap_respects_gaps_and_distinct_values() -> None:
    from chapter_situation import repeated_situations

    a = "庭／朝／立つ／案内役"
    b = "庭／朝・昼／座る／見学者"
    c = "庭／昼／歩く／受付"
    assert not repeated_situations({1: a, 2: b, 3: c})
    assert not repeated_situations({1: a, 2: b, 4: b})
    assert not repeated_situations({1: "庭／未定／未定／案内役", 2: "庭／未定／未定／受付"})
    notes = repeated_situations({1: a, 2: a, 4: b, 5: b})
    assert len(notes) == 2


def test_illustration_review_only_older_pages(tmp_path: Path) -> None:
    import os
    import novel_migration_audit as audit

    pages = tmp_path / "illustrations" / "pages"
    pages.mkdir(parents=True)
    text = tmp_path / "_novel_text" / "novel_text03.md"
    text.parent.mkdir()
    text.touch()
    for chapter, page, stamp in [(3, 1, 100), (3, 2, 300), (4, 1, 100)]:
        path = pages / f"illustration_{chapter:02d}_p{page:02d}.yaml"
        path.touch()
        os.utime(path, (stamp, stamp))
    os.utime(text, (200, 200))
    note, = audit._review_illustrations(tmp_path)
    assert "03_p01" in note and "03_p02" not in note and "04_p01" not in note


def test_default_is_read_only(tmp_path: Path) -> None:
    catalog = _catalog(tmp_path)
    work = _work(tmp_path)
    before_cfg = (work / "config.md").read_text(encoding="utf-8")
    before_design = (work / "design_specification.md").read_text(encoding="utf-8")

    result = nfs.sync_work(work, catalog_root=catalog)
    assert result["applied"] is False
    assert result["status"] == "planned"
    assert (work / "config.md").read_text(encoding="utf-8") == before_cfg
    assert (work / "design_specification.md").read_text(encoding="utf-8") == before_design
    assert not (work / "_novel_text_backup").exists()


def test_apply_two_stage_backup_and_idempotent(tmp_path: Path) -> None:
    catalog = _catalog(tmp_path)
    work = _work(tmp_path)

    first = nfs.sync_work(work, apply=True, catalog_root=catalog)
    assert first["applied"] is True
    assert first["status"] == "updated"
    assert len(first["backups"]) == 2
    assert (work / "_novel_text_backup" / "config.md_v001.md").is_file()
    assert (work / "_novel_text_backup" / "design_specification.md_v001.md").is_file()

    cfg = (work / "config.md").read_text(encoding="utf-8")
    assert "| 治療深度 | （未記入・要確認） |" in cfg
    assert "| 妊娠 | （未記入・要確認） |" in cfg

    design = (work / "design_specification.md").read_text(encoding="utf-8")
    ch1 = design.split("### 第1章")[1].split("### 第2章")[0]
    ch2 = design.split("### 第2章")[1].split("### 第3章")[0]
    ch3 = design.split("### 第3章")[1]

    # Stage 1: 深度欄が無い第1章には chapter_fields だけ入る
    assert "**深度**: （未記入・要確認）" in ch1
    assert "**越え方**: （未記入・要確認）" in ch1
    assert "**治療欲**" not in ch1
    assert "1. 太郎が立つ。" in ch1

    # Stage 2: 深度あり（非0）の第2章には推奨欄の空枠が入る
    assert "**治療欲**: （未記入・要確認）" in ch2
    assert "**ZENGI**: （未記入・要確認）" in ch2
    assert "**深度**: 深度Lv.3" in ch2

    # 深度0の第3章には推奨欄は入らない
    assert "**治療欲**" not in ch3

    # 執筆ガード: 第1章の未記入 chapter_fields は止める、第2章の未記入推奨欄は除く
    manifest = nfm.load_repo_manifest(catalog)
    assert manifest is not None
    with pytest.raises(nbd.BeatDraftError, match="深度・越え方"):
        nbd.check_and_filter_chapter_section(work, 1, ch1, profiles=list(manifest.profiles))
    filtered_ch2 = nbd.check_and_filter_chapter_section(work, 2, ch2, profiles=list(manifest.profiles))
    assert "**治療欲**" not in filtered_ch2
    assert "**深度**: 深度Lv.3" in filtered_ch2

    # 2回目は差分なし（冪等）
    second = nfs.sync_work(work, apply=True, catalog_root=catalog)
    assert second["applied"] is False
    assert second["status"] == "clean"
    assert second["changes"] == []
    assert second["backups"] == []


def test_apply_refuses_unfinished_story_reflection(tmp_path: Path) -> None:
    catalog = _catalog(tmp_path)
    work = _work(tmp_path)
    sr_dir = work / "_work" / "story_reflection"
    sr_dir.mkdir(parents=True)
    (sr_dir / "op.json").write_text(json.dumps({"status": "prepared"}), encoding="utf-8")

    with pytest.raises(nfs.SyncError, match="途中"):
        nfs.sync_work(work, apply=True, catalog_root=catalog)


def test_apply_refuses_journal_only_unfinished(tmp_path: Path) -> None:
    catalog = _catalog(tmp_path)
    work = _work(tmp_path)
    sr_dir = work / "_work" / "story_reflection"
    sr_dir.mkdir(parents=True)
    # op.json 無しで op.jsonl だけ途中状態
    (sr_dir / "op.jsonl").write_text(
        json.dumps({"kind": "transition", "operation_id": "op-1", "status": "prepared"}) + "\n",
        encoding="utf-8",
    )

    with pytest.raises(nfs.SyncError, match="途中"):
        nfs.sync_work(work, apply=True, catalog_root=catalog)


def test_apply_refuses_story_reflection_lock(tmp_path: Path) -> None:
    catalog = _catalog(tmp_path)
    work = _work(tmp_path)
    sr_dir = work / "_work" / "story_reflection"
    sr_dir.mkdir(parents=True)
    (sr_dir / "op.lock").write_text("locked", encoding="utf-8")

    with pytest.raises(nfs.SyncError, match="排他|途中"):
        nfs.sync_work(work, apply=True, catalog_root=catalog)


def test_alias_prevents_duplicate_depth_slot(tmp_path: Path) -> None:
    catalog = _catalog(tmp_path)
    work = _work(
        tmp_path,
        config="## 基本情報\n\n| 項目 | 内容 |\n|------|------|\n| novel_ID | 001 |\n| 治療深度 | 深度Lv.2 |\n| 妊娠 | 出さない |\n",
        design=(
            "# 設計書\n\n## 3. 章構成\n\n"
            "### 第1章 別名あり\n**治療深度**: 深度Lv.2\n**越え方**: 越え方①\n"
            "**治療欲**: 平熱\n**治療器**: 平常\n**体位**: 座位\n**ZENGI**: 素式\n"
        ),
    )
    result = nfs.sync_work(work, apply=True, catalog_root=catalog)
    assert result["status"] == "clean"
    assert "**深度**" not in (work / "design_specification.md").read_text(encoding="utf-8")


def test_preserves_bom_and_mixed_newlines(tmp_path: Path) -> None:
    catalog = _catalog(tmp_path)
    work = _work(tmp_path)
    design_path = work / "design_specification.md"
    raw = (
        b"\xef\xbb\xbf# \xe8\xa8\xad\xe8\xa8\x88\xe6\x9b\xb8\r\n"
        b"## 3. \xe7\xab\xa0\xe6\xa7\x8b\xe6\x88\x90\n"
        b"### \xe7\xac\xac1\xe7\xab\xa0 A\n"
        b"**\xe7\x8a\xb6\xe6\x85\x8b**: \xe6\x9c\xaa\xe7\xa8\xbf\n"
    )
    design_path.write_bytes(raw)
    nfs.sync_work(work, apply=True, catalog_root=catalog)
    after = design_path.read_bytes()
    assert after.startswith(b"\xef\xbb\xbf")
    assert b"\r\n## 3. " in after
    assert b"\n### " in after


def test_config_without_table_does_not_announce_changes(tmp_path: Path) -> None:
    catalog = _catalog(tmp_path)
    work = _work(tmp_path, config="# config\n\n表はまだ無い。\n")
    result = nfs.sync_work(work, catalog_root=catalog)
    assert not any("config.md" in line for line in result["changes"])
    assert "config.md" not in result["diffs"]


def test_inserts_missing_fields_before_existing_later_field(tmp_path: Path) -> None:
    catalog = _catalog(tmp_path)
    work = _work(
        tmp_path,
        design=(
            "# 設計書\n\n## 3. 章構成\n\n"
            "### 第1章 順\n**深度**: 深度Lv.3\n**越え方**: 越え方②\n"
            "**体位**: 座位\n**ZENGI**: 素式\n"
        ),
    )
    nfs.sync_work(work, apply=True, catalog_root=catalog)
    text = (work / "design_specification.md").read_text(encoding="utf-8")
    assert text.index("**治療欲**") < text.index("**治療器**") < text.index("**体位**")


def test_declined_and_manifest_missing(tmp_path: Path) -> None:
    catalog = _catalog(tmp_path)
    work_declined = _work(tmp_path, meta_extra="- **現行化**: 契約見送り（2026-12-19）\n")
    res_declined = nfs.sync_work(work_declined, apply=True, catalog_root=catalog)
    assert res_declined["status"] == "declined"
    assert res_declined["applied"] is False

    empty_catalog = tmp_path / "empty_catalog"
    empty_catalog.mkdir()
    res_missing = nfs.sync_work(work_declined, apply=True, catalog_root=empty_catalog)
    assert res_missing["status"] == "manifest_missing"
    assert res_missing["applied"] is False
