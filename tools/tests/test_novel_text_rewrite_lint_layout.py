"""METRON OFF の検出専用プロファイル。"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import novel_text_rewrite_lint as lint  # noqa: E402


@pytest.fixture
def chapter(tmp_path, monkeypatch):
    monkeypatch.setenv(lint.ENV_RULES, str(ROOT / lint.DEFAULT_RULES))
    monkeypatch.setattr(lint, "repo_root", lambda: tmp_path)
    folder = tmp_path / "_novel_text"
    folder.mkdir()
    return folder / "novel_text01.md"


def test_layout_boundaries(chapter):
    chapter.write_text("　" + "あ"*250 + "\n\n" + "い"*400 + "\n" + "う"*401
                       + "\n" + "え。"*10 + "\n" + "お。"*11, encoding="utf8")
    result = lint.run_lint(chapter, profile="layout")
    assert result["ok"]
    assert [i["line"] for i in result["issues"] if i["level"] == "warning"] == [4, 6]
    summary = result["issues"][-1]["message"]
    assert "2/5（40.0%）" in summary and "4文超 2" in summary and "最大 L4" in summary


def test_no_prose(chapter):
    chapter.write_text("---\ntitle: abc\n---\n# 題\n\n「話」\n　『話』\n<!--\n注\n-->\n"
                       "~~~\ncode\n~~~\n- 注\n|列|\n---\n", encoding="utf8")
    assert not lint.run_lint(chapter, profile="layout")["issues"]


def test_override_and_isolation(chapter, tmp_path):
    (tmp_path / lint.NOVEL_RULES_NAME).write_text("paragraph_length:\n  warning_chars: 3\n", encoding="utf8")
    chapter.write_text("　晴れた。", encoding="utf8")
    assert len(lint.run_lint(chapter, profile="layout")["issues"]) == 2
    for profile in ("default", "full", "grammar", "hook"):
        rules = lint.run_lint(chapter, profile=profile, strict=True)["active_rules"]
        assert not set(rules) & {"paragraph_length_stats", "paragraph_too_long", "writer_slips"}


def test_slips(chapter, tmp_path):
    sentence = "窓の外から聞こえてきた子供たちの声が次第に遠ざかっていった。"
    chapter.write_text("「僕は麗子さん」\n　僕は麗子さんに指示目標を聞いた。\n" + sentence + "\n" + sentence,
                       encoding="utf8")
    def hits():
        return {(i["matched"], i["line"]) for i in lint.run_lint(chapter, profile="slips")["issues"]}
    assert hits() == {("honorific", 2), ("leak", 2), ("dup", 4)}
    (tmp_path / "config.md").write_text("三人称", encoding="utf8")
    (tmp_path / lint.NOVEL_RULES_NAME).write_text("honorific_allowlist: [麗子さん]\n", encoding="utf8")
    assert hits() == {("first", 2), ("leak", 2), ("dup", 4)}


def test_old_working_rules(chapter, tmp_path, monkeypatch):
    monkeypatch.delenv(lint.ENV_RULES)
    standard = tmp_path / lint.DEFAULT_RULES
    standard.parent.mkdir()
    standard.write_bytes((ROOT / lint.DEFAULT_RULES).read_bytes())
    working = tmp_path / lint.USER_RULES
    working.parent.mkdir()
    working.write_text("profiles: {default: {rules: []}}\nrules: []\n", encoding="utf8")
    chapter.write_text("---\n　" + "え。"*11 + "\n---", encoding="utf8")
    assert lint.run_lint(chapter, profile="layout")["issues"][0]["line"] == 2
    assert not lint.run_lint(chapter)["active_rules"]


def test_author_note_wins(chapter, tmp_path):
    (tmp_path / lint.NOVEL_RULES_NAME).write_text(
        "rules:\n  - {id: author_note_leak, level: error, patterns: [指示目標を書く]}\n", encoding="utf8")
    chapter.write_text("　指示目標を書く。本文下限も書く。", encoding="utf8")
    hits = lint.run_lint(chapter, profile="slips")["issues"]
    assert len(hits) == 1
    assert not lint.run_lint(chapter, profile="full")["ok"]


def test_sentence_guide_counts_only_periods_per_line(chapter):
    chapter.write_text("　" + "あ。"*4 + "え！？\n　" + "い。"*5, encoding="utf8")
    stats, = lint.run_lint(chapter, profile="layout")["issues"]
    assert "4文超 1、" in stats["message"]
    assert "地の文2段落" == stats["matched"]


@pytest.mark.parametrize("limits", ["", "paragraph_length: {guide_chars: 250}"])
def test_incomplete_custom_layout(chapter, tmp_path, monkeypatch, limits):
    custom = tmp_path / "custom.yaml"
    custom.write_text("profiles: {layout: {rules: [paragraph_length_stats]}}\n"
                      "rules: [{id: paragraph_length_stats, level: info}]\n" + limits, encoding="utf8")
    monkeypatch.setenv(lint.ENV_RULES, str(custom))
    chapter.write_text("　朝だ。", encoding="utf8")
    with pytest.raises(ValueError, match="paragraph_length"):
        lint.run_lint(chapter, profile="layout")
