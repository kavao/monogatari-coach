"""METRON の正規保存稿を章ごとに管理する。計測だけでは更新しない。"""
import argparse
from datetime import datetime, timezone
from difflib import SequenceMatcher, unified_diff
from hashlib import sha256
import json
from pathlib import Path
import sys

from inspection_flags import load_inspection_flags, InspectionFlag
from metron.storage import atomic_write_text
from work_paths import new_only_location


def digest(raw):
    return "sha256:" + sha256(raw).hexdigest()


def record_path(chapter):
    return new_only_location(chapter.parent.parent, "chapter_baseline") / (chapter.name + ".json")


def record(chapter, expected, route, *, protected=()):
    raw = chapter.read_bytes()
    if digest(raw) != expected:
        raise ValueError("保存予定稿と正本が異なります。基準は更新しません")
    data = dict(protected=sorted(protected), text=raw.decode("utf-8"), sha256=expected, route=route,
                saved_at=datetime.now(timezone.utc).isoformat())
    atomic_write_text(record_path(chapter), json.dumps(data, ensure_ascii=False, indent=2))


def reference(chapter, run=None):
    path = record_path(chapter)
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        if digest(data["text"].encode()) != data["sha256"]:
            raise ValueError("保存稿のハッシュ不一致")
        return "saved", data["text"]
    if run:
        from writing_bridge.publish import read_publish_state, _assemble, RequestKind
        state = read_publish_state(run / "publish_state.json")
        if state.status != "completed" or state.published_path != chapter.relative_to(chapter.parent.parent).as_posix():
            raise ValueError("対象章の完了済み run を指定してください")
        body = (run / "published.md").read_text(encoding="utf-8")
        for kind in RequestKind:
            text = _assemble(state, body, kind)
            if digest(text.encode()) == state.intended_raw_sha256:
                return "reference_only", text
        raise ValueError("旧稿の復元結果が一致しません")
    return "unknown", None


def compare(chapter, run=None):
    source, old = reference(chapter, run)
    raw = chapter.read_bytes()
    current = normalize(raw.decode("utf-8"))
    result: dict[str, object] = dict(source=source, current=digest(raw))
    if old is not None:
        old = normalize(old)
        if source == "saved":
            result["protected"] = sorted(active_ranges(chapter, current))
        result["changed"] = old != current
        result["diff"] = "".join(unified_diff(old.splitlines(True), current.splitlines(True),
                                               "previous", "current", n=1))
    return result


def normalize(text):
    return text.replace("\r\n", "\n").replace("\r", "\n")


def remap(old, new, protected, *, manual=False, approved=False):
    """Move protected half-open line ranges; an empty range marks a deletion."""
    if normalize(old) == normalize(new):
        return set(protected)
    ops = SequenceMatcher(None, old.splitlines(), new.splitlines(), autojunk=False).get_opcodes()
    result = set()
    for op, a, b, c, d in ops:
        if op != "equal":
            if manual:
                result.add((c, d))
            elif not approved:
                for left, right in protected:
                    if max(a, left) < min(b, right) or (
                        (a == b or left == right) and max(a, left) <= min(b, right)
                    ):
                        raise ValueError("手直しと修正案が重なります。該当箇所の採否を確認してください")
            continue
        for left, right in protected:
            start, end = max(a, left), min(b, right)
            if start < end or (left == right and start == end):
                result.add((c + start - a, c + end - a))
    return result


def active_ranges(chapter, current):
    previous = reference(chapter)[1]
    if previous is None:
        return set()
    data = json.loads(record_path(chapter).read_text(encoding="utf8"))
    return remap(previous, current, {tuple(pair) for pair in data.get("protected", [])},
                 manual=True)


def guard(chapter, current, proposed, approved=False):
    return remap(current, proposed, active_ranges(chapter, current), approved=approved)


def publish_guard(chapter, proposed, approved=False):
    from writing_bridge.errors import BridgeError
    if chapter.is_file():
        try:
            guard(chapter, chapter.read_text(encoding="utf8"), proposed, approved)
        except ValueError as exc:
            raise BridgeError("JOB_CONFLICT", str(exc)) from exc


def record_publish(chapter, expected, route, backup):
    protected = set()
    if backup:
        current = backup.read_text(encoding="utf8")
        proposed = chapter.read_text(encoding="utf8")
        if current == proposed:
            return  # Measurement only. Preserve both baseline and outstanding edits.
        protected = guard(chapter, current, proposed, approved=True)
    record(chapter, expected, route, protected=protected)


def finish(chapter, expected):
    if digest(chapter.read_bytes()) != expected or compare(chapter).get("changed") is not False:
        raise ValueError("仕上げ後に正本が変わったか、基準が不明です")
    path = record_path(chapter)
    data = json.loads(path.read_text(encoding="utf8"))
    data["protected"] = []
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2))


def save(chapter, expected, candidate=None, *, approved=False):
    from writing_bridge.publish import _next_backup_path
    raw = chapter.read_bytes()
    if digest(raw) != expected:
        raise ValueError("比較後に正本が変更されました。再比較してください")
    text = candidate.read_text(encoding="utf-8") if candidate else raw.decode("utf-8")
    protected = set()
    if candidate:
        _, previous = reference(chapter)
        if previous is None:
            raise ValueError("最終保存稿が不明です。承認後に adopt してください")
        current = raw.decode("utf-8")
        protected = guard(chapter, current, text, approved)
    elif record_path(chapter).exists():
        raise ValueError("登録済みの比較元を adopt で置き換えられません")
    backup = chapter.parent.parent / "_novel_text_backup"
    backup.mkdir(exist_ok=True)
    target = _next_backup_path(backup, chapter.name)
    with target.open("xb") as f:
        f.write(raw)
    if chapter.read_bytes() != raw:
        raise ValueError("退避中に本文が変わりました")
    if candidate:
        atomic_write_text(chapter, text)
    saved = digest(text.encode())
    record(chapter, saved, "direct" if candidate else "approved_current", protected=protected)
    return {"backup": str(target), "current": saved}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("compare", "save", "adopt", "finish"))
    parser.add_argument("chapter", type=Path)
    parser.add_argument("--run", type=Path)
    parser.add_argument("--expected")
    parser.add_argument("--approved-overlap", action="store_true", help="重なる修正を作者が承認済み")
    parser.add_argument("--candidate", type=Path)
    args = parser.parse_args()
    path = args.chapter.resolve()
    if path.parent.name != "_novel_text" or not path.match("novel_text*.md"):
        parser.error("章の正本を指定してください")
    if load_inspection_flags(path.parent.parent / "config.md").metron != InspectionFlag.ON:
        if args.action != "compare":
            parser.error("METRON OFF")
        print('{"source":"off"}')
        return
    if args.action == "compare":
        print(json.dumps(compare(path, args.run), ensure_ascii=False))
    else:
        if not args.expected or (args.action == "save") != bool(args.candidate):
            parser.error("--expected は必須、--candidate は save のみ必須")
        if args.action == "finish":
            finish(path, args.expected)
        else:
            result = save(path, args.expected, args.candidate, approved=args.approved_overlap)
            print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    from console_io import configure_stdio_utf8
    configure_stdio_utf8()
    try:
        main()
    except (ValueError, OSError, KeyError) as exc:
        sys.exit(f"本文比較・保存に失敗。基準を確認してください。「{exc}」")
