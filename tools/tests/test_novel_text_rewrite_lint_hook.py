"""本文 lint の段落末引き型プロファイル（計画 20261208 Phase 4）。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import novel_text_rewrite_lint as lint  # noqa: E402

EXAMPLE_YAML = ROOT / "_how_to.example" / "novel_text_rewrite_rules.yaml"

PLAIN = "　イーディスは台へ手を置いた。"
HOOK = "　秤の皿だけが残った。"


def _work_text(tmp_path: Path, body: str, name: str = "novel_text01.md") -> Path:
    work = tmp_path / "work"
    folder = work / "_novel_text"
    folder.mkdir(parents=True)
    path = folder / name
    path.write_text(body if body.endswith("\n") else body + "\n", encoding="utf-8")
    return work


def _run(tmp_path, monkeypatch, body: str, *, profile: str = "hook"):
    monkeypatch.setenv(lint.ENV_RULES, str(EXAMPLE_YAML))
    work = _work_text(tmp_path, body)
    return lint.run_lint(work, profile=profile, root=ROOT)


def _ids(result: dict, rule_id: str) -> list[dict]:
    return [item for item in result["issues"] if item["rule_id"] == rule_id]


def test_hook_ratio_exactly_twenty_five_percent_is_info(tmp_path, monkeypatch):
    # 12段落中3引き型 = 25%。警告は出さず、件数と比率は info。
    lines = [PLAIN] * 9 + [HOOK] * 3
    result = _run(tmp_path, monkeypatch, "\n\n".join(["# 第一章", ""] + lines))
    hits = _ids(result, "hook_paragraph_end")
    assert len(hits) == 1
    assert hits[0]["level"] == "info"
    assert "25.0%" in hits[0]["matched"]
    assert "3/12" in hits[0]["matched"]


def test_hook_ratio_twenty_two_percent_is_info_for_scatter(tmp_path, monkeypatch):
    # 9段落中2引き型 ≈ 22%。散らし判断（20%超）に使う件数と比率を info で出す。
    lines = [PLAIN] * 7 + [HOOK] * 2
    result = _run(tmp_path, monkeypatch, "\n\n".join(["# 第一章", ""] + lines))
    hits = _ids(result, "hook_paragraph_end")
    assert len(hits) == 1
    assert hits[0]["level"] == "info"
    assert "22.2%" in hits[0]["matched"]
    assert "2/9" in hits[0]["matched"]


def test_hook_ratio_over_twenty_five_percent_warns(tmp_path, monkeypatch):
    lines = [PLAIN] * 8 + [HOOK] * 4
    result = _run(tmp_path, monkeypatch, "\n\n".join(["# 第一章", ""] + lines))
    hits = _ids(result, "hook_paragraph_end")
    assert len(hits) == 1
    assert hits[0]["level"] == "warning"
    assert "33.3%" in hits[0]["matched"]
    assert "4/12" in hits[0]["matched"]


def test_dialogue_hook_is_not_counted(tmp_path, monkeypatch):
    lines = [PLAIN] * 8 + [
        "「皿だけが残った」",
        "「先にあるのは試験だけです」",
        "「このまま動かない」",
        "「手元に残っている」",
    ]
    result = _run(tmp_path, monkeypatch, "\n\n".join(["# 第一章", ""] + lines))
    hits = _ids(result, "hook_paragraph_end")
    assert len(hits) == 1
    assert hits[0]["level"] == "info"
    assert "0.0%" in hits[0]["matched"]
    assert "0/8" in hits[0]["matched"]


def test_zero_hook_hits_emits_info(tmp_path, monkeypatch):
    lines = [PLAIN] * 12
    result = _run(tmp_path, monkeypatch, "\n\n".join(["# 第一章", ""] + lines))
    hits = _ids(result, "hook_paragraph_end")
    assert len(hits) == 1
    assert hits[0]["level"] == "info"
    assert "0.0%" in hits[0]["matched"]
    assert "0/12" in hits[0]["matched"]


def test_dialogue_only_file_emits_nothing(tmp_path, monkeypatch):
    lines = [
        "「皿だけが残った」",
        "「先にあるのは試験だけです」",
    ]
    result = _run(tmp_path, monkeypatch, "\n\n".join(["# 第一章", ""] + lines))
    assert _ids(result, "hook_paragraph_end") == []


def test_profiles_wire_hook_into_its_own_profile_only(tmp_path, monkeypatch):
    monkeypatch.setenv(lint.ENV_RULES, str(EXAMPLE_YAML))
    work = _work_text(tmp_path, "# 第一章\n\n　兄は湯を汲んだ。\n")
    hook = lint.run_lint(work, profile="hook", root=ROOT)
    full = lint.run_lint(work, profile="full", root=ROOT)
    default = lint.run_lint(work, profile="default", root=ROOT)
    assert "hook_paragraph_end" in hook["active_rules"]
    # full には入れない。project_check の --require-text-lint が strict で warning を
    # error に昇格させるため、既存作品の執筆前チェックを落とさない。
    assert "hook_paragraph_end" not in full["active_rules"]
    assert "hook_paragraph_end" not in default["active_rules"]


def test_sonomama_is_not_a_hook(tmp_path, monkeypatch):
    """「そのまま」は普通の地の文。「のまま動かない」型だけを拾う。"""
    lines = [PLAIN] * 10 + [
        "　イーディスは帳面をそのまま閉じた。",
        "　椅子はそのままだった。",
        "　棚はそのまま残った。",
    ]
    result = _run(tmp_path, monkeypatch, "\n\n".join(["# 第一章", ""] + lines))
    hits = _ids(result, "hook_paragraph_end")
    # 「棚はそのまま残った」だけは「残った」で当たる（型の語）。「そのまま」単独は当たらない。
    # lookbehind は「そ」1字（「そのまま」=「そ」+「のまま」なので `(?<!その)` では拾ってしまう）。
    assert len(hits) == 1
    assert hits[0]["level"] == "info"
    assert "1/13" in hits[0]["matched"]
    assert "残った" in hits[0]["matched"]
    assert "そのまま閉じた" not in hits[0]["matched"]
    assert "椅子はそのまま" not in hits[0]["matched"]


def test_inline_dialogue_at_line_end_is_not_counted(tmp_path, monkeypatch):
    """地の文の同じ行の末尾にある台詞は、段落末として数えない。"""
    lines = [PLAIN] * 10 + [
        "　イーディスは帳面を閉じた。「それだけが残った」",
        "　父は湯を汲んだ。「このまま動かない」",
        "　母は椅子を引いた。「先にあるのは試験だけです」",
    ]
    result = _run(tmp_path, monkeypatch, "\n\n".join(["# 第一章", ""] + lines))
    hits = _ids(result, "hook_paragraph_end")
    assert len(hits) == 1
    assert hits[0]["level"] == "info"
    assert "0.0%" in hits[0]["matched"]
    assert "0/13" in hits[0]["matched"]
    assert "残った" not in hits[0]["matched"]
