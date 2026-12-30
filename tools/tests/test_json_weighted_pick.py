"""json_weighted_pick.py の --exclude 動作テスト。"""

from __future__ import annotations

import random
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1]
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from json_weighted_pick import run_pick  # noqa: E402


def test_exclude_string_list():
    data = {"items": ["A", "B", "C"]}
    out = run_pick(data, "items", rng=random.Random(1), excludes=["A,B"])
    assert out["picked"] == "C"
    assert out["mode"] == "uniform"
    assert out["excluded_count"] == 2


def test_exclude_weighted_dict_by_label_and_stage():
    data = {
        "反応": [
            {"label": "固まる", "確率": 50},
            {"label": "誤認", "確率": 50},
        ],
        "キス段階": [
            {"stage": 0, "label": "0_口づけ未満", "確率": 50},
            {"stage": 3, "label": "3_唇端・短い唇", "確率": 50},
        ],
    }
    out = run_pick(data, "反応", rng=random.Random(2), excludes=["固まる"])
    assert out["picked"]["label"] == "誤認"
    assert out["mode"] == "weighted"
    assert out["excluded_count"] == 1

    out_stage = run_pick(data, "キス段階", rng=random.Random(2), excludes=["3"])
    assert out_stage["picked"]["stage"] == 0
    assert out_stage["excluded_count"] == 1


def test_exclude_all_raises():
    data = {"items": [{"label": "A", "確率": 100}]}
    with pytest.raises(ValueError, match="候補が空になりました"):
        run_pick(data, "items", rng=random.Random(1), excludes=["A"])


def test_without_exclude_omits_excluded_count():
    data = {"items": ["A", "B"]}
    out = run_pick(data, "items", rng=random.Random(1))
    assert "excluded_count" not in out
