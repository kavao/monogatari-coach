#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""改訂枝（novel_branch.py）の fork / list / diff。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import fs_retry  # noqa: E402
import novel_branch as nb  # noqa: E402
import novel_code_allocate as nca  # noqa: E402

_META = """# _meta.md

# I. 内部メタ情報（Internal Meta: 執筆管理・AI指示用）

## 1. 執筆フェーズ・ステータス

- 現在: 第2章まで

## 2. 執筆用コンテキスト・アンカー

- 伏線: なし
"""

_CONFIG = """# config.md — 「元」

## 基本情報

| 項目 | 内容 |
|------|------|
| novel_ID | 051 |
| 作品名 | 元 |
| 資料上の別名 | フォルダ名略称「051_元」 |
| METRON | {metron} |
| CHRONOS | OFF |
| AUDIT_LOG | ON |
"""


def _trunk(novels: Path, *, metron: str = "ON") -> Path:
    work = novels / "051_元"
    (work / "_novel_text").mkdir(parents=True)
    (work / "config.md").write_text(_CONFIG.format(metron=metron), encoding="utf-8")
    (work / "_meta.md").write_text(_META, encoding="utf-8")
    for name in ("proposal.md", "design_specification.md", "character.md", "world.md"):
        (work / name).write_text(f"# {name}\n\n1. 一項\n", encoding="utf-8")
    (work / "_novel_text" / "novel_text01.md").write_text("第一章の本文。", encoding="utf-8")
    (work / "_novel_text_backup").mkdir()
    (work / "_novel_text_backup" / "novel_text01_v001.md").write_text("旧", encoding="utf-8")
    (work / "_reader" / "_work").mkdir(parents=True)
    (work / "_reader" / "20261101_1200.md").write_text("評価", encoding="utf-8")
    (work / "_reader" / "_work" / "x.json").write_text("{}", encoding="utf-8")
    (work / "_work" / "metron" / "ch01").mkdir(parents=True)
    (work / "_work" / "metron" / "ch01" / "report.json").write_text("{}", encoding="utf-8")
    (work / "_metron").mkdir()
    (work / "tag" / "characters").mkdir(parents=True)
    (work / "tag" / "characters" / "a.yaml").write_text("id: a\n", encoding="utf-8")
    (work / "tag" / "a.png").write_bytes(b"\x89PNG")
    (work / "tag.zip").write_bytes(b"PK")
    (work / "references").mkdir()
    (work / "references" / "memo.md").write_text("参考", encoding="utf-8")
    (work / "__pycache__").mkdir()
    return work


_DIR_NOISE = frozenset({".DS_Store", "desktop.ini", "Thumbs.db", "ehthumbs.db"})


@pytest.fixture()
def novels(tmp_path: Path) -> Path:
    root = tmp_path / "novels"
    root.mkdir()
    return root


def _visible_names(path: Path) -> list[str]:
    """空ディレクトリ判定から OS が足すゴミファイルを外す。"""
    return sorted(p.name for p in path.iterdir() if p.name not in _DIR_NOISE)


def _rels(plan: nb.ForkPlan) -> set[str]:
    return {e.rel for e in plan.copies}


def test_dry_run_skeleton_text_default(novels: Path) -> None:
    trunk = _trunk(novels)
    (trunk / "_story_reflection_op.json").write_text("{}", encoding="utf-8")
    plan = nb.build_fork_plan(trunk, novels_root=novels, reason="revision")

    assert plan.scope == "skeleton_text"
    assert plan.label == "051a"
    assert Path(plan.target).name == "051a_元"
    rels = _rels(plan)
    assert {"config.md", "_meta.md", "_novel_text/novel_text01.md"} <= rels
    assert not any(r.startswith(("_work", "_metron", "_reader", "_novel_text_backup", "tag", "references")) for r in rels)
    assert "_story_reflection_op.json" not in rels
    assert "tag.zip" not in rels
    assert "_reader" in plan.empty_dirs
    assert any("METRON ON" in w for w in plan.warnings)
    assert not any("CHARACTER_PREVIEW の設定値だけ継承" in w for w in plan.warnings)
    assert plan.create_meta_yaml is True
    assert any("_meta.yaml" in w and "--meta-only" in w for w in plan.warnings)
    assert not any("枝の表には足さない" in w for w in plan.warnings)
    assert {"rel": "config.md", "count": 1} in plan.self_references
    # dry-run は何も作らない
    assert not (novels / "051a_元").exists()


def test_skeleton_excludes_text(novels: Path) -> None:
    trunk = _trunk(novels)
    plan = nb.build_fork_plan(trunk, novels_root=novels, scope="skeleton", reason="revision")
    assert not any(r.startswith("_novel_text/") for r in _rels(plan))
    assert set(plan.empty_dirs) == {"_novel_text", "_reader"}


def test_full_keeps_confirm_layers_out_unless_included(novels: Path) -> None:
    trunk = _trunk(novels)
    plan = nb.build_fork_plan(trunk, novels_root=novels, scope="full", reason="compare")
    rels = _rels(plan)
    assert "tag/characters/a.yaml" in rels
    assert "references/memo.md" in rels
    assert "tag/a.png" not in rels
    assert not any(r.startswith(("_reader/", "_novel_text_backup/", "_work/")) for r in rels)
    assert "tag.zip" not in rels

    plan2 = nb.build_fork_plan(
        trunk, novels_root=novels, scope="full", reason="compare", includes=["images", "reader", "backup", "archives"]
    )
    rels2 = _rels(plan2)
    assert {"tag/a.png", "_reader/20261101_1200.md", "_novel_text_backup/novel_text01_v001.md", "tag.zip"} <= rels2
    # _reader/_work は --include reader でも写さない
    assert not any(r.startswith("_reader/_work") for r in rels2)
    assert not any(r.startswith("_work/") for r in rels2)


def test_apply_creates_branch_and_links(novels: Path) -> None:
    trunk = _trunk(novels)
    plan = nb.build_fork_plan(trunk, novels_root=novels, reason="revision")
    result = nb.apply_fork(plan, novels_root=novels, note="発表から時間がたった", today="2026-11-23")

    branch = novels / "051a_元"
    assert result["verify"]["ok"], result["verify"]
    config = (branch / "config.md").read_text(encoding="utf-8")
    assert "| novel_ID | 051 |\n| branch | a |\n| parent_ID | 051 |\n| branch_reason | revision |\n| 作品名 |" in config
    assert (trunk / "config.md").read_text(encoding="utf-8") == _CONFIG.format(metron="ON")
    assert (branch / "_work" / "metron").is_dir()
    assert _visible_names(branch / "_work" / "metron") == []
    assert (branch / "_reader").is_dir()
    assert _visible_names(branch / "_reader") == []
    assert not (branch / "_metron").exists()
    assert not (branch / "_story_reflection_op.json").exists()

    branch_meta = (branch / "_meta.md").read_text(encoding="utf-8")
    assert "### 改訂枝" in branch_meta
    assert "`novels/051_元`" in branch_meta
    assert "発表から時間がたった" in branch_meta
    # 雛形の ## 見出しの並びは変えない（改訂枝は I.1 の中）
    i1 = branch_meta.index("## 1. 執筆フェーズ・ステータス")
    sub = branch_meta.index("### 改訂枝")
    i2 = branch_meta.index("## 2. 執筆用コンテキスト・アンカー")
    assert i1 < sub < i2

    trunk_meta = (trunk / "_meta.md").read_text(encoding="utf-8")
    assert "`novels/051a_元` を作った（revision・skeleton_text）" in trunk_meta
    assert trunk_meta.index("### 改訂枝") < trunk_meta.index("## 2. 執筆用コンテキスト・アンカー")
    assert (trunk / "_novel_text_backup" / "_meta_v001.md").read_text(encoding="utf-8") == _META

    # 元に無い _meta.yaml は雛形から足す（中身は scaffold のテンプレート）
    assert (branch / "_meta.yaml").is_file()
    assert result["meta_yaml"] == "created from template"

    # 採番は分岐で消費しない
    scanned = nca.scan_novels(novels)
    assert scanned["next_code"] == 52, scanned
    assert scanned["duplicates"] == []


def test_dry_run_warns_when_inspection_flag_rows_missing(novels: Path) -> None:
    trunk = _trunk(novels)
    (trunk / "config.md").write_text(
        "## 基本情報\n\n| 項目 | 内容 |\n|------|------|\n| novel_ID | 051 |\n| 作品名 | 元 |\n",
        encoding="utf-8",
    )
    plan = nb.build_fork_plan(trunk, novels_root=novels, reason="revision")
    assert any("行が無い" in w and "枝の表には足さない" in w for w in plan.warnings)
    nb.apply_fork(plan, novels_root=novels, note="行なし", today="2026-12-20")
    branch_config = (novels / "051a_元" / "config.md").read_text(encoding="utf-8")
    assert "| METRON |" not in branch_config
    assert "| CHRONOS |" not in branch_config
    assert "| AUDIT_LOG |" not in branch_config


def test_apply_keeps_existing_meta_yaml(novels: Path) -> None:
    trunk = _trunk(novels)
    (trunk / "_meta.yaml").write_text("schema_version: 1\nkeep: trunk\n", encoding="utf-8")
    plan = nb.build_fork_plan(trunk, novels_root=novels, reason="revision")
    assert plan.create_meta_yaml is False
    assert not any("_meta.yaml" in w for w in plan.warnings)
    result = nb.apply_fork(plan, novels_root=novels, note="yaml あり", today="2026-12-20")
    branch_yaml = (novels / "051a_元" / "_meta.yaml").read_text(encoding="utf-8")
    assert branch_yaml == "schema_version: 1\nkeep: trunk\n"
    assert result["meta_yaml"] == "skip (exists)"


def test_apply_retries_access_denied_rename(novels: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fs_retry.time, "sleep", lambda _delay: None)
    trunk = _trunk(novels)
    plan = nb.build_fork_plan(trunk, novels_root=novels, reason="revision")
    real_rename = fs_retry.os.rename
    calls = {"n": 0}

    def flaky(src: object, dst: object) -> None:
        if ".forking" in Path(src).name:
            calls["n"] += 1
            if calls["n"] < 3:
                error = PermissionError(13, "Access is denied")
                error.winerror = 5
                raise error
        real_rename(src, dst)

    monkeypatch.setattr(fs_retry.os, "rename", flaky)
    result = nb.apply_fork(plan, novels_root=novels, today="2026-11-23")
    assert calls["n"] == 3
    assert result["verify"]["ok"], result["verify"]
    assert (novels / "051a_元").is_dir()


def test_second_branch_gets_b_and_does_not_copy_trunk_history(novels: Path) -> None:
    trunk = _trunk(novels, metron="OFF")
    nb.apply_fork(nb.build_fork_plan(trunk, novels_root=novels, reason="revision"), novels_root=novels, today="2026-11-23")
    plan = nb.build_fork_plan(trunk, novels_root=novels, reason="compare")
    assert plan.label == "051b"
    nb.apply_fork(plan, novels_root=novels, today="2026-11-24")

    b_meta = (novels / "051b_元" / "_meta.md").read_text(encoding="utf-8")
    assert "051a_元" not in b_meta
    assert b_meta.count("### 改訂枝") == 1
    trunk_meta = (trunk / "_meta.md").read_text(encoding="utf-8")
    assert trunk_meta.count("### 改訂枝") == 1
    assert "051a_元" in trunk_meta and "051b_元" in trunk_meta
    assert not (novels / "051b_元" / "_work").exists()  # METRON OFF は scaffold しない


def test_project_check_accepts_branch(novels: Path) -> None:
    from novel_project_check import check_novel_project

    trunk = _trunk(novels)
    nb.apply_fork(nb.build_fork_plan(trunk, novels_root=novels, reason="revision"), novels_root=novels)
    kwargs = dict(min_file_bytes=1, require_tag_md=False, require_manga_dir=False, require_character_structure=False)
    trunk_result = check_novel_project(trunk, **kwargs)
    branch_result = check_novel_project(novels / "051a_元", **kwargs)
    # 枝は元と同じ判定になる（novel_ID / フォルダ名の検査で落ちない）
    assert not [i for i in branch_result["issues"] if "novel_ID" in i]
    assert branch_result["ok"] == trunk_result["ok"]


def test_apply_refuses_when_trunk_story_reflection_is_unfinished(novels: Path) -> None:
    trunk = _trunk(novels)
    (trunk / "_story_reflection_op.json").write_text("{}", encoding="utf-8")
    plan = nb.build_fork_plan(trunk, novels_root=novels, reason="revision")
    with pytest.raises(nb.BranchError) as e:
        nb.apply_fork(plan, novels_root=novels)
    assert e.value.code == "TRUNK_BUSY"
    assert not (novels / "051a_元").exists()
    assert not any(p.name.endswith(".forking") for p in novels.iterdir())
    assert (trunk / "_meta.md").read_text(encoding="utf-8") == _META


def test_apply_requires_reason(novels: Path) -> None:
    trunk = _trunk(novels)
    plan = nb.build_fork_plan(trunk, novels_root=novels)
    with pytest.raises(nb.BranchError) as e:
        nb.apply_fork(plan, novels_root=novels)
    assert e.value.code == "NO_REASON"
    assert not (novels / "051a_元").exists()


def test_refuses_existing_and_bad_branch_letter(novels: Path) -> None:
    trunk = _trunk(novels)
    nb.apply_fork(nb.build_fork_plan(trunk, novels_root=novels, reason="revision"), novels_root=novels)
    with pytest.raises(nb.BranchError) as e:
        nb.build_fork_plan(trunk, novels_root=novels, reason="revision", branch="a")
    assert e.value.code == "BRANCH_EXISTS"
    with pytest.raises(nb.BranchError):
        nb.build_fork_plan(trunk, novels_root=novels, branch="ab")


def test_fork_from_branch_creates_next_letter(novels: Path) -> None:
    trunk = _trunk(novels)
    nb.apply_fork(nb.build_fork_plan(trunk, novels_root=novels, reason="revision"), novels_root=novels)
    parent = novels / "051a_元"
    plan = nb.build_fork_plan(parent, novels_root=novels, reason="compare")
    assert plan.label == "051b"
    assert plan.parent_label == "051a"
    result = nb.apply_fork(plan, novels_root=novels, note="aから比較", today="2026-12-20")
    child = novels / "051b_元"
    assert result["verify"]["ok"], result["verify"]
    config = (child / "config.md").read_text(encoding="utf-8")
    assert "| branch | b |" in config
    assert "| parent_ID | 051a |" in config
    assert config.count("| branch |") == 1
    assert config.count("| parent_ID |") == 1
    child_meta = (child / "_meta.md").read_text(encoding="utf-8")
    assert "`novels/051a_元`" in child_meta
    assert "parent_ID 051a" in child_meta
    assert "その親 051" in child_meta
    assert "051a_元` を作った" not in child_meta
    parent_meta = (parent / "_meta.md").read_text(encoding="utf-8")
    assert "`novels/051b_元` を作った" in parent_meta
    assert "`novels/051_元`" in parent_meta


def test_second_fork_from_trunk_uses_next_letter_not_lineage(novels: Path) -> None:
    trunk = _trunk(novels)
    nb.apply_fork(nb.build_fork_plan(trunk, novels_root=novels, reason="revision"), novels_root=novels)
    plan = nb.build_fork_plan(trunk, novels_root=novels, reason="compare")
    assert plan.label == "051b"
    assert plan.parent_label == "051"
    nb.apply_fork(plan, novels_root=novels, today="2026-12-20")
    config = (novels / "051b_元" / "config.md").read_text(encoding="utf-8")
    assert "| parent_ID | 051 |" in config
    assert "| branch | b |" in config


def test_fork_from_branch_ok_when_trunk_duplicated(novels: Path) -> None:
    trunk = _trunk(novels)
    nb.apply_fork(nb.build_fork_plan(trunk, novels_root=novels, reason="revision"), novels_root=novels)
    other = novels / "051_別作品"
    other.mkdir()
    (other / "config.md").write_text(_CONFIG.format(metron="OFF"), encoding="utf-8")
    plan = nb.build_fork_plan(novels / "051a_元", novels_root=novels, reason="compare")
    assert plan.label == "051b"
    assert plan.parent_label == "051a"


def test_refuses_ambiguous_parent_branch(novels: Path) -> None:
    trunk = _trunk(novels)
    nb.apply_fork(nb.build_fork_plan(trunk, novels_root=novels, reason="revision"), novels_root=novels)
    other = novels / "051a_別"
    other.mkdir()
    (other / "config.md").write_text(
        "## 基本情報\n\n| novel_ID | 051 |\n| branch | a |\n| parent_ID | 051 |\n"
        "| branch_reason | compare |\n| 作品名 | 別 |\n",
        encoding="utf-8",
    )
    with pytest.raises(nb.BranchError) as e:
        nb.build_fork_plan(novels / "051a_元", novels_root=novels, reason="compare")
    assert e.value.code == "AMBIGUOUS_PARENT"


def test_branch_config_upsert_replaces_and_fills_missing() -> None:
    text = (
        "## 基本情報\n\n| novel_ID | 051 |\n| branch | a |\n| parent_ID | 051 |\n"
        "| branch_reason | revision |\n| 作品名 | 元 |\n"
    )
    out = nb.branch_config_text(text, branch="b", parent_label="051a", reason="compare", source_branch="a")
    assert "| branch | b |" in out
    assert "| parent_ID | 051a |" in out
    assert "| branch_reason | compare |" in out
    assert out.count("| branch |") == 1
    assert out.count("| parent_ID |") == 1
    missing = "## 基本情報\n\n| novel_ID | 051 |\n| branch | a |\n| branch_reason | revision |\n| 作品名 | 元 |\n"
    filled = nb.branch_config_text(missing, branch="b", parent_label="051a", reason="compare", source_branch="a")
    assert "| parent_ID | 051a |" in filled
    assert filled.count("| parent_ID |") == 1
    assert "| branch | b |" in filled
    crlf = text.replace("\n", "\r\n")
    out_crlf = nb.branch_config_text(crlf, branch="b", parent_label="051a", reason="compare", source_branch="a")
    assert out_crlf.count("| branch |") == 1
    assert "| branch | b |" in out_crlf.replace("\r\n", "\n")


def test_cli_dry_run_by_default(novels: Path, capsys) -> None:
    _trunk(novels)
    assert nb.main(["--novels-dir", str(novels), "fork", "--from", "051", "--reason", "revision"]) == 0
    out = capsys.readouterr().out
    assert "dry-run" in out and "051a_元" in out
    assert not (novels / "051a_元").exists()


def test_list_and_diff(novels: Path, capsys) -> None:
    trunk = _trunk(novels)
    nb.apply_fork(nb.build_fork_plan(trunk, novels_root=novels, reason="revision"), novels_root=novels)
    branch = novels / "051a_元"
    (branch / "_novel_text" / "novel_text01.md").write_text("第一章の本文を直した。", encoding="utf-8")
    (branch / "_novel_text" / "novel_text02.md").write_text("第二章。", encoding="utf-8")
    (branch / "design_specification.md").write_text("# d\n\n1. 一項\n2. 二項\n", encoding="utf-8")

    rows = nb.list_branches(novels)
    assert [(r["role"], r["folder"], r["verify_ok"]) for r in rows] == [("元", "051_元", True), ("改訂枝", "051a_元", True)]

    data = nb.diff_works(trunk, branch, list(nb.DIFF_LAYERS))
    text = data["layers"]["text"]
    assert text["changed"] == ["_novel_text/novel_text01.md"]
    assert text["added"] == ["_novel_text/novel_text02.md"]
    assert text["total"] == {"a": 7, "b": 11 + 4}
    design = data["layers"]["design"]
    assert design["shape"]["design_specification.md"]["b"]["numbered"] == 2
    assert data["reader_files"]["b"] == 0
    assert "config.md" in data["layers"]["canon"]["changed"]

    assert nb.main(["--novels-dir", str(novels), "diff", "051", "051a", "--layer", "text"]) == 0
    assert "合計: 7 → 15（+8）" in capsys.readouterr().out


def test_images_are_held_back_wherever_they_are(novels: Path) -> None:
    trunk = _trunk(novels)
    (trunk / "cover.png").write_bytes(b"\x89PNG")
    (trunk / "references" / "map.jpg").write_bytes(b"\xff\xd8")
    for scope in ("skeleton", "full"):
        rels = _rels(nb.build_fork_plan(trunk, novels_root=novels, scope=scope, reason="revision", includes=["references"] if scope == "skeleton" else None))
        assert "cover.png" not in rels and "references/map.jpg" not in rels, scope
        assert "references/memo.md" in rels
    rels = _rels(nb.build_fork_plan(trunk, novels_root=novels, scope="full", reason="revision", includes=["images"]))
    assert {"cover.png", "references/map.jpg", "tag/a.png"} <= rels


def test_diff_total_counts_only_novel_text_files(novels: Path) -> None:
    trunk = _trunk(novels, metron="OFF")
    nb.apply_fork(nb.build_fork_plan(trunk, novels_root=novels, reason="revision"), novels_root=novels)
    branch = novels / "051a_元"
    (branch / "_novel_text" / "matter").mkdir()
    (branch / "_novel_text" / "matter" / "afterword.md").write_text("あとがき六字", encoding="utf-8")
    (branch / "_novel_text" / "memo.md").write_text("メモ", encoding="utf-8")
    text = nb.diff_works(trunk, branch, ["text"])["layers"]["text"]
    # 変更ファイルには出るが、文字数は novel_char_count.py と同じ対象だけ
    assert "_novel_text/matter/afterword.md" in text["added"]
    assert [r["file"] for r in text["chars"]] == ["_novel_text/novel_text01.md"]
    assert text["total"] == {"a": 7, "b": 7}


def test_cli_accepts_explicit_dry_run(novels: Path, capsys) -> None:
    _trunk(novels)
    assert nb.main(["--novels-dir", str(novels), "fork", "--from", "051", "--reason", "revision", "--dry-run"]) == 0
    assert "--dry-run を付けていたら外す" in capsys.readouterr().out
    assert not (novels / "051a_元").exists()
    with pytest.raises(SystemExit):
        nb.main(["--novels-dir", str(novels), "fork", "--from", "051", "--dry-run", "--apply"])


def test_refuses_fork_when_trunk_code_is_duplicated(novels: Path) -> None:
    trunk = _trunk(novels)
    other = novels / "051_別作品"
    other.mkdir()
    (other / "config.md").write_text(_CONFIG.format(metron="OFF"), encoding="utf-8")
    with pytest.raises(nb.BranchError) as e:
        nb.build_fork_plan(trunk, novels_root=novels, reason="revision")
    assert e.value.code == "AMBIGUOUS_TRUNK"
    assert "novel_code_allocate" in str(e.value)
    assert "資料上の別名" in str(e.value)


def test_branch_config_rows_follow_novel_id_even_after_blank_line() -> None:
    text = "## 基本情報\n\n| novel_ID | 051 |\n| 作品名 | 元 |\n"
    out = nb.branch_config_text(text, branch="a", parent_label="051", reason="revision")
    assert out == (
        "## 基本情報\n\n| novel_ID | 051 |\n| branch | a |\n| parent_ID | 051 |\n"
        "| branch_reason | revision |\n| 作品名 | 元 |\n"
    )
    crlf = text.replace("\n", "\r\n")
    out_crlf = nb.branch_config_text(crlf, branch="a", parent_label="051", reason="revision")
    assert "| novel_ID | 051 |\r\n| branch | a |\r\n" in out_crlf


def test_branch_meta_says_what_the_branch_lacks(novels: Path) -> None:
    trunk = _trunk(novels)
    plan = nb.build_fork_plan(trunk, novels_root=novels, scope="skeleton", reason="revision")
    nb.apply_fork(plan, novels_root=novels, today="2026-11-23")
    meta = (novels / "051a_元" / "_meta.md").read_text(encoding="utf-8")
    line = next(l for l in meta.splitlines() if l.startswith("- **写す前の記録**"))
    assert "`051_元` の時点" in line
    assert "`_novel_text/ の中身`" in line and "`_reader/ の中身`" in line and "`tag/`" in line
    # 機械の記録は「無いもの」に並べない（写さないのが当然のため）
    assert "_work" not in line and "_metron" not in line


def test_trunk_record_failure_after_create_is_reported(novels: Path, monkeypatch) -> None:
    trunk = _trunk(novels)
    plan = nb.build_fork_plan(trunk, novels_root=novels, reason="revision")

    def boom(*_a, **_k):
        raise OSError("disk full")

    monkeypatch.setattr(nb, "_record_on_trunk", boom)
    result = nb.apply_fork(plan, novels_root=novels)
    assert (novels / "051a_元").is_dir()
    assert result["trunk_meta"].startswith("未記録")
    assert any("disk full" in w for w in result["warnings"])


def test_character_preview_image_warns_settings_only(novels: Path) -> None:
    trunk = _trunk(novels)
    config = (trunk / "config.md").read_text(encoding="utf-8")
    config += "| CHARACTER_PREVIEW | IMAGE |\n| CHARACTER_PREVIEW_SCOPE | MAIN |\n"
    (trunk / "config.md").write_text(config, encoding="utf-8")
    (trunk / "_work" / "character_preview").mkdir(parents=True, exist_ok=True)
    (trunk / "_work" / "character_preview" / "state.json").write_text(
        '{"schema_version": 1, "status": "tags_ready"}\n', encoding="utf-8"
    )
    plan = nb.build_fork_plan(trunk, novels_root=novels, reason="revision")
    assert plan.flags["CHARACTER_PREVIEW"] == "IMAGE"
    assert plan.flags["CHARACTER_PREVIEW_SCOPE"] == "MAIN"
    assert any("CHARACTER_PREVIEW の設定値だけ継承" in w for w in plan.warnings)
    assert not any(r.startswith("_work/character_preview") for r in _rels(plan))


def test_character_preview_absent_does_not_pollute_flags(novels: Path) -> None:
    trunk = _trunk(novels)
    plan = nb.build_fork_plan(trunk, novels_root=novels, reason="revision")
    assert "CHARACTER_PREVIEW" not in plan.flags
    assert "CHARACTER_PREVIEW_SCOPE" not in plan.flags


def test_character_preview_bad_config_raises_branch_error(novels: Path) -> None:
    trunk = _trunk(novels)
    config = (trunk / "config.md").read_text(encoding="utf-8")
    config += "| CHARACTER_PREVIEW | BOGUS |\n"
    (trunk / "config.md").write_text(config, encoding="utf-8")
    with pytest.raises(nb.BranchError) as exc:
        nb.build_fork_plan(trunk, novels_root=novels, reason="revision")
    assert exc.value.code == "BAD_CONFIG"


def test_insert_branch_record_legacy_meta() -> None:
    out = nb.insert_branch_record("# 古いメタ\n\n- メモ\n", ["- 行"])
    assert out.endswith("## 改訂枝\n\n- 行\n")
    out2 = nb.insert_branch_record(out, ["- 次"])
    assert out2.count("## 改訂枝") == 1 and out2.endswith("- 行\n- 次\n")
