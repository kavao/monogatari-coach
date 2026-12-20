"""仕上げの次の一手を記録から選ぶ。ファイルは変更しない。"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import asdict
from pathlib import Path

import novel_pending_work as pending
import novel_sub_episode_need as need
from novel_length_judge import chapter_text_files, latest_record
from work_paths import WorkPathError, iter_unit_ids, resolve_unit


def chapter_hash(work: Path, chapter: int) -> str | None:
    files = chapter_text_files(work, chapter)
    if not files:
        return None
    if len(files) == 1:
        return hashlib.sha256(files[0].read_bytes()).hexdigest()
    digest = hashlib.sha256()
    for path in files:
        name = path.relative_to(work).as_posix().encode("utf-8")
        content = path.read_bytes()
        digest.update(len(name).to_bytes(8, "big"))
        digest.update(name)
        digest.update(len(content).to_bytes(8, "big"))
        digest.update(content)
    return digest.hexdigest()


def completed_loops(work: Path, chapter: int) -> list[tuple[Path, dict[str, str]]]:
    found = []
    for day in sorted(iter_unit_ids(work, "reader")):
        base = resolve_unit(work, "reader", day).base
        for path in sorted(base.glob("loop_*/loop.md")):
            values = pending._headers(path.read_text(encoding="utf-8"))
            if (pending._to_int(values.get("対象章", "")) == chapter and values.get("状態") == "完了"
                    and values.get("作業種別") != "再提案"):
                found.append((path, values))
    return found


def decide(work: Path, chapter: int, target: int | None = None) -> dict:
    result = {"status": "error", "next_step": "確認", "reason": "", "source": [], "chapter_sha256": None}
    try:
        result["chapter_sha256"] = chapter_hash(work, chapter)
        state = pending.collect(work)
        if state.errors:
            result["reason"] = "記録を読めない: " + "、".join(state.errors)
            return result
        # 章を特定できない保留は安全に対象外と判断できない。
        items = [i for i in state.chapter_items if i.chapter in (chapter, None)]
        blockers = [i for i in items if i.kind not in ("loop", "handoff")]
        if blockers:
            item = blockers[0]
            if item.chapter is None:
                result.update(status="wait", next_step="対象章を確認", reason="対象章を特定できない未解決の記録がある",
                              source=[item.source])
                return result
            result.update(status="wait" if item.kind in ("held", "held_check") else "resume",
                          next_step=item.next_step, reason=item.detail, source=[item.source])
            return result
        loops = [i for i in items if i.kind in ("loop", "handoff")]
        if any(i.chapter is None for i in loops):
            result.update(status="wait", next_step="対象章を確認", reason="対象章を特定できない未完了記録がある",
                          source=[i.source for i in loops])
            return result
        if len(loops) > 1 and not all(i.next_step == "仕上げ3小段" for i in loops):
            result.update(status="wait", next_step="続ける記録を確認", reason="未完了の記録が複数ある",
                          source=[i.source for i in loops])
            return result
        if loops:
            item = loops[0]
            result.update(status="wait" if item.kind == "handoff" else "resume", next_step=item.next_step,
                          reason=item.detail, source=[i.source for i in loops])
            loop_path = work / item.source
            record = latest_record(loop_path, chapter) if loop_path.name == "loop.md" else None
            if record:
                result.update(loop=item.source, request=record["request"])
            if item.next_step == "追加後の再判定":
                values = pending._headers(loop_path.read_text(encoding="utf-8"))
                saved_goal = values.get("増量目標字数")
                evaluated = (loop_path.parent / "triage_r2.md").is_file() or values.get("評価2実施済み") == "はい"
                after_addition = "仕上げ3小段" if evaluated else "評価2"
                if saved_goal == "指定なし":
                    # 判定はしないが、採否表の未返答と読めない記録は先に見る。
                    triage, triage_errors = need.read_triage(work, chapter)
                    if triage_errors:
                        result.update(status="error", next_step="判定できない記録を確認",
                                      reason="記録を読めない: " + "、".join(triage_errors))
                    elif triage.held:
                        result.update(status="wait", next_step="返答待ち",
                                      reason=f"未返答の子エピソードの案が {triage.held} 件ある（返答が先）")
                    else:
                        result.update(next_step=after_addition, reason="字数指定のない追加は採用分で終了")
                    return result
                if saved_goal is not None:
                    judgement = need.judge(work, chapter, expand_to=int(saved_goal))
                elif record:
                    judgement = need.judge(work, chapter, loop=loop_path, request=record["request"])
                else:
                    judgement = need.judge(work, chapter, target=target)
                result["need"] = asdict(judgement)
                if judgement.errors:
                    result.update(status="error", next_step="判定できない記録を確認", reason=judgement.reason)
                elif judgement.triage.held:
                    result.update(status="wait", next_step="返答待ち",
                                  reason=f"未返答の子エピソードの案が {judgement.triage.held} 件ある（返答が先）")
                elif saved_goal is not None and judgement.status == need.STATUS_HOLD:
                    result.update(status="wait", next_step="増量前の版を確認", reason=judgement.reason)
                elif judgement.coverage in ("要確認", "missing", "補修後確認", "報告"):
                    result.update(status="wait" if judgement.coverage == "報告" else "resume",
                                  next_step=judgement.coverage, reason=judgement.length_reason)
                elif judgement.status == need.STATUS_PROPOSE:
                    result.update(status="propose", next_step="子エピソードを提案", reason=judgement.reason)
                else:
                    # 評価2の後の再判定なら評価を繰り返さない。
                    result.update(next_step=after_addition, reason=judgement.reason)
            return result
        finished = completed_loops(work, chapter)
        if finished:
            digest = result["chapter_sha256"]
            latest, headers = finished[-1]
            recorded = headers.get("仕上げ本文SHA256", "").lower()
            result["source"] = [str(latest.relative_to(work))]
            if digest and recorded == digest:
                result.update(status="complete", next_step="完了", reason="仕上げ済みの本文と一致")
            else:
                reason = "旧版の完了記録に本文ハッシュがない" if not recorded else "仕上げ後の本文が変更されたか、本文を特定できない"
                result.update(status="wait", next_step="本文の版を確認", reason=reason)
        elif not result["chapter_sha256"]:
            result.update(status="wait", next_step="対象本文を確認", reason="対象章の本文が見つからない")
        else:
            result.update(status="start", next_step="評価1", reason="対象章の評価ループは見つからない")
    except (OSError, UnicodeError, ValueError, WorkPathError) as error:
        result.update(status="error", next_step="確認", reason=f"記録を確認できない: {error}")
    return result


def main(argv: list[str] | None = None) -> int:
    from console_io import configure_stdio_utf8

    configure_stdio_utf8()
    parser = argparse.ArgumentParser(description="章の仕上げの次の一手を確認（読み取り専用）")
    parser.add_argument("novel")
    parser.add_argument("--chapter", type=int, required=True)
    parser.add_argument("--target", type=int)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.chapter <= 0 or (args.target is not None and args.target <= 0):
        parser.error("章番号と目標字数は正の整数")
    work = Path(args.novel).resolve()
    if not work.is_dir():
        print("作品フォルダがない", file=sys.stderr)
        return 2
    result = decide(work, args.chapter, args.target)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"{result['next_step']}: {result['reason']}\n本文SHA256: {result['chapter_sha256'] or '確認できない'}")
    return 2 if result["status"] == "error" else 0


if __name__ == "__main__":
    raise SystemExit(main())
