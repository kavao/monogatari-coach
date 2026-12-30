import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import novel_finish_next as finish
import pytest


def put(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


@pytest.fixture
def work(tmp_path):
    put(tmp_path / "config.md", "## 基本情報\n\n| 項目 | 値 |\n| --- | --- |\n| METRON | OFF |\n")
    put(tmp_path / "_novel_text/novel_text03.md", "# 第3章\n\n" + "あ" * 900 + "\n")
    return tmp_path


def loop(work, state="未完了", step="採否表後", extra=""):
    return put(work / "_work/reader/20261217/loop_0900/loop.md",
               f"対象章: 3\n状態: {state}\n次の段: {step}\n{extra}")


def test_complete_requires_matching_hash_and_unfinished_takes_priority(work):
    digest = hashlib.sha256((work / "_novel_text/novel_text03.md").read_bytes()).hexdigest()
    loop(work, "完了", "", f"仕上げ本文SHA256: {digest}\n")
    assert finish.decide(work, 3)["status"] == "complete"
    put(work / "_novel_text/novel_text03.md", "変わった本文")
    assert finish.decide(work, 3)["next_step"] == "本文の版を確認"
    loop(work, "完了", "")
    assert finish.decide(work, 3)["status"] == "wait"
    loop(work, extra="再判定待ち: なし\n")
    assert finish.decide(work, 3)["next_step"] == "採否表後"


def test_partial_approval_then_rejected_rejudges(work):
    p = loop(work, step="確認待ちの解消", extra="再判定待ち: あり\n")
    triage = p.parent / "triage_r1.md"
    header = "| 区分 | どこ | 内容 | メモ |\n| --- | --- | --- | --- |\n"
    adopted = "| 承認（子エピソード） | 第3章 提案1-1 | 布 | [段] 保存: ch03-001/run-0006 [段] 検証: OK [段] 同期: op-1 [反映済み] |\n"
    put(triage, header + adopted + "| 保留（子エピソード） | 第3章 提案1-2 | 釘 | |\n")
    assert finish.decide(work, 3, 1000)["status"] == "wait"
    put(triage, header + adopted + "| 却下（子エピソード） | 第3章 提案1-2 | 釘 | |\n")
    assert finish.decide(work, 3, 1000)["status"] != "propose"
    assert finish.decide(work, 3, 1200)["status"] == "propose"


def test_one_off_addition_does_not_reopen_the_old_target(work):
    loop(work, step="追加後の再判定", extra="増量目標字数: 指定なし\n評価2実施済み: はい\n")
    assert finish.decide(work, 3, target=4000)["next_step"] == "仕上げ3小段"


@pytest.mark.parametrize("goal", ["指定なし", "1100", "1200"])
def test_addition_still_waits_for_held_rows(work, goal):
    put(work / "_novel_text/novel_text03.md", "あ" * 1100)
    loop(work, step="追加後の再判定", extra=f"増量目標字数: {goal}\n評価2実施済み: はい\n")
    other = work / "_work/reader/20261216/loop_0800"
    put(other / "loop.md", "対象章: 3\n状態: 完了\n次の段: \n")
    put(other / "triage_r1.md", "| 区分 | どこ | 内容 | メモ |\n| --- | --- | --- | --- |\n"
        "| 保留（子エピソード・承認待ち） | 第3章 提案1-1 | 布 | |\n")
    result = finish.decide(work, 3)
    assert result["status"] == "wait" and result["next_step"] == "返答待ち"
    assert "未返答" in result["reason"]


def test_expansion_resumes_against_fixed_goal(work):
    loop(work, step="追加後の再判定", extra="増量目標字数: 1100\n")
    body = work / "_novel_text/novel_text03.md"
    put(body, "あ" * 1050)
    result = finish.decide(work, 3)
    assert result["status"] == "propose" and result["need"]["missing"] == 50
    put(body, "あ" * 1100)
    assert finish.decide(work, 3)["next_step"] == "評価2"


def test_after_evaluation_two_do_not_evaluate_again(work):
    p = loop(work, step="仕上げ3小段", extra="再判定待ち: あり\n")
    put(p.parent / "triage_r2.md", "| 区分 | どこ | 内容 | メモ |\n| --- | --- | --- | --- |\n")
    assert finish.decide(work, 3, 900)["next_step"] == "仕上げ3小段"


@pytest.mark.parametrize(("record", "expected"), [("はい", "仕上げ3小段"), ("いいえ", "評価2"), ("", "評価2")])
def test_reproposal_inherits_evaluation_two(work, record, expected):
    loop(work, step="追加後の再判定", extra=f"作業種別: 再提案\n評価2実施済み: {record}\n")
    assert finish.decide(work, 3, 900)["next_step"] == expected


def test_decline_reopen_and_two_round_limit(work):
    p = loop(work, step="追加後の再判定")
    triage = p.parent / "triage_r1.md"
    header = "| 区分 | どこ | 内容 | メモ |\n| --- | --- | --- | --- |\n"
    decline = "| 却下（子エピソード） | 第3章 | 不足分 | 足さない |\n"
    put(triage, header + decline)
    assert finish.decide(work, 3, 1000)["next_step"] == "評価2"
    put(triage, header + decline + "| 再提案（子エピソード） | 第3章 | | |\n")
    assert finish.decide(work, 3, 1000)["status"] != "propose"
    assert finish.decide(work, 3, 1200)["status"] == "propose"
    put(triage, header + "| 却下（子エピソード） | 第3章 提案1-1 | 布 | |\n"
        + "| 却下（子エピソード） | 第3章 提案2-1 | 釘 | |\n")
    result = finish.decide(work, 3, 1200)
    assert result["next_step"] == "評価2"
    assert "上限" in result["reason"]


def test_latest_completion_and_multi_file_hash(work):
    digest = finish.chapter_hash(work, 3)
    loop(work, "完了", "", f"仕上げ本文SHA256: {digest}\n")
    newer = work / "_work/reader/20261218/loop_1000/loop.md"
    put(newer, "対象章: 3\n状態: 完了\n次の段:\n")
    assert "ハッシュがない" in finish.decide(work, 3)["reason"]
    put(work / "_novel_text/novel_text03_2.md", "続き")
    assert finish.chapter_hash(work, 3) != digest


def test_unreadable_triage_stops(work):
    p = loop(work, step="追加後の再判定")
    (p.parent / "triage_r1.md").write_bytes(b"\xff")
    assert finish.decide(work, 3, 1000)["status"] == "error"


def test_rejudgement_error_cannot_resume(work):
    loop(work, step="追加後の再判定")
    put(work / "config.md", "## 基本情報\n\n| 項目 | 値 |\n| --- | --- |\n| METRON | INVALID |\n")
    result = finish.decide(work, 3)
    assert result["status"] == "error"
    assert result["next_step"] == "確認"


def test_missing_text_and_completed_reproposal(work):
    assert finish.decide(work, 4)["next_step"] == "対象本文を確認"
    digest = finish.chapter_hash(work, 3)
    loop(work, "完了", "", f"仕上げ本文SHA256: {digest}\n")
    put(work / "_work/reader/20261218/loop_1000/loop.md",
        "対象章: 3\n作業種別: 再提案\n状態: 完了\n次の段:\n")
    assert finish.decide(work, 3)["status"] == "complete"


@pytest.mark.parametrize("stage,expected", [("着手: old", "設計から"), ("着手: old [段] 設計: OK", "保存から")])
def test_interrupted_approval_is_resumed(work, stage, expected):
    p = loop(work)
    put(p.parent / "triage_r1.md", "| 区分 | どこ | 内容 | メモ |\n| --- | --- | --- | --- |\n"
        + f"| 承認（子エピソード） | 第3章 提案1-1 | 布 | [段] {stage} |\n")
    assert expected in finish.decide(work, 3)["next_step"]

def test_finish_recovers_required_length(work):
    from novel_length_judge import judge_chapter
    path = loop(work, step="追加後の再判定")
    put(work / "design_specification.md", "### 第3章\n**分量目安**：1000字")
    judge_chapter(work, 3, loop=path, request="minimum", begin=True, required=1200)
    result = finish.decide(work, 3)
    assert result["request"] == "minimum"
    assert result["status"] == "propose"
    assert result["need"]["chapter_target_source"] == "今回の必須字数"


def test_goal_matching_version_and_legacy_marker(work):
    digest = finish.chapter_hash(work, 3)
    path = work / "_work/reader/20261217/loop.md"
    marker = '- 分量依頼完了 第3章 "goal-3"\n'
    stamp = f"- 仕上げ本文SHA256: {digest}\n"
    put(path, stamp + '- 分量依頼完了 第2章 "goal-2"\n')
    assert finish.decide(work, 3)["status"] == "start"
    put(path, path.read_text("utf8") + marker)
    assert finish.decide(work, 3)["status"] == "wait"
    put(path, stamp + marker)
    assert finish.decide(work, 3)["status"] == "complete"
    put(work / "_novel_text/novel_text03.md", "差し替え")
    assert finish.decide(work, 3)["status"] == "wait"


def test_goal_unfinished_and_conflict(work):
    from novel_length_judge import judge_chapter
    digest = finish.chapter_hash(work, 3)
    path = put(work / "_work/reader/20261217/loop.md", "")
    judge_chapter(work, 3, loop=path, request="r", begin=True)
    assert finish.decide(work, 3)["status"] == "wait"
    with path.open("a", encoding="utf8") as out:
        out.write(f'- 仕上げ本文SHA256: {digest}\n- 分量依頼完了 第3章 "r"\n')
    assert finish.decide(work, 3)["status"] == "complete"
    loop(work, "完了", "", "仕上げ本文SHA256: bad\n")
    assert finish.decide(work, 3)["status"] == "wait"
    loop(work, step="評価2")
    assert finish.decide(work, 3)["next_step"] == "評価2"


@pytest.mark.parametrize("header, template", [
    ("区分 | どこ | 内容 | メモ", "{kind} | 第3章 提案1-1 | 駅 | {memo}"),
    ("No | 区分 | どこ | 内容 | メモ", "1 | {kind} | 第3章 提案1-1 | 駅 | {memo}"),
    ("番号 | どこ | 指摘 | 区分 | 扱い | メモ", "1 | 第3章 提案1-1 | 駅 | {kind} | 案 | {memo}"),
    ("No | メモ | 箇所 | 区分 | 扱い", "1 | {memo} | 第3章 提案1-1 | {kind} | 駅"),
])
def test_goal_uses_triage_headers_even_when_finished(work, header, template):
    from novel_sub_episode_need import read_triage
    folder = work / "_work/reader/20261217"
    digest = finish.chapter_hash(work, 3)
    put(folder / "loop.md", f'- 仕上げ本文SHA256: {digest}\n- 分量依頼完了 第3章 "g"\n')
    table = "## 第3章 第1回\n| " + header + " |\n|" + "---|" * len(header.split("|")) + "\n"
    def set_row(kind, memo=""):
        put(folder / "triage.md", table + "| " + template.format(kind=kind, memo=memo) + " |\n")
        return finish.decide(work, 3)
    assert set_row("保留（子エピソード・承認待ち）")["status"] == "wait"
    assert read_triage(work, 3)[0].held == 1
    assert read_triage(work, 2)[0].held == 0
    assert set_row("保留（矛盾修正・承認待ち）")["status"] == "wait"
    old = set_row("保留（加筆案・承認待ち）→ 承認（2026-12-09）")
    assert old["status"] == "wait" and "元の判断" in old["next_step"]
    assert set_row("承認（子エピソード）")["status"] != "complete"
    assert set_row("却下（子エピソード）", "足さない")["status"] == "complete"
    assert read_triage(work, 3)[0].declined


def test_multiple_tables_do_not_share_column_positions(work):
    from novel_sub_episode_need import read_triage
    put(work / "_work/reader/20261217/triage.md",
        "## 第3章 第1回\n| No | どこ | 区分 | メモ |\n|---|---|---|---|\n"
        "| 1 | 提案1-1 | 見送り | 保留（子エピソード・承認待ち） |\n"
        "## 第4章 第1回\n| 区分 | どこ | メモ |\n|---|---|---|\n"
        "| 保留（子エピソード・承認待ち） | 提案1-1 | |\n")
    assert read_triage(work, 3)[0].held == 0
    assert read_triage(work, 4)[0].held == 1
    assert finish.decide(work, 3)["status"] == "start"
