"""未執筆章の再配分と採用した展開の変更を保存前に照合する。作品には書き込まない。"""
from __future__ import annotations

import argparse
from collections import Counter
import difflib
import json
import re
import sys
from pathlib import Path

from novel_beat_intent_check import DESIGN_ITEM_RE
from novel_migration_audit import parse_chapter_blocks
from story_reflection_op import parse_body_filename
from work_format import visible_markdown


def chapters(text):
    blocks, duplicates = parse_chapter_blocks(visible_markdown(text))
    if duplicates or not blocks or list(blocks) != list(range(1, len(blocks) + 1)):
        raise ValueError("第1章からの章番号の欠落・重複・順序を確認")
    return blocks


def items(blocks, start, end, *, candidate=False, owners=None):
    result = []
    for chapter in range(start, end + 1):
        count = previous = 0
        attached = False
        indent = None
        for line_no, line in enumerate(blocks[chapter].splitlines()):
            stripped = line.strip()
            match = DESIGN_ITEM_RE.fullmatch(stripped)
            if match:
                depth = len(line.expandtabs()) - len(line.expandtabs().lstrip())
                count += 1
                number, body = int(match[1]), match[2].strip()
                if number <= previous or (candidate and number != count):
                    hint = "（番号付きの入れ子・字下げを確認）" if depth or indent else ""
                    raise ValueError(f"第{chapter}章の章項番号を確認{hint}")
                indent = depth
                previous = number
                result.append((chapter, number, body))
                attached = True
            elif re.match(r"^(?:#{1,6}\s|\||---|(?:[-*]\s*)?\*\*|(?:[-*]\s*)?(?:必須下限|分量目安|目標|状態変化)[：:])", stripped):
                attached = False
            elif attached and stripped:
                # 裏の注・台詞・折り返した本文を、移動先でも同じ出来事に結びつける。
                n, i, body = result[-1]
                result[-1] = (n, i, body + "\n" + stripped)
            if attached and owners is not None:
                owners[line_no] = previous
        if not count:
            raise ValueError(f"第{chapter}章に番号付きの章項がない。比較で止め、現行化を相談")
    return result


QUOTE = re.compile(r"確定台詞\s*「[^」]*」")
REFERENCE = re.compile(r"第\d+章")


def stationary_quotes(text, blocks, moved):
    """移動指定の章項だけを除き、欄外も含めた台詞の相対順を保つ。"""
    if not moved:
        return QUOTE.findall(text)
    visible = visible_markdown(text).splitlines()
    raw = text.splitlines()
    offset = 0
    for chapter, block in blocks.items():
        start = visible.index(block.splitlines()[0], offset)
        offset = start + len(block.splitlines())
        if chapter not in moved:
            continue
        owners = {}
        items(blocks, chapter, chapter, owners=owners)
        for line_no, number in owners.items():
            if number in moved[chapter]:
                index = start + line_no
                # コメント中の台詞は移動対象に含めない。
                for match in reversed(list(QUOTE.finditer(visible[index]))):
                    raw[index] = raw[index][:match.start()] + raw[index][match.end():]
    return QUOTE.findall("\n".join(raw))


def references(text):
    """参照番号だけの差は表と原文差分で人が確認する。"""
    return REFERENCE.split(text), QUOTE.findall(text)


def renumbered_block(text):
    lines = []
    for line in text.splitlines():
        match = DESIGN_ITEM_RE.fullmatch(line.strip())
        lines.append((bool(match), references(match[2] if match else line)))
    return lines


def position(item):
    return f"{item[0]}.{item[1]}"


def changed_items(src, dst, changes):
    """明示分を一度ずつ取り除き、残りが同じ順で保存されているか調べる。"""
    if not isinstance(changes, list) or not changes:
        raise ValueError("変更一覧は空でない配列にする")
    old = {position(item): item for item in src}
    new = {position(item): item for item in dst}
    explicit = []
    for i, entry in enumerate(changes, 1):
        if (not isinstance(entry, dict) or set(entry) != {"old", "new", "text"}
                or not isinstance(entry["text"], str) or not entry["text"].strip()):
            raise ValueError(f"変更一覧の{i}件目は old・new・text を指定")
        pair = []
        for key, pool in (("old", old), ("new", new)):
            ref = entry[key]
            if ref is None:
                pair.append(None)
                continue
            if not isinstance(ref, str) or ref not in pool:
                raise ValueError(f"変更一覧の{i}件目の {key} が対象外・重複・不正")
            item = pool.pop(ref)
            if key == "new" and entry["old"] is not None:
                matches = references(item[2]) == references(entry["text"])
            else:
                matches = item[2] == entry["text"]
            if not matches:
                raise ValueError(f"変更一覧の{i}件目の {key} と章項の文言が不一致")
            pair.append(item)
        if not any(pair):
            raise ValueError("変更一覧に旧章項と新章項の両方がない")
        if entry["old"] == entry["new"]:
            raise ValueError("旧位置と新位置が同じ章項は移動一覧から除く")
        if None in pair and "確定台詞" in entry["text"]:
            raise ValueError("確定台詞を含む章項を追加・削除で付け替えられない")
        explicit.append(tuple(pair))
    if [references(s[2]) for s in old.values()] != [references(d[2]) for d in new.values()]:
        raise ValueError("変更一覧にない章項の追加・削除・順序・文言変更")
    return explicit, list(zip(old.values(), new.values()))


def compare(work: Path, candidate: Path, first: int, last: int, *, review=None, changes=None):
    before = (work / "design_specification.md").read_text(encoding="utf-8-sig")
    after = candidate.read_text(encoding="utf-8-sig")
    old, new = chapters(before), chapters(after)
    delta = len(new) - len(old)
    new_last = last + delta
    if not 1 <= first <= last <= len(old) or new_last < first:
        raise ValueError("旧章の対象範囲と変更後の章数を確認")
    directory = work / "_novel_text"
    files = directory.iterdir() if directory.exists() else ()
    for path in files:
        if not path.name.lower().startswith("novel_text") or path.suffix.lower() != ".md":
            continue
        parsed = parse_body_filename(path.name)
        if not parsed:
            raise ValueError(f"本文の対象章を特定できないため要確認 {path.name}")
        if parsed[0] >= first and (delta or parsed[0] <= last):
            raise ValueError(f"既稿に影響するため比較まで {path.name}")

    moved_old, moved_new = {}, {}
    outside_refs = []
    for n, block in old.items():
        if first <= n <= last:
            continue
        target = n if n < first else n + delta
        if block == new[target]:
            continue
        compare_block = renumbered_block if delta and n > last else references
        if compare_block(block) != compare_block(new[target]):
            raise ValueError(f"対象外の第{n}章に変更あり（新第{target}章）")
        if target == n:
            for lineno, (a, b) in enumerate(zip(block.splitlines(), new[target].splitlines()), 1):
                if a != b:
                    outside_refs.append(((n, f"行{lineno}", a), (target, f"行{lineno}", b)))
    # 改番された後続章も、章ごとに元の章項を保持する。
    pairs = [(first, last, first, new_last)]
    if delta:
        pairs.extend((n, n, n + delta, n + delta) for n in range(last + 1, len(old) + 1))
    mapping = []
    for start, end, target_start, target_end in pairs:
        src = items(old, start, end)
        dst = items(new, target_start, target_end, candidate=True)
        if start == first and changes is not None:
            explicit, kept = changed_items(src, dst, changes)
            for source, dest in explicit:
                if source and dest and QUOTE.search(source[2]):
                    moved_old.setdefault(source[0], set()).add(source[1])
                    moved_new.setdefault(dest[0], set()).add(dest[1])
            mapping.extend(explicit)
            mapping.extend(kept)
            continue
        if [references(s[2]) for s in src] != [references(d[2]) for d in dst]:
            raise ValueError(f"旧第{start}〜{end}章の章項の欠落・追加・順序・文言を確認")
        mapping.extend(zip(src, dst))
    # 章項以外の注記にある確定台詞も保護する。
    if (Counter(QUOTE.findall(before)) != Counter(QUOTE.findall(after))
            or stationary_quotes(before, old, moved_old) != stationary_quotes(after, new, moved_new)):
        raise ValueError("確定台詞の原文・順序を確認")
    if review is not None:
        # 原文を使い、章外の必須節・コメント・移動に伴う参照の差も落とさない。
        review.extend(difflib.unified_diff(
            before.splitlines(), after.splitlines(), fromfile="変更前", tofile="変更案",
            n=1, lineterm=""))
    return mapping + outside_refs


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("candidate", type=Path, help="変更案の設計書全文")
    parser.add_argument("--first", type=int, required=True, help="対象の旧先頭章")
    parser.add_argument("--last", type=int, required=True, help="対象の旧末尾章")
    parser.add_argument("--changes", type=Path, help="採用した順序変更・追加・削除の一覧（JSON）")
    args = parser.parse_args(argv)
    try:
        review = []
        changes = None
        if args.changes is not None:
            changes = json.loads(args.changes.read_text(encoding="utf-8-sig"))
            if not isinstance(changes, list):
                raise ValueError("変更一覧は配列で指定")
        mapping = compare(args.work, args.candidate, args.first, args.last, review=review, changes=changes)
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print("| 旧章.項 | 新章.項 | 出来事 |")
    print("|---|---|---|")
    for index, (old, new) in enumerate(mapping):
        label = ""
        if changes and index < len(changes):
            if old is None:
                label = "【追加】"
            elif new is None:
                label = "【削除】"
            else:
                label = "【移動】"
        if old and new and old[2] != new[2]:
            refs = [f"{a}→{b}" for a, b in zip(REFERENCE.findall(old[2]), REFERENCE.findall(new[2])) if a != b]
            label += "【参照変更 " + "、".join(refs) + "】"
        item = new or old
        assert item is not None  # 対応表の行は新旧の少なくとも一方を持つ
        body = item[2].replace("\n", "<br>").replace("|", r"\|")
        print(f"| {position(old) if old else 'なし'} | {position(new) if new else 'なし'} | {label}{body} |")
    if review:
        print("\n要確認（章項の移動・参照の改番・章外の追加削除を含む原文差分）")
        print("\n".join(review))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
