from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from showing_policy import writer_policy  # noqa: E402

SECTION = """# meta

## 3.7 見せ方軸
- **プリセット**: relation_slice_style
- **実効方針**（説明）:
  - 情報: 内心は短く、手で見せる（INTERIORITY +）。人物は返事で立つ（BUILD_MATERIAL ++）
  - 規範: 指定なし（設計を優先。衝突は下）
  - 温度: 照れは短く残す（TONE_MODE ironic）
- **設計との衝突**:
  - AGENCY: プリセット 反応 / 設計 — 設計を優先
{translation}
## 3.8 表現ミックス
- **執筆方針への訳**: ここは別の節
"""


def test_translation_is_preferred() -> None:
    text = SECTION.format(translation="- **執筆方針への訳**: 内心は短く、手で見せる\n")
    assert writer_policy(text) == ["内心は短く、手で見せる"]


def test_falls_back_to_effective_policy_without_ids_or_unset() -> None:
    policies = writer_policy(SECTION.format(translation=""))
    assert policies == ["情報: 内心は短く、手で見せる。人物は返事で立つ", "温度: 照れは短く残す"]
    joined = "\n".join(policies)
    for token in ("INTERIORITY", "BUILD_MATERIAL", "TONE_MODE", "AGENCY", "relation_slice_style", "指定なし"):
        assert token not in joined


def test_no_section_gives_nothing() -> None:
    assert writer_policy("# meta\n\n## 3.8 表現ミックス\n- **執筆方針への訳**: x\n") == []


def test_crlf_meta_is_read() -> None:
    text = SECTION.format(translation="- **執筆方針への訳**: 内心は短く\n").replace("\n", "\r\n")
    assert writer_policy(text) == ["内心は短く"]
