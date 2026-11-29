"""新規作品の _meta.md を必須見出しのそろった形で始める（_workingspace/plans/20261129_meta-scaffold-gate.md）。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import inspection_bootstrap as ib  # noqa: E402
import novel_branch as nb  # noqa: E402
import novel_expression_mix as mix  # noqa: E402
import novel_meta_check as m  # noqa: E402
import novel_onboard  # noqa: E402
import novel_project_check as npc  # noqa: E402

# 今回の 150〜159 と同じ、雛形を写さずに書いた短い形
SHORT_META = """# 作品メタ情報

## 1. 現在の章・項
- 次回タスク: 第1章を書く。

## 3.5 Plan Mode Gate B 記録
- **状態**: Gate A・Gate B 完了。
- **ジャンル**: genre/human_drama.md

## 3.7 見せ方軸
- **プリセット**: 指定なし

## 3.8 表現ミックス
- **状態**: OFF

## 評価・足切り履歴

| 日時 | 種別 | 結果 | 保存先 |
|------|------|------|--------|
"""


def _work(tmp_path: Path, name: str = "001_試験作品", *, marked: bool = False) -> Path:
    work = tmp_path / "novels" / name
    work.mkdir(parents=True)
    code = int(name.split("_", 1)[0].rstrip("abcdefghijklmnopqrstuvwxyz"))
    title = name.split("_", 1)[1]
    config = ib.initial_config_text(code, title)
    if not marked:
        config = config.replace("| META_FORM | REQUIRED |\n", "")
    (work / "config.md").write_text(config, encoding="utf-8")
    return work


def _set_genre(work: Path) -> None:
    path = work / "_meta.md"
    text = path.read_text(encoding="utf-8")
    heading = "## 3.5 Plan Mode Gate B 記録\n"
    start = text.index(heading) + len(heading)
    end = text.index("\n", start)
    path.write_text(text[:start] + "- **ジャンル**: genre/human_drama.md" + text[end:], encoding="utf-8")


# ── init ─────────────────────────────────────────────────────────────────


def test_init_text_is_new_without_duplicates_and_without_template_prose() -> None:
    text = m.init_text()
    result = m.check_text(text)
    assert result.form == "new"
    assert result.duplicates == []
    assert "## 3.7 見せ方軸" in text and "## 3.8 表現ミックス" in text
    # 雛形の説明文（状態行の括弧書き）を写さない
    assert "(OFF / ON。機械が読む" not in text
    assert "- **状態**: OFF" in text
    assert m.init_text() == text  # 決定的


def test_create_initial_meta_does_not_overwrite(tmp_path: Path) -> None:
    work = tmp_path / "w"
    path, status = m.create_initial_meta(work)
    assert status == "created"
    path.write_text("作者が書いた中身\n", encoding="utf-8")
    assert m.create_initial_meta(work) == (path, "exists")
    assert path.read_text(encoding="utf-8") == "作者が書いた中身\n"


def test_create_initial_meta_keeps_file_created_concurrently(tmp_path: Path, monkeypatch) -> None:
    """有無を確かめたあとに別の処理が作った場合も上書きしない（O_EXCL）。"""
    work = tmp_path / "w"
    work.mkdir()
    target = work / "_meta.md"
    real_exists = Path.exists

    def racing_exists(self: Path) -> bool:
        if self == target and not real_exists(self):
            # 確かめた直後に別の処理が作る
            target.write_text("別の処理の中身\n", encoding="utf-8")
            return False
        return real_exists(self)

    monkeypatch.setattr(Path, "exists", racing_exists)
    _, status = m.create_initial_meta(work)
    assert status == "exists"
    assert target.read_text(encoding="utf-8") == "別の処理の中身\n"


def test_init_cli_reports_exists(tmp_path: Path, capsys) -> None:
    work = tmp_path / "w"
    assert m.main(["init", str(work)]) == 0
    assert m.main(["init", str(work)]) == 3
    assert "EXISTS" in capsys.readouterr().out


def test_init_meta_passes_gate_b_freeze_and_validate(tmp_path: Path) -> None:
    """init の表現ミックスは filler なので、Gate B の freeze → validate がそのまま通る。"""
    work = tmp_path / "w"
    m.create_initial_meta(work)
    assert not mix.resolve_mix(work, root=ROOT).enabled  # OFF と読める
    _set_genre(work)
    mix.freeze_work(work, root=ROOT, dry_run=False, today="2026-11-29")
    assert mix.resolve_mix(work, root=ROOT).enabled
    assert m.check_text((work / "_meta.md").read_text(encoding="utf-8")).form == "new"


# ── 印（META_FORM） ──────────────────────────────────────────────────────


def test_initial_config_has_mark() -> None:
    text = ib.initial_config_text(1, "試験")
    assert "| META_FORM | REQUIRED |" in text


def test_mark_meta_form_adds_row_once(tmp_path: Path) -> None:
    work = _work(tmp_path)
    assert not m.read_meta_form(work / "config.md")
    assert m.mark_meta_form(work) == "marked"
    assert m.read_meta_form(work / "config.md")
    assert m.mark_meta_form(work) == "already"
    assert (work / "config.md").read_text(encoding="utf-8").count("META_FORM") == 1


def test_mark_meta_form_keeps_bom(tmp_path: Path) -> None:
    work = _work(tmp_path)
    path = work / "config.md"
    path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
    assert m.mark_meta_form(work) == "marked"
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")
    assert m.read_meta_form(path)


def test_meta_form_bad_value_is_error(tmp_path: Path) -> None:
    work = _work(tmp_path)
    path = work / "config.md"
    path.write_text(path.read_text(encoding="utf-8").replace(
        "| CHAPTER_STATUS | SYNOPSIS |", "| CHAPTER_STATUS | SYNOPSIS |\n| META_FORM | YES |"), encoding="utf-8")
    with pytest.raises(m.MetaError):
        m.read_meta_form(path)


# ── project check のケース表（計画 3.2） ─────────────────────────────────


def _meta_issues(work: Path, *, new_work: bool) -> dict:
    return npc._check_meta_form(work, new_work=new_work)


def test_onboard_style_new_work_passes(tmp_path: Path) -> None:
    work = _work(tmp_path, marked=True)
    m.create_initial_meta(work)
    result = _meta_issues(work, new_work=False)
    assert result["required"] and result["issues"] == []


def test_short_meta_new_work_is_error_then_migrate_passes_and_marks(tmp_path: Path) -> None:
    work = _work(tmp_path)
    (work / "_meta.md").write_text(SHORT_META, encoding="utf-8")
    result = _meta_issues(work, new_work=True)
    assert result["issues"] and "legacy" in result["issues"][0]
    assert not m.read_meta_form(work / "config.md")  # 通るまで印を付けない

    text = (work / "_meta.md").read_text(encoding="utf-8")
    (work / "_meta.md").write_text(m.migrate_text(text).text, encoding="utf-8")
    result = _meta_issues(work, new_work=True)
    assert result["issues"] == []
    assert result["mark_pending"]
    assert not m.read_meta_form(work / "config.md")  # 形の確認だけでは書かない

    out = {"ok": True, "issues": [], "infos": [], "optional": {"meta_form": result}}
    npc._apply_meta_form_mark(work, out)
    assert out["ok"] and m.read_meta_form(work / "config.md")


def test_gate_a_failure_does_not_mark(tmp_path: Path) -> None:
    """形は通っても、Gate A 全体（必須資料の不足など）が NG なら印を付けず config.md を変えない。"""
    work = _work(tmp_path)
    m.create_initial_meta(work)
    before = (work / "config.md").read_bytes()
    result = npc.check_novel_project(
        work, min_file_bytes=48, require_tag_md=False, require_manga_dir=False, new_work=True
    )
    assert result["ok"] is False
    assert result["optional"]["meta_form"]["issues"] == []
    assert (work / "config.md").read_bytes() == before


def test_apply_mark_skipped_when_overall_ng(tmp_path: Path) -> None:
    work = _work(tmp_path)
    m.create_initial_meta(work)
    result = _meta_issues(work, new_work=True)
    out = {"ok": False, "issues": ["必須ファイル: proposal.md"], "infos": [], "optional": {"meta_form": result}}
    npc._apply_meta_form_mark(work, out)
    assert not m.read_meta_form(work / "config.md")


@pytest.mark.parametrize("marked,new_work,blocks", [(False, False, False), (True, False, True), (False, True, True)])
def test_unreadable_meta_is_diagnosed_not_crash(tmp_path: Path, marked: bool, new_work: bool, blocks: bool) -> None:
    work = _work(tmp_path, marked=marked)
    (work / "_meta.md").write_bytes("形".encode("cp932"))
    result = _meta_issues(work, new_work=new_work)
    assert bool(result["issues"]) is blocks
    assert result["issues"] or result["infos"]


@pytest.mark.parametrize("marked,new_work,blocks", [(False, False, False), (True, False, True), (False, True, True)])
def test_meta_directory_is_diagnosed(tmp_path: Path, marked: bool, new_work: bool, blocks: bool) -> None:
    work = _work(tmp_path, marked=marked)
    (work / "_meta.md").mkdir()
    result = _meta_issues(work, new_work=new_work)
    assert bool(result["issues"]) is blocks
    assert result["issues"] or result["infos"]


@pytest.mark.parametrize("new_work,blocks", [(False, False), (True, True)])
def test_config_directory_is_diagnosed(tmp_path: Path, new_work: bool, blocks: bool) -> None:
    work = tmp_path / "novels" / "001_試験作品"
    (work / "config.md").mkdir(parents=True)
    m.create_initial_meta(work)
    result = _meta_issues(work, new_work=new_work)
    assert bool(result["issues"]) is blocks
    assert result["issues"] or result["infos"]


def test_part_heading_duplicate_is_issue() -> None:
    text = m.init_text() + "\n# I. 内部メタ情報（Internal Meta: 執筆管理・AI指示用）\n"
    assert m.check_text(text).form == "new"  # 判定の基準は変えない
    assert any("部の見出しが重複" in issue for issue in m.form_issues(text))


def test_marked_work_catches_later_breakage(tmp_path: Path) -> None:
    work = _work(tmp_path, marked=True)
    m.create_initial_meta(work)
    path = work / "_meta.md"
    text = path.read_text(encoding="utf-8")
    path.write_text(text + "\n## 2. 執筆用コンテキスト・アンカー\n重複\n", encoding="utf-8")
    result = _meta_issues(work, new_work=False)
    assert any("重複" in issue for issue in result["issues"])
    path.write_text(text.replace("## 1.5 goal の状況", "## goal メモ"), encoding="utf-8")
    assert _meta_issues(work, new_work=False)["issues"]


@pytest.mark.parametrize("with_text", [False, True])
def test_unmarked_existing_work_is_info_only(tmp_path: Path, with_text: bool) -> None:
    work = _work(tmp_path)
    (work / "_meta.md").write_text(SHORT_META, encoding="utf-8")
    if with_text:
        (work / "_novel_text").mkdir()
        (work / "_novel_text" / "novel_text01.md").write_text("# 第1章\n\n本文。\n", encoding="utf-8")
    result = _meta_issues(work, new_work=False)
    assert result["issues"] == []
    assert result["infos"]
    assert not m.read_meta_form(work / "config.md")


def test_new_work_on_branch_is_rejected(tmp_path: Path) -> None:
    work = _work(tmp_path, "001a_試験作品")
    m.create_initial_meta(work)
    assert _meta_issues(work, new_work=True)["issues"]


def test_branch_config_drops_mark() -> None:
    text = ib.initial_config_text(51, "元の作品")
    out = nb.branch_config_text(text, branch="a", parent_digits="051", reason="revision")
    assert "META_FORM" not in out
    assert "| branch | a |" in out


@pytest.mark.parametrize("row", ["  | META_FORM | REQUIRED |", "|META_FORM|REQUIRED|", "| meta_form | REQUIRED |"])
def test_branch_config_drops_mark_in_any_readable_form(row: str) -> None:
    text = f"## 基本情報\n| 項目 | 値 |\n|---|---|\n| novel_ID | 051 |\n{row}\n| METRON | ON |\n\n## ステータス\n"
    out = nb.branch_config_text(text, branch="a", parent_digits="051", reason="revision")
    assert "META_FORM" not in out.upper()
    assert "| METRON | ON |" in out and "## ステータス" in out


def test_branch_config_drops_mark_with_bom() -> None:
    text = "﻿" + ib.initial_config_text(51, "元の作品")
    out = nb.branch_config_text(text, branch="a", parent_digits="051", reason="revision")
    assert "META_FORM" not in out
    assert out.startswith("﻿")


def test_branch_config_drops_mark_without_trailing_newline() -> None:
    text = "## 基本情報\n| 項目 | 値 |\n|---|---|\n| novel_ID | 051 |\n| META_FORM | REQUIRED |"
    out = nb.branch_config_text(text, branch="a", parent_digits="051", reason="revision")
    assert "META_FORM" not in out
    assert "| branch | a |" in out


# ── onboard ──────────────────────────────────────────────────────────────


def test_onboard_creates_new_meta_and_mark(tmp_path: Path, monkeypatch) -> None:
    root = tmp_path
    (root / "novels").mkdir()
    monkeypatch.setattr(novel_onboard, "repo_root", lambda: root)
    monkeypatch.setattr(
        novel_onboard,
        "bootstrap_novel",
        lambda novel_dir, _root: novel_dir.mkdir(parents=True, exist_ok=True) or [],
    )
    monkeypatch.setattr(novel_onboard, "determine_next_step", lambda _work: ("Plan Mode", "次へ"))
    assert novel_onboard.main(["試験作品"]) == 0
    work = root / "novels" / "001_試験作品"
    text = (work / "_meta.md").read_text(encoding="utf-8")
    assert m.check_text(text).form == "new"
    assert m.read_meta_form(work / "config.md")
    assert not mix.resolve_mix(work, root=ROOT).enabled


def test_onboard_does_not_touch_existing_folder_meta(tmp_path: Path, monkeypatch) -> None:
    root = tmp_path
    work = root / "novels" / "001_既存作品"
    work.mkdir(parents=True)
    (work / "_meta.md").write_text(SHORT_META, encoding="utf-8")
    monkeypatch.setattr(novel_onboard, "repo_root", lambda: root)
    monkeypatch.setattr(novel_onboard, "bootstrap_novel", lambda novel_dir, _root: [])
    monkeypatch.setattr(novel_onboard, "determine_next_step", lambda _work: ("Plan Mode", "次へ"))
    monkeypatch.setattr(novel_onboard, "_run_project_check", lambda *_a, **_k: {"ok": True})
    novel_onboard.main([str(work)])
    assert (work / "_meta.md").read_text(encoding="utf-8") == SHORT_META
    assert os.path.exists(work / "_meta.md")
