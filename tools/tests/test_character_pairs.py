from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from character_pairs import chapter_context, check_pairs

SPEC = dict(heading="人物間の相性", types=["甲型", "乙型"], strengths=["強"],
            directions=["庇護", "依存"], clash=["反発", "割り切り"],
            complement=["庇護", "依存"], forbidden=[["割り切り", "割り切り"]])
HEADINGS = ["田中 甲（こう）", "乙（おつ）"]
HEADER = "## 人物間の相性\n"
ROW = "- 甲×乙: 身体 甲型・強 ／ 思い合い 甲 庇護 ／ 乙 依存（補完）"


@pytest.mark.parametrize("row,reason", [
    (ROW.replace("補完", "一致"), "対称は"),
    (ROW.replace("乙:", "甲:"), "同一人物"),
    (ROW.replace("乙:", "丙:"), "未登録"),
    (ROW.replace("甲型・強", "甲型"), "型・強度"),
    (ROW.replace("庇護", "割り切り").replace("依存", "割り切り"), "禁止組"),
    (ROW + "\n- 乙×甲: 別行", "重複"),
    ("- 甲×乙: 交代する", "双方"),
    ("- 乙×甲: 交代する", "登場順"),
])
def test_errors(row, reason):
    assert any(reason in note for note in check_pairs(HEADER + row, HEADINGS, SPEC))


def test_optional_and_split():
    assert not list(check_pairs("## 他の節\n" + ROW, HEADINGS, SPEC))
    for row in (ROW, ROW.replace("甲型・強", "無し"),
                ROW.replace("甲型・強 ／ ", "甲型＋乙型・強（後天）\n- 甲×乙: ")
                   .replace("庇護", "庇護＋依存").replace("補完", "補完・甲 未覚")):
        assert not list(check_pairs(HEADER + row, HEADINGS, SPEC))
    assert "曖昧" in next(check_pairs(HEADER + ROW, HEADINGS + ["山田 甲（こう）"], SPEC))


def test_indented_constitution_note():
    note = "  - 体質接続: 甲の芳香は起点にしない"
    assert not list(check_pairs(HEADER + ROW + "\n" + note, HEADINGS, SPEC))
    assert any("形で記入" in item for item in check_pairs(HEADER + ROW + "\n- 体質接続: 起点にしない", HEADINGS, SPEC))
    orphan = HEADER + "  - 体質接続: 親が無い\n" + ROW
    assert any("形で記入" in item for item in check_pairs(orphan, HEADINGS, SPEC))
    assert any("形で記入" in item for item in check_pairs(HEADER + "  - 体質接続: 親が無い\n", HEADINGS, SPEC))


def test_focus_and_fallback():
    text = HEADER + ROW + "\n- 甲×丙: 別組\n## メモ\n原文"
    selected = chapter_context(text, "甲と乙", SPEC["heading"])
    assert ROW in selected and "別組" not in selected and "原文" in selected
    assert "別組" in chapter_context(text, "二人", SPEC["heading"])
    noted = HEADER + ROW + "\n  - 体質接続: 甲側\n- 乙×丙: 別組\n  - 体質接続: 丙側\n## メモ\n原文"
    focused = chapter_context(noted, "甲と乙", SPEC["heading"])
    assert "甲側" in focused and "別組" not in focused and "丙側" not in focused


def test_optional_checklist_integration(tmp_path, monkeypatch):
    import yaml
    from novel_character_md_check import check_character_file

    checklist = tmp_path / "rules.yaml"
    checklist.write_text(yaml.safe_dump({"pair_section": SPEC, "profiles": {"plan": {"require_fields": []}}}),
                         encoding="utf-8")
    monkeypatch.setenv("MONOCRI_CHARACTER_CHECKLIST", str(checklist))
    path = tmp_path / "character.md"
    base = "# 登場人物\n## 田中 甲（こう）\n## 乙（おつ）\n"
    for tail, expected in [("", 0), (HEADER + ROW, 0), (HEADER + "- 甲×乙: 交代する", 1)]:
        path.write_text(base + tail, encoding="utf-8")
        result = check_character_file(path)
        assert result["ok"]
        assert len(result["warnings"]) == expected
