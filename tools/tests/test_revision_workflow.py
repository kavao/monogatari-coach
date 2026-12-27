import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import character_preview as cp
import chapter_baseline as cb
import novel_audit_freshness as audit


@pytest.fixture
def chapter(tmp_path):
    (tmp_path / "config.md").write_text(
        "## 基本情報\n\n| 項目 | 内容 |\n|---|---|\n| METRON | ON |\n| CHARACTER_PREVIEW | OFF |\n",
        encoding="utf8")
    p = tmp_path / "_novel_text" / "novel_text01.md"
    p.parent.mkdir()
    p.write_text("# 第一章\n\n", encoding="utf8")
    return p


def test_offer(tmp_path, chapter):
    assert not cp.offer_status(tmp_path)["offer"]
    (tmp_path / "_meta.md").write_text("本編起草前の人物プレビュー OFF（未応答・既定 OFF）", encoding="utf8")
    assert cp.offer_status(tmp_path)["offer"]
    cp.offer_status(tmp_path, "shown")
    assert not cp.offer_status(tmp_path)["offer"]
    assert cp.offer_status(tmp_path, "OFF")["answer"] == "OFF"
    assert not cp.offer_status(tmp_path)["offer"]


@pytest.mark.parametrize("mode,expected", [("default", True), ("OFF", False)])
def test_decision(tmp_path, chapter, mode, expected):
    cp.offer_status(tmp_path, mode)
    assert cp.offer_status(tmp_path)["offer"] is expected
    chapter.write_text("本文", encoding="utf8")
    assert not cp.offer_status(tmp_path)["offer"]


def test_missing_and_broken(tmp_path, chapter):
    (tmp_path / "config.md").unlink()
    assert cp.offer_status(tmp_path)["offer"]
    cp.offer_status(tmp_path, "shown")
    (cp.state_dir(tmp_path) / "offer.json").write_text("{}")
    with pytest.raises(cp.CharacterPreviewError):
        cp.offer_status(tmp_path)


def test_compare_save(tmp_path, chapter):
    assert cb.compare(chapter)["source"] == "unknown"
    cb.record(chapter, cb.digest(chapter.read_bytes()), "publish")
    draft = tmp_path / "candidate.md"
    draft.write_text("台詞\n削除\n", encoding="utf8")
    cb.save(chapter, cb.compare(chapter)["current"], draft)
    assert not cb.compare(chapter)["changed"]
    chapter.write_text("手で変更\n追記\n", encoding="utf8")
    comparison = cb.compare(chapter)
    assert "-削除" in comparison["diff"] and "+追記" in comparison["diff"]
    with pytest.raises(ValueError, match="重なります"):
        cb.save(chapter, comparison["current"], draft)
    with pytest.raises(ValueError):
        cb.remap("a\nc", "a\nb\nc", {(1, 1)})
    assert cb.remap("A\nb\nc", "A\nb\nC", {(0, 1)}) == {(0, 1)}
    chapter.write_text("再編集", encoding="utf8")
    with pytest.raises(ValueError):
        cb.save(chapter, comparison["current"], draft)
    assert chapter.read_text(encoding="utf8") == "再編集"
    with pytest.raises(ValueError):
        cb.record(chapter, comparison["current"], "direct")
    assert "-削除" in cb.compare(chapter)["diff"]


def test_revision(tmp_path):
    for name in audit.SETTING_FILES:
        (tmp_path / name).write_text("initial")
    before = tmp_path / "before.json"
    before.write_text(json.dumps(audit.current_hashes(tmp_path)))
    args = ["revision", str(tmp_path), "--before", str(before), "--direct", "character.md"]
    def check():
        options = audit.build_parser().parse_args(args)
        return options.func(options)
    (tmp_path / "design_specification.md").write_text("reflection")
    assert check() == 0
    (tmp_path / "character.md").write_text("revision")
    assert check() == 1
    reader = tmp_path / "_reader"
    reader.mkdir()
    (reader / "consistency_design_20261227_1000.md").write_text(
        "- scope: design\n- 起動: post_revision\n" + audit.render_hash_lines(audit.current_hashes(tmp_path)),
        encoding="utf8")
    assert check() == 0
    # A second user correction starts from the new settings, not the first revision.
    before.write_text(json.dumps(audit.current_hashes(tmp_path)))
    (tmp_path / "character.md").write_text("second revision")
    assert check() == 1
    (reader / "consistency_design_20261227_1001.md").write_text(
        "- scope: design\n- 起動: post_revision\n" + audit.render_hash_lines(audit.current_hashes(tmp_path)),
        encoding="utf8")
    assert check() == 0
    (tmp_path / "world.md").unlink()
    assert check() == 2


def test_off_has_no_baseline(tmp_path, chapter, monkeypatch, capsys):
    config = tmp_path / "config.md"
    config.write_text(config.read_text(encoding="utf8").replace("METRON | ON", "METRON | OFF"),
                      encoding="utf8")
    monkeypatch.setattr(sys, "argv", ["chapter_baseline", "compare", str(chapter)])
    cb.main()
    assert json.loads(capsys.readouterr().out)["source"] == "off"
    assert not cb.record_path(chapter).exists()


def test_offer_followed_by_tag(tmp_path, chapter):
    cp.offer_status(tmp_path, "default")
    cp.offer_status(tmp_path, "shown")
    config = tmp_path / "config.md"
    config.write_text(config.read_text(encoding="utf8").replace("PREVIEW | OFF", "PREVIEW | TAG"),
                      encoding="utf8")
    assert cp.offer_status(tmp_path, "TAG")["answer"] == "TAG"
    assert not cp.offer_status(tmp_path)["offer"]
    item, error = cp.pending_work_item(tmp_path)
    assert error is None and item["status"] == "not_started"


def test_protection_survives_multiple_saves(chapter, tmp_path):
    chapter.write_bytes("一\n二\n三\n".encode())
    cb.record(chapter, cb.digest(chapter.read_bytes()), "publish")
    chapter.write_bytes("一\n手直し\n三\n".encode())
    draft = tmp_path / "candidate.md"
    draft.write_text("一\n手直し\n第三\n", encoding="utf8")
    cb.save(chapter, cb.compare(chapter)["current"], draft)
    draft.write_text("一\n二\n第三\n", encoding="utf8")
    with pytest.raises(ValueError, match="重なります"):
        cb.save(chapter, cb.compare(chapter)["current"], draft)
    cb.finish(chapter, cb.compare(chapter)["current"])
    result = cb.save(chapter, cb.compare(chapter)["current"], draft)
    assert Path(result["backup"]).is_file()
    assert result["current"] == cb.digest(chapter.read_bytes())


def test_measurement_and_publish_protection(chapter, tmp_path):
    from writing_bridge.errors import BridgeError
    chapter.write_bytes(b"a\nb\nc\n")
    cb.record(chapter, cb.digest(chapter.read_bytes()), "publish")
    chapter.write_bytes(b"a\r\nb\r\nc\r\n")
    assert not cb.compare(chapter)["changed"]
    chapter.write_bytes(b"a\nmanual\nc\n")
    old = tmp_path / "backup"
    old.write_bytes(chapter.read_bytes())
    original_record = cb.record_path(chapter).read_bytes()
    cb.record_publish(chapter, cb.digest(chapter.read_bytes()), "publish", old)
    assert cb.record_path(chapter).read_bytes() == original_record
    proposed = "intro\na\nmanual\nc\n"
    cb.publish_guard(chapter, proposed)
    chapter.write_bytes(proposed.encode())
    cb.record_publish(chapter, cb.digest(chapter.read_bytes()), "publish", old)
    assert cb.compare(chapter)["protected"] == [(2, 3)]
    reverted = proposed.replace("manual", "b")
    with pytest.raises(BridgeError):
        cb.publish_guard(chapter, reverted)
    cb.publish_guard(chapter, reverted, approved=True)


def test_branch_does_not_offer(tmp_path):
    branch = tmp_path / "167a_改訂"
    branch.mkdir()
    assert not cp.offer_status(branch)["offer"]


def test_preserve_deletion_after_save(chapter, tmp_path):
    chapter.write_bytes(b"a\nb\nc\nd\n")
    cb.record(chapter, cb.digest(chapter.read_bytes()), "publish")
    chapter.write_bytes(b"a\nc\nd\n")
    draft = tmp_path / "draft"
    draft.write_bytes(b"a\nc\nD\n")
    cb.save(chapter, cb.digest(chapter.read_bytes()), draft)
    draft.write_bytes(b"a\nb\nc\nD\n")
    with pytest.raises(ValueError):
        cb.save(chapter, cb.digest(chapter.read_bytes()), draft)
