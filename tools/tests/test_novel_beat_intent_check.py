#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import novel_beat_intent_check as nbic  # noqa: E402

BEATS = """generation:
  granularity: auto
  chars_floor: 600
beats:
  - id: a_look
    type: action
    intent: 悠希が桶を二か所に置き、翌朝に手を入れて温度を比べる
    budget: {paragraphs: [2, 4], dialogue_turns: [0, 2], sensory: 1, interiority: 1, new_facts: 1, chars_hint: 300}
  - id: b_know
    type: action
    intent: 悠希が炉だけでは風呂にならないと分かる
    budget: {paragraphs: [2, 4], dialogue_turns: [0, 2], sensory: 1, interiority: 1, new_facts: 1, chars_hint: 300}
  - id: c_say
    type: dialogue
    intent: ノラが桶が足りないと口にする。ノラは知らせを持って来た
    budget: {paragraphs: [2, 4], dialogue_turns: [1, 3], sensory: 1, interiority: 1, new_facts: 1, chars_hint: 300}
"""


def _work(tmp_path: Path) -> Path:
    work = tmp_path / "998_湯"
    scene = work / "_work" / "metron" / "ch01-001"
    scene.mkdir(parents=True)
    (scene / "beats.yaml").write_text(BEATS, encoding="utf-8")
    return work


def test_find_cognitive_verbs_skips_lookalikes() -> None:
    assert nbic.find_cognitive_verbs("村人が知らせを受け、道が分かれる") == []
    assert nbic.find_cognitive_verbs("湯が立ったと知る") == ["知る"]
    assert nbic.find_cognitive_verbs("足りないと口にし、置き場がないと気づく") == ["口にし", "気づく"]


def test_check_novel_reports_beats_with_cognitive_verbs(tmp_path: Path) -> None:
    report = nbic.check_novel(_work(tmp_path))

    assert report.scenes == ["ch01-001"]
    assert report.beat_count == 3
    assert [(f.beat_id, f.word) for f in report.findings] == [("b_know", "分かる"), ("c_say", "口にす")]
    assert report.findings[0].beats_path == "_work/metron/ch01-001/beats.yaml"


def test_ignore_removes_beat_and_cli_is_advisory(tmp_path: Path, capsys) -> None:
    work = _work(tmp_path)
    before = {p: p.read_bytes() for p in work.rglob("*") if p.is_file()}

    assert nbic.main([str(work), "--ignore", "ch01-001/b_know", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)

    assert [f["beat_id"] for f in payload["findings"]] == ["c_say"]
    assert payload["ignored"] == ["ch01-001/b_know"]
    assert {p: p.read_bytes() for p in work.rglob("*") if p.is_file()} == before


def test_missing_work_returns_2(tmp_path: Path) -> None:
    assert nbic.main([str(tmp_path / "none")]) == 2


CONTRACT_CANON = """scene:
  id: ch01-001
  forbidden:
    - 湯を魔法で沸かすことを描かない。執筆注の欠如を地の文で言わない
"""

CONTRACT_TERM = """scene:
  id: ch01-001
  forbidden:
    - 当番表という語を書くこと（第2章が初出）
    - 温泉街という語を書かない。執筆注の欠如を地の文で言わない
"""

CONTRACT_RAW = """scene:
  id: ch01-001
  forbidden:
    - 入口に触れる
"""

DESIGN = """### 第1章 湯

1. 悠希が桶を二か所に置く。（湯を出る言い訳は作らない）
2. ノラが知らせを持って来る。
3. 炉を見る。
4. 水温を比べる。
5. 蓋を閉める。
"""

BEATS_PAREN = """generation:
  granularity: auto
  chars_floor: 600
beats:
  - id: a_look
    type: action
    intent: 悠希が桶を二か所に置き、翌朝に手を入れて温度を比べる
    budget: {paragraphs: [2, 4], dialogue_turns: [0, 2], sensory: 1, interiority: 1, new_facts: 1, chars_hint: 300}
  - id: leak_paren
    type: action
    intent: 悠希は蓋を閉める（湯を出る言い訳は作らない）
    budget: {paragraphs: [2, 4], dialogue_turns: [0, 2], sensory: 1, interiority: 1, new_facts: 1, chars_hint: 300}
  - id: leak_absence
    type: action
    intent: 翔が札を足すのは途中で湯を出る言い訳を作らないからである
    budget: {paragraphs: [2, 4], dialogue_turns: [0, 2], sensory: 1, interiority: 1, new_facts: 1, chars_hint: 300}
"""

BEATS_CLEAN = """generation:
  granularity: auto
  chars_floor: 600
beats:
  - id: a_look
    type: action
    intent: 悠希が桶を二か所に置き、翌朝に手を入れて温度を比べる
    budget: {paragraphs: [2, 4], dialogue_turns: [0, 2], sensory: 1, interiority: 1, new_facts: 1, chars_hint: 300}
  - id: first_then
    type: action
    intent: 悠希は必ず蓋を閉め、まず番台へ行き、湯を少しずつ沈める
    budget: {paragraphs: [2, 4], dialogue_turns: [0, 2], sensory: 1, interiority: 1, new_facts: 1, chars_hint: 300}
"""


def _scene(tmp_path: Path, beats: str, contract: str | None = None, design: str | None = None) -> Path:
    work = tmp_path / "998_湯"
    scene = work / "_work" / "metron" / "ch01-001"
    scene.mkdir(parents=True)
    (scene / "beats.yaml").write_text(beats, encoding="utf-8")
    if contract is not None:
        (scene / "contract.yaml").write_text(contract, encoding="utf-8")
    if design is not None:
        (work / "design_specification.md").write_text(design, encoding="utf-8")
    return work


def test_absence_hits_skip_lookalikes() -> None:
    assert nbic.find_absence_hits("悠希は必ず蓋を閉め、まず番台へ行き、湯を少しずつ沈める") == []
    assert nbic.find_absence_hits("文香はしずかにうなずく。湯は少ないがわずかに温い") == []
    assert nbic.find_absence_hits("「中身は聞かない」と返す", strip_quotes=True) == []
    assert "しない" in nbic.find_absence_hits("新しい挿入はしない")
    assert "ない" in nbic.find_absence_hits("桶が足りない")
    assert "ず" in nbic.find_absence_hits("すぐ上がらず流しを待つ")


def test_paren_check_ignores_negation_inside_dialogue_quotes(tmp_path: Path) -> None:
    beats = """generation:
  granularity: auto
  chars_floor: 600
beats:
  - id: say_ok
    type: dialogue
    intent: 紗江は「中身は聞かない」と返し、湯呑みを置く
    budget: {paragraphs: [2, 4], dialogue_turns: [1, 2], sensory: 1, interiority: 1, new_facts: 1, chars_hint: 300}
"""
    work = _scene(tmp_path, beats, CONTRACT_CANON)
    assert nbic.main([str(work), "--paren-check", "--no-design"]) == 0


def test_paren_check_is_off_by_default(tmp_path: Path) -> None:
    work = _scene(tmp_path, BEATS_PAREN)
    report = nbic.check_novel(work)
    assert report.paren_error_count == 0
    assert all(f.kind == "cognitive" for f in report.findings)
    assert nbic.main([str(work)]) == 0


def test_paren_check_errors_on_paren_and_absence(tmp_path: Path, capsys) -> None:
    work = _scene(tmp_path, BEATS_PAREN, CONTRACT_CANON)
    assert nbic.main([str(work), "--paren-check", "--no-design", "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    kinds = {f["kind"] for f in payload["findings"] if f["severity"] == "error"}
    beats = {f["beat_id"] for f in payload["findings"] if f["severity"] == "error"}
    assert "paren" in kinds
    assert "absence" in kinds
    assert "leak_paren" in beats
    assert "leak_absence" in beats
    assert payload["paren_error_count"] >= 2


def test_paren_check_passes_clean_intent(tmp_path: Path) -> None:
    work = _scene(tmp_path, BEATS_CLEAN, CONTRACT_CANON)
    assert nbic.main([str(work), "--paren-check", "--no-design"]) == 0


def test_forbidden_raw_is_error_canonical_is_ok(tmp_path: Path, capsys) -> None:
    raw = _scene(tmp_path, BEATS_CLEAN, CONTRACT_RAW)
    assert nbic.main([str(raw), "--paren-check", "--no-design", "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert any(f["kind"] == "forbidden" for f in payload["findings"])

    (raw / "_work" / "metron" / "ch01-001" / "contract.yaml").write_text(
        CONTRACT_CANON, encoding="utf-8"
    )
    assert nbic.main([str(raw), "--paren-check", "--no-design"]) == 0

    (raw / "_work" / "metron" / "ch01-001" / "contract.yaml").write_text(
        CONTRACT_TERM, encoding="utf-8"
    )
    assert nbic.main([str(raw), "--paren-check", "--no-design"]) == 0


def test_design_leak_does_not_require_item_beat_count_match(tmp_path: Path, capsys) -> None:
    work = _scene(tmp_path, BEATS_PAREN, CONTRACT_CANON, DESIGN)
    assert nbic.main([str(work), "--paren-check", "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    leaks = [f for f in payload["findings"] if f["kind"] == "design_leak"]
    assert leaks
    assert any("言い訳" in f["word"] for f in leaks)
    # 設計は 5 項、Beat は 3。項数不一致では落とさない。
    assert payload["beat_count"] == 3
    assert "項数" not in json.dumps(payload, ensure_ascii=False)


DESIGN_OUTER = """### 第1章 湯

1. 悠希が桶を二か所に置く。（湯を出る言い訳は作らない）
2. 翔は座らず、一度その形を見る。
3. 紗江は「中身は聞かない」と返す。
4. 炉を見る。

**状態変化・関係変化**: 入口には進まない。桶を置く。

## 4. 執筆における必須構成要素

| 要素 | この作品での現れ |
|------|------------------|
| 場と禁止線 | 食卓では手当てを始めない |
"""


def test_design_check_lists_outer_absence_as_advice(tmp_path: Path, capsys) -> None:
    work = tmp_path / "998_湯"
    work.mkdir()
    (work / "design_specification.md").write_text(DESIGN_OUTER, encoding="utf-8")

    assert nbic.main([str(work), "--design-check", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    outer = [f for f in payload["findings"] if f["kind"] == "design_outer"]
    locs = {(f["scene_id"], f["beat_id"]) for f in outer}
    assert ("ch01", "2") in locs
    assert ("ch01", "状態変化・関係変化") in locs
    assert ("must", "場と禁止線") in locs
    assert ("ch01", "1") not in locs
    assert ("ch01", "3") not in locs
    assert payload["design_outer_count"] == len(outer)
    assert all(f["severity"] == "advice" for f in outer)


def test_design_check_chapter_filter_skips_must(tmp_path: Path, capsys) -> None:
    work = tmp_path / "998_湯"
    work.mkdir()
    (work / "design_specification.md").write_text(DESIGN_OUTER, encoding="utf-8")
    assert nbic.main([str(work), "--design-check", "--chapter", "1", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    locs = {(f["scene_id"], f["beat_id"]) for f in payload["findings"] if f["kind"] == "design_outer"}
    assert ("must", "場と禁止線") not in locs
    assert ("ch01", "2") in locs


def test_design_check_missing_design_returns_2(tmp_path: Path) -> None:
    work = tmp_path / "998_湯"
    work.mkdir()
    assert nbic.main([str(work), "--design-check"]) == 2

