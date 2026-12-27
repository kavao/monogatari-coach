#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""how_to の軽量マニフェストに基づき、欠けている欄の空枠だけを安全に差し込む。

既定は読み取り専用（差分表示のみ）。書込みは `--apply` のときだけ行う。
- 既存の中身・確定台詞・未記入行（filler）・BOM・既存行の改行コードは変更しない。
- 書込みは一時ファイルを経由し、元バイトが途中で変わっていなければ `os.replace` で置き換える。
- 書込み前に `_novel_text_backup/<元ファイル名>_vNNN.md` へ元バイトのまま退避する。
- ストーリー反映と同じ判定・排他（`cmd_inspect` + `acquire_lock` + snapshot）を保持する。
- 2段階: `skip_when.field` が未決の章には `chapter_extra_fields` の枠を足さない。
- ツール側に作業固有の欄名・並び順を持たない。定義はすべて `format_manifest.py` 経由で読む。
"""

from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

import format_manifest as nfm  # noqa: E402
import novel_migration_audit as nma  # noqa: E402
import story_reflection_op as sro  # noqa: E402

BACKUP_DIR_NAME = "_novel_text_backup"
_BOM = b"\xef\xbb\xbf"
_CHAPTER_HEAD_RE = re.compile(r"^(#{2,3}\s*第(\d+)章.*)$")
_FIELD_LINE_RE = re.compile(r"^[^\S\r\n]*[-*]?[^\S\r\n]*\*{0,2}[^*:\n：]+?\*{0,2}[^\S\r\n]*[:：]")
_TABLE_ROW_RE = re.compile(r"^[^\S\r\n]*\|")
_BACKUP_VER_RE = re.compile(r"_v(\d+)\.md$")


class SyncError(RuntimeError):
    """適用できない状態。"""


def _dominant_eol(text: str) -> str:
    return "\r\n" if text.count("\r\n") > text.count("\n") - text.count("\r\n") else "\n"


def _next_backup_path(work: Path, filename: str) -> Path:
    backup_dir = work / BACKUP_DIR_NAME
    prefix = f"{filename}_v"
    max_ver = 0
    if backup_dir.is_dir():
        for entry in backup_dir.iterdir():
            if not entry.name.startswith(prefix):
                continue
            match = _BACKUP_VER_RE.search(entry.name)
            if match:
                max_ver = max(max_ver, int(match.group(1)))
    return backup_dir / f"{filename}_v{max_ver + 1:03d}.md"


def _write_atomic_with_backup(path: Path, expected_raw: bytes, new_text: str, *, work: Path) -> Path:
    """元の BOM・既存行の改行を保ち、退避してから一時ファイル経由で置き換える。"""
    backup_path = _next_backup_path(work, path.name)
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    backup_path.write_bytes(expected_raw)

    bom = _BOM if expected_raw.startswith(_BOM) else b""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_bytes(bom + new_text.encode("utf-8"))
    try:
        if path.read_bytes() != expected_raw:
            raise SyncError(f"{path.name} が書き込みの途中で変わった。もう一度実行する")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    return backup_path


class _StoryReflectionGuard:
    """`_novel_meta_check._StoryReflectionGuard` と同じ判定・排他を持つ。"""

    def __init__(self, work: Path) -> None:
        self.work = work
        self.held: Any = None

    @staticmethod
    def _snapshot(paths: sro.NovelPaths) -> tuple[bytes | None, bytes | None]:
        def read(p: Path) -> bytes | None:
            return p.read_bytes() if p.is_file() else None

        return read(paths.current), read(paths.journal)

    def __enter__(self) -> "_StoryReflectionGuard":
        try:
            paths = sro.NovelPaths(self.work)
            snapshot = self._snapshot(paths)
            verdict = sro.cmd_inspect(paths)["verdict"]
        except sro.OpError as error:
            raise SyncError(f"ストーリー反映の状態を確かめられない（{error.code}）") from error
        if verdict not in {"terminal_match", "missing", "terminal"}:
            raise SyncError(f"ストーリー反映の操作が途中（{verdict}）。終わってから実行する")
        try:
            self.held = sro.acquire_lock(paths, "format-sync-" + os.urandom(4).hex())
        except sro.OpError as error:
            raise SyncError(f"ストーリー反映の排他を取れない（{error.code}）") from error
        if self._snapshot(paths) != snapshot:
            self._release()
            raise SyncError("ストーリー反映の操作が始まった。終わってから実行する")
        return self

    def _release(self) -> None:
        if self.held is not None and not sro.unlink_owned_lock(self.held):
            self.held = None
            raise SyncError("ストーリー反映の排他を消せない。lock-inspect で確かめる")
        self.held = None

    def __exit__(self, *exc: object) -> None:
        self._release()


def check_story_reflection_clear(work: Path) -> None:
    """互換ヘルパー: ストーリー反映の途中・lock 中なら SyncError を送出する。"""
    with _StoryReflectionGuard(work):
        return


def _insert_config_rows(text: str, missing_rows: list[str], filler: str) -> tuple[str, list[str]]:
    """基本情報表（novel_ID を含む表、無ければ先頭の Markdown 表）の末尾に欠けた行を差し込む。"""
    if not missing_rows:
        return text, []
    lines = text.splitlines(keepends=True)
    table_ranges: list[tuple[int, int]] = []
    idx = 0
    while idx < len(lines):
        if _TABLE_ROW_RE.match(lines[idx]):
            start = idx
            while idx < len(lines) and _TABLE_ROW_RE.match(lines[idx]):
                idx += 1
            table_ranges.append((start, idx))
        else:
            idx += 1
    if not table_ranges:
        return text, []
    chosen = table_ranges[0]
    for start, end in table_ranges:
        block = "".join(lines[start:end])
        if re.search(r"^[^\S\r\n]*\|[^\S\r\n]*novel_ID[^\S\r\n]*\|", block, re.M | re.I):
            chosen = (start, end)
            break
    insert_at = chosen[1]
    eol = _dominant_eol(text)
    new_lines = [f"| {label} | {filler} |{eol}" for label in missing_rows]
    if insert_at > 0 and not lines[insert_at - 1].endswith(("\n", "\r")):
        lines[insert_at - 1] += eol
    return "".join(lines[:insert_at] + new_lines + lines[insert_at:]), list(missing_rows)


def _chapter_spans(lines: list[str]) -> list[tuple[int, int, int]]:
    """(chapter_num, heading_idx, end_idx) の一覧。"""
    heads: list[tuple[int, int, int]] = []
    for i, line in enumerate(lines):
        match = _CHAPTER_HEAD_RE.match(line.rstrip("\r\n"))
        if match:
            level = len(match.group(1)) - len(match.group(1).lstrip("#"))
            heads.append((int(match.group(2)), i, level))
    spans: list[tuple[int, int, int]] = []
    for num, start, level in heads:
        end = len(lines)
        for j in range(start + 1, len(lines)):
            hm = re.match(r"^(#{1,6})\s", lines[j])
            if hm and len(hm.group(1)) <= level:
                end = j
                break
        spans.append((num, start, end))
    return spans


def _default_insertion_index(lines: list[str], start: int, end: int) -> int:
    """章見出し直後のメタ欄ブロックの末尾（ただし **状態** / **分量目安** / **確定** より前）。"""
    cursor = start + 1
    while cursor < end and lines[cursor].strip() == "":
        cursor += 1
    last_meta = cursor
    while cursor < end:
        stripped = lines[cursor].strip()
        if not stripped:
            break
        if re.match(r"^[-*]?[^\S\r\n]*\*{0,2}(?:状態|分量目安|確定|状態変化)\*{0,2}[^\S\r\n]*[:：]", stripped):
            return cursor
        if _FIELD_LINE_RE.match(lines[cursor]):
            last_meta = cursor + 1
            cursor += 1
            continue
        break
    return last_meta


def _find_line_index(
    lines: list[str],
    start: int,
    end: int,
    label: str,
    aliases: dict[str, tuple[str, ...]],
) -> int | None:
    for idx in range(start + 1, end):
        for name in nfm.names_for_label(label, aliases):
            if nfm.label_line_re(name).match(lines[idx].rstrip("\r\n")):
                return idx
    return None


def _plan_single_chapter_lines(
    lines: list[str],
    start: int,
    end: int,
    merged_body: str,
    profiles: list[nfm.FormatProfile],
    *,
    chapter_num: int,
    eol: str,
) -> tuple[list[tuple[int, str]], list[str]]:
    """章ごとの欠け欄を、マニフェスト順を保って既存欄の直前または末尾へ挿す計画を作る。"""
    # (label, filler, aliases, is_extra)
    ordered: list[tuple[str, str, dict[str, tuple[str, ...]], bool]] = []
    seen_all: set[str] = set()
    for profile in profiles:
        for label in profile.chapter_fields:
            if label not in seen_all:
                ordered.append((label, profile.filler, profile.aliases, False))
                seen_all.add(label)
        if not nfm.skip_extra_fields(merged_body, profile):
            for label in profile.chapter_extra_fields:
                if label not in seen_all:
                    ordered.append((label, profile.filler, profile.aliases, True))
                    seen_all.add(label)

    # 既存の各欄の現在行インデックスを記録
    existing_idx: dict[str, int] = {}
    for label, _filler, aliases, _is_extra in ordered:
        found = _find_line_index(lines, start, end, label, aliases)
        if found is not None:
            existing_idx[label] = found

    fallback = _default_insertion_index(lines, start, end)
    # 末尾から逆順に見ることで、「後ろにある最初の既存欄の直前」を決める
    next_anchor: int | None = None
    planned: list[tuple[int, str]] = []
    notes: list[str] = []
    # 後ろに既存欄が一つも無いときは、直前の既存欄の直後へ挿す（深度より前に他の欄が来ない）
    prev_anchors: list[int | None] = []
    last_seen: int | None = None
    for label, _filler, _aliases, _is_extra in ordered:
        prev_anchors.append(last_seen)
        if label in existing_idx:
            last_seen = existing_idx[label]

    for idx_in_ordered in range(len(ordered) - 1, -1, -1):
        label, filler, aliases, is_extra = ordered[idx_in_ordered]
        if nfm.field_state(merged_body, label, filler=filler, aliases=aliases) != nfm.STATE_MISSING:
            if label in existing_idx:
                next_anchor = existing_idx[label]
            continue
        if next_anchor is not None:
            at = next_anchor
        elif prev_anchors[idx_in_ordered] is not None:
            at = prev_anchors[idx_in_ordered] + 1  # type: ignore[operator]
        else:
            at = fallback
        planned.append((at, f"**{label}**: {filler}{eol}"))
        suffix = "（推奨）" if is_extra else ""
        notes.append(f"design_specification.md: 第{chapter_num}章に **{label}** の空枠を追加{suffix}")

    planned.reverse()
    notes.reverse()
    return planned, notes


def plan_design_changes(
    design_text: str,
    profiles: list[nfm.FormatProfile],
) -> tuple[str, list[str]]:
    """設計書の各章に欠けている空枠だけを、マニフェスト順・2段階で挿入する。"""
    eol = _dominant_eol(design_text)
    lines = design_text.splitlines(keepends=True)
    spans = _chapter_spans(lines)
    merged_bodies: dict[int, str] = {}
    for num, start, end in spans:
        merged_bodies[num] = merged_bodies.get(num, "") + "".join(lines[start:end])

    all_insertions: list[tuple[int, int, str]] = []  # (at, seq, line)
    notes: list[str] = []
    seen_chapters: set[int] = set()
    seq = 0
    for num, start, end in spans:
        if num in seen_chapters:
            continue
        seen_chapters.add(num)
        chapter_planned, chapter_notes = _plan_single_chapter_lines(
            lines,
            start,
            end,
            merged_bodies[num],
            profiles,
            chapter_num=num,
            eol=eol,
        )
        for at, line in chapter_planned:
            all_insertions.append((at, seq, line))
            seq += 1
        notes.extend(chapter_notes)

    if not all_insertions:
        return design_text, []

    # 同じ挿入位置なら元の順（seq 昇順）を保ったまま、行インデックスの後ろから差し込む
    grouped: dict[int, list[str]] = {}
    for at, _seq, line in sorted(all_insertions, key=lambda item: (item[0], item[1])):
        grouped.setdefault(at, []).append(line)
    for at in sorted(grouped, reverse=True):
        chunk = list(grouped[at])
        if at > 0 and not lines[at - 1].endswith(("\n", "\r")):
            chunk.insert(0, eol)
        lines[at:at] = chunk
    return "".join(lines), notes


def _unified_diff(filename: str, before: str, after: str) -> str:
    return "".join(
        difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile=f"a/{filename}",
            tofile=f"b/{filename}",
        )
    )


def _read_raw_text(path: Path) -> tuple[bytes, str] | None:
    if not path.is_file():
        return None
    raw = path.read_bytes()
    return raw, raw.decode("utf-8-sig")


def _compute_plan(
    work: Path,
    active: list[nfm.FormatProfile],
) -> tuple[list[str], dict[str, str], dict[Path, tuple[bytes, str]]]:
    changes: list[str] = []
    diffs: dict[str, str] = {}
    updates: dict[Path, tuple[bytes, str]] = {}

    config_path = work / "config.md"
    cfg_pair = _read_raw_text(config_path)
    if cfg_pair is not None:
        cfg_raw, cfg_text = cfg_pair
        missing_rows: list[str] = []
        seen_cfg: set[str] = set()
        filler_for_cfg = active[0].filler
        for profile in active:
            for label in profile.config_rows:
                if label in seen_cfg:
                    continue
                if nma._config_row_state(cfg_text, label, profile.filler) == nfm.STATE_MISSING:
                    missing_rows.append(label)
                    seen_cfg.add(label)
                    filler_for_cfg = profile.filler
        if missing_rows:
            after_cfg, added_rows = _insert_config_rows(cfg_text, missing_rows, filler_for_cfg)
            if added_rows and after_cfg != cfg_text:
                for label in added_rows:
                    changes.append(f"config.md: 表の行 | {label} | の空枠を追加")
                diffs["config.md"] = _unified_diff("config.md", cfg_text, after_cfg)
                updates[config_path] = (cfg_raw, after_cfg)

    design_path = work / "design_specification.md"
    design_pair = _read_raw_text(design_path)
    if design_pair is not None:
        design_raw, design_text = design_pair
        after_design, design_notes = plan_design_changes(design_text, active)
        if after_design != design_text:
            changes.extend(design_notes)
            diffs["design_specification.md"] = _unified_diff(
                "design_specification.md", design_text, after_design
            )
            updates[design_path] = (design_raw, after_design)

    return changes, diffs, updates


def sync_work(
    work: Path,
    *,
    apply: bool = False,
    catalog_root: Path | None = None,
) -> dict[str, Any]:
    work = work.resolve()
    manifest = nfm.load_repo_manifest(catalog_root or nfm.repo_root())
    if manifest is None:
        return {
            "work": str(work.as_posix()),
            "applied": False,
            "status": "manifest_missing",
            "message": "定義がないため未検査",
            "changes": [],
            "diffs": {},
            "backups": [],
        }
    meta_read = nma.read_file(work / "_meta.md")
    if meta_read.state == "ok" and meta_read.text is not None and nma.CURRENTIZE_DECLINE.search(meta_read.text):
        return {
            "work": str(work.as_posix()),
            "applied": False,
            "status": "declined",
            "message": "契約見送り済みのため対象外",
            "changes": [],
            "diffs": {},
            "backups": [],
        }
    selected = nma.selected_relative_ids(meta_read)
    design_read = nma.read_file(work / "design_specification.md")
    design_text = design_read.text if design_read.state == "ok" and design_read.text else ""
    active = [p for p in manifest.profiles if nfm.profile_active(selected, p, design_text=design_text)]
    if not active:
        return {
            "work": str(work.as_posix()),
            "applied": False,
            "status": "no_matching_profile",
            "message": "該当するフォーマット定義なし",
            "changes": [],
            "diffs": {},
            "backups": [],
        }

    backups: list[str] = []
    if apply:
        with _StoryReflectionGuard(work):
            changes, diffs, updates = _compute_plan(work, active)
            for path, (expected_raw, new_text) in updates.items():
                backup_path = _write_atomic_with_backup(path, expected_raw, new_text, work=work)
                backups.append(str(backup_path.as_posix()))
    else:
        changes, diffs, updates = _compute_plan(work, active)

    return {
        "work": str(work.as_posix()),
        "applied": bool(apply and updates),
        "status": "updated" if (apply and updates) else ("planned" if updates else "clean"),
        "manifest": {
            "source_kind": manifest.source_kind,
            "updated_at": manifest.updated_at,
        },
        "changes": changes,
        "diffs": diffs,
        "backups": backups,
    }


def _print_human(payload: dict[str, Any]) -> None:
    print(f"=== フォーマット枠同期: {Path(payload['work']).name} ({payload['status']}) ===")
    if payload.get("message"):
        print(payload["message"])
    if payload.get("changes"):
        for line in payload["changes"]:
            print(f"- {line}")
    else:
        print("差分なし")
    for name, diff_text in (payload.get("diffs") or {}).items():
        if diff_text:
            print(f"--- diff: {name} ---")
            print(diff_text, end="" if diff_text.endswith("\n") else "\n")
    if payload.get("backups"):
        print("退避:")
        for b in payload["backups"]:
            print(f"- {b}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="マニフェストに基づき欠けている欄の空枠を差し込む（既定は表示のみ。--apply で書込み）"
    )
    parser.add_argument("work_dir", type=Path, help="novels/NNN_作品名")
    parser.add_argument("--apply", action="store_true", help="退避してから実際に書き込む")
    parser.add_argument("--dry-run", action="store_true", help="表示のみ（既定と同じ）")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
        except (OSError, ValueError):
            pass
    if args.apply and args.dry_run:
        print("--apply と --dry-run は同時に指定できない", file=sys.stderr)
        return 2
    if not args.work_dir.is_dir():
        print(f"作品フォルダが無い: {args.work_dir}", file=sys.stderr)
        return 2
    try:
        payload = sync_work(args.work_dir, apply=args.apply)
    except (SyncError, nfm.ManifestError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        _print_human(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
