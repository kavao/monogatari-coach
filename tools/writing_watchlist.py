"""作者共通と作品限定の注意表現。執筆経路に渡すのは有効な指示だけ。"""
from __future__ import annotations

import argparse
import os
import re
import sys
import socket
import tempfile
from dataclasses import dataclass, replace
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEVELS = ("禁止", "原則回避", "多用注意", "文脈確認", "観察中")
START = "## 注意表現\n<!-- writing-watchlist:start -->"
END = "<!-- writing-watchlist:end -->"
HEADER = "| ID | 状態 | 適用先 | 手掛かり | 強度 | 条件 | 残す条件 | 対応 |\n|" + "---|" * 8
HISTORY = "### 注意表現の変更履歴\n| 日付 | ID | 変更前 | 変更後 | 根拠 |\n|" + "---|" * 5


@dataclass(frozen=True)
class Rule:
    id: str
    state: str
    scope: str
    cue: str
    level: str
    condition: str
    keep: str
    action: str

    def cells(self):
        return (self.id, self.state, self.scope, self.cue, self.level,
                self.condition, self.keep, self.action)

    def describe(self):
        return "・".join(self.cells()[1:])


def section(text: str) -> str:
    text = text.replace("\r\n", "\n").lstrip("\ufeff")
    if "<!-- writing-watchlist:" not in text:
        return ""
    if (text.count("<!-- writing-watchlist:") != 2 or text.count(START) != 1
            or text.count(END) != 1 or text.index(END) < text.index(START)):
        raise ValueError("注意表現の開始・終了印が不正。原本を別に退避し、隣の .md.watchlist.bak と比較して注意表現の節と履歴だけを復元してください")
    return text[text.index(START):text.index(END) + len(END)]


def parse(text: str, prefix: str):
    block = section(text)
    if not block:
        if re.search(r"(?m)^## 注意表現\s*$", text) or (prefix == "W" and text.strip()):
            raise ValueError("既存の注意表現の書式を確認してください")
        return {}, []
    first = START + "\n" + HEADER + "\n"
    if not block.startswith(first) or block.count(HISTORY) != 1:
        raise ValueError("注意表現の表または履歴が不正")
    body, log = block[len(first):-len(END)].split(HISTORY)
    rules = {}
    for line in body.strip().splitlines():
        cells = [s.strip() for s in line.split("|")]
        if len(cells) != 10 or cells[0] or cells[-1] or not all(cells[1:-1]):
            raise ValueError("注意表現の列が不正")
        rule = Rule(*cells[1:-1])
        exception = prefix == "P" and rule.level == "例外" and re.fullmatch(r"W\d+", rule.cue)
        if (not re.fullmatch(prefix + r"\d{2,}", rule.id) or rule.id in rules
                or rule.state not in ("有効", "無効", "候補")
                or not (exception or rule.level in LEVELS)):
            raise ValueError(f"注意表現のID・状態・強度が不正または重複: {rule.id}")
        rules[rule.id] = rule
    return rules, log.strip().splitlines()


def source(work, prefix, root):
    if prefix == "W":
        return root / "_how_to" / "writing_watchlist.md"
    if not work or not (work / "_meta.md").is_file():
        raise ValueError("作品限定の更新には --work と既存の _meta.md が必要")
    return work / "_meta.md"


def read_rules(work=None, root=None, *, partial=False):
    rules = {}
    for prefix in ("W", "P"):
        if prefix == "P" and (not work or not (work / "_meta.md").is_file()):
            continue
        path = source(work, prefix, root or ROOT)
        try:
            if path.exists():
                rules.update(parse(path.read_text(encoding="utf-8-sig"), prefix)[0])
        except (OSError, ValueError) as error:
            if not partial:
                raise
            print(f"{path.name} の注意表現を適用できません: {error}", file=sys.stderr)
    return rules


def instructions(rules, review=False):
    for r in rules.values():
        if r.state != "有効" or r.level not in LEVELS[:4 if review else 3]:
            continue
        note = f"{r.id} {r.scope}・{r.level}「{r.cue}」{r.condition}。{r.action}。残す条件は{r.keep}"
        for ex in rules.values():
            if ex.state == "有効" and ex.level == "例外" and ex.cue == r.id:
                note += f"。{ex.id} {ex.scope}で{ex.condition}場合は残す"
        yield note


def draft_notes(work, root=None):
    return list(instructions(read_rules(work, root, partial=True)))


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
        except BaseException:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def save(path, prefix, args):
    raw = path.read_bytes() if path.exists() else b""
    text = raw.decode("utf-8-sig").replace("\r\n", "\n")
    rules, history = parse(text, prefix)
    old = rules.get(args.id)
    if args.id and not old:
        raise ValueError("対象IDがありません")
    if args.command in ("disable", "enable"):
        if not old:
            raise ValueError("--id が必要")
        new = replace(old, state="無効" if args.command == "disable" else "有効")
    else:
        if not old and not (args.cue and args.condition):
            raise ValueError("IDを省く場合は --cue と --condition が必要")
        if not old:
            matches = [r for r in rules.values() if (r.cue, r.condition) == (args.cue, args.condition)
                       and (args.scope is None or r.scope == args.scope)]
            if len(matches) > 1:
                raise ValueError("複数の適用先があります。--id か --scope を指定してください")
            old = matches[0] if matches else None
        if not old and not args.level:
            raise ValueError("新規登録には --level が必要")
        if old and args.state is not None and old.state != args.state:
            raise ValueError("既存項目の採用・再開は enable、解除は disable を使ってください")
        number = max((int(k[1:]) for k in rules), default=0) + 1
        base = old or Rule(f"{prefix}{number:02}", "有効", "本文の地の文", "", "", "",
                           "確定台詞・作中の正式名称", "前後を読み重複を避ける")
        changes = {key: value for key, value in vars(args).items()
                   if key in ("scope", "cue", "condition", "level", "keep", "action", "state")
                   and value is not None}
        new = replace(base, **changes)
        if new.level == "例外" and (prefix != "P" or new.cue not in read_rules(None)):
            raise ValueError("作品の例外には登録済みの作者共通IDが必要")
        similar = [r for r in rules.values() if r.id != new.id and r.cue == new.cue]
        if any((r.scope, r.condition) == (new.scope, new.condition) for r in similar):
            raise ValueError("別IDの登録と重複します")
        if similar and not old and not args.separate:
            ids = ", ".join(r.id for r in similar)
            raise ValueError(f"同じ手掛かりがあります（{ids}）。変更は --id、別の注意として追加する場合は --separate")
    for cell in (*new.cells(), args.reason):
        if (not cell.strip() or cell.strip() != cell or any(c in cell for c in "|\r\n")
                or "<!--" in cell or len(cell.splitlines()) != 1):
            raise ValueError("空欄・両端空白・縦棒・改行・コメント開始記号は使用不可")
    if old == new:
        return new.id
    rules[new.id] = new
    before = old.describe() if old else "未登録"
    history.append(f"| {date.today()} | {new.id} | {before} | {new.describe()} | {args.reason} |")
    rows = ["| " + " | ".join(r.cells()) + " |" for r in rules.values()]
    block = "\n".join([START, HEADER, *rows, "", HISTORY, *history, END])
    prev = section(text)
    updated = text.replace(prev, block) if prev else text + ("\n\n" if text else "") + block + "\n"
    if parse(updated, prefix) != (rules, history):
        raise ValueError("保存前の再読込に失敗")
    if b"\r\n" in raw:
        updated = updated.replace("\n", "\r\n")
    data = updated.encode("utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8")
    if (path.read_bytes() if path.exists() else b"") != raw:
        raise ValueError("更新中に保存先が変化しました")
    if raw:
        atomic(path.with_suffix(".md.watchlist.bak"), raw)
    atomic(path, data)
    if path.read_bytes() != data:
        raise ValueError("保存後の照合に失敗")
    return new.id


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=["list", "draft", "review", "put", "enable", "disable"])
    p.add_argument("--work", type=Path)
    p.add_argument("--id")
    p.add_argument("--scope")
    p.add_argument("--separate", action="store_true")
    p.add_argument("--cue")
    p.add_argument("--condition")
    p.add_argument("--level", choices=(*LEVELS, "例外"))
    p.add_argument("--keep")
    p.add_argument("--action")
    p.add_argument("--reason", default="作者指示")
    p.add_argument("--state", choices=("有効", "候補"))
    a = p.parse_args(argv)
    if a.work and not (a.work / "_meta.md").is_file():
        p.error("作品の _meta.md が見つかりません")
    if a.command in ("list", "draft", "review"):
        rules = read_rules(a.work, partial=a.command != "list")
        if a.command == "list":
            for r in rules.values():
                print(r.id, r.describe())
        else:
            for line in instructions(rules, a.command == "review"):
                print(line)
        return
    prefix = "P" if a.work else "W"
    path = source(a.work, prefix, ROOT)
    if a.work:
        from novel_meta_check import _StoryReflectionGuard
        with _StoryReflectionGuard(a.work.resolve()):
            print(save(path, prefix, a))
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        lock = path.with_suffix(".lock")
        try:
            handle = lock.open("x", encoding="utf-8")
        except FileExistsError as exc:
            owner = lock.read_text(encoding="utf-8", errors="replace")[:160] or "所有者不明"
            raise ValueError(f"{lock.name} が存在します（{owner}）。他の端末を含め更新が終わったことを確認後、残存ロックだけを退避してください") from exc
        try:
            with handle:
                handle.write(f"{socket.gethostname()} PID={os.getpid()} {datetime.now().astimezone().isoformat()}")
                handle.flush()
                print(save(path, prefix, a))
        finally:
            lock.unlink()


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        sys.exit(f"注意表現を処理できません: {exc}")
