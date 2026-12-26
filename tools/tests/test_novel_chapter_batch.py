import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import novel_chapter_batch as batch


def write(root, name, text):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf8")


def design(*events):
    return "## 章構成\n" + "".join(
        f"### 第{i}章\n**確定出来事**:\n" +
        "".join(f"{j}. {s}\n" for j, s in enumerate(event.split("・"), 1))
        for i, event in enumerate(events, 1))


def progress(root):
    return ("- **出来事同期**: 第1章・第2章 更新 op=case\n"
            + batch.counts.format_table(batch.counts.measure_chapters(root), measured_on="2026-12-22"))


@pytest.fixture
def work(tmp_path):
    write(tmp_path, "config.md", "## 基本情報\n|項目|値|\n|---|---|\n| METRON | OFF |\n")
    write(tmp_path, batch.DESIGN, design("封筒", "切符・駅"))
    write(tmp_path, batch.META, "旧版\n")
    write(tmp_path, "_novel_text/novel_text01.md", "封筒\n")
    write(tmp_path, "_novel_text/novel_text02.md", "切符\n駅\n")
    return tmp_path


def stage(work):
    record = work / "_work/chapter_arrange/case"
    batch.prepare(work, record, 1, 2)
    after = record / "after"
    write(after, batch.DESIGN, design("封筒・切符", "駅"))
    write(after, "_novel_text/novel_text01.md", "封筒\n切符\n")
    write(after, "_novel_text/novel_text02.md", "駅\n")
    write(after, batch.META, progress(after))
    with (record / "mapping.md").open("a", encoding="utf8") as stream:
        stream.write("承認範囲: 第1〜2章の切符を前倒し\n照合済み: 発見と翌朝の駅\n")
    return record


def invoke(work, action, token=None):
    args = [action, str(work), "case"]
    if token:
        args.extend(["--approved", token])
    return batch.main(args)


def test_watchlist_preserved(work, capsys):
    import writing_watchlist as wl
    wl.main(["put", "--work", str(work), "--cue", "間", "--level", "多用注意", "--condition", "連続"])
    capsys.readouterr()
    original = (work / batch.META).read_text(encoding="utf8")
    section = wl.section(original)
    record = stage(work)
    after = record / "after"
    for damaged in ("", section.replace("連続", "変更"), section.replace("作者指示", "履歴改変")):
        write(after, batch.META, progress(after) + "\n" + damaged)
        assert invoke(work, "check") == 1
        assert "注意表現" in capsys.readouterr().err
        assert (work / batch.META).read_text(encoding="utf8") == original
    write(after, batch.META, progress(after) + "\n" + section)
    assert invoke(work, "check") == 0
    assert invoke(work, "apply", json.loads(capsys.readouterr().out)["approval"]) == 0
    assert wl.section((work / batch.META).read_text(encoding="utf8")) == section


def test_apply_and_repeat(work, capsys):
    old = batch.inventory(work)
    record = stage(work)
    assert invoke(work, "check") == 0
    data = json.loads(capsys.readouterr().out)
    assert set(data["evidence"]["after"]) == {"第1章", "第2章"}
    assert batch.inventory(work) == old
    assert invoke(work, "apply", data["approval"]) == 0
    assert batch.inventory(work) == batch.inventory(record / "after")
    assert batch.inventory(record / "before") == old
    assert not batch.pending.collect(work).work_items
    assert invoke(work, "apply", data["approval"]) == 1
    assert invoke(work, "recover") == 1


@pytest.mark.parametrize("crash", [False, True])
def test_interrupt_at_second_chapter(work, monkeypatch, crash):
    record = stage(work)
    token = batch.run(work, record, "check")["approval"]
    old = batch.inventory(work)
    real = batch.install

    def interrupt(root, source, name, expected, target):
        if name.endswith("02.md") and source.name == "after":
            if crash:
                raise KeyboardInterrupt()
            raise OSError("書込中断")
        real(root, source, name, expected, target)

    monkeypatch.setattr(batch, "install", interrupt)
    if crash:
        with pytest.raises(KeyboardInterrupt):
            invoke(work, "apply", token)
        assert batch.inventory(work) != old
        assert batch.pending.collect(work).work_items[0].detail == "未完了"
        assert invoke(work, "apply", token) == 1
        assert invoke(work, "recover") == 0
    else:
        assert invoke(work, "apply", token) == 1
    assert batch.inventory(work) == old
    assert not batch.pending.collect(work).work_items


@pytest.mark.parametrize("name,text", [
    ("_novel_text/novel_text01.md", "封筒\n切符\n切符\n"),
    ("_novel_text/novel_text02.md", "駅に行く\n"),
    (batch.DESIGN, design("封筒", "切符・駅")),
    (batch.META, "- **出来事同期**: op=case\n"),
    ("config.md", "変更\n"),
])
def test_reject_partial_or_lost_events(work, name, text):
    record = stage(work)
    write(record / "after", name, text)
    assert invoke(work, "check") == 1


def test_stale_and_external_change(work):
    record = stage(work)
    token = batch.run(work, record, "check")["approval"]
    write(record / "after", batch.META, progress(record / "after") + "\n追記\n")
    assert invoke(work, "apply", token) == 1
    write(work, batch.META, "外部変更")
    assert invoke(work, "recover") == 1
    assert batch.read(work / batch.META) == "外部変更"


def test_split_then_renumber(work):
    write(work, batch.DESIGN, design("封筒", "切符・駅", "旅立ち"))
    write(work, "_novel_text/novel_text03.md", "旅立ち\n")
    record = stage(work)
    after = record / "after"
    write(after, batch.DESIGN, design("封筒", "切符", "駅", "旅立ち"))
    write(after, "_novel_text/novel_text01.md", "封筒\n")
    write(after, "_novel_text/novel_text02.md", "切符\n")
    write(after, "_novel_text/novel_text03.md", "駅\n")
    write(after, "_novel_text/novel_text04.md", "旅立ち\n")
    write(after, batch.META, progress(after))
    check = batch.run(work, record, "check")
    assert invoke(work, "apply", check["approval"]) == 0
    assert batch.inventory(work) == batch.inventory(after)


def test_process_death_after_one_write(work):
    import subprocess

    record = stage(work)
    token = batch.run(work, record, "check")["approval"]
    script = """
import os,sys
import novel_chapter_batch as b
real = b.install
def die(*args):
    real(*args)
    os._exit(77)
b.install = die
sys.exit(b.main())
"""
    result = subprocess.run([sys.executable, "-c", script, "apply", str(work), "case", "--approved", token],
                            cwd=Path(batch.__file__).parent, timeout=30)
    assert result.returncode == 77
    assert batch.story.NovelPaths(work).lock.exists()
    assert batch.inventory(work) != batch.inventory(record / "before")
    assert invoke(work, "recover") == 0
    assert not batch.story.NovelPaths(work).lock.exists()
    assert batch.inventory(work) == batch.inventory(record / "before")


def test_merge_and_restore_deleted_file(work, monkeypatch):
    record = stage(work)
    after = record / "after"
    write(after, batch.DESIGN, design("封筒・切符・駅"))
    write(after, "_novel_text/novel_text01.md", "封筒\n切符\n駅\n")
    (after / "_novel_text/novel_text02.md").unlink()
    write(after, batch.META, progress(after))
    check = batch.run(work, record, "check")
    real = batch.install

    def fail(root, source, name, expected, target):
        if source == after and name == batch.META:
            raise OSError("進捗保存に失敗")
        real(root, source, name, expected, target)

    monkeypatch.setattr(batch, "install", fail)
    assert invoke(work, "apply", check["approval"]) == 1
    assert batch.inventory(work) == batch.inventory(record / "before")


def test_split_files_and_unique_evidence(work):
    record = stage(work)
    after = record / "after"
    (after / "_novel_text/novel_text01.md").unlink()
    write(after, "_novel_text/novel_text01_1.md", "封筒\n")
    write(after, "_novel_text/novel_text01_2.md", "切符\n")
    write(after, batch.META, progress(after))
    data = batch.run(work, record, "check")
    assert len(data["evidence"]["after"]["第1章"]["input_text_sha256"]) == 2
    assert invoke(work, "apply", data["approval"]) == 0
    assert batch.inventory(work) == batch.inventory(after)


def test_status_tail(work):
    with (work / "config.md").open("a", encoding="utf8") as stream:
        stream.write("| CHAPTER_STATUS | TEXT |\n| CHAPTER_STATUS_STYLE | diff |\n")
    tail = "\n<!-- status:begin -->\n更新\n<!-- status:end -->\n"
    for file in (work / "_novel_text").glob("*.md"):
        file.write_text(batch.read(file) + tail, encoding="utf8")
    record = stage(work)
    assert invoke(work, "check") == 1
    after = record / "after"
    for file in (after / "_novel_text").glob("*.md"):
        file.write_text(batch.read(file) + tail, encoding="utf8")
    write(after, batch.META, progress(after))
    assert invoke(work, "check") == 0


def test_fixed_dialogue_moves_with_draft(work):
    mark = "（確定台詞「切符」）"
    write(work, batch.DESIGN, design("封筒", mark + "・駅"))
    write(work, "_novel_text/novel_text02.md", "「切符」\n駅\n")
    record = stage(work)
    after = record / "after"
    write(after, "_novel_text/novel_text01.md", "封筒\n「切符」\n")
    write(after, batch.META, progress(after))
    assert invoke(work, "check") == 1
    write(after, batch.DESIGN, design("封筒・" + mark, "駅"))
    assert invoke(work, "check") == 0


@pytest.mark.parametrize("name", ["writing/ch01-01/run/request.json", "metron/ch01-01/beats.yaml",
                                  "chapter_arrange/old/mapping.md"])
def test_active_blocks_prepare(work, name):
    write(work / "_work", name, "状態: 未完了\n")
    assert batch.main(["prepare", str(work), "case", "--first", "1", "--last", "2"]) == 1
    assert not (work / "_work/chapter_arrange/case").exists()


def test_foreign_lock_is_not_removed(work):
    stage(work)
    paths = batch.story.NovelPaths(work)
    lock = batch.story.acquire_lock(paths, "other")
    lock.close_fd()
    assert invoke(work, "recover") == 1
    assert paths.lock.exists()
    assert batch.story.unlink_owned_lock(batch.story.hold_existing_lock(paths))


def test_on_cannot_bypass_publish(work):
    write(work, "config.md", "## 基本情報\n|項目|値|\n|---|---|\n| METRON | ON |\n")
    with pytest.raises(ValueError, match="publish"):
        stage(work)


def test_no_changes_if_pending_appears_after_check(work):
    record = stage(work)
    data = batch.run(work, record, "check")
    assert dict(old=2, new=1, old_lines=[1, 1], new_lines=[2, 2]) in data["evidence"]["transfers"]
    write(work, "_work/chapter_arrange/another/mapping.md", "状態: 準備中\n")
    assert invoke(work, "apply", data["approval"]) == 1
    assert batch.inventory(work) == batch.inventory(record / "before")


def test_inspect_scenes_is_read_only(work, capsys):
    write(work, "_work/metron/ch02-001/contract.yaml", "scene_id: ch02-001\n")
    assert batch.main(["inspect", str(work)]) == 0
    scene = json.loads(capsys.readouterr().out)["scenes"][0]
    assert scene["materials"] == ["contract.yaml"] and scene["chapter"] == 2
    assert not (work / "_work/chapter_arrange").exists()


def test_interrupted_foreign_edit_never_overwritten(work, monkeypatch):
    record = stage(work)
    token = batch.run(work, record, "check")["approval"]
    real = batch.install

    def stop(*args):
        real(*args)
        raise KeyboardInterrupt()

    monkeypatch.setattr(batch, "install", stop)
    with pytest.raises(KeyboardInterrupt):
        invoke(work, "apply", token)
    monkeypatch.setattr(batch, "install", real)
    write(work, "_novel_text/novel_text01.md", "他の編集\n")
    assert invoke(work, "recover") == 1
    assert batch.read(work / "_novel_text/novel_text01.md") == "他の編集\n"
    assert batch.pending.collect(work).work_items[0].detail == "未完了"


def test_existing_payoff_plan_cannot_disappear(work):
    write(work, "proposal.md", "## 読者の期待\n指定なし（検討済み・固定しない）\n")
    plan = "## 読者の期待と回収計画\n指定なし（検討済み・固定しない）\n"
    write(work, batch.DESIGN, plan + batch.read(work / batch.DESIGN))
    record = stage(work)
    assert invoke(work, "check") == 1
    after = record / "after"
    write(after, batch.DESIGN, plan + batch.read(after / batch.DESIGN))
    assert invoke(work, "check") == 0


def test_lost_backup_stops_apply(work):
    record = stage(work)
    token = batch.run(work, record, "check")["approval"]
    before = batch.inventory(work)
    (record / "before" / "_novel_text/novel_text01.md").unlink()
    assert invoke(work, "apply", token) == 1
    assert batch.inventory(work) == before


def titled(root, n, text, title="章題", prefix=""):
    write(root, f"_novel_text/novel_text{n:02d}.md", f"{prefix}# 第{n}章　{title}\n\n{text}\n")


@pytest.mark.parametrize("action", ["advance", "merge", "split"])
def test_titled_chapters_and_renumbering(work, action):
    write(work, batch.DESIGN, design("封筒", "切符・駅", "旅立ち"))
    for n, text in enumerate(["封筒", "切符\n駅", "旅立ち"], 1):
        titled(work, n, text)
    record = stage(work)
    after = record / "after"
    if action == "merge":
        events = ["封筒・切符・駅", "旅立ち"]
        (after / "_novel_text/novel_text03.md").unlink()
    elif action == "split":
        events = ["封筒", "切符", "駅", "旅立ち"]
    else:
        events = ["封筒・切符", "駅", "旅立ち"]
    for n, event in enumerate(events, 1):
        titled(after, n, event.replace("・", "\n"), "変更後" if n == 1 else "章題")
    write(after, batch.DESIGN, design(*events))
    write(after, batch.META, progress(after))
    check = batch.run(work, record, "check")
    review = check["review"]["要確認"]
    assert review["_novel_text/novel_text01.md"]["heading"]["after"] == "# 第1章　変更後"
    assert invoke(work, "apply", check["approval"]) == 0
    assert batch.inventory(work) == batch.inventory(after)


def test_wrong_title_after_renumbering(work):
    write(work, batch.DESIGN, design("封筒", "切符・駅", "旅立ち"))
    titled(work, 3, "旅立ち")
    record = stage(work)
    after = record / "after"
    (after / "_novel_text/novel_text03.md").rename(after / "_novel_text/novel_text04.md")
    write(after, batch.DESIGN, design("封筒", "切符", "駅", "旅立ち"))
    titled(after, 1, "封筒")
    titled(after, 2, "切符")
    titled(after, 3, "駅")
    write(after, batch.META, progress(after))
    with pytest.raises(ValueError, match="章見出し"):
        batch.run(work, record, "check")


def test_layout_and_required_section_diffs(work):
    titled(work, 1, "封筒", prefix="---\nname: test\n---\n")
    write(work, batch.DESIGN, batch.read(work / batch.DESIGN) + "## 必須\n鍵を渡す。\n")
    record = stage(work)
    review = batch.run(work, record, "check")["review"]["要確認"]
    changes = review["_novel_text/novel_text01.md"]
    assert changes["heading"]["after"] == ""
    assert changes["blank_lines"] == {"before": [1], "after": []}
    assert "name: test" in changes["front_matter"]["before"]
    assert "-## 必須" in review[batch.DESIGN] and "-旧版" in review[batch.META]


@pytest.mark.parametrize("bad", ["切符", "封筒・切符・父が死ぬ"])
def test_design_event_loss_or_invention_requires_explicit_changes(work, bad):
    record = stage(work)
    write(record / "after", batch.DESIGN, design(bad, "駅"))
    with pytest.raises(ValueError, match="章項"):
        batch.run(work, record, "check")


def test_explicit_design_only_correction_bound_to_check(work):
    record = stage(work)
    write(record / "after", batch.DESIGN, design("封筒を取る・切符", "駅"))
    changes = [dict(old="1.1", new=None, text="封筒"), dict(old=None, new="1.1", text="封筒を取る")]
    write(record, "changes.json", json.dumps(changes))
    check = batch.run(work, record, "check")
    assert check["evidence"]["changes"] == changes
    write(record, "changes.json", json.dumps(changes[::-1]))
    assert invoke(work, "apply", check["approval"]) == 1


def test_prepare_failure_does_not_block_next_attempt(work, monkeypatch):
    real = batch.story.atomic_write_bytes

    def fail(path, data):
        if path.name == "base.json":
            raise OSError("中断")
        real(path, data)

    before = batch.inventory(work)
    monkeypatch.setattr(batch.story, "atomic_write_bytes", fail)
    with pytest.raises(OSError):
        stage(work)
    assert not batch.pending.collect(work).work_items
    monkeypatch.setattr(batch.story, "atomic_write_bytes", real)
    assert batch.main(["prepare", str(work), "retry", "--first", "1", "--last", "2"]) == 0
    assert batch.inventory(work) == before


def test_cancel_legacy_incomplete_prepare(work):
    before = batch.inventory(work)
    write(work, "_work/chapter_arrange/case/mapping.md", "状態: 準備中\n旧対象: 第1〜2章\n")
    assert invoke(work, "recover") == 0
    assert not batch.pending.collect(work).work_items
    assert batch.inventory(work) == before
