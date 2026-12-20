"""評価2・最終通読のため、本文を版と範囲つきで順に表示する。"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

from novel_length_judge import chapter_hash, chapter_text_files


def read_page(work: Path, chapter: int, start: int = 0, expected: str | None = None,
              size: int = 1600) -> str:
    digest = chapter_hash(work, chapter)
    if not digest or (start and not expected) or (expected and expected != digest):
        raise ValueError("本文または版が一致しません。先頭から確認してください")
    files = chapter_text_files(work, chapter)
    parts = [(p.name, p.read_text(encoding="utf-8")) for p in files]
    total = sum(len(body) for _, body in parts)
    if not 0 <= start < total or size <= 0 or any(not body.strip() for _, body in parts):
        raise ValueError("空の本文または表示範囲を確認してください")
    if chapter_hash(work, chapter) != digest:
        raise ValueError("読込中に本文が変わりました")
    end = min(total, start + size)
    lines = [f"第{chapter}章 SHA256={digest} 範囲 [{start},{end}) / {total}"]
    offset = 0
    for name, body in parts:
        left, right = max(0, start - offset), min(len(body), end - offset)
        if left < right:
            lines.extend([f"--- {name} [{left},{right}) ---", body[left:right]])
        offset += len(body)
    lines.append(f"次 --start {end} --sha256 {digest}" if end < total else f"末尾 SHA256={digest}")
    return "\n".join(lines)


def verify_ranges(work: Path, chapter: int, expected: str, ranges: list[str]) -> str:
    """表示ログの範囲と最新版の一致だけを確認する。読解の判定はしない。"""
    if not expected or chapter_hash(work, chapter) != expected:
        raise ValueError("本文の版が違います。先頭から読み直してください")
    total = sum(len(p.read_text(encoding="utf-8")) for p in chapter_text_files(work, chapter))
    end = 0
    for span in ranges:
        left, separator, right = span.partition(":")
        if not separator or not left.isdecimal() or not right.isdecimal():
            raise ValueError("表示した範囲を開始:終了の形で指定してください")
        if int(left) != end or int(right) <= end:
            raise ValueError("表示範囲に抜け、重複、または逆順があります")
        end = int(right)
    if not end or end != total or chapter_hash(work, chapter) != expected:
        raise ValueError("表示範囲が最新稿の全文と一致しません")
    return f"版・範囲一致 SHA256={expected} [0,{end})"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--chapter", type=int, required=True)
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--size", type=int, default=1600)
    parser.add_argument("--sha256")
    parser.add_argument("--verify", nargs="+", metavar="開始:終了", help="記録した表示範囲と最新版を照合")
    args = parser.parse_args(argv)
    try:
        if args.verify:
            if not args.sha256 or args.start:
                parser.error("--verify は --sha256 と一緒に指定し、--start は外してください")
            print(verify_ranges(args.work, args.chapter, args.sha256, args.verify))
        else:
            print(read_page(args.work, args.chapter, args.start, args.sha256, args.size))
    except (ValueError, OSError) as error:
        print(error, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
