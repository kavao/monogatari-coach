#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""旧形式作品の現行化診断（読み取り専用）。

Gate A（novel_project_check）には混ぜない。作品ファイルは書き換えない。
不足・要確認・情報を1回で列挙する。
プロファイル任意欄は `_how_to/format_manifest.yaml`（無ければ `_how_to.example/`）を読む。
定義が無いときは情報「定義がないため未検査」。欄は欄なし／未記入／記入済みの3状態。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

import format_manifest as nfm  # noqa: E402
import chapter_situation  # noqa: E402
import novel_character_md_check as nchar  # noqa: E402
import novel_code_allocate as nca  # noqa: E402
import novel_glossary as ngl  # noqa: E402
import novel_howto_contract_check as nhc  # noqa: E402
import novel_meta_check as nmc  # noqa: E402
import novel_project_check as npc  # noqa: E402
import novel_work_migrate as nwm  # noqa: E402

STATUS_DONE = ("執筆済み", "執筆済", "清書済", "清書中", "初稿", "完了")
STATUS_NOT_DONE_FIRST = ("未完了", "待ち", "未初稿", "初稿前")
LEFTOVER_PHRASES = ("人間中心、若妖精少数", "若妖精少数")
CURRENTIZE_DECLINE = nfm.CURRENTIZE_DECLINE
SHOWING_HEAD = re.compile(r"^#{2,3}\s*.*見せ方軸", re.M)
MIX_HEAD = re.compile(r"^#{2,3}\s*.*表現ミックス", re.M)
PROPOSAL_TARGET = re.compile(r"ターゲット層")
PROPOSAL_SYNOPSIS = re.compile(r"あらすじ")
PROPOSAL_APPEAL_HEAD = re.compile(r"^#{1,6}\s+.*魅力", re.M)
PROPOSAL_APPEAL_BOLD = re.compile(r"^\s*[-*]?\s*\*\*[^*]*魅力[^*]*\*\*\s*$", re.M)
CHAPTER_STATUS_ROW = re.compile(
    r"^\s*\|\s*CHAPTER_STATUS\s*\|",
    re.I | re.M,
)
CHAPTER_OUTLINE = re.compile(r"章構成")
VOLUME_HINT = re.compile(r"分量目安")
STATE_HINT = re.compile(r"状態変化")
_RE_HEADING = re.compile(r"^(#{1,6})\s")
_RE_TABLE_ROW = re.compile(r"^\s*\|")
_RE_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{3,}")

DESIGN_FILES = (
    "proposal.md",
    "design_specification.md",
    "config.md",
    "character.md",
    "world.md",
    "_meta.md",
)


# プロファイル任意欄の定義は `_how_to/format_manifest.yaml`（無ければ `_how_to.example/`）。
# tools 側に葉名・欄名を置かない。Gate A の必須にはしない。


@dataclass(frozen=True)
class Finding:
    id: str
    severity: str
    file: str
    message: str


@dataclass(frozen=True)
class FileRead:
    text: str | None
    state: str  # ok / missing / unreadable


def repo_root() -> Path:
    return _TOOLS_DIR.parent


def _issue_text(item: Any) -> str:
    if isinstance(item, dict):
        return str(item.get("message") or item)
    message = getattr(item, "message", None)
    return str(message or item)


def read_file(path: Path) -> FileRead:
    if not path.is_file():
        return FileRead(None, "missing")
    try:
        return FileRead(path.read_text(encoding="utf-8-sig"), "ok")
    except (OSError, UnicodeError):
        return FileRead(None, "unreadable")


def classify_status(status: str) -> str:
    """not_started / done / unknown。未完了・待ち・未初稿を完了より先に除く。"""
    if any(token in status for token in npc._STATUS_NOT_STARTED):
        return "not_started"
    if any(token in status for token in STATUS_NOT_DONE_FIRST):
        return "not_started"
    if any(token in status for token in STATUS_DONE):
        return "done"
    return "unknown"


def extract_schedule_section(design_text: str) -> tuple[bool, str]:
    """執筆スケジュール見出しの本文。同じかより上の見出しで区切る（### は残す）。"""
    lines = design_text.splitlines()
    start: int | None = None
    level: int | None = None
    for index, line in enumerate(lines):
        heading = _RE_HEADING.match(line)
        if heading and npc._RE_SCHEDULE_HEADING.search(line):
            start = index + 1
            level = len(heading.group(1))
            break
    if start is None:
        return False, ""
    body: list[str] = []
    for line in lines[start:]:
        heading = _RE_HEADING.match(line)
        if heading and level is not None and len(heading.group(1)) <= level:
            break
        body.append(line)
    return True, "\n".join(body)


def parse_schedule_from_section(section: str) -> dict[int, str]:
    schedule: dict[int, str] = {}
    for line in section.splitlines():
        match = npc._RE_SCHEDULE_LINE.search(line)
        if match:
            schedule[int(match.group(1))] = match.group(2).strip()
    return schedule


def looks_like_table(section: str) -> bool:
    rows = [ln for ln in section.splitlines() if _RE_TABLE_ROW.match(ln) and not _RE_TABLE_RULE.match(ln)]
    return len(rows) >= 2


def _chapter_list(chapters: list[int]) -> str:
    return "・".join(f"第{n}章" for n in chapters)


def inspect_schedule(design_text: str | None, written: list[int]) -> dict[str, Any]:
    """スケジュール節の形式と、本文がある章とのずれ。

    kind: missing_heading / empty / list / table / unreadable
    表形式など読めないときは「記載なし」を出さない。
    """
    findings: list[Finding] = []
    if design_text is None:
        return {"kind": "missing_heading", "parsed": {}, "findings": findings}

    has_heading, section = extract_schedule_section(design_text)
    parsed = parse_schedule_from_section(section) if has_heading else {}
    if not has_heading:
        if written:
            findings.append(
                Finding("schedule_no_heading", "confirm", "design_specification.md", "執筆スケジュール節が無い")
            )
        return {"kind": "missing_heading", "parsed": parsed, "findings": findings}

    if parsed:
        kind = "list"
    elif looks_like_table(section):
        kind = "table"
    elif section.strip():
        kind = "unreadable"
    else:
        kind = "empty"

    if kind in {"table", "unreadable"}:
        label = "表形式" if kind == "table" else "読めない形式"
        findings.append(
            Finding(
                "schedule_unreadable",
                "confirm",
                "design_specification.md",
                f"執筆スケジュールが{label}のため、章の状態を読み取れない（記載なしとは分けて扱う）",
            )
        )
        return {"kind": kind, "parsed": parsed, "findings": findings}

    if kind == "empty" and written:
        findings.append(
            Finding("schedule_unreadable", "confirm", "design_specification.md", "執筆スケジュール節が空で、章の状態を読み取れない")
        )
        return {"kind": kind, "parsed": parsed, "findings": findings}

    unknown: list[int] = []
    for chapter in written:
        status = parsed.get(chapter)
        if status is None:
            findings.append(
                Finding(
                    "schedule_missing_entry",
                    "confirm",
                    "design_specification.md",
                    f"第{chapter}章の本文があるのに、執筆スケジュールに記載がない",
                )
            )
            continue
        kind_status = classify_status(status)
        if kind_status == "not_started":
            findings.append(
                Finding(
                    "schedule_not_started",
                    "confirm",
                    "design_specification.md",
                    f"第{chapter}章の本文があるのに、執筆スケジュールが「{status}」のまま",
                )
            )
        elif kind_status == "unknown":
            unknown.append(chapter)
    if unknown:
        findings.append(
            Finding(
                "schedule_no_done",
                "confirm",
                "design_specification.md",
                f"{_chapter_list(unknown)}の本文があるのに、執筆スケジュールに完了を示す語が無い",
            )
        )
    return {"kind": kind, "parsed": parsed, "findings": findings}


def _story_sync_findings(work: Path, schedule: dict[str, Any]) -> list[Finding]:
    sync = npc._check_story_sync(work)
    own_ids = {item.id for item in schedule["findings"]}
    out: list[Finding] = []
    for warning in sync.get("warnings") or []:
        if "記載がありません" in warning:
            continue
        if "schedule_not_started" in own_ids and any(token in warning for token in npc._STATUS_NOT_STARTED):
            continue
        finding_id = "schedule_split" if "分割" in warning else "schedule_sync"
        out.append(Finding(finding_id, "confirm", "design_specification.md", warning))
    return out


def _duplicate_findings(work: Path, novels_root: Path) -> list[Finding]:
    parsed = nca.parse_folder_name(work.name)
    if parsed is None or not novels_root.is_dir():
        return []
    scan = nca.scan_novels(novels_root)
    findings: list[Finding] = []
    trunks = [e["folder"] for e in scan.get("entries") or [] if e["code"] == parsed.code and not e["branch"]]
    if len(trunks) > 1:
        findings.append(
            Finding(
                "duplicate_code",
                "gap",
                "config.md",
                f"番号 {parsed.digits} の元フォルダが複数ある（{', '.join(trunks)}）。先に採番し直す",
            )
        )
    for dup in scan.get("duplicates") or []:
        if dup["code"] == parsed.code and (dup.get("branch") or None) == parsed.branch:
            if parsed.branch:
                findings.append(
                    Finding(
                        "duplicate_code",
                        "gap",
                        "config.md",
                        f"同じ枝のフォルダが複数ある（{', '.join(dup['folders'])}）",
                    )
                )
    return findings


def _config_findings(work: Path, read: FileRead) -> list[Finding]:
    if read.state != "ok" or read.text is None:
        return []
    novel_id = nca.read_novel_id_from_config(work / "config.md")
    findings: list[Finding] = []
    if novel_id is None:
        if re.search(r"novel_ID", read.text, re.I):
            findings.append(
                Finding("config_table", "gap", "config.md", "novel_ID が表形式（| novel_ID |）ではない")
            )
        else:
            findings.append(Finding("config_table", "gap", "config.md", "novel_ID が無い"))
    verified = nca.verify_work_dir(work)
    for issue in verified.get("issues") or []:
        if "表形式で読み取れませんでした" in issue:
            continue
        findings.append(Finding("config_table", "gap", "config.md", issue))
    if not CHAPTER_STATUS_ROW.search(read.text):
        findings.append(
            Finding(
                "config_chapter_status",
                "info",
                "config.md",
                "CHAPTER_STATUS 行が無い（行なしは SYNOPSIS。既存の行は書き換えない）",
            )
        )
    findings.extend(_inspection_flag_findings(work, read))
    return findings


def _inspection_flag_findings(work: Path, read: FileRead) -> list[Finding]:
    """行そのものが無いこと。保存先の WARN（--check-inspection-layers）とは別。"""
    if read.state != "ok":
        return []
    from inspection_flags import FLAG_KEYS, InspectionConfigError, load_inspection_flags

    try:
        flags = load_inspection_flags(work / "config.md")
    except InspectionConfigError as error:
        return [Finding("inspection_flags", "confirm", "config.md", str(error))]
    missing = [key for key in FLAG_KEYS if not flags.is_explicit(key)]
    if not missing:
        return []
    return [
        Finding(
            "inspection_flags",
            "confirm",
            "config.md",
            "基本情報表に "
            + " / ".join(missing)
            + " 行が無い（行なしは暗黙 METRON OFF・CHRONOS OFF・AUDIT_LOG ON。書くかは確認。"
            "新規の既定 ON は当てない）",
        )
    ]


def _character_findings(work: Path, read: FileRead) -> list[Finding]:
    if read.state != "ok":
        return []
    try:
        result = nchar.check_character_file(work / "character.md", novel_dir=work, profile="plan", root=repo_root())
    except (OSError, UnicodeError):
        return [Finding("unreadable_file", "confirm", "character.md", "character.md が UTF-8 として読めない")]
    findings: list[Finding] = []
    for error in result.get("errors") or []:
        findings.append(Finding("character_structure", "gap", "character.md", _issue_text(error)))
    for warning in result.get("warnings") or []:
        findings.append(Finding("character_structure", "confirm", "character.md", _issue_text(warning)))
    return findings


def _has_currentize_decline(gate_b: str) -> bool:
    return bool(CURRENTIZE_DECLINE.search(gate_b))


def _meta_yaml_findings(work: Path) -> list[Finding]:
    """画像用メタ。METRON の有無とは別。無いときは現行化の不足。"""
    yaml_path = work / "_meta.yaml"
    yml_path = work / "_meta.yml"
    if yaml_path.is_file():
        return []
    if yml_path.is_file():
        return [
            Finding(
                "meta_yaml",
                "confirm",
                "_meta.yml",
                "_meta.yml がある（novel_scaffold.py --meta-only で _meta.yaml へリネーム可能）",
            )
        ]
    return [
        Finding(
            "meta_yaml",
            "gap",
            "_meta.yaml",
            "_meta.yaml が無い（novel_scaffold.py --meta-only で作成可能）",
        )
    ]


def _meta_findings(read: FileRead) -> list[Finding]:
    if read.state != "ok" or read.text is None:
        return []
    text = read.text.replace("\r\n", "\n")
    form = nmc.check_text(text).form
    findings: list[Finding] = []
    if form != "new":
        findings.append(
            Finding(
                "meta_form",
                "gap",
                "_meta.md",
                f"_meta.md の形が {form}。形の移行は novel_meta_check.py migrate --dry-run",
            )
        )
    contract = nhc.check_meta(text, repo_root())
    has_selected = contract.format == "new" and bool(contract.selected)
    declined = _has_currentize_decline(nhc.extract_gate_b(text))
    if declined and not has_selected:
        findings.append(
            Finding("contract_declined", "info", "_meta.md", "創作技法契約は見送り済み。同じ確認を繰り返さない")
        )
        return findings
    if not has_selected:
        findings.append(
            Finding("contract_selected", "confirm", "_meta.md", "創作技法契約の selected が無い（本文の前に Gate B を入れるか確認）")
        )
    if not SHOWING_HEAD.search(text):
        findings.append(Finding("contract_showing", "confirm", "_meta.md", "見せ方軸の節が無い"))
    if not MIX_HEAD.search(text):
        findings.append(Finding("contract_mix", "confirm", "_meta.md", "表現ミックスの節が無い"))
    return findings


def _world_findings(read: FileRead) -> list[Finding]:
    if read.state != "ok" or read.text is None:
        return []
    findings: list[Finding] = []
    glossary = ngl.parse_glossary(read.text)
    if glossary.form == ngl.MISSING:
        findings.append(Finding("world_glossary", "gap", "world.md", "## 用語 節が無い"))
    elif glossary.form == ngl.LEGACY:
        findings.append(Finding("world_glossary", "confirm", "world.md", "用語集が旧形式（読取互換）"))
    for phrase in LEFTOVER_PHRASES:
        if phrase in read.text:
            findings.append(
                Finding(
                    "leftover_phrase",
                    "confirm",
                    "world.md",
                    f"旧テンプレート由来の定型句「{phrase}」がある（要確認。語彙リストは増やさない）",
                )
            )
            break
    return findings


def _proposal_findings(read: FileRead) -> list[Finding]:
    if read.state != "ok" or read.text is None:
        return []
    findings: list[Finding] = []
    if not PROPOSAL_TARGET.search(read.text):
        findings.append(Finding("proposal_target", "confirm", "proposal.md", "ターゲット層の記載が無い"))
    if not PROPOSAL_SYNOPSIS.search(read.text):
        findings.append(Finding("proposal_synopsis", "confirm", "proposal.md", "あらすじの記載が無い"))
    if not PROPOSAL_APPEAL_HEAD.search(read.text) and not PROPOSAL_APPEAL_BOLD.search(read.text):
        findings.append(Finding("proposal_appeal", "confirm", "proposal.md", "魅力の見出しが無い"))
    return findings


parse_chapter_blocks = nfm.parse_chapter_blocks


def _design_common_findings(design: FileRead, config: FileRead) -> list[Finding]:
    if design.state != "ok" or design.text is None:
        return []
    findings: list[Finding] = []
    has_outline = bool(CHAPTER_OUTLINE.search(design.text))
    if not has_outline and config.state == "ok" and config.text and CHAPTER_OUTLINE.search(config.text):
        has_outline = True
    if not has_outline:
        findings.append(Finding("design_outline", "confirm", "design_specification.md", "章構成の見出しが無い"))
    blocks, duplicates = parse_chapter_blocks(design.text)
    if duplicates:
        uniq = sorted(set(duplicates))
        findings.append(
            Finding(
                "design_chapter_dup",
                "confirm",
                "design_specification.md",
                f"{_chapter_list(uniq)}の見出しが複数ある（内容は結合して見る）",
            )
        )
    if not blocks:
        findings.append(
            Finding("design_chapter_fields", "confirm", "design_specification.md", "章見出し（第N章）が無い")
        )
        return findings
    missing_volume = [n for n, body in sorted(blocks.items()) if not VOLUME_HINT.search(body)]
    missing_state = [n for n, body in sorted(blocks.items()) if not STATE_HINT.search(body)]
    if missing_volume:
        findings.append(
            Finding(
                "design_volume",
                "confirm",
                "design_specification.md",
                f"{_chapter_list(missing_volume)}に分量目安が無い",
            )
        )
    if missing_state:
        findings.append(
            Finding(
                "design_state",
                "confirm",
                "design_specification.md",
                f"{_chapter_list(missing_state)}に状態変化が無い",
            )
        )
    return findings


def selected_relative_ids(read: FileRead) -> list[str]:
    if read.state != "ok" or read.text is None:
        return []
    contract = nhc.check_meta(read.text, repo_root())
    return [leaf.relative_id.replace("\\", "/") for leaf in contract.selected if leaf.relative_id]


def _source_note(source: str) -> str:
    if source == "working":
        return "作業用葉。公式の必須ではない"
    return "標準葉の任意欄"


def _match_note(profile: nfm.FormatProfile) -> str:
    return " / ".join(profile.selected_any)


def _config_row_state(text: str, label: str, filler: str) -> str:
    match = re.search(rf"^\s*\|\s*{re.escape(label)}\s*\|\s*([^|]*)\|", text, re.M)
    if not match:
        if nfm.config_table_has_row(text, label):
            return nfm.STATE_BLANK
        return nfm.STATE_MISSING
    value = match.group(1).strip()
    blanks = nfm.BLANK_VALUES | {filler.strip()}
    if value in blanks:
        return nfm.STATE_BLANK
    return nfm.STATE_FILLED


def _review_chapters(blocks: dict[int, str], profile: nfm.FormatProfile) -> list[str]:
    """検討用の候補。意図的な反復や例外を機械的な不適合にしない。"""
    notes = []
    for label in profile.chapter_review_fields:
        situations = {}
        previous = {}
        stages = {}
        for number, body in sorted(blocks.items()):
            state = nfm.field_state(body, label, filler=profile.filler, aliases=profile.aliases)
            prefix = f"第{number}章 {label}"
            match = nfm.find_label_match(body, label, aliases=profile.aliases)
            if match is None or state != nfm.STATE_FILLED:
                notes.append(f"{prefix} " + ("欄なし" if state == nfm.STATE_MISSING else "未記入"))
                continue
            value = match[1].strip()
            if value.startswith("対象外"):
                if not re.fullmatch(r"対象外（[^（）]*[^\s（）][^（）]*）", value):
                    notes.append(f"{prefix} 対象外の理由を記入")
                continue
            if label == "シチュエーション":
                situations[number] = value
                continue
            key = re.sub(r"\s+", "", value)
            if previous.get(key) == number - 1:
                notes.append(f"{prefix} 前章と同一。意図した反復か確認")
            previous[key] = number
            # 人物名 E番号 の明示された項だけを比較。説明内の区切りを除く。
            for part in re.split(r"[/／]", re.sub(r"（[^（）]*）", "", value)):
                entry = re.fullmatch(r"\s*([^／/]*?)\s*E([0-4])\s*", part)
                if not entry:
                    continue
                for name in entry[1].split("・"):
                    name = name.strip()
                    stage = int(entry[2])
                    if name in stages:
                        old_number, old = stages[name]
                        if old_number < number and old > stage:
                            notes.append(f"{prefix} {name} 第{old_number}章 E{old}→E{stage}。理由を確認")
                    stages[name] = number, stage
        if situations:
            notes.extend(f"{label} {note}" for note in chapter_situation.repeated_situations(situations))
    return notes


def _review_illustrations(work: Path) -> list[str]:
    """時刻差は再確認の目安。内容の不一致とは判定しない。"""
    pages = work / "illustrations" / "pages"
    notes = []
    if not pages.is_dir():
        return notes
    for text in sorted((work / "_novel_text").glob("novel_text*.md")):
        match = re.fullmatch(r"novel_text(\d+)\.md", text.name)
        if not match:
            continue
        chapter = int(match[1])
        try:
            modified = text.stat().st_mtime_ns
            older = [p.name for p in sorted(pages.glob(f"illustration_{chapter:02d}_p*.yaml"))
                     if p.stat().st_mtime_ns < modified]
        except OSError:
            notes.append(f"第{chapter}章 本文と挿絵の更新日時を確認できない")
            continue
        if older:
            notes.append(f"第{chapter}章 本文更新後のタグ・挿絵を照合（本文より古い YAML: {', '.join(older)}）")
    return notes


def _profile_audit(
    selected: list[str],
    *,
    config: FileRead,
    design: FileRead,
    declined: bool = False,
    catalog_root: Path | None = None,
) -> tuple[list[Finding], dict[str, Any]]:
    """selected にある葉の欄名を検査し、3区分（欄なし／未記入／対象外・見送り）の要約も返す。"""
    report: dict[str, Any] = {
        "manifest": None,
        "active_profiles": [],
        "missing": [],
        "blank": [],
        "skipped": [],
    }
    if declined:
        report["skipped"].append("契約見送り（_meta.md §3.5）")
        return [], report
    try:
        manifest = nfm.load_repo_manifest(catalog_root or repo_root())
    except nfm.ManifestError as error:
        return (
            [
                Finding(
                    "format_manifest_invalid",
                    "confirm",
                    nfm.MANIFEST_NAME,
                    f"フォーマット定義が読めない: {error}",
                )
            ],
            report,
        )
    if manifest is None:
        return (
            [
                Finding(
                    "format_manifest_missing",
                    "info",
                    nfm.MANIFEST_NAME,
                    "定義がないため未検査",
                )
            ],
            report,
        )
    report["manifest"] = {
        "source_kind": manifest.source_kind,
        "updated_at": manifest.updated_at,
        "schema_version": manifest.schema_version,
    }
    design_text = design.text if design.state == "ok" and design.text else ""
    config_text = config.text if config.state == "ok" and config.text else ""
    if not selected and not design_text and not config_text:
        return [], report
    findings: list[Finding] = []
    blocks, _dups = parse_chapter_blocks(design.text) if design.state == "ok" and design.text else ({}, [])
    for profile in manifest.profiles:
        kind = nfm.profile_activation_kind(
            selected, profile, design_text=design_text, config_text=config_text
        )
        if not kind:
            continue
        report["active_profiles"].append(profile.id)
        if profile.chapter_review_fields:
            report.setdefault("chapter_review", []).extend(_review_chapters(blocks, profile))
        note = _source_note(profile.source)
        if kind == "selected":
            reason_prefix = f"selected に {_match_note(profile)} があるのに、"
        elif kind == "config_genre":
            genres = " / ".join(profile.config_genre_any) or profile.id
            reason_prefix = f"config.md のジャンルが {genres} なのに、"
        else:
            hit_fields = " / ".join(profile.design_chapter_fields_any)
            reason_prefix = f"設計書に {hit_fields} の行があるのに、"
        if config.state == "ok" and config.text is not None:
            missing_config: list[str] = []
            blank_config: list[str] = []
            for label in profile.config_rows:
                state = _config_row_state(config.text, label, profile.filler)
                if state == nfm.STATE_MISSING:
                    missing_config.append(label)
                elif state == nfm.STATE_BLANK:
                    blank_config.append(label)
            for label in missing_config:
                report["missing"].append(f"config.md: {label}")
                findings.append(
                    Finding(
                        "profile_config",
                        "confirm",
                        "config.md",
                        f"{reason_prefix}{label} の表の行が無い（{note}）",
                    )
                )
            for label in blank_config:
                report["blank"].append(f"config.md: {label}")
                findings.append(
                    Finding(
                        "profile_config_blank",
                        "confirm",
                        "config.md",
                        f"{reason_prefix}{label} の表の行が未記入（{note}）",
                    )
                )
        if design.state != "ok" or design.text is None or not blocks:
            continue
        for label in profile.chapter_fields:
            missing = [
                n
                for n, body in sorted(blocks.items())
                if nfm.field_state(body, label, filler=profile.filler, aliases=profile.aliases) == nfm.STATE_MISSING
            ]
            blank = [
                n
                for n, body in sorted(blocks.items())
                if nfm.field_state(body, label, filler=profile.filler, aliases=profile.aliases) == nfm.STATE_BLANK
            ]
            if missing:
                report["missing"].append(f"design_specification.md: {_chapter_list(missing)} {label}")
                findings.append(
                    Finding(
                        "profile_chapter",
                        "confirm",
                        "design_specification.md",
                        f"{reason_prefix}{_chapter_list(missing)}に{label}が無い（{note}）",
                    )
                )
            if blank:
                report["blank"].append(f"design_specification.md: {_chapter_list(blank)} {label}")
                findings.append(
                    Finding(
                        "profile_chapter_blank",
                        "confirm",
                        "design_specification.md",
                        f"{reason_prefix}{_chapter_list(blank)}の{label}が未記入（{note}）",
                    )
                )
        if profile.chapter_extra_fields:
            extra_missing: list[str] = []
            extra_blank: list[str] = []
            for n, body in sorted(blocks.items()):
                if profile.skip_extra_field:
                    gate_state = nfm.field_state(
                        body,
                        profile.skip_extra_field,
                        filler=profile.filler,
                        aliases=profile.aliases,
                    )
                    if gate_state != nfm.STATE_FILLED:
                        report["skipped"].append(f"第{n}章: 推奨欄（{profile.skip_extra_field}が未決のため保留）")
                        continue
                    if nfm.skip_extra_fields(body, profile):
                        report["skipped"].append(f"第{n}章: 推奨欄（{profile.skip_extra_field}0のため対象外）")
                        continue
                absent = [
                    label
                    for label in profile.chapter_extra_fields
                    if nfm.field_state(body, label, filler=profile.filler, aliases=profile.aliases) == nfm.STATE_MISSING
                ]
                empty = [
                    label
                    for label in profile.chapter_extra_fields
                    if nfm.field_state(body, label, filler=profile.filler, aliases=profile.aliases) == nfm.STATE_BLANK
                ]
                if absent:
                    extra_missing.append(f"第{n}章（{'・'.join(absent)}）")
                if empty:
                    extra_blank.append(f"第{n}章（{'・'.join(empty)}）")
            if extra_missing:
                report["missing"].append(f"design_specification.md: {'、'.join(extra_missing)}")
                findings.append(
                    Finding(
                        "profile_chapter_extra",
                        "confirm",
                        "design_specification.md",
                        f"{reason_prefix}{'、'.join(extra_missing)}に推奨欄が無い（{note}）",
                    )
                )
            if extra_blank:
                report["blank"].append(f"design_specification.md: {'、'.join(extra_blank)}")
                findings.append(
                    Finding(
                        "profile_chapter_extra_blank",
                        "confirm",
                        "design_specification.md",
                        f"{reason_prefix}{'、'.join(extra_blank)}の推奨欄が未記入（{note}）",
                    )
                )
    return findings, report


def _profile_findings(
    selected: list[str],
    *,
    config: FileRead,
    design: FileRead,
    catalog_root: Path | None = None,
) -> list[Finding]:
    findings, _report = _profile_audit(
        selected, config=config, design=design, catalog_root=catalog_root
    )
    return findings


def _work_migrate_findings(work: Path) -> list[Finding]:
    try:
        advice = nwm.advise(work, "edit")
    except nwm.MigrationError as error:
        return [Finding("work_migrate", "confirm", "_work/", str(error))]
    if advice.get("propose_migration"):
        return [
            Finding(
                "work_migrate",
                "confirm",
                "_work/",
                advice.get("message") or "機械の記録の移行を勧める（novel_work_migrate.py --dry-run）",
            )
        ]
    return []


def inspect_format(
    work: Path, reads: dict[str, FileRead], *, catalog_root: Path | None = None
) -> tuple[list[Finding], list[str], dict[str, Any]]:
    """現行化と版診断に共通する書式だけを確認する。作品一覧の再走査を含めない。"""
    findings: list[Finding] = []
    design_read = reads["design_specification.md"]
    findings.extend(_config_findings(work, reads["config.md"]))
    findings.extend(_character_findings(work, reads["character.md"]))
    findings.extend(_meta_findings(reads["_meta.md"]))
    findings.extend(_world_findings(reads["world.md"]))
    findings.extend(_proposal_findings(reads["proposal.md"]))
    findings.extend(_design_common_findings(design_read, reads["config.md"]))
    selected = selected_relative_ids(reads["_meta.md"])
    meta_read = reads["_meta.md"]
    declined = (
        meta_read.state == "ok"
        and meta_read.text is not None
        and CURRENTIZE_DECLINE.search(meta_read.text) is not None
    )
    profile_findings, profile_report = _profile_audit(
        selected,
        config=reads["config.md"],
        design=design_read,
        declined=declined,
        catalog_root=catalog_root,
    )
    findings.extend(profile_findings)
    if "chapter_review" in profile_report:
        profile_report["chapter_review"].extend(_review_illustrations(work))
    findings.extend(_meta_yaml_findings(work))
    return findings, selected, profile_report


def audit_work(
    work: Path,
    *,
    novels_root: Path | None = None,
    catalog_root: Path | None = None,
) -> dict[str, Any]:
    work = work.resolve()
    novels_root = (novels_root or work.parent).resolve()
    reads = {name: read_file(work / name) for name in DESIGN_FILES}
    missing_files = [name for name, item in reads.items() if item.state == "missing"]
    if not (work / "_meta.yaml").is_file() and not (work / "_meta.yml").is_file():
        missing_files.append("_meta.yaml")
    written_map = npc._written_chapter_map(npc._novel_text_files(work))
    written = sorted(written_map)
    design_read = reads["design_specification.md"]
    schedule = inspect_schedule(design_read.text, written)
    findings: list[Finding] = []
    for name, item in reads.items():
        if item.state == "missing":
            findings.append(Finding("missing_file", "gap", name, f"{name} が無い"))
        elif item.state == "unreadable":
            findings.append(Finding("unreadable_file", "confirm", name, f"{name} が UTF-8 として読めない"))
    findings.extend(_duplicate_findings(work, novels_root))
    findings.extend(_work_migrate_findings(work))
    common, selected, profile_report = inspect_format(work, reads, catalog_root=catalog_root)
    findings.extend(common)
    findings.extend(schedule["findings"])
    if design_read.state == "ok":
        findings.extend(_story_sync_findings(work, schedule))

    payload = {
        "work": str(work.as_posix()),
        "written_chapters": written,
        "schedule_kind": schedule["kind"],
        "missing_files": missing_files,
        "selected": selected,
        "profile_report": profile_report,
        "findings": [asdict(item) for item in findings],
        "counts": {
            "gap": sum(1 for item in findings if item.severity == "gap"),
            "confirm": sum(1 for item in findings if item.severity == "confirm"),
            "info": sum(1 for item in findings if item.severity == "info"),
        },
    }
    return payload


def _print_human(payload: dict[str, Any]) -> None:
    print(f"=== 現行化診断: {Path(payload['work']).name} ===")
    print(f"スケジュール形式: {payload['schedule_kind']}")
    selected = payload.get("selected") or []
    if selected:
        print("契約葉: " + ", ".join(selected))
    profile_report = payload.get("profile_report") or {}
    manifest_info = profile_report.get("manifest")
    if manifest_info:
        print(
            f"フォーマット定義: {manifest_info['source_kind']} / updated_at: {manifest_info['updated_at']}"
            "（新旧判定には使わない）"
        )
    if payload["missing_files"]:
        print("欠けたファイル: " + ", ".join(payload["missing_files"]))
    labels = {"gap": "不足", "confirm": "要確認", "info": "情報"}
    grouped: dict[str, list[dict[str, Any]]] = {"gap": [], "confirm": [], "info": []}
    for item in payload["findings"]:
        grouped[item["severity"]].append(item)
    for key in ("gap", "confirm", "info"):
        rows = grouped[key]
        print(f"{labels[key]} ({len(rows)})")
        for item in rows:
            print(f"- [{item['id']}] {item['file']}: {item['message']}")
    if any(profile_report.get(key) for key in ("missing", "blank", "skipped")):
        print("フォーマット欄の3区分:")
        for key, title in (
            ("missing", "欄なし"),
            ("blank", "未記入"),
            ("skipped", "対象外・見送り"),
        ):
            items = profile_report.get(key) or []
            print(f"  {title} ({len(items)})")
            for text in items:
                print(f"  - {text}")
    for note in profile_report.get("chapter_review", []):
        print(f"章の確認: {note}")
    if not payload["findings"] and not profile_report.get("chapter_review"):
        print("指摘なし")


def _iter_work_dirs(novels_dir: Path) -> list[Path]:
    works: list[Path] = []
    for entry in sorted(novels_dir.iterdir()):
        if not entry.is_dir() or entry.name.startswith("_"):
            continue
        if (entry / "config.md").is_file() or (entry / "_meta.md").is_file():
            works.append(entry)
    return works


def scan_all_works(
    novels_dir: Path,
    *,
    catalog_root: Path | None = None,
) -> dict[str, Any]:
    """読み取り専用で全作品の欄なし／未記入／対象外・見送りを集計する。"""
    novels_dir = novels_dir.resolve()
    rows: list[dict[str, Any]] = []
    manifest_info: dict[str, Any] | None = None
    for work in _iter_work_dirs(novels_dir):
        meta_read = read_file(work / "_meta.md")
        config_read = read_file(work / "config.md")
        design_read = read_file(work / "design_specification.md")
        selected = selected_relative_ids(meta_read)
        declined = (
            meta_read.state == "ok"
            and meta_read.text is not None
            and CURRENTIZE_DECLINE.search(meta_read.text) is not None
        )
        findings, report = _profile_audit(
            selected,
            config=config_read,
            design=design_read,
            declined=declined,
            catalog_root=catalog_root,
        )
        if manifest_info is None and report.get("manifest"):
            manifest_info = report["manifest"]
        review = report.get("chapter_review", [])
        if "chapter_review" in report:
            review.extend(_review_illustrations(work))
        if report["missing"] or report["blank"] or report["skipped"] or review:
            rows.append(
                {
                    "work": work.name,
                    "missing": len(report["missing"]),
                    "blank": len(report["blank"]),
                    "skipped": len(report["skipped"]),
                    "chapter_review": len(review),
                    "findings": len(findings),
                }
            )
    return {
        "novels_dir": str(novels_dir.as_posix()),
        "manifest": manifest_info,
        "total_works": len(_iter_work_dirs(novels_dir)),
        "matched_works": len(rows),
        "with_issues": sum(1 for row in rows if row["missing"] or row["blank"]),
        "rows": rows,
    }


def _print_scan(payload: dict[str, Any]) -> None:
    print(f"=== 現行化一覧（読み取り専用）: {payload['novels_dir']} ===")
    manifest = payload.get("manifest")
    if manifest:
        print(
            f"フォーマット定義: {manifest['source_kind']} / updated_at: {manifest['updated_at']}"
            "（新旧判定には使わない）"
        )
    else:
        print("フォーマット定義: なし（定義がないため未検査）")
    print(
        f"対象作品: {payload['total_works']} / 該当・見送りあり: {payload['matched_works']}"
        f" / 欄なし・未記入あり: {payload['with_issues']}"
    )
    for row in payload["rows"]:
        print(
            f"- {row['work']}: 欄なし {row['missing']} / 未記入 {row['blank']}"
            f" / 対象外・見送り {row['skipped']} / 章の確認 {row['chapter_review']}"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="旧形式作品の現行化診断（読み取り専用。Gate A に混ぜない）")
    parser.add_argument("work_dir", type=Path, nargs="?", help="novels/NNN_作品名")
    parser.add_argument("--novels-dir", type=Path, default=None, help="novels/（既定: 作品の親、または ./novels）")
    parser.add_argument("--scan-all", action="store_true", help="読み取り専用で全作品のフォーマット欄を一覧する")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
        except (OSError, ValueError):
            pass
    if args.scan_all:
        novels_dir = args.novels_dir or (repo_root() / "novels")
        if not novels_dir.is_dir():
            print(f"novels フォルダが無い: {novels_dir}", file=sys.stderr)
            return 2
        payload = scan_all_works(novels_dir)
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            _print_scan(payload)
        return 0
    work = args.work_dir
    if work is None or not work.is_dir():
        print(f"作品フォルダが無い: {work}", file=sys.stderr)
        return 2
    payload = audit_work(work, novels_root=args.novels_dir)
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        _print_human(payload)
    counts = payload["counts"]
    if counts["gap"] or counts["confirm"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
