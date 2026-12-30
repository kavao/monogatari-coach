"""本文 lint の章またぎ重複検出（YAML 駆動・汎用 info ルール）。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import novel_text_rewrite_lint as lint  # noqa: E402

_RULES_YAML = """defaults:
  target_globs:
    - "_novel_text/novel_text*.md"
  skip_line_patterns:
    - "^#"

rules:
  - id: detach_sound_repeat
    level: info
    context_pattern: "(?:閉め|離れ|開き|引い)"
    patterns:
      - "かたんっ"
      - "ぎいっ"
      - "ごとんっ"
    message: "同じ擬音が章をまたいで重複している。"

profiles:
  detach:
    description: "章をまたぐ重複候補（info のみ）"
    rules:
      - detach_sound_repeat
"""


def _write_chapters(tmp_path: Path, chapters: dict[str, str]) -> Path:
    work = tmp_path / "work"
    folder = work / "_novel_text"
    folder.mkdir(parents=True)
    for name, body in chapters.items():
        (folder / name).write_text(body.rstrip() + "\n", encoding="utf-8")
    return work


def _run(tmp_path: Path, monkeypatch, chapters: dict[str, str], *, strict: bool = False):
    rules_path = tmp_path / "rules.yaml"
    rules_path.write_text(_RULES_YAML, encoding="utf-8")
    monkeypatch.setenv(lint.ENV_RULES, str(rules_path))
    work = _write_chapters(tmp_path, chapters)
    return lint.run_lint(work, profile="detach", strict=strict, root=ROOT)


def test_distinct_terms_produce_no_issues(tmp_path, monkeypatch):
    result = _run(
        tmp_path,
        monkeypatch,
        {
            "novel_text01.md": "　戸を閉めると、かたんっ、と音がした。",
            "novel_text02.md": "　扉が開き、ぎいっ、と蝶番が鳴った。",
            "novel_text03.md": "　椅子を引いた拍子に、ごとんっ、と響いた。",
        },
    )
    assert result["ok"] is True
    assert result["issues"] == []


def test_repeated_term_across_chapters_is_info(tmp_path, monkeypatch):
    result = _run(
        tmp_path,
        monkeypatch,
        {
            "novel_text01.md": "　戸を閉めると、かたんっ、と音がした。",
            "novel_text02.md": "　窓を閉めると、かたんっ、と音がした。",
        },
        strict=True,
    )
    assert result["ok"] is True
    assert len(result["issues"]) == 1
    issue = result["issues"][0]
    assert issue["level"] == "info"
    assert issue["rule_id"] == "detach_sound_repeat"
    assert issue["matched"] == "かたんっ×2"
    assert "novel_text01.md:1" in issue["message"]
    assert "novel_text02.md:1" in issue["message"]


def test_dialogue_and_non_context_lines_are_ignored(tmp_path, monkeypatch):
    result = _run(
        tmp_path,
        monkeypatch,
        {
            "novel_text01.md": "「かたんっ、て閉めたよ」\n\n　遠くでかたんっ、と鳴った。",
            "novel_text02.md": "　ただかたんっ、と響いた。\n\n　机の上でかたんっ、と鳴った。",
        },
    )
    assert result["ok"] is True
    assert result["issues"] == []
