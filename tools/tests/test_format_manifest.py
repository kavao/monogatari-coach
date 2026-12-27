#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import format_manifest as nfm  # noqa: E402

_VALID = """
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
    skip_when:
      extra: depth_all_zero
    filler: "（未記入・要確認）"
"""


def _write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "format_manifest.yaml"
    path.write_text(text.strip() + "\n", encoding="utf-8")
    return path


def test_load_valid_manifest(tmp_path: Path) -> None:
    manifest = nfm.load_manifest(_write(tmp_path, _VALID))
    assert manifest.schema_version == 1
    assert manifest.updated_at == "2026-12-20"
    assert len(manifest.profiles) == 1
    profile = manifest.profiles[0]
    assert profile.id == "body_therapy"
    assert "episode/mature/epsode_mature_progression.md" in profile.selected_any


def test_unknown_key_is_error(tmp_path: Path) -> None:
    text = _VALID.replace("updated_at: \"2026-12-20\"", "updated_at: \"2026-12-20\"\nextra: 1")
    with pytest.raises(nfm.ManifestError, match="未知のキー"):
        nfm.load_manifest(_write(tmp_path, text))


def test_duplicate_id_is_error(tmp_path: Path) -> None:
    text = """
schema_version: 1
updated_at: "2026-12-20"
profiles:
  - id: body_therapy
    source: working
    match:
      selected_any:
        - genre/body_therapy.md
  - id: body_therapy
    source: standard
    match:
      selected_any:
        - genre/romcom.md
"""
    with pytest.raises(nfm.ManifestError, match="重複"):
        nfm.load_manifest(_write(tmp_path, text))


def test_field_states() -> None:
    assert nfm.field_state("**視点**: 太郎\n", "深度") == nfm.STATE_MISSING
    assert nfm.field_state("**深度**: （未記入・要確認）\n", "深度") == nfm.STATE_BLANK
    assert nfm.field_state("**深度**: 深度Lv.3（外）\n", "深度") == nfm.STATE_FILLED
    assert nfm.field_state("- **ZENGI**: 素式\n", "ZENGI") == nfm.STATE_FILLED


def test_config_table_row_is_exact() -> None:
    text = "| 治療深度上限 | 深度Lv.3 |\n妊娠は扱わない。\n"
    assert not nfm.config_table_has_row(text, "治療深度")
    assert not nfm.config_table_has_row(text, "妊娠")
    assert nfm.config_table_has_row("| 治療深度 | 第1章は外 |\n", "治療深度")


def test_skip_extra_without_depth() -> None:
    profile = nfm.FormatProfile(
        id="body_therapy",
        source="working",
        selected_any=("genre/body_therapy.md",),
        config_rows=(),
        chapter_fields=("深度",),
        chapter_extra_fields=("治療欲",),
        aliases={"深度": ("治療深度",)},
        skip_extra_field="深度",
        skip_extra_when="depth_all_zero",
        filler="（未記入・要確認）",
    )
    assert nfm.skip_extra_fields("**視点**: 太郎\n", profile)
    assert nfm.skip_extra_fields("**深度**: （未記入・要確認）\n", profile)
    assert nfm.skip_extra_fields("**深度**: 深度Lv.0（触れない）\n", profile)
    assert not nfm.skip_extra_fields("**深度**: 深度Lv.2（玄関では触れない）\n", profile)
    assert not nfm.skip_extra_fields("**治療深度**: 深度Lv.2\n", profile)


def test_profile_active_any_leaf() -> None:
    profile = nfm.FormatProfile(
        id="body_therapy",
        source="working",
        selected_any=("genre/body_therapy.md", "episode/mature/epsode_mature_progression.md"),
        config_rows=(),
        chapter_fields=(),
        chapter_extra_fields=(),
        aliases={},
        skip_extra_field="深度",
        skip_extra_when="depth_all_zero",
        filler="（未記入・要確認）",
    )
    assert nfm.profile_active(["episode/mature/epsode_mature_progression.md"], profile)
    assert nfm.profile_active(["genre/body_therapy.md"], profile)
    assert not nfm.profile_active(["genre/human_drama.md"], profile)


def test_resolve_prefers_working(tmp_path: Path) -> None:
    (tmp_path / "_how_to").mkdir()
    (tmp_path / "_how_to.example").mkdir()
    (tmp_path / "_how_to" / nfm.MANIFEST_NAME).write_text(_VALID, encoding="utf-8")
    (tmp_path / "_how_to.example" / nfm.MANIFEST_NAME).write_text(
        _VALID.replace("body_therapy", "other"), encoding="utf-8"
    )
    found = nfm.resolve_manifest_path(tmp_path)
    assert found == tmp_path / "_how_to" / nfm.MANIFEST_NAME
    loaded = nfm.load_repo_manifest(tmp_path)
    assert loaded is not None and loaded.source_kind == "working"


def test_resolve_missing(tmp_path: Path) -> None:
    assert nfm.resolve_manifest_path(tmp_path) is None
    assert nfm.load_repo_manifest(tmp_path) is None


def test_aliases_and_no_newline_cross() -> None:
    aliases = {"深度": ("治療深度",)}
    assert nfm.field_state("**治療深度**: 深度Lv.2\n", "深度", aliases=aliases) == nfm.STATE_FILLED
    text = "**深度**:\n**越え方**: （未記入・要確認）\n"
    assert nfm.field_state(text, "深度", aliases=aliases) == nfm.STATE_BLANK
    assert nfm.field_state(text, "越え方", aliases=aliases) == nfm.STATE_BLANK


def test_skip_extra_without_skip_field_does_not_skip() -> None:
    profile = nfm.FormatProfile(
        id="generic",
        source="standard",
        selected_any=("genre/romcom.md",),
        config_rows=(),
        chapter_fields=(),
        chapter_extra_fields=("見せ場",),
        aliases={},
        skip_extra_field="",
        skip_extra_when="",
        filler="（未記入・要確認）",
    )
    assert not nfm.skip_extra_fields("**視点**: 太郎\n", profile)


def test_profile_active_design_chapter_fields_any() -> None:
    profile = nfm.FormatProfile(
        id="body_therapy",
        source="working",
        selected_any=("genre/body_therapy.md",),
        config_rows=(),
        chapter_fields=("深度", "越え方"),
        chapter_extra_fields=(),
        aliases={"深度": ("治療深度",)},
        skip_extra_field="深度",
        skip_extra_when="depth_all_zero",
        filler="（未記入・要確認）",
        design_chapter_fields_any=("深度",),
    )
    assert not nfm.profile_active(["genre/human_drama.md"], profile, design_text="### 第1章\n**視点**: 太郎\n")
    assert nfm.profile_active(["genre/human_drama.md"], profile, design_text="### 第1章\n**深度**: 深度Lv.1\n")
    assert nfm.profile_active([], profile, design_text="### 第1章\n**治療深度**: 深度Lv.2\n")
