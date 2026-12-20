"""設計上の分量目安だけでは子エピソードを提案しない。"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from novel_char_count import count_chars
from novel_length_judge import judge_chapter
from novel_sub_episode_need import judge


@pytest.mark.parametrize("chars", [5580, 5400, 5100, 5099, 4134])
def test_off_estimated_length_does_not_propose(tmp_path, chars):
    work = tmp_path / "900_baseline"
    text_dir = work / "_novel_text"
    text_dir.mkdir(parents=True)
    (work / "config.md").write_text(
        "## 基本情報\n\n| 項目 | 値 |\n| --- | --- |\n| METRON | OFF |\n",
        encoding="utf-8",
    )
    (work / "design_specification.md").write_text(
        "## 章構成\n\n### 第1章 駅まで\n\n**分量目安**: 6,000字\n\n1. 駅へ行く。\n",
        encoding="utf-8",
    )
    prefix = "# 第1章\n\n"
    text = prefix + "あ" * (chars - count_chars(prefix, strip_fm=True))
    (text_dir / "novel_text01.md").write_text(text, encoding="utf-8")

    length = judge_chapter(work, 1)
    proposal = judge(work, 1)

    assert length.chars == chars
    assert proposal.status == "案なし"
    assert proposal.need_total == 0
    assert proposal.chapter_target_source == "設計の分量目安"

    assert not length.can_deepen
    assert length.complete == (chars >= 5100)
    assert proposal.coverage == length.coverage == ("不要" if chars >= 5100 else "要確認")


@pytest.fixture
def draft(tmp_path):
    work = tmp_path / "901_station"
    folder = work / "_novel_text"
    folder.mkdir(parents=True)
    (work / "config.md").write_text("## 基本情報\n\n| 項目 | 値 |\n| --- | --- |\n| METRON | OFF |\n", "utf8")
    (work / "design_specification.md").write_text(
        "### 第1章\n**分量目安**：6000字\n1. 切符を渡す。\n### 第2章\n返事を聞く。", "utf8")
    chapter = folder / "novel_text01.md"
    chapter.write_text("あ" * 5000, "utf8")
    (folder / "novel_text02.md").write_text("「行くよ」", "utf8")
    loop = work / "loop.md"
    loop.write_text("次の段=評価2\n", "utf8")
    return work, chapter, dict(loop=loop, request="draft1")


def test_check_is_bound_to_reviewed_version(draft):
    work, chapter, args = draft
    result = judge_chapter(work, 1, begin=True, **args)
    assert result.coverage == "要確認"
    checked = judge_chapter(work, 1, coverage="ok", version=result.version, **args)
    assert checked.complete and checked.target_status == "below"
    assert judge_chapter(work, 1, **args).coverage == "ok"
    assert judge(work, 1, **args).coverage == "ok"
    chapter.write_text("い" * 5000, "utf8")
    changed = judge_chapter(work, 1, **args)
    assert changed.coverage == "要確認" and not changed.complete
    with pytest.raises(ValueError):
        judge_chapter(work, 1, coverage="ok", version=result.version, **args)
    missing = judge_chapter(work, 1, coverage="missing", missing_items=[1], version=changed.version, **args)
    assert not missing.complete and not missing.can_deepen
    assert chapter.with_name("novel_text02.md").read_text("utf8") == "「行くよ」"


def test_minimum_is_strict_and_scoped(draft):
    work, chapter, args = draft
    initial = judge_chapter(work, 1, required=6000, begin=True, **args)
    assert not initial.can_deepen and initial.cap == 5750
    chapter.write_text("え" * 5999, "utf8")
    assert not judge_chapter(work, 1, **args).complete
    assert judge(work, 1, **args).chapter_status == "below"
    assert judge_chapter(work, 1, target=6000).complete
    assert judge_chapter(work, 2, begin=True, **args).target is None
    assert judge_chapter(work, 1, loop=args["loop"], request="other", begin=True, author="清書して").complete
    assert args["loop"].read_text("utf8").startswith("次の段=評価2")
    design = work / "design_specification.md"
    design.write_text("### 第1章\n**分量目安**：3000字\n**必須字数**：6000字", "utf8")
    assert not judge_chapter(work, 1).complete
    assert judge_chapter(work, 1, required=5999).complete


def test_cap_and_held_proposal(draft):
    work, chapter, args = draft
    first = judge_chapter(work, 1, deepen=True, begin=True, **args)
    assert first.can_deepen and first.remaining == 750
    chapter.write_text("あ" * 5750, "utf8")
    resumed = judge_chapter(work, 1, begin=True, **args)
    assert resumed.base_version == first.base_version and resumed.remaining == 0 and not resumed.can_deepen
    with pytest.raises(ValueError):
        judge_chapter(work, 1, **args, required=8000)
    other = dict(loop=args["loop"], request="later")
    assert judge_chapter(work, 1, deepen=True, begin=True, author="もう少し深めて", **other).remaining == 862
    folder = work / "_work/reader/20261217/loop_1200"
    folder.mkdir(parents=True)
    triage = folder / "triage_r1.md"
    row = "| 保留（子エピソード・承認待ち） | 第1章 提案1-1 | 駅で | |"
    triage.write_text("# 第1章 採否表\n\n| 区分 | どこ | 内容 | メモ |\n| --- | --- | --- | --- |\n" + row, "utf8")
    assert not judge_chapter(work, 1, **other).can_deepen
    assert judge(work, 1, **other).triage.held == 1
    assert triage.read_text("utf8").endswith(row)

def test_cli_resume_with_fictional_scene(draft):
    work, chapter, args = draft
    tools = Path(__file__).resolve().parents[1]
    shared = [str(work), "--chapter", "1", "--loop", str(args["loop"]),
              "--request", "station", "--json"]

    def run(tool, code, *extra):
        result = subprocess.run(
            [sys.executable, "-X", "utf8", str(tools / tool), *shared, *extra],
            capture_output=True, encoding="utf8", check=False,
        )
        assert result.returncode == code, result.stderr
        return json.loads(result.stdout)

    length = "novel_length_judge.py"
    proposal = "novel_sub_episode_need.py"
    chapter.write_text("駅で用事を済ませた。", "utf8")
    first = run(length, 1, "--begin")
    assert first["coverage"] == "要確認"
    run(length, 1, "--coverage", "missing", "--missing-items", "1", "--version", first["version"])
    assert run(proposal, 0)["coverage"] == "missing"
    scene = "改札の前で、私は弟の手に切符を押し込んだ。\\n「行く？」"
    chapter.write_text(scene, "utf8")
    revised = run(length, 1)
    assert revised["coverage"] == "補修後確認"
    run(length, 0, "--coverage", "ok", "--version", revised["version"])
    assert run(length, 0)["complete"]
    final = run(proposal, 0)
    assert final["status"] == "案なし" and final["need_total"] == 0
    assert chapter.read_text("utf8") == scene
    assert chapter.with_name("novel_text02.md").read_text("utf8") == "「行くよ」"


def test_adjustment_threshold_and_legacy_resume(draft):
    work, chapter, args = draft
    assert not judge_chapter(work, 1, target=7000).can_deepen
    assert judge_chapter(work, 1, target=6000).can_deepen
    assert not judge_chapter(work, 1, required=6000).can_deepen
    with pytest.raises(ValueError, match="記録がありません"):
        judge_chapter(work, 1, **args)
    assert args["loop"].read_text("utf8") == "次の段=評価2\n"
    judge_chapter(work, 1, begin=True, **args)
    design = work / "design_specification.md"
    design.write_text("### 第1章\n**必須字数**：5001字", "utf8")
    assert not judge_chapter(work, 1, **args).complete
    assert judge(work, 1, **args).chapter_target_source == "設計の必須字数"

def test_one_repair_even_if_tolerance_reached(draft):
    work, chapter, args = draft
    before = judge_chapter(work, 1, begin=True, **args)
    with pytest.raises(ValueError):
        judge_chapter(work, 1, coverage="missing", missing_items=[2], version=before.version, **args)
    judge_chapter(work, 1, coverage="missing", missing_items=[1], version=before.version, **args)
    chapter.write_text("い" * 5400, "utf8")
    after = judge_chapter(work, 1, **args)
    assert after.coverage == "補修後確認" and not after.complete
    judge_chapter(work, 1, coverage="missing", version=after.version, **args)
    chapter.write_text("う" * 6000, "utf8")
    result = judge_chapter(work, 1, **args)
    assert result.coverage == "報告" and not result.complete and not result.can_deepen


def test_changed_id_or_day_does_not_renew_cap(draft):
    work, chapter, args = draft
    first = judge_chapter(work, 1, begin=True, **args)
    chapter.write_text("え" * first.cap, "utf8")
    later = work / "_work/reader/20261221/loop.md"
    later.parent.mkdir(parents=True)
    for path in (args["loop"], later):
        with pytest.raises(ValueError, match="draft1"):
            judge_chapter(work, 1, begin=True, loop=path, request="other", deepen=True)
    resumed = judge_chapter(work, 1, begin=True, loop=later, request="other", author="仕上げて")
    assert resumed.cap == first.cap
    assert judge_chapter(work, 1, begin=True, loop=later, request="fresh",
                         author="描写を深めて", deepen=True).base_chars == first.cap


def test_design_bookkeeping_keeps_coverage(draft):
    work, chapter, args = draft
    first = judge_chapter(work, 1, begin=True, **args)
    judge_chapter(work, 1, coverage="ok", version=first.version, **args)
    design = work / "design_specification.md"
    spec = design.read_text("utf8").replace("### 第2章", "**実文字数**：5000字\n状態：完了\n### 第2章")
    design.write_text(spec + "\n1. 返事をする。", "utf8")
    assert judge_chapter(work, 1, **args).complete
    design.write_text(spec.replace("切符", "手紙"), "utf8")
    assert judge_chapter(work, 1, **args).coverage == "要確認"


def test_bad_estimate_only_falls_back_to_metron_floor(draft, monkeypatch):
    work, _, _ = draft
    monkeypatch.setattr("novel_length_judge.scene_floors", lambda *_: ([("ch01-a", 4500)], []))
    design = work / "design_specification.md"
    for field, allowed in [("分量目安", True), ("必須字数", False)]:
        design.write_text(f"### 第1章\n**{field}**：標準", "utf8")
        assert judge_chapter(work, 1).complete is allowed


def test_story_need_is_separate_from_shortage(draft):
    work, chapter, args = draft
    chapter.write_text("い" * 5400, "utf8")
    assert judge(work, 1).presented == 0
    reason = "弟が切符を受け取る行動がなければ、その後の選択が成立しない"
    assert judge(work, 1, story_reason=reason).presented == 1
    path = work / "_work/reader/20261220/loop_1000"
    path.mkdir(parents=True)
    (path / "triage_r1.md").write_text(
        "# 第1章 採否表\n\n| 区分 | どこ | 内容 | メモ |\n| --- | --- | --- | --- |\n"
        "| 保留（子エピソード・承認待ち） | 第1章 提案1-1 | 駅で | |", "utf8")
    assert judge(work, 1, story_reason=reason).presented == 0


@pytest.mark.parametrize("goal", [False, True])
def test_same_words_can_start_again_after_completion(draft, goal):
    work, chapter, args = draft
    options = dict(begin=True, deepen=True, author="第1章を深めて")
    first = judge_chapter(work, 1, **args, **options)
    chapter.write_text("え" * first.cap, "utf8")
    later = work / "later" / "loop.md"
    later.parent.mkdir()
    again = dict(loop=later, request="new", **options)
    path = args["loop"]
    old = path.read_text("utf8")
    for header in ("対象章: 1\n状態: 未完了\n", "対象章: 2\n状態: 完了\n"):
        path.write_text(header + old, "utf8")
        with pytest.raises(ValueError, match="draft1"):
            judge_chapter(work, 1, **again)
    if goal:
        path.write_text(old + '- 分量依頼完了 第1章 "draft1"\n', "utf8")
    else:
        path.write_text("対象章: 1\n状態: 完了\n" + old, "utf8")
    assert judge_chapter(work, 1, **again).base_chars == first.cap


def test_read_across_parts_and_change_of_version(draft):
    from novel_chapter_read import read_page
    from novel_finish_next import chapter_hash
    work, chapter, _ = draft
    chapter.write_text("切符を", "utf8")
    second = chapter.with_name("novel_text01_2.md")
    second.write_text("渡した。", "utf8")
    digest = chapter_hash(work, 1)
    page = read_page(work, 1, size=4)
    assert "切符を" in page and "渡" in page and "--start 4" in page
    assert "した。" in read_page(work, 1, 4, digest)
    second.write_text("渡せず。", "utf8")
    with pytest.raises(ValueError):
        read_page(work, 1, 4, digest)
    with pytest.raises(ValueError):
        read_page(work, 1, 4)


def test_first_and_checked_drafts_are_immutable(draft):
    from novel_length_judge import latest_record
    work, chapter, args = draft
    other = chapter.with_name("novel_text01_2.md")
    other.write_bytes("止まった。\r\n".encode())
    first = judge_chapter(work, 1, **args, begin=True, draft="first")
    judge_chapter(work, 1, **args, draft="first")
    other.write_text("止まり、戻った。", "utf8")
    with pytest.raises(ValueError):
        judge_chapter(work, 1, **args, draft="first")
    final = judge_chapter(work, 1, **args, draft="checked")
    record = latest_record(args["loop"], 1)
    assert record["first"]["version"] == first.version == final.base_version
    assert record["checked"]["version"] == final.version != first.version
    assert (work / record["first"]["path"] / other.name).read_bytes() == "止まった。\r\n".encode()
    assert (work / record["checked"]["path"] / other.name).read_bytes() == other.read_bytes()
    other.write_text("変更", "utf8")
    with pytest.raises(ValueError):
        judge_chapter(work, 1, **args, draft="checked")


def test_backup_failure_leaves_loop_and_body_untouched(draft):
    work, chapter, args = draft
    old = args["loop"].read_bytes(), chapter.read_bytes()
    (work / "drafts").write_text("競合", "utf8")
    with pytest.raises(OSError):
        judge_chapter(work, 1, **args, begin=True, draft="first")
    assert old == (args["loop"].read_bytes(), chapter.read_bytes())


def test_verify_read_ranges_requires_latest_full_version(draft):
    from novel_chapter_read import main, verify_ranges
    from novel_finish_next import chapter_hash
    work, chapter, _ = draft
    digest = chapter_hash(work, 1)
    args = [str(work), "--chapter", "1", "--sha256", digest, "--verify", "0:3000", "3000:5000"]
    assert main(args) == 0
    for ranges in (["3000:5000"], ["0:3000"], ["0:3000", "2999:5000"], ["0:5001"]):
        with pytest.raises(ValueError):
            verify_ranges(work, 1, digest, ranges)
    chapter.write_text("い" * 5000, "utf8")
    assert main(args) == 2


def test_existing_finish_cannot_create_checked_draft(draft):
    work, _, args = draft
    judge_chapter(work, 1, begin=True, **args)
    with pytest.raises(ValueError, match="既稿の仕上げ"):
        judge_chapter(work, 1, draft="checked", **args)
    assert not (work / "drafts").exists()
    assert judge_chapter(work, 1, **args).coverage == "要確認"
