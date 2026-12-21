from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import novel_pending_work as pending  # noqa: E402


def touch(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    return path


TRIAGE_HEAD = "# goal 採否表\n\n## 第1回（第4章）\n\n| 区分 | 箇所 | 扱い | メモ |\n|------|------|------|------|\n"


def kinds(result: pending.Result) -> list[tuple[str, int | None]]:
    return [(item.kind, item.chapter) for item in result.chapter_items]


def test_empty_work_has_nothing(tmp_path: Path) -> None:
    result = pending.collect(tmp_path)
    assert result.chapter_items == [] and result.work_items == [] and result.errors == []


def test_character_preview_pending_from_config(tmp_path: Path) -> None:
    touch(
        tmp_path / "config.md",
        "# c\n\n## 基本情報\n\n| 項目 | 内容 |\n|------|------|\n| CHARACTER_PREVIEW | IMAGE |\n",
    )
    result = pending.collect(tmp_path)
    assert [(item.kind, item.next_step) for item in result.work_items] == [
        ("character_preview", "対象の確認")
    ]
    assert result.errors == []


def test_character_preview_unreadable_state_is_error(tmp_path: Path) -> None:
    touch(
        tmp_path / "config.md",
        "# c\n\n## 基本情報\n\n| 項目 | 内容 |\n|------|------|\n| CHARACTER_PREVIEW | TAG |\n",
    )
    path = tmp_path / "_work" / "character_preview" / "state.json"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"\xff\xfe")
    result = pending.collect(tmp_path)
    assert result.work_items == []
    assert result.errors and "読めません" in result.errors[0]


def test_unfinished_loop_and_handoff(tmp_path: Path) -> None:
    day = tmp_path / "_work/reader/20261213"
    touch(day / "loop_0900/loop.md", "対象章: 2\n作業種別: 仕上げ\n状態: 未完了\n次の段: 採否表後\n")
    touch(day / "loop_1000/loop.md", "対象章: 3\n作業種別: 書いて\n状態: 未完了\n次の段: 評価2（手渡し待ち）\n")
    touch(day / "loop_1100/loop.md", "対象章: 4\n作業種別: 書いて\n状態: 完了\n次の段:\n")
    assert kinds(pending.collect(tmp_path)) == [("loop", 2), ("handoff", 3)]


def test_goal_triage_held_and_answered(tmp_path: Path) -> None:
    touch(tmp_path / "_work/reader/20261213/triage.md", TRIAGE_HEAD
          + "| 保留（矛盾修正・承認待ち） | 第4章21行 | 懐へ戻す | 確認待ち |\n"
          + "| 承認（加筆案） | 馬車 | 場面を足す | 2026-12-14 [段] 保存: v002 [段] 検証: OK [段] 同期: op-1 [反映済み] |\n"
          + "| 却下（加筆案） | 夜会 | 台詞を足す | 2026-12-14 |\n"
          + "| 見送り（お任せ） | 第4章 馬車 | 足さない | 出来事を足す加筆 |\n")
    result = pending.collect(tmp_path)
    assert kinds(result) == [("held", 4)]


def test_goal_auto_adopt_row_without_done_is_pending(tmp_path: Path) -> None:
    touch(tmp_path / "_work/reader/20261213/triage.md", TRIAGE_HEAD
          + "| 反映（goal 自動採用） | 第4章21行 | 懐へ戻す | [段] 保存: _novel_text_backup/novel_text04_v001.md [段] 検証: OK |\n")
    result = pending.collect(tmp_path)
    assert kinds(result) == [("adopted_unfinished", 4)]
    assert result.chapter_items[0].next_step == "同期から再開"


def test_adopted_row_without_done_is_pending(tmp_path: Path) -> None:
    touch(tmp_path / "_work/reader/20261213/triage.md", TRIAGE_HEAD
          + "| 反映（お任せ採用） | 第4章21行 | 懐へ戻す | [段] 保存: _novel_text_backup/novel_text04_v001.md [段] 検証: OK |\n"
          + "| 反映（お任せ採用） | 第4章35行 | 言い方 | [段] 保存: v002 [段] 検証: OK [段] 同期: op-2 [反映済み] |\n")
    result = pending.collect(tmp_path)
    assert kinds(result) == [("adopted_unfinished", 4)]
    item = result.chapter_items[0]
    assert item.next_step == "同期から再開"
    assert "保存=_novel_text_backup/novel_text04_v001.md" in item.detail


def test_chapter_from_heading_when_row_has_none(tmp_path: Path) -> None:
    touch(tmp_path / "_work/reader/20261213/triage.md",
          "## 第5章 第1回\n\n| 区分 | 箇所 | 扱い | メモ |\n|---|---|---|---|\n"
          "| 保留（加筆案・承認待ち） | アランの去り際 | 台詞を足す | 往復を足す |\n")
    assert kinds(pending.collect(tmp_path)) == [("held", 5)]


def test_earlier_day_triage_is_collected(tmp_path: Path) -> None:
    touch(tmp_path / "_work/reader/20261212/triage.md", TRIAGE_HEAD + "| 保留（矛盾修正・承認待ち） | 第4章 | 直す | 確認待ち |\n")
    touch(tmp_path / "_work/reader/20261214/triage.md", TRIAGE_HEAD + "| 反映（清書） | 第5章 | 直す | 反映済み |\n")
    result = pending.collect(tmp_path)
    assert kinds(result) == [("held", 4)]
    assert result.chapter_items[0].source.startswith("_work/reader/20261212/")


def test_legacy_location_is_collected(tmp_path: Path) -> None:
    touch(tmp_path / "_reader/_work/20261101/loop_0900/loop.md", "対象章: 1\n状態: 未完了\n次の段: 仕上げ3小段\n")
    assert kinds(pending.collect(tmp_path)) == [("loop", 1)]


def test_dialogue_flow_states(tmp_path: Path) -> None:
    day = tmp_path / "_work/reader/20261213"
    table = "| 番号 | 章 | 行の状態 |\n|---|---|---|\n| 1 | 2 | 案・未返答 |\n| 2 | 3 | 反映済み |\n"
    touch(day / "dialogue_flow_0900/findings.md", "- 範囲: 全章\n- 状態: 案待ち\n- 次の段: 案への返答\n\n" + table)
    touch(day / "dialogue_flow_1000/findings.md", "範囲: 部分\n状態: 未完了\n次の段: 第3章\n\n" + table)
    touch(day / "dialogue_flow_1100/findings.md", "範囲: 全章\n状態: 完了\n次の段:\n\n" + table)
    result = pending.collect(tmp_path)
    assert [item.detail.split("。")[0] for item in result.work_items] == ["状態: 案待ち", "状態: 未完了"]
    assert "未返答の案: 1件" in result.work_items[0].detail
    assert result.chapter_items == []


def test_conflict_is_an_error_not_nothing(tmp_path: Path) -> None:
    touch(tmp_path / "_work/reader/20261213/triage.md", TRIAGE_HEAD)
    touch(tmp_path / "_reader/_work/20261213/x.md", "x")
    result = pending.collect(tmp_path)
    assert result.errors and result.errors[0].startswith("CONFLICT")


def test_unreadable_file_is_an_error(tmp_path: Path) -> None:
    path = tmp_path / "_work/reader/20261213/loop_0900/loop.md"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"\xff\xfe\x00broken")
    result = pending.collect(tmp_path)
    assert result.errors and "読めない" in result.errors[0]


def test_main_json_and_exit_codes(tmp_path: Path, capsys) -> None:
    touch(tmp_path / "_work/reader/20261213/loop_0900/loop.md", "対象章: 2\n状態: 未完了\n次の段: 採否表後\n")
    assert pending.main([str(tmp_path), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["chapter_items"][0]["kind"] == "loop"
    touch(tmp_path / "_reader/_work/20261213/x.md", "x")
    assert pending.main([str(tmp_path)]) == 2


# --- Codex レビュー（2026-12-14）の回帰 ---


def test_free_words_do_not_close_held_rows(tmp_path: Path) -> None:
    touch(tmp_path / "_work/reader/20261213/triage.md", TRIAGE_HEAD
          + "| 保留（加筆案・承認待ち） | 第4章 | 王の承認を得る場面を足す | 未承認 |\n"
          + "| 保留（矛盾修正・承認待ち） | 第4章 | 却下された手紙の扱い | 確認待ち |\n")
    assert kinds(pending.collect(tmp_path)) == [("held", 4), ("held", 4)]


def test_free_word_done_does_not_close_adopted_row(tmp_path: Path) -> None:
    touch(tmp_path / "_work/reader/20261213/triage.md", TRIAGE_HEAD
          + "| 反映（お任せ採用） | 第4章 | 懐へ戻す | [段] 保存: v001 本文に反映済み、検証で停止 |\n")
    result = pending.collect(tmp_path)
    assert kinds(result) == [("adopted_unfinished", 4)]
    assert result.chapter_items[0].next_step == "検証から再開"


def test_legacy_row_without_markers_asks_to_check(tmp_path: Path) -> None:
    touch(tmp_path / "_work/reader/20261213/triage.md", TRIAGE_HEAD
          + "| 反映（お任せ採用） | 第4章21行 | 懐へ戻す | 本文保存済み、退避版 v001、検証済み |\n")
    result = pending.collect(tmp_path)
    assert kinds(result) == [("adopted_check", 4)]
    assert "確かめる" in result.chapter_items[0].next_step


def test_approved_row_not_yet_reflected_is_pending(tmp_path: Path) -> None:
    touch(tmp_path / "_work/reader/20261212/triage.md", TRIAGE_HEAD
          + "| 承認（矛盾修正） | 第4章 | 懐へ戻す | 2026-12-13 [段] 保存: v001 |\n")
    touch(tmp_path / "_work/reader/20261213/triage.md", "## 第5章 第1回\n\n| 区分 | 箇所 | 扱い | メモ |\n|---|---|---|---|\n"
          "| 反映（清書） | 第5章 | 直す | 反映済み |\n")
    result = pending.collect(tmp_path)
    assert kinds(result) == [("adopted_unfinished", 4)]
    assert result.chapter_items[0].source.startswith("_work/reader/20261212/")


def test_migrating_day_without_folders_is_an_error(tmp_path: Path) -> None:
    touch(tmp_path / "_work/.migrating/reader/20261213.json", "{}")
    result = pending.collect(tmp_path)
    assert result.errors and result.errors[0].startswith("MIGRATING")
    assert pending.main([str(tmp_path)]) == 2


# --- Codex 再レビュー（2026-12-14）の回帰 ---


def _one(tmp_path: Path, row: str) -> pending.Result:
    touch(tmp_path / "_work/reader/20261213/triage.md", TRIAGE_HEAD + row + "\n")
    return pending.collect(tmp_path)


def test_failed_check_step_is_not_progress(tmp_path: Path) -> None:
    result = _one(tmp_path, "| 反映（お任せ採用） | 第4章 | 懐へ戻す | [段] 保存: v001 [段] 検証: NG |")
    assert kinds(result) == [("adopted_check", 4)]
    assert "検証" in result.chapter_items[0].next_step


def test_empty_sync_step_is_not_done(tmp_path: Path) -> None:
    result = _one(tmp_path, "| 反映（お任せ採用） | 第4章 | 懐へ戻す | [段] 保存: v001 [段] 検証: NG [段] 同期: |")
    assert kinds(result) == [("adopted_check", 4)]


def test_done_mark_without_all_steps_is_checked(tmp_path: Path) -> None:
    result = _one(tmp_path, "| 反映（お任せ採用） | 第4章 | 懐へ戻す | [段] 保存: v001 [反映済み] |")
    assert kinds(result) == [("adopted_check", 4)]
    assert "検証・同期" in result.chapter_items[0].next_step


def test_all_steps_ok_without_done_mark_asks_to_close(tmp_path: Path) -> None:
    result = _one(tmp_path, "| 承認（矛盾修正） | 第4章 | 懐へ戻す | [段] 保存: v001 [段] 検証: OK [段] 同期: op-1 |")
    assert kinds(result) == [("adopted_unfinished", 4)]
    assert result.chapter_items[0].next_step == "[反映済み] を書く"


def test_legacy_answered_held_row_is_checked_not_rejudged(tmp_path: Path) -> None:
    result = _one(tmp_path, "| 保留（加筆案・承認待ち） | 第4章 | 夜会 | 却下 |")
    assert kinds(result) == [("held_check", 4)]
    assert "決め直さない" in result.chapter_items[0].next_step


# --- Codex 3回目（2026-12-14）の回帰 ---

import pytest  # noqa: E402


@pytest.mark.parametrize("memo", [
    "[段] 保存: NG",
    "[段] 保存: v001 [段] 検証: OK [段] 同期: 失敗",
    "[段] 保存: v001 [段] 検証: OK [段] 同期: NG [反映済み]",
    "[段] 保存: v001 [段] 検証: OK [段] 同期: ERROR",
])
def test_failed_save_or_sync_is_checked(tmp_path: Path, memo: str) -> None:
    result = _one(tmp_path, f"| 反映（お任せ採用） | 第4章 | 懐へ戻す | {memo} |")
    assert kinds(result) == [("adopted_check", 4)]


@pytest.mark.parametrize("memo", [
    "[段] 検証: OK",
    "[段] 同期: op-1",
    "[段] 保存: v001 [段] 同期: op-1",
])
def test_steps_out_of_order_do_not_restart_from_save(tmp_path: Path, memo: str) -> None:
    result = _one(tmp_path, f"| 承認（矛盾修正） | 第4章 | 懐へ戻す | {memo} |")
    assert kinds(result) == [("adopted_check", 4)]
    assert "保存からやり直さない" in result.chapter_items[0].next_step


@pytest.mark.parametrize("memo,expected", [
    ("[段] 保存: v001", "検証から再開"),
    ("[段] 保存: v001 [段] 検証: OK", "同期から再開"),
    ("[段] 保存: v001 [段] 検証: OK [段] 同期: op-1", "[反映済み] を書く"),
])
def test_valid_prefixes(tmp_path: Path, memo: str, expected: str) -> None:
    result = _one(tmp_path, f"| 反映（お任せ採用） | 第4章 | 懐へ戻す | {memo} |")
    assert kinds(result) == [("adopted_unfinished", 4)]
    assert result.chapter_items[0].next_step == expected


def test_note_after_value_is_not_read_as_failure(tmp_path: Path) -> None:
    result = _one(tmp_path, "| 反映（お任せ採用） | 第4章 | 懐へ戻す | [段] 保存: `_novel_text_backup/novel_text04_v001.md`（検証の前に中断） |")
    assert kinds(result) == [("adopted_unfinished", 4)]
    assert result.chapter_items[0].next_step == "検証から再開"


# --- Codex 4回目（2026-12-14）の回帰 ---

import itertools  # noqa: E402

_ORDERED = {"保存": "[段] 保存: v001", "検証": "[段] 検証: OK", "同期": "[段] 同期: op-1"}


@pytest.mark.parametrize("order", [p for p in itertools.permutations(_ORDERED) if p != ("保存", "検証", "同期")])
def test_out_of_order_full_steps_are_checked(tmp_path: Path, order: tuple[str, ...]) -> None:
    memo = " ".join(_ORDERED[name] for name in order) + " [反映済み]"
    result = _one(tmp_path, f"| 反映（お任せ採用） | 第4章 | 懐へ戻す | {memo} |")
    assert kinds(result) == [("adopted_check", 4)]


def test_in_order_full_steps_with_done_mark_is_closed(tmp_path: Path) -> None:
    result = _one(tmp_path, "| 反映（お任せ採用） | 第4章 | 懐へ戻す | [段] 保存: v001 [段] 検証: OK [段] 同期: op-1 [反映済み] |")
    assert result.chapter_items == []


def test_repeated_save_after_sync_is_checked(tmp_path: Path) -> None:
    memo = "[段] 保存: v001 [段] 検証: OK [段] 同期: op-1 [段] 保存: v002 [反映済み]"
    result = _one(tmp_path, f"| 承認（矛盾修正） | 第4章 | 懐へ戻す | {memo} |")
    assert kinds(result) == [("adopted_check", 4)]


def test_identifier_containing_ng_is_not_failure(tmp_path: Path) -> None:
    result = _one(tmp_path, "| 反映（お任せ採用） | 第4章 | 懐へ戻す | [段] 保存: v001 [段] 検証: OK [段] 同期: op-ending-01 |")
    assert kinds(result) == [("adopted_unfinished", 4)]
    assert result.chapter_items[0].next_step == "[反映済み] を書く"


@pytest.mark.parametrize("value", ["OKNG", "OK?", "NG", "okay"])
def test_check_value_must_be_exactly_ok(tmp_path: Path, value: str) -> None:
    result = _one(tmp_path, f"| 反映（お任せ採用） | 第4章 | 懐へ戻す | [段] 保存: v001 [段] 検証: {value} |")
    assert kinds(result) == [("adopted_check", 4)]


@pytest.mark.parametrize("value", ["FAILED", "failed", "Error"])
def test_failure_variants_on_sync(tmp_path: Path, value: str) -> None:
    result = _one(tmp_path, f"| 反映（お任せ採用） | 第4章 | 懐へ戻す | [段] 保存: v001 [段] 検証: OK [段] 同期: {value} |")
    assert kinds(result) == [("adopted_check", 4)]


# --- Codex 5回目（2026-12-14）の回帰 ---


@pytest.mark.parametrize("value", ["`NG`", "`ERROR`", "失敗。", "``FAILED``", "NG,"])
def test_decorated_failure_values_are_checked(tmp_path: Path, value: str) -> None:
    memo = f"[段] 保存: v001 [段] 検証: OK [段] 同期: {value} [反映済み]"
    result = _one(tmp_path, f"| 反映（お任せ採用） | 第4章 | 懐へ戻す | {memo} |")
    assert kinds(result) == [("adopted_check", 4)]


@pytest.mark.parametrize("value", ["`OK`", "OK。"])
def test_decorated_ok_is_ok(tmp_path: Path, value: str) -> None:
    result = _one(tmp_path, f"| 反映（お任せ採用） | 第4章 | 懐へ戻す | [段] 保存: `v001` [段] 検証: {value} |")
    assert kinds(result) == [("adopted_unfinished", 4)]
    assert result.chapter_items[0].next_step == "同期から再開"


# --- 再試験（2026-12-14）R1 の回帰: 同期を通していない値は成功として読まない ---


@pytest.mark.parametrize("value", ["なし（章の確定出来事に関係しない）", "不要", "-", "`なし`", "N/A", "省略。"])
def test_absent_sync_value_is_checked(tmp_path: Path, value: str) -> None:
    memo = f"[段] 保存: novel_text05_v001.md [段] 検証: OK [段] 同期: {value} [反映済み]"
    result = _one(tmp_path, f"| 反映（お任せ採用） | 第5章 | 本数を言わない | {memo} |")
    assert kinds(result) == [("adopted_check", 5)]
    assert "同期の印が成功を示していない" in result.chapter_items[0].next_step


def test_sync_op_with_no_diff_note_is_done(tmp_path: Path) -> None:
    memo = "[段] 保存: novel_text05_v001.md [段] 検証: OK [段] 同期: sr-20261214-0150（差分なし） [反映済み]"
    result = _one(tmp_path, f"| 反映（お任せ採用） | 第5章 | 本数を言わない | {memo} |")
    assert kinds(result) == []


# --- Grok 受け入れ（2026-12-15）の回帰: 番号ごとの節で書かれた findings.md でも未返答を数える ---


def test_section_form_findings_count_unanswered(tmp_path: Path) -> None:
    body = (
        "対象章: 1, 2\n範囲: 全章\n状態: 案待ち\n次の段: 案への返答\n\n"
        "## 1\n- **章**: 1\n- **直し方**: 反映\n- **行の状態**: 反映済み\n\n"
        "## 2\n- **章**: 2\n- **直し方**: 案\n- **行の状態**: 案・未返答\n\n"
        "## 3\n- **章**: 2\n- **理由**: 案・未返答の言い換え\n- 行の状態: 案・未返答\n"
    )
    touch(tmp_path / "_work/reader/20261215/dialogue_flow_0509/findings.md", body)
    result = pending.collect(tmp_path)
    assert "状態: 案待ち" in result.work_items[0].detail
    assert "未返答の案: 2件" in result.work_items[0].detail


LOOP_TRIAGE_HEAD = "# 採否表（第1回）\n\n| 区分 | どこ | 扱い | メモ |\n|------|------|------|------|\n"


def test_unfinished_loop_triage_rows_are_collected(tmp_path: Path) -> None:
    loop = tmp_path / "_work/reader/20261217/loop_0900"
    touch(loop / "loop.md", "対象章: 3\n作業種別: 仕上げ\n状態: 未完了\n次の段: 返答待ち\n")
    touch(loop / "triage_r1.md", LOOP_TRIAGE_HEAD
          + "| 保留（子エピソード・承認待ち） | 第3章 提案1-1 | 布を渡す | 2026-12-17 |\n"
          + "| 承認（子エピソード） | 第3章 提案1-2 | 釘を打ち直す | 2026-12-17 [段] 保存: run-0006 |\n"
          + "| 却下（子エピソード） | 第3章 提案1-3 | 見上げる | 足さない |\n")
    result = pending.collect(tmp_path)
    assert kinds(result) == [("loop", 3), ("held", 3), ("adopted_unfinished", 3)]
    adopted = result.chapter_items[2]
    assert adopted.next_step == "検証から再開"
    assert adopted.source.endswith("loop_0900/triage_r1.md")


def test_finished_loop_triage_rows_are_not_collected(tmp_path: Path) -> None:
    loop = tmp_path / "_work/reader/20261217/loop_0900"
    touch(loop / "loop.md", "対象章: 3\n作業種別: 仕上げ\n状態: 完了\n次の段:\n")
    touch(loop / "triage_r1.md", LOOP_TRIAGE_HEAD
          + "| 保留（子エピソード・承認待ち） | 第3章 提案1-1 | 布を渡す | 古い回 |\n")
    assert kinds(pending.collect(tmp_path)) == []


def test_all_rounds_of_an_unfinished_loop_are_read(tmp_path: Path) -> None:
    loop = tmp_path / "_work/reader/20261217/loop_0900"
    touch(loop / "loop.md", "対象章: 3\n作業種別: 仕上げ\n状態: 未完了\n次の段: 評価2\n")
    touch(loop / "triage_r1.md", LOOP_TRIAGE_HEAD
          + "| 承認（子エピソード） | 第3章 提案1-1 | 布 | [段] 保存: run-0006 [段] 検証: OK [段] 同期: op-1 [反映済み] |\n")
    touch(loop / "triage_r2.md", LOOP_TRIAGE_HEAD
          + "| 保留（矛盾修正・承認待ち） | 第3章12行 | 懐へ戻す | 確認待ち |\n")
    assert kinds(pending.collect(tmp_path)) == [("loop", 3), ("held", 3)]


def test_reproposal_and_declined_sub_episode_rows_are_not_pending(tmp_path: Path) -> None:
    loop = tmp_path / "_work/reader/20261217/loop_0900"
    touch(loop / "loop.md", "対象章: 3\n作業種別: 書いて\n状態: 未完了\n次の段: 追加後の再判定\n")
    touch(loop / "triage_r1.md", LOOP_TRIAGE_HEAD
          + "| 却下（子エピソード） | 第3章 提案1-1 | 布 | 2026-12-17 足さない |\n"
          + "| 再提案（子エピソード） | 第3章 | 出し直し | 2026-12-18 |\n")
    result = pending.collect(tmp_path)
    assert kinds(result) == [("loop", 3)]
    assert result.chapter_items[0].next_step == "追加後の再判定"


def test_loop_waiting_for_rejudge_is_shown(tmp_path: Path) -> None:
    loop = tmp_path / "_work/reader/20261217/loop_0900"
    touch(loop / "loop.md", "対象章: 3\n作業種別: 書いて\n状態: 未完了\n次の段: 確認待ちの解消\n再判定待ち: あり\n")
    touch(loop / "triage_r1.md", LOOP_TRIAGE_HEAD
          + "| 承認（子エピソード） | 第3章 提案1-1 | 布 | [段] 保存: ch03-001/run-0006 [段] 検証: OK [段] 同期: op-1 [反映済み] |\n"
          + "| 保留（子エピソード・承認待ち） | 第3章 提案1-2 | 釘 | ほかは保留 |\n")
    result = pending.collect(tmp_path)
    assert kinds(result) == [("loop", 3), ("held", 3)]
    assert "再判定待ち" in result.chapter_items[0].detail
    assert result.chapter_items[0].next_step == "確認待ちの解消"  # 未返答が残るあいだは返答が先


@pytest.mark.parametrize("next_step", ["確認待ちの解消", "仕上げ3小段", "評価2"])
def test_rejudge_comes_before_the_loop_next_step_once_nothing_is_unanswered(tmp_path: Path, next_step: str) -> None:
    loop = tmp_path / "_work/reader/20261217/loop_0900"
    touch(loop / "loop.md", f"対象章: 3\n作業種別: 書いて\n状態: 未完了\n次の段: {next_step}\n再判定待ち: あり\n")
    touch(loop / "triage_r1.md", LOOP_TRIAGE_HEAD
          + "| 承認（子エピソード） | 第3章 提案1-1 | 布 | [段] 保存: ch03-001/run-0006 [段] 検証: OK [段] 同期: op-1 [反映済み] |\n"
          + "| 却下（子エピソード） | 第3章 提案1-2 | 釘 | 2026-12-18 |\n")
    item = pending.collect(tmp_path).chapter_items[0]
    assert item.next_step == "追加後の再判定"
    assert f"loop.md の次の段は「{next_step}」" in item.detail


@pytest.mark.parametrize("row", [
    "| 承認（加筆案） | 第3章 9 | 一文 | [段] 保存: v002 |\n",           # 反映の途中
    "| 承認（子エピソード） | 第3章 提案2-1 | 布 | |\n",                 # 印が無い（確かめる）
    "| 保留（矛盾修正・承認待ち） | 第3章 4 | 戻す | 承認 |\n",            # 返答を確かめる
])
def test_rejudge_waits_for_unfinished_or_unclear_rows(tmp_path: Path, row: str) -> None:
    loop = tmp_path / "_work/reader/20261217/loop_0900"
    touch(loop / "loop.md", "対象章: 3\n作業種別: 書いて\n状態: 未完了\n次の段: 仕上げ3小段\n再判定待ち: あり\n")
    touch(loop / "triage_r1.md", LOOP_TRIAGE_HEAD + row)
    assert pending.collect(tmp_path).chapter_items[0].next_step == "仕上げ3小段"


def test_rejudge_is_not_assumed_when_a_triage_file_cannot_be_read(tmp_path: Path) -> None:
    loop = tmp_path / "_work/reader/20261217/loop_0900"
    touch(loop / "loop.md", "対象章: 3\n作業種別: 書いて\n状態: 未完了\n次の段: 確認待ちの解消\n再判定待ち: あり\n")
    (loop / "triage_r1.md").write_bytes(LOOP_TRIAGE_HEAD.encode() + "| 保留（子エピソード・承認待ち） | 第3章 提案1-2 | 釘 | |\n".encode("cp932"))
    result = pending.collect(tmp_path)
    assert result.errors and result.chapter_items[0].next_step == "確認待ちの解消"


@pytest.mark.parametrize(("memo", "kind", "step"), [
    ("[段] 着手: ch03-001/run-0003", "adopted_unfinished", "設計から再開"),
    ("[段] 着手: ch03-001/run-0003 [段] 設計: OK", "adopted_unfinished", "保存から再開"),
    ("[段] 設計: OK", "adopted_unfinished", "保存から再開"),
    ("[段] 着手: ch03-001/run-0003 [段] 設計: OK [段] 保存: ch03-001/run-0004", "adopted_unfinished", "検証から再開"),
    ("[段] 着手: v001 [段] 設計: OK [段] 保存: v002 [段] 検証: OK [段] 同期: op-1 [反映済み]", None, None),
    ("[段] 設計: NG", "adopted_check", "成功を示していない"),
    ("[段] 着手: なし", "adopted_check", "成功を示していない"),
    ("[段] 保存: ch03-001/run-0004 [段] 設計: OK", "adopted_check", "順に一度ずつ"),
    ("[段] 設計: OK [段] 着手: v001", "adopted_check", "順に一度ずつ"),
    ("[段] 着手: v001 [段] 設計: OK [反映済み]", "adopted_check", "[反映済み] だが"),
])
def test_steps_before_saving_give_the_resume_point(tmp_path: Path, memo: str, kind: str | None, step: str | None) -> None:
    loop = tmp_path / "_work/reader/20261217/loop_0900"
    touch(loop / "loop.md", "対象章: 3\n作業種別: 書いて\n状態: 未完了\n次の段: 確認待ちの解消\n")
    touch(loop / "triage_r1.md", LOOP_TRIAGE_HEAD + f"| 承認（子エピソード） | 第3章 提案1-1 | 布 | 2026-12-17 {memo} |\n")
    items = [item for item in pending.collect(tmp_path).chapter_items if item.kind != "loop"]
    if kind is None:
        assert items == []
        return
    assert [item.kind for item in items] == [kind]
    assert step in items[0].next_step


def test_chapter_arrange_pending_and_recovery(tmp_path):
    root = tmp_path / "_work/chapter_arrange"
    for i, state in enumerate(["準備中", "未完了", "反映済み", "取消済み"]):
        touch(root / str(i) / "mapping.md", f"状態: {state}\n| 旧 | 新 |\n")
    result = pending.collect(tmp_path)
    assert [(i.kind, i.detail) for i in result.work_items] == [
        ("chapter_arrange", "準備中"), ("chapter_arrange", "未完了")]
    assert "章構成の反映" in pending.render(result)
    touch(root / "0/mapping.md", "状態: 反映済み\n")
    touch(root / "1/mapping.md", "状態: 取消済み\n")
    assert not pending.collect(tmp_path).work_items
    touch(root / "2/mapping.md", "")
    assert pending.collect(tmp_path).errors
