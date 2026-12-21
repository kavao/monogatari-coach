import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import novel_chapter_arrange as arrange


def design(*groups):
    return "## 章構成\n" + "".join(
        f"### 第{n}章\n" + "".join(f"{i}. {event}\n" for i, event in enumerate(group, 1))
        for n, group in enumerate(groups, 1)
    )


@pytest.fixture
def work(tmp_path):
    (tmp_path / "_novel_text").mkdir()
    (tmp_path / "_novel_text/novel_text01.md").write_text("既稿", encoding="utf8")
    (tmp_path / "design_specification.md").write_text(
        design("甲", "乙丙", "丁戊", "己"), encoding="utf8")
    return tmp_path


@pytest.mark.parametrize("groups,first,last,target", [
    (("甲", "乙丙丁", "戊", "己"), 2, 3, [2, 2, 2, 3]),
    (("甲", "乙", "丙丁戊", "己"), 2, 3, [2, 3, 3, 3]),
    (("甲", "乙丙丁戊", "己"), 2, 3, [2, 2, 2, 2, 3]),
    (("甲", "乙", "丙", "丁戊", "己"), 2, 2, [2, 3, 4, 4, 5]),
])
def test_mapping(work, groups, first, last, target):
    candidate = work / "candidate.md"
    candidate.write_text(design(*groups), encoding="utf8")
    before = {p: p.read_bytes() for p in work.rglob("*") if p.is_file()}
    pairs = arrange.compare(work, candidate, first, last)
    assert [dst[0] for _, dst in pairs] == target
    assert {p: p.read_bytes() for p in work.rglob("*") if p.is_file()} == before


@pytest.mark.parametrize("groups", [
    ("甲", "乙丙", "丁", "己"), ("甲", "乙丙丙", "丁戊", "己"),
    ("甲", "乙丁", "丙戊", "己"), ("甲", "乙丙", "", "己"),
    ("改", "乙丙", "丁戊", "己"), ("甲", "乙丙丁戊", "改"),
])
def test_reject_changes(work, groups):
    candidate = work / "candidate.md"
    candidate.write_text(design(*groups), encoding="utf8")
    with pytest.raises(ValueError):
        arrange.compare(work, candidate, 2, 3)


@pytest.mark.parametrize("name", ["novel_text02.md", "novel_text04_2.md", "novel_text05.md"])
def test_existing_draft_including_renumbered_chapter(work, name):
    (work / "_novel_text" / name).touch()
    candidate = work / "candidate.md"
    candidate.write_text(design("甲", "乙", "丙", "丁戊", "己"), encoding="utf8")
    with pytest.raises(ValueError, match="既稿"):
        arrange.compare(work, candidate, 2, 2)


def test_quote_and_cli(work, capsys):
    path = work / "design_specification.md"
    original = path.read_text(encoding="utf8")
    path.write_text("（確定台詞「待って」）\n" + original, encoding="utf8")
    candidate = work / "candidate.md"
    args = [str(work), str(candidate), "--first", "2", "--last", "3"]
    candidate.write_text(design("甲", "乙丙丁", "戊", "己"), encoding="utf8")
    assert arrange.main(args) == 1
    assert "確定台詞" in capsys.readouterr().err
    candidate.write_text("（確定台詞「待って」）\n" + candidate.read_text(encoding="utf8"), encoding="utf8")
    assert arrange.main(args) == 0
    assert "| 3.1 | 2.3 | 丁 |" in capsys.readouterr().out


def test_renumbered_chapter_preserves_goal_and_reports_reference(work, capsys):
    path = work / "design_specification.md"
    path.write_text(path.read_text(encoding="utf8") + "**目標**: 第3章で真相\n", encoding="utf8")
    candidate = work / "candidate.md"
    split = design("甲", "乙", "丙", "丁戊", "己")
    candidate.write_text(split, encoding="utf8")
    with pytest.raises(ValueError, match="対象外"):
        arrange.compare(work, candidate, 2, 2)
    candidate.write_text(split + "**目標**: 第4章で真相\n", encoding="utf8")
    assert arrange.main([str(work), str(candidate), "--first", "2", "--last", "2"]) == 0
    output = capsys.readouterr().out
    assert "要確認" in output and "+**目標**: 第4章で真相" in output


@pytest.mark.parametrize("note", ["（裏: まだ知らない）", "（確定台詞「戻る」）", "  手紙を開く。"])
def test_note_follows_event(work, note):
    path = work / "design_specification.md"
    raw = path.read_text(encoding="utf8")
    path.write_text(raw.replace("1. 乙", "1. 乙\n" + note), encoding="utf8")
    candidate = work / "candidate.md"
    for text in (raw, raw.replace("2. 丙", "2. 丙\n" + note)):
        candidate.write_text(text, encoding="utf8")
        with pytest.raises(ValueError, match="章項"):
            arrange.compare(work, candidate, 2, 3)


def test_review_includes_outside_sections_and_limits(work, capsys):
    path = work / "design_specification.md"
    raw = path.read_text(encoding="utf8")
    path.write_text(raw.replace("1. 乙", "**必須下限**: 1000字\n1. 乙") + "## 必須\n手紙\n", encoding="utf8")
    candidate = work / "candidate.md"
    candidate.write_text(raw + "## 備考\n翌朝\n", encoding="utf8")
    assert arrange.main([str(work), str(candidate), "--first", "2", "--last", "3"]) == 0
    output = capsys.readouterr().out
    assert all(word in output for word in ["要確認", "-**必須下限**", "-## 必須", "-手紙", "+翌朝"])


def test_legacy_item_numbers_preserved_in_table(work):
    path = work / "design_specification.md"
    raw = path.read_text(encoding="utf8")
    path.write_text(raw.replace("2. 丙", "    4. 丙"), encoding="utf8")
    candidate = work / "candidate.md"
    candidate.write_text(raw, encoding="utf8")
    assert arrange.compare(work, candidate, 2, 2)[1] == ((2, 4, "丙"), (2, 2, "丙"))
    candidate.write_text(path.read_text(encoding="utf8"), encoding="utf8")
    with pytest.raises(ValueError, match="番号"):
        arrange.compare(work, candidate, 2, 2)
    path.write_text(raw.replace("1. 乙", "- 乙").replace("2. 丙", "- 丙"), encoding="utf8")
    with pytest.raises(ValueError, match="現行化"):
        arrange.compare(work, candidate, 2, 2)


def test_approved_changes_and_merge(work, capsys):
    import json

    # 丁を先に見せ、丙を削り、末尾に庚を足す。己は改番のみ。
    candidate = work / "candidate.md"
    candidate.write_text(design("甲", "丁乙戊庚", "己"), encoding="utf8")
    changes = work / "changes.json"
    changes.write_text(json.dumps([
        {"old": "3.1", "new": "2.1", "text": "丁"},
        {"old": "2.2", "new": None, "text": "丙"},
        {"old": None, "new": "2.4", "text": "庚"},
    ]), encoding="utf8")
    args = [str(work), str(candidate), "--first", "2", "--last", "3"]
    before = {p: p.read_bytes() for p in work.iterdir() if p.is_file()}
    assert arrange.main(args) == 1
    assert arrange.main(args + ["--changes", str(changes)]) == 0
    output = capsys.readouterr().out
    for row in ("3.1 | 2.1 | 【移動】丁", "2.2 | なし | 【削除】丙", "なし | 2.4 | 【追加】庚",
                "4.1 | 3.1 | 己"):
        assert row in output
    assert before == {p: p.read_bytes() for p in work.iterdir() if p.is_file()}
    for raw in ("null", "[]", "{}", "invalid"):
        changes.write_text(raw, encoding="utf8")
        assert arrange.main(args + ["--changes", str(changes)]) == 1


@pytest.mark.parametrize("old,new,text", [
    ("2.2", "2.1", "乙"), ("2.2", "2.2", "丙"), (None, None, "乙"),
    ("4.1", None, "己"), (None, "3.1", "丁"), (2, None, "丙"),
])
def test_changes_fail_closed(work, old, new, text):
    candidate = work / "candidate.md"
    candidate.write_text(design("甲", "丙乙", "丁戊", "己"), encoding="utf8")
    with pytest.raises(ValueError):
        arrange.compare(work, candidate, 2, 2, changes=[dict(old=old, new=new, text=text)])


def test_move_requires_exact_remainder_and_unique_positions(work):
    candidate = work / "candidate.md"
    candidate.write_text(design("甲", "丙乙", "丁戊", "己"), encoding="utf8")
    move = dict(old="2.2", new="2.1", text="丙")
    assert arrange.compare(work, candidate, 2, 2, changes=[move])
    with pytest.raises(ValueError, match="重複"):
        arrange.compare(work, candidate, 2, 2, changes=[move, move])
    candidate.write_text(design("甲", "丙乙庚", "丁戊", "己"), encoding="utf8")
    with pytest.raises(ValueError, match="一覧にない"):
        arrange.compare(work, candidate, 2, 2, changes=[move])
    (work / "_novel_text/novel_text02_1.md").touch()
    with pytest.raises(ValueError, match="既稿"):
        arrange.compare(work, candidate, 2, 2, changes=[move])


def test_approved_delete_cannot_remove_fixed_quote():
    text = "立ち去る。（確定台詞「さようなら」）"
    with pytest.raises(ValueError, match="確定台詞"):
        arrange.changed_items([(2, 1, text)], [], [dict(old="2.1", new=None, text=text)])


@pytest.mark.parametrize("split,move", [(False, False), (False, True), (True, True), (True, False)])
def test_reference_only_changes(work, capsys, split, move):
    import json

    before = design("甲", "乙丙", "丁戊", "己").replace("乙", "第4章の鍵").replace("丙", "第4章で回収")
    (work / "design_specification.md").write_text(before, encoding="utf8")
    group = "丙乙" if move else "乙丙"
    groups = list(group) if split else [group]
    ref = "第5章" if split else "第3章"
    after = design("甲", *groups, "丁戊", "己").replace("乙", ref + "の鍵").replace("丙", ref + "で回収")
    candidate = work / "candidate.md"
    candidate.write_text(after, encoding="utf8")
    args = [str(work), str(candidate), "--first", "2", "--last", "2"]
    if move:
        changes = work / "changes.json"
        changes.write_text(json.dumps([dict(old="2.2", new="2.1", text="第4章で回収")]), encoding="utf8")
        args.extend(["--changes", str(changes)])
    assert arrange.main(args) == 0
    assert capsys.readouterr().out.count("参照変更 第4章→" + ref) == 2
    candidate.write_text(after.replace("の鍵", "の手紙"), encoding="utf8")
    assert arrange.main(args) == 1


def test_reference_outside_moved_chapters(work, capsys):
    path = work / "design_specification.md"
    old = design("甲", "乙丙", "丁戊", "己").replace("己", "第3章の記録")
    path.write_text(old, encoding="utf8")
    candidate = work / "candidate.md"
    candidate.write_text(old.replace("第3章の記録", "第2章の記録"), encoding="utf8")
    assert arrange.main([str(work), str(candidate), "--first", "2", "--last", "3"]) == 0
    assert "参照変更 第3章→第2章" in capsys.readouterr().out


def test_only_declared_quote_move_allowed(work):
    a = "返事をする。（確定台詞「はい」）"
    b = "声をかける。\n（確定台詞「第3章」）"
    path = work / "design_specification.md"
    prefix = "（確定台詞「先」）\n（確定台詞「後」）\n"
    path.write_text(prefix + design("甲", [a, b], "丁戊", "己"), encoding="utf8")
    candidate = work / "candidate.md"
    after = prefix + design("甲", [b, a], "丁戊", "己")
    candidate.write_text(after, encoding="utf8")
    change = [dict(old="2.2", new="2.1", text=b)]
    with pytest.raises(ValueError):
        arrange.compare(work, candidate, 2, 2)
    assert arrange.compare(work, candidate, 2, 2, changes=change)
    for invalid in (after.replace("「第3章」", "「第4章」"), after.replace("はい", "違う"),
                    after + "（確定台詞「はい」）", after.replace("先", "仮").replace("後", "先").replace("仮", "後")):
        candidate.write_text(invalid, encoding="utf8")
        with pytest.raises(ValueError):
            arrange.compare(work, candidate, 2, 2, changes=change)


def test_stationary_change_and_nested_numbering(work):
    path = work / "design_specification.md"
    with pytest.raises(ValueError, match="同じ章項"):
        arrange.compare(work, path, 2, 2, changes=[dict(old="2.1", new="2.1", text="乙")])
    candidate = work / "nested.md"
    candidate.write_text(path.read_text(encoding="utf8").replace("2. 丙", "  1. 注\n2. 丙"), encoding="utf8")
    with pytest.raises(ValueError, match="入れ子"):
        arrange.compare(work, candidate, 2, 2)
