#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
作品フォルダの執筆前チェック（Monogatari Coach 想定）。

- 必須 Markdown・必須ディレクトリの存在と最小サイズ
- tools/novel_code_allocate.py の verify と整合（config / フォルダ名）

運用: .rulesync/skills/novel-project-readiness/SKILL.md を参照。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

# novel_code_allocate と同じディレクトリから import
_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

import novel_code_allocate as nca  # noqa: E402
import novel_character_md_check as ncmc  # noqa: E402
import novel_image_layout as nil  # noqa: E402
import novel_text_rewrite_lint as ntrl  # noqa: E402
import inspection_flags as iflags  # noqa: E402


# overview.md「小説ファイル」に基づく執筆開始前の必須（本文ファイルは未作成でもよい）
# _meta.yaml は画像生成・ポーション運用でのみ必須（--require-meta-yaml で有効化）。
# 通常検査は「なし」表示のみ。現行化診断（novel_migration_audit）では不足。
# 分岐・現行化の補完は novel_scaffold.py --meta-only（--bootstrap はディレクトリも作る）。
DEFAULT_REQUIRED_FILES = (
    "proposal.md",
    "design_specification.md",
    "config.md",
    "character.md",
    "world.md",
    "_meta.md",
)

DEFAULT_REQUIRED_DIRS = (
    "_novel_text",
    "_reader",
)


def _file_status(path: Path, min_bytes: int) -> dict[str, Any]:
    if not path.is_file():
        return {"path": str(path), "ok": False, "reason": "missing"}
    size = path.stat().st_size
    if size < min_bytes:
        return {
            "path": str(path),
            "ok": False,
            "reason": f"too_small ({size} < {min_bytes} bytes)",
            "size": size,
        }
    return {"path": str(path), "ok": True, "size": size}


def _dir_status(path: Path) -> dict[str, Any]:
    if not path.is_dir():
        return {"path": str(path), "ok": False, "reason": "missing"}
    return {"path": str(path), "ok": True}


_RE_SLUSH_SCORE = re.compile(r"(?<!\d)(\d{1,3})\s*/\s*100(?!\d)")
_RE_SLUSH_G3_STATUS = re.compile(r"足切りステータス[:：]\s*G3合格")
_RE_SLUSH_PASS = re.compile(r"読むべき")
_NEW_READER_PAT = re.compile(r"^\d{8}_\d{4}\.md$")


def _check_slush_g3(work: Path) -> dict[str, Any]:
    """G3 足切り通過確認。_meta.md または最新 _reader/*.md を参照する。"""
    # 1. _meta.md の 足切りステータス: G3合格 を確認
    meta = work / "_meta.md"
    if meta.is_file():
        try:
            text = meta.read_text(encoding="utf-8", errors="replace")
            if _RE_SLUSH_G3_STATUS.search(text):
                return {"ok": True, "source": "_meta.md", "detail": "足切りステータス: G3合格"}
        except OSError:
            pass

    # 2. _reader/ の最新 YYYYMMDD_HHMM.md を確認
    reader_dir = work / "_reader"
    if not reader_dir.is_dir():
        return {"ok": False, "source": None, "detail": "_reader/ が存在しない"}

    candidates = sorted(
        [f for f in reader_dir.glob("*.md") if _NEW_READER_PAT.match(f.name)],
        reverse=True,
    )
    if not candidates:
        return {"ok": False, "source": None, "detail": "_reader/YYYYMMDD_HHMM.md が存在しない"}

    for f in candidates[:3]:  # 最新3件を確認
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        scores = [int(m.group(1)) for m in _RE_SLUSH_SCORE.finditer(text) if int(m.group(1)) <= 100]
        score = max(scores) if scores else None
        passed = bool(_RE_SLUSH_PASS.search(text))
        if score is not None and score >= 55 and passed:
            return {
                "ok": True,
                "source": f.name,
                "detail": f"判定: 読むべき / スコア: {score} / 100",
            }

    latest = candidates[0].name
    return {
        "ok": False,
        "source": latest,
        "detail": "G3 足切り通過の記録なし（スコア ≥ 55 かつ「読むべき」の _reader/*.md が見つからない）",
    }


_RE_NOVEL_TEXT = re.compile(r"^novel_text(\d+)(?:_(\d+))?\.md$")
_RE_SCHEDULE_HEADING = re.compile(r"^#{1,6}\s*.*執筆スケジュール")
_RE_SCHEDULE_LINE = re.compile(r"第(\d+)章[^：:\n]*[：:]\s*(.+?)\s*$")
_RE_SUBPART_KEYWORD = re.compile(r"(前半|後半|項|分割|_1|_2|_3)")
_STATUS_NOT_STARTED = ("未着手", "未定", "予定", "未執筆")


def _novel_text_files(work: Path) -> list[Path]:
    text_dir = work / "_novel_text"
    if not text_dir.is_dir():
        return []
    return sorted(f for f in text_dir.glob("novel_text*.md") if _RE_NOVEL_TEXT.match(f.name))


def _next_steps(work: Path, optional: dict[str, Any]) -> list[str]:
    """OK 時の「次にすべきこと」。本文の有無と未計測章で案内を変える。"""

    written = sorted(_written_chapter_map(_novel_text_files(work)))
    if not written:
        return [
            "python tools/novel_project_check.py ... --check-image-layout",
            "design_specification.md を最終確認",
            "novel_text01.md（または novel_text01_1.md）の初稿執筆",
        ]
    pending = (optional.get("inspection_layers") or {}).get("unmeasured_chapters") or []
    if pending:
        first = pending[0]
        label = "計測が古い" if first.get("missing") == ["最新本文の計測"] else "未計測"
        return [
            f"第{first.get('chapter')}章（{label}）の後追い計測"
            "（契約・Beat → prepare → receive → inspect）",
            "計測が済んでから次章の執筆へ進む",
        ]
    next_chapter = written[-1] + 1
    return [
        f"第{next_chapter}章（novel_text{next_chapter:02d}.md）の執筆、"
        f"または既存の第{written[0]}〜{written[-1]}章の清書・評価",
        "design_specification.md の未執筆章の予定を確認",
    ]


def _written_chapter_map(files: list[Path]) -> dict[int, list[int | None]]:
    """章番号 → 項番号（項なしは None）のリスト。"""
    out: dict[int, list[int | None]] = {}
    for f in files:
        m = _RE_NOVEL_TEXT.match(f.name)
        if not m:
            continue
        chapter = int(m.group(1))
        sub = int(m.group(2)) if m.group(2) else None
        out.setdefault(chapter, []).append(sub)
    return out


def _parse_schedule(design_text: str) -> dict[int, str]:
    """design_specification.md の「執筆スケジュール」節から 章番号→状態文字列 を抽出。"""
    lines = design_text.splitlines()
    in_schedule = False
    schedule: dict[int, str] = {}
    for line in lines:
        if _RE_SCHEDULE_HEADING.search(line):
            in_schedule = True
            continue
        if in_schedule:
            # 次の見出しでスケジュール節を抜ける
            if re.match(r"^#{1,6}\s", line):
                break
            m = _RE_SCHEDULE_LINE.search(line)
            if m:
                schedule[int(m.group(1))] = m.group(2).strip()
    return schedule


def _check_story_sync(work: Path) -> dict[str, Any]:
    """本文ファイルと design_specification.md 執筆スケジュールの食い違いを WARNING 検出。

    意味内容までは判定せず、章番号・ファイル存在・スケジュール表記の形式的ズレのみを見る。
    """
    warnings: list[str] = []
    files = _novel_text_files(work)
    chapters = _written_chapter_map(files)

    design = work / "design_specification.md"
    schedule: dict[int, str] = {}
    design_ok = design.is_file()
    if design_ok:
        try:
            schedule = _parse_schedule(design.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            design_ok = False

    if not files:
        return {
            "ok": True,
            "written_chapters": [],
            "schedule_chapters": sorted(schedule.keys()),
            "warnings": warnings,
            "detail": "本文ファイルがまだ無いため同期チェックはスキップ",
        }

    if not design_ok:
        warnings.append("design_specification.md が読めないため執筆スケジュールと照合できません")
        return {
            "ok": False,
            "written_chapters": sorted(chapters.keys()),
            "schedule_chapters": [],
            "warnings": warnings,
        }

    # 1. 本文があるのにスケジュールが未着手のまま
    for chapter in sorted(chapters.keys()):
        status = schedule.get(chapter)
        if status is None:
            warnings.append(
                f"第{chapter}章の本文ファイルがあるのに、執筆スケジュールに第{chapter}章の記載がありません"
            )
            continue
        if any(token in status for token in _STATUS_NOT_STARTED):
            warnings.append(
                f"第{chapter}章の本文ファイルがあるのに、執筆スケジュールが「{status}」のままです"
            )

    # 2. 前後半・項ファイルがあるのに、スケジュールに分割記載がない
    design_text_l = ""
    if design_ok:
        try:
            design_text_l = design.read_text(encoding="utf-8", errors="replace")
        except OSError:
            design_text_l = ""
    for chapter, subs in sorted(chapters.items()):
        has_sub = any(s is not None for s in subs)
        if has_sub:
            status = schedule.get(chapter, "")
            # スケジュール行または設計書全体に分割の手掛かりがあるか
            if not _RE_SUBPART_KEYWORD.search(status) and not _RE_SUBPART_KEYWORD.search(
                design_text_l
            ):
                warnings.append(
                    f"第{chapter}章は前半・後半（項）ファイルに分割されていますが、"
                    f"design_specification.md に分割の記載が見当たりません"
                )

    return {
        "ok": not warnings,
        "written_chapters": sorted(chapters.keys()),
        "schedule_chapters": sorted(schedule.keys()),
        "warnings": warnings,
    }


def _illustration_page_yaml_paths(work: Path) -> list[Path]:
    pages = work / "illustrations" / "pages"
    if not pages.is_dir():
        return []
    return sorted(pages.glob("illustration_*.yaml"))


def _needs_cover_plan(work: Path) -> bool:
    for path in _illustration_page_yaml_paths(work):
        if path.stem.startswith("illustration_00"):
            return True
    return False


def _current_text_hash(text_path: Path) -> str:
    """writing_bridge と同じ正規化（NFC・LF・マーカー除去）で本文ハッシュを取る。"""

    from writing_bridge.hashes import text_sha256

    return text_sha256(text_path.read_text(encoding="utf-8"))


def _measured_text_hashes(work: Path, chapter: int) -> dict[str, Any]:
    """章の run が測った本文ハッシュを、対象ファイル（request.yaml の text_path）ごとに集める。

    report.json の target_text_sha256 は、inspect では測った版、publish では保存後の
    本文ファイルのハッシュである。今の本文と一致する run があれば、その本文は計測済み。
    """

    import json

    import yaml

    from work_paths import WorkPathError, iter_unit_ids, resolve_unit

    run_exists = False
    hashes: dict[str, set[str]] = {}
    layout_errors: list[dict[str, str]] = []
    # 執筆接続の場面は古い _writing/ と新しい _work/writing/ のどちらにもありうる。場面ごとに組の規則で
    # 置き場を決め、競合（両方にある）・移行中の場面は計測済みの根拠に採用しない（ゲートで止める）。
    scenes: list[Path] = []
    for scene_id in iter_unit_ids(work, "writing"):
        if not re.fullmatch(rf"ch{chapter:02d}-\d+", scene_id):
            continue
        try:
            scenes.append(resolve_unit(work, "writing", scene_id).base)
        except WorkPathError as error:
            layout_errors.append({"scene": scene_id, "code": error.code})
    for scene in scenes:
        if not scene.is_dir():
            continue
        for run in scene.iterdir():
            if not (run.is_dir() and re.fullmatch(r"run-\d+", run.name)):
                continue
            run_exists = True
            report = run / "report.json"
            request = run / "request.yaml"
            if not (report.is_file() and request.is_file()):
                continue
            try:
                digest = json.loads(report.read_text(encoding="utf-8")).get("target_text_sha256")
                target = (yaml.safe_load(request.read_text(encoding="utf-8")) or {}).get("target") or {}
            except (OSError, ValueError, yaml.YAMLError):
                continue
            text_rel = target.get("text_path") if isinstance(target, dict) else None
            if isinstance(digest, str) and isinstance(text_rel, str):
                hashes.setdefault(text_rel.replace("\\", "/"), set()).add(digest)
    return {"run_exists": run_exists, "hashes": hashes, "layout_errors": layout_errors}


def _check_inspection_layers(work: Path) -> dict[str, Any]:
    """作品フラグと検査レイヤの保存先を確認する（WARN はゲートにしない）。"""

    config_path = work / "config.md"
    try:
        flags = iflags.load_inspection_flags(config_path)
        # 自動ワークフローの起動判定では、CHRONOS だけ ON（METRON は OFF）を設定エラーにする。
        iflags.require_linked_inspection_flags(flags)
    except iflags.InspectionConfigError as error:
        return {
            "ok": False,
            "config_path": str(config_path),
            "error": str(error),
            "flags": None,
            "warnings": [],
        }

    from work_paths import WorkPathError, iter_unit_ids, kind_roots, resolve_unit

    warnings: list[str] = []
    if flags.value_for("METRON") is iflags.InspectionFlag.ON:
        # METRON の保存先は新しい _work/metron/ か、以前からある _metron/（両方を見る）。
        metron_roots = kind_roots(work, "metron")
        if not metron_roots:
            warnings.append("検査レイヤ METRON がONですが保存先がありません: _work/metron/（以前の作品は _metron/）")
        elif not any(child.is_file() for root in metron_roots for child in root.rglob("*")):
            names = "・".join(root.relative_to(work).as_posix() + "/" for root in metron_roots)
            warnings.append(f"検査レイヤ METRON がONですが {names} が空です")
    if flags.value_for("CHRONOS") is iflags.InspectionFlag.ON and not (work / "chronos").is_dir():
        warnings.append("検査レイヤ CHRONOS がONですが保存先がありません: chronos/")

    unmeasured_chapters: list[dict[str, Any]] = []
    excluded_chapters: list[int] = []
    metron_on = flags.value_for("METRON") is iflags.InspectionFlag.ON
    if metron_on:
        # 章ごとに本文ファイル（項分割を含む）をまとめる。
        chapters: dict[int, list[Path]] = {}
        for text_path in _novel_text_files(work):
            match = _RE_NOVEL_TEXT.match(text_path.name)
            if match is None:
                continue
            chapters.setdefault(int(match.group(1)), []).append(text_path)
        for chapter in sorted(chapters):
            files = chapters[chapter]
            if flags.measure_from is not None and chapter < flags.measure_from:
                # METRON_FROM より前は下書き期として未計測ゲートの対象外。
                excluded_chapters.append(chapter)
                continue
            # METRON の場面も組の規則で置き場を決める。競合・移行中の場面は契約・Beat の根拠にしない。
            scene_dirs: list[Path] = []
            metron_layout_errors: list[str] = []
            for scene_id in iter_unit_ids(work, "metron"):
                if not re.fullmatch(rf"ch{chapter:02d}-[0-9]+", scene_id):
                    continue
                try:
                    scene_dirs.append(resolve_unit(work, "metron", scene_id).base)
                except WorkPathError as error:
                    metron_layout_errors.append(f"{scene_id}: {error.code}")
            contract_exists = any((scene / "contract.yaml").is_file() for scene in scene_dirs)
            beats_exists = any((scene / "beats.yaml").is_file() for scene in scene_dirs)
            measured = _measured_text_hashes(work, chapter)
            run_exists = measured["run_exists"]
            missing: list[str] = []
            if not contract_exists:
                missing.append("contract.yaml")
            if not beats_exists:
                missing.append("beats.yaml")
            if not run_exists:
                missing.append("run")
            stale_files: list[str] = []
            if run_exists:
                for text_path in files:
                    rel = text_path.relative_to(work).as_posix()
                    if _current_text_hash(text_path) not in measured["hashes"].get(rel, set()):
                        stale_files.append(text_path.name)
                if stale_files:
                    missing.append("最新本文の計測")
            for error in measured["layout_errors"]:
                # 置き場が決まらない場面（競合・移行中）があれば、その章は計測済みにしない。
                missing.append(f"場面の置き場（{error['scene']}: {error['code']}）")
            for entry in metron_layout_errors:
                missing.append(f"METRON の場面の置き場（{entry}）")
            if not missing:
                continue
            representative = next(
                (f for f in files if f.name == f"novel_text{chapter:02d}.md"), files[0]
            )
            try:
                display_text = str(representative.relative_to(work.parent))
            except ValueError:
                display_text = str(representative)
            item = {
                "chapter": chapter,
                "text_path": display_text,
                "missing": missing,
                "stale": bool(stale_files),
                "stale_files": stale_files,
            }
            unmeasured_chapters.append(item)
            if stale_files and missing == ["最新本文の計測"]:
                warnings.append(
                    f"本文 {display_text} は計測後に書き換わっています（計測が古い: {', '.join(stale_files)}）"
                )
            else:
                warnings.append(
                    f"本文 {display_text} がありますが METRON 未計測です（欠落: {', '.join(missing)}）"
                )

        if unmeasured_chapters:
            hint = (
                f"（計測対象は第{flags.measure_from}章以降）"
                if flags.measure_from is not None
                else "（下書き期の章を対象から外すときは config.md の基本情報表に METRON_FROM を置く）"
            )
            warnings.append(
                "METRON 未計測章（計測が古い章を含む）があります。新規章・場面追記は単一章の依頼でも "
                "prepare → receive → inspect を先に行い、_novel_text へ直接追記しないでください。"
                "複数章処理では最初の未計測章で停止し、欠落項目を解消して計測を完了してから次章へ進んでください。"
                "この警告は終了コード0でも次章遷移のゲートとして扱います。" + hint
            )

    return {
        "ok": True,
        "config_path": str(config_path),
        "flags": flags.as_dict(),
        "warnings": warnings,
        "unmeasured_chapters": unmeasured_chapters,
        "excluded_chapters": excluded_chapters,
    }


def _check_chapter_status(work: Path) -> dict[str, Any]:
    """章末ステータス（CHAPTER_STATUS）の設定と本文のブロックを確かめる。

    設定エラーは NG。印の壊れ・値と食い違うブロックは WARN。印のない旧形式の章末ブロックは INFO。
    正本は workflow-specification「章末ステータスの表示（CHAPTER_STATUS）」。
    """

    import chapter_status as cs

    result: dict[str, Any] = {"ok": True, "warnings": [], "infos": []}
    try:
        config = cs.load_chapter_status(work / "config.md")
    except cs.ChapterStatusConfigError as error:
        result.update(ok=False, error=str(error))
        return result
    result["mode"] = config.mode.value
    result["style"] = config.style
    result["explicit"] = bool(config.explicit)
    legacy: list[str] = []
    for path in _novel_text_files(work):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        scan = cs.scan(text)
        for error in scan.errors:
            result["warnings"].append(f"章末ステータスの印: {path.name}: {error}")
        if scan.blocks and config.mode is not cs.ChapterStatusMode.TEXT:
            result["warnings"].append(
                f"章末ステータス: CHAPTER_STATUS={config.mode.value} ですが {path.name} に章末ブロックがあります"
            )
        for line in cs.find_legacy_blocks(text):
            legacy.append(f"{path.name}:{line}")
    if config.mode is cs.ChapterStatusMode.TEXT and not (work / cs.STATUS_DISPLAY_NAME).is_file():
        result["warnings"].append(
            f"章末ステータス: CHAPTER_STATUS=TEXT ですが {cs.STATUS_DISPLAY_NAME} がありません"
            "（tools/novel_status_display.py init で作る）"
        )
    result["legacy"] = legacy
    if legacy and config.mode is not cs.ChapterStatusMode.TEXT:
        result["infos"].append(
            "旧形式の章末ブロック（印なし）: "
            + "、".join(legacy)
            + "。本文に残すなら config.md に CHAPTER_STATUS | TEXT と CHAPTER_STATUS_STYLE | experience_log"
            " などを足し、作者の指示で印を付け直す。残さないなら設計へ移す（本文は自動で書き換えない）"
        )
    return result


def _check_meta_form(work: Path, *, new_work: bool) -> dict[str, Any]:
    """`_meta.md` の形（計画 _workingspace/plans/20261129_meta-scaffold-gate.md）。書かない。

    - 新規起こしの Gate A（``new_work``）と、config.md に ``| META_FORM | REQUIRED |`` の印がある作品では、
      形が ``new`` でない・見出し（節と部）が重複している・読めないときに止める。
    - 新規起こしで形が通り、まだ印が無ければ ``mark_pending`` を立てる。印を書くのは、Gate A 全体の
      合否が決まったあと（``check_novel_project`` の最後）で、全体が通ったときだけ。
    - 印の無い既存作品は止めない（形が new でない・読めないときに INFO だけ）。
    """
    import novel_meta_check as nmc

    result: dict[str, Any] = {
        "required": False, "marked": False, "mark_pending": False, "form": None, "issues": [], "infos": []
    }
    parsed = nca.parse_folder_name(work.name)
    if new_work and parsed is not None and parsed.branch:
        result["issues"].append("_meta.md の形: 改訂枝は新規起こしではない（--new-work を付けない）")
        return result
    try:
        marked = nmc.read_meta_form(work / "config.md")
    except nmc.MetaError as error:
        result["issues"].append(f"_meta.md の形: {error}")
        return result
    except (OSError, UnicodeError) as error:
        # config.md が読めないと印の有無が分からない。新規起こしなら止め、ほかは従来どおり止めない
        message = f"_meta.md の形: config.md を読めず新規作品の印を確かめられない（{error}）"
        (result["issues"] if new_work else result["infos"]).append(message)
        return result
    result["marked"] = marked
    required = new_work or marked
    result["required"] = required
    meta = work / "_meta.md"
    if not meta.exists():
        # 有無は必須ファイルの確認が報告する。ファイルでないときは下の読み込みで「読めない」として扱う
        return result
    try:
        text = meta.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    except (OSError, UnicodeError) as error:
        message = f"_meta.md を UTF-8 で読めない（{error}）"
        (result["issues"] if required else result["infos"]).append(message)
        return result
    result["form"] = nmc.check_text(text).form
    issues = nmc.form_issues(text)
    if required:
        for issue in issues:
            result["issues"].append(
                f"{issue}（新規作品の確認。直し方: uv run python tools/novel_meta_check.py migrate "
                f"{work.as_posix()} --dry-run）"
            )
        if not issues and new_work and not marked:
            result["mark_pending"] = True
    elif issues:
        result["infos"].append(
            f"{issues[0]}。新しい形へ移すときは tools/novel_work_migrate.py --advise edit の勧めに従う"
        )
    return result


def _apply_meta_form_mark(work: Path, out: dict[str, Any]) -> None:
    """Gate A 全体が通ったときだけ新規作品の印を付ける。通らなければ config.md を変えない。"""
    import novel_meta_check as nmc

    meta_form = out["optional"].get("meta_form") or {}
    if not meta_form.get("mark_pending") or not out["ok"]:
        return
    try:
        nmc.mark_meta_form(work)
    except (nmc.MetaError, OSError, UnicodeError) as error:
        out["ok"] = False
        out["issues"].append(f"_meta.md の形: 新規作品の印を付けられない（{error}）")
        return
    meta_form["marked"] = True
    meta_form["mark_pending"] = False
    out["infos"].append("config.md に新規作品の印（| META_FORM | REQUIRED |）を付けた")


def check_novel_project(
    work: Path,
    *,
    min_file_bytes: int,
    require_tag_md: bool,
    require_manga_dir: bool,
    require_meta_yaml: bool = False,
    require_illustration_plan: bool = False,
    require_character_structure: bool = True,
    character_profile: str = "plan",
    character_strict: bool = False,
    character_suggest: bool = False,
    require_text_lint: bool = False,
    text_lint_profile: str = "default",
    require_slush_g3: bool = False,
    check_story_sync: bool = False,
    strict_story_sync: bool = False,
    check_inspection_layers: bool = False,
    check_layout: bool = False,
    new_work: bool = False,
) -> dict[str, Any]:
    work = work.resolve()
    out: dict[str, Any] = {
        "work_dir": str(work),
        "ok": True,
        "novel_code_verify": None,
        "required_files": [],
        "required_dirs": [],
        "optional": {},
        "issues": [],
        "warnings": [],
        "infos": [],
    }

    if not work.is_dir():
        out["ok"] = False
        out["issues"].append(f"ディレクトリがありません: {work}")
        return out

    v = nca.verify_work_dir(work)
    out["novel_code_verify"] = v
    if not v.get("ok"):
        out["ok"] = False
        for i in v.get("issues") or []:
            out["issues"].append(f"novel_ID/フォルダ名: {i}")

    for name in DEFAULT_REQUIRED_FILES:
        p = work / name
        st = _file_status(p, min_file_bytes)
        out["required_files"].append({"name": name, **st})
        if not st["ok"]:
            out["ok"] = False
            out["issues"].append(f"必須ファイル: {name} — {st.get('reason', 'bad')}")

    for name in DEFAULT_REQUIRED_DIRS:
        p = work / name
        st = _dir_status(p)
        out["required_dirs"].append({"name": name, **st})
        if not st["ok"]:
            out["ok"] = False
            out["issues"].append(f"必須ディレクトリ: {name} — {st.get('reason')}")

    if require_character_structure:
        try:
            char_result = ncmc.check_character_file(
                work / "character.md",
                novel_dir=work,
                profile=character_profile,
                strict=character_strict,
                suggest=character_suggest,
                root=Path(__file__).resolve().parent.parent,
            )
        except Exception as e:
            char_result = {
                "ok": False,
                "profile": character_profile,
                "strict": character_strict,
                "suggest": character_suggest,
                "errors": [{"level": "ERROR", "message": str(e)}],
                "warnings": [],
                "hints": [],
                "suggestions": [],
                "characters": [],
            }
        out["optional"]["character_structure"] = char_result
        if not char_result.get("ok"):
            out["ok"] = False
            for issue in char_result.get("errors") or []:
                character = issue.get("character")
                prefix = f"{character}: " if character else ""
                out["issues"].append(
                    f"character.md 構造: {prefix}{issue.get('message', 'bad')}"
                )

    meta_yaml = work / "_meta.yaml"
    meta_yaml_ok = meta_yaml.is_file()
    out["optional"]["meta_yaml_exists"] = meta_yaml_ok
    if require_meta_yaml:
        st = _file_status(meta_yaml, min_file_bytes)
        out["required_files"].append({"name": "_meta.yaml", **st})
        if not st["ok"]:
            out["ok"] = False
            out["issues"].append(f"必須ファイル: _meta.yaml — {st.get('reason', 'bad')}（--require-meta-yaml 指定）")

    tag_dir = work / "tag"
    tag_mds = sorted(tag_dir.glob("*.md")) if tag_dir.is_dir() else []
    out["optional"]["tag_md_count"] = len(tag_mds)
    out["optional"]["tag_files"] = [t.name for t in tag_mds]

    if require_tag_md:
        if not tag_mds:
            out["ok"] = False
            out["issues"].append("tag/*.md が1件もありません（--require-tag 指定）")

    # tag/<romaji>/ は各 md と同名フォルダ推奨（欠けを WARN）
    missing_romaji_dirs: list[str] = []
    for md in tag_mds:
        stem = md.stem
        sub = tag_dir / stem
        if not sub.is_dir():
            missing_romaji_dirs.append(stem)
    out["optional"]["tag_romaji_dirs_missing"] = missing_romaji_dirs

    manga_dir = work / "manga"
    out["optional"]["manga_dir_exists"] = manga_dir.is_dir()
    if require_manga_dir and not manga_dir.is_dir():
        out["ok"] = False
        out["issues"].append("manga/ がありません（--require-manga-dir 指定）")

    ill_pages = _illustration_page_yaml_paths(work)
    out["optional"]["illustration_page_yaml_count"] = len(ill_pages)
    if require_illustration_plan:
        plans_dir = work / "illustrations" / "plans"
        chapter_plan = plans_dir / "chapter_plan.md"
        cover_plan = plans_dir / "cover_plan.md"
        cover_required = _needs_cover_plan(work)
        chapter_st = _file_status(chapter_plan, min_file_bytes)
        cover_st = _file_status(cover_plan, min_file_bytes) if cover_required else {"ok": True}
        out["optional"]["illustration_plan"] = {
            "chapter_plan_ok": chapter_st["ok"],
            "cover_plan_required": cover_required,
            "cover_plan_ok": cover_st["ok"],
        }
        out["required_files"].append({"name": "illustrations/plans/chapter_plan.md", **chapter_st})
        if not chapter_st["ok"]:
            out["ok"] = False
            out["issues"].append(
                f"必須ファイル: illustrations/plans/chapter_plan.md — "
                f"{chapter_st.get('reason', 'bad')}（--require-illustration-plan 指定）"
            )
        if cover_required:
            out["required_files"].append({"name": "illustrations/plans/cover_plan.md", **cover_st})
            if not cover_st["ok"]:
                out["ok"] = False
                out["issues"].append(
                    f"必須ファイル: illustrations/plans/cover_plan.md — "
                    f"{cover_st.get('reason', 'bad')}（表紙 YAML あり・--require-illustration-plan 指定）"
                )

    if require_slush_g3:
        g3_result = _check_slush_g3(work)
        out["optional"]["slush_g3"] = g3_result
        if not g3_result["ok"]:
            out["ok"] = False
            out["issues"].append(f"足切り G3: {g3_result['detail']}（--require-slush-g3 指定）")

    if require_text_lint:
        try:
            lint_result = ntrl.run_lint(
                work,
                profile=text_lint_profile,
                strict=True,
                root=Path(__file__).resolve().parent.parent,
            )
            out["optional"]["text_lint"] = {
                "ok": lint_result["ok"],
                "profile": text_lint_profile,
                "files_checked": len(lint_result.get("files_checked") or []),
                "issues_count": len(lint_result.get("issues") or []),
                "issues": lint_result.get("issues") or [],
            }
            if not lint_result["ok"]:
                out["ok"] = False
                cnt = len(lint_result.get("issues") or [])
                out["issues"].append(
                    f"本文 lint: {cnt} 件の問題あり（--require-text-lint / profile: {text_lint_profile}）"
                )
        except Exception as e:
            out["optional"]["text_lint"] = {"ok": False, "error": str(e)}
            out["ok"] = False
            out["issues"].append(f"本文 lint 実行エラー: {e}")

    if check_story_sync:
        sync_result = _check_story_sync(work)
        out["optional"]["story_sync"] = sync_result
        for w in sync_result.get("warnings") or []:
            if strict_story_sync:
                out["ok"] = False
                out["issues"].append(f"本文・設計書同期: {w}（--strict-story-sync 指定）")
            else:
                out["warnings"].append(f"本文・設計書同期: {w}")

    if check_layout:
        # 古い構成の印（機械の記録が作品直下や古い置き場にある）。WARN だけで NG にはしない。
        from work_paths import MIGRATING_DIR, legacy_markers

        markers = [{"kind": item.kind, "path": item.path} for item in legacy_markers(work)]
        pending = sorted(
            path.relative_to(work).as_posix() for path in work.joinpath(*MIGRATING_DIR.split("/")).glob("*/*.json")
        )
        out["optional"]["layout"] = {"legacy_markers": markers, "interrupted_migrations": pending}
        if markers:
            out["warnings"].append(
                "古い構成の印: "
                + "、".join(item["path"] for item in markers)
                + "（新しい構成へ移すときは tools/novel_work_migrate.py --dry-run から）"
            )
        if pending:
            out["warnings"].append("中断した移行: " + "、".join(pending) + "（tools/novel_work_migrate.py --recover）")

    meta_form_result = _check_meta_form(work, new_work=new_work)
    out["optional"]["meta_form"] = meta_form_result
    if meta_form_result["issues"]:
        out["ok"] = False
        out["issues"].extend(meta_form_result["issues"])
    out["infos"].extend(meta_form_result["infos"])

    chapter_status_result = _check_chapter_status(work)
    out["optional"]["chapter_status"] = chapter_status_result
    if not chapter_status_result["ok"]:
        out["ok"] = False
        out["issues"].append(f"章末ステータス設定: {chapter_status_result.get('error')}")
    out["warnings"].extend(chapter_status_result.get("warnings") or [])
    out["infos"].extend(chapter_status_result.get("infos") or [])

    if check_inspection_layers:
        inspection_result = _check_inspection_layers(work)
        out["optional"]["inspection_layers"] = inspection_result
        if not inspection_result["ok"]:
            out["ok"] = False
            out["issues"].append(
                f"検査レイヤ設定: {inspection_result.get('error', '設定エラー')}"
            )
        else:
            out["warnings"].extend(inspection_result.get("warnings") or [])

    _apply_meta_form_mark(work, out)
    return out


def main(argv: list[str] | None = None) -> int:
    from console_io import configure_stdio_utf8

    configure_stdio_utf8()

    p = argparse.ArgumentParser(
        description="作品フォルダの執筆前・資料準備チェック（必須ファイル/ディレクトリ）"
    )
    p.add_argument(
        "work_dir",
        type=Path,
        help="novels/NNN_作品名",
    )
    p.add_argument(
        "--min-file-bytes",
        type=int,
        default=48,
        help="必須 .md の最小バイト数（空ファイル検出。既定: 48）",
    )
    p.add_argument(
        "--require-tag",
        action="store_true",
        help="tag/*.md が少なくとも1つ必要（Tag Mode 済みを必須にする）",
    )
    p.add_argument(
        "--require-manga-dir",
        action="store_true",
        help="manga/ ディレクトリが存在することを必須にする",
    )
    p.add_argument("--json", action="store_true", help="JSON で出力")
    p.add_argument(
        "--check-image-layout",
        action="store_true",
        help="novel_image_layout.py と連携して tag/<romaji>/ と manga/_assets/ の完全性を検証",
    )
    p.add_argument(
        "--require-illustration-plan",
        action="store_true",
        help=(
            "illustrations/plans/chapter_plan.md を必須にする。"
            "illustration_00*.yaml がある場合は cover_plan.md も必須"
        ),
    )
    p.add_argument(
        "--require-meta-yaml",
        action="store_true",
        help="_meta.yaml を必須チェック対象にする（画像生成・ポーション運用時に指定）",
    )
    p.add_argument(
        "--no-character-structure",
        action="store_true",
        help="character.md のチェックリスト構造 lint をスキップする（既定は実行）",
    )
    p.add_argument(
        "--require-character-structure",
        action="store_true",
        help="character.md 構造 lint を明示的に有効化（既定で有効。無効化は --no-character-structure）",
    )
    p.add_argument(
        "--character-profile",
        default="plan",
        help="character.md 構造 lint の profile（既定: plan）",
    )
    p.add_argument(
        "--character-strict",
        action="store_true",
        help="character.md 構造 lint の移行猶予 WARN を ERROR 扱いにする",
    )
    p.add_argument(
        "--character-suggest",
        action="store_true",
        help="character.md 構造 lint の不足項目追記案・表形式変換案を JSON 出力に含める",
    )
    p.add_argument(
        "--require-text-lint",
        action="store_true",
        help="本文 rewrite lint を --strict で実行し、違反があれば NG とする（清書完了ゲート）",
    )
    p.add_argument(
        "--text-lint-profile",
        default="default",
        help="本文 lint のプロファイル（既定: default）",
    )
    p.add_argument(
        "--require-slush-g3",
        action="store_true",
        help=(
            "G3 足切り通過を必須チェックにする。"
            "_meta.md の「足切りステータス: G3合格」または最新 _reader/YYYYMMDD_HHMM.md の"
            "スコア ≥ 55 かつ「読むべき」判定を確認する。"
        ),
    )
    p.add_argument(
        "--check-story-sync",
        action="store_true",
        help=(
            "本文ファイル（_novel_text/novel_text*.md）と design_specification.md の"
            "執筆スケジュール・章分割の食い違いを WARNING 表示する（既定では NG にしない）"
        ),
    )
    p.add_argument(
        "--strict-story-sync",
        action="store_true",
        help="--check-story-sync の食い違いを WARNING ではなく NG（失敗）扱いにする",
    )
    p.add_argument(
        "--check-layout",
        action="store_true",
        help="作品フォルダの古い構成の印と、中断した移行を表示する（WARN だけ）",
    )
    p.add_argument(
        "--check-inspection-layers",
        action="store_true",
        help="config.md の METRON / CHRONOS / AUDIT_LOG フラグと保存先を確認する（欠落は WARN）",
    )
    p.add_argument(
        "--new-work",
        action="store_true",
        help=(
            "新規起こしの Gate A として確かめる。_meta.md の形が new でない・見出しが重複していれば NG。"
            "通ったら config.md に | META_FORM | REQUIRED | の印を付ける（以後は毎回確かめる）"
        ),
    )
    p.add_argument(
        "--bootstrap",
        action="store_true",
        help="_meta.yaml / _novel_text / _reader / references/novelai を不足分だけ作成してからチェック",
    )
    p.add_argument(
        "--metron",
        choices=("ON", "OFF"),
        default=None,
        help="未作成フォルダを --bootstrap するときの METRON（省略時: 未応答・既定 ON）",
    )
    p.add_argument(
        "--chronos",
        choices=("ON", "OFF"),
        default=None,
        help="未作成フォルダを --bootstrap するときの CHRONOS（省略時: 休止中・既定 OFF。ON は METRON も ON のときだけ）",
    )
    args = p.parse_args(argv)

    if args.bootstrap:
        from inspection_bootstrap import (
            InspectionBootstrapError,
            initialize_new_layers,
            validate_layer_pair,
        )

        try:
            validate_layer_pair(args.metron, args.chronos)
        except InspectionBootstrapError as error:
            print(f"error: {error}", file=sys.stderr)
            return 2
        from novel_scaffold import bootstrap_novel, repo_root as scaffold_root

        work = args.work_dir
        if not work.is_absolute():
            work = scaffold_root() / work
        work = work.resolve()
        was_absent = not work.exists()
        print(f"bootstrap: {work}")
        try:
            if was_absent and nca.parse_folder_code(work.name) is None:
                print(
                    "error: 新規 --bootstrap のフォルダ名は 'NNN_タイトル' 形式が必要です",
                    file=sys.stderr,
                )
                return 2
            new_parsed = nca.parse_folder_name(work.name)
            if was_absent and new_parsed is not None and new_parsed.branch:
                print(
                    "error: 改訂枝は --bootstrap で新規に起こしません。"
                    "元から tools/novel_branch.py fork --from <元フォルダ> で分岐してください（既定で dry-run）",
                    file=sys.stderr,
                )
                return 2
            if was_absent:
                try:
                    work.mkdir(parents=True, exist_ok=False)
                except FileExistsError:
                    # 競合相手が作成した作品は既存作品として扱い、フラグを初期化しない。
                    was_absent = False
            for rel, status in bootstrap_novel(work, scaffold_root()):
                print(f"  {rel}: {status}")
            if was_absent:
                parsed_new = nca.parse_folder_name(work.name)
                assert parsed_new is not None
                code = parsed_new.code
                title = parsed_new.title
                for rel, status in initialize_new_layers(
                    work,
                    code,
                    title,
                    metron=args.metron,
                    chronos=args.chronos,
                ):
                    print(f"  {rel}: {status}")
                from novel_meta_check import MetaError, create_initial_meta

                try:
                    meta_path, meta_status = create_initial_meta(work)
                except MetaError as e:
                    print(f"error: _meta.md の作成失敗: {e}", file=sys.stderr)
                    return 2
                print(f"  {meta_path.name}: {meta_status}")
        except FileNotFoundError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        except InspectionBootstrapError as e:
            print(f"error: 検査レイヤ初期化失敗: {e}", file=sys.stderr)
            return 2
        except OSError as e:
            print(f"error: 初期ファイル作成失敗: {e}", file=sys.stderr)
            return 2
        print()

    require_character_structure = not args.no_character_structure
    if args.require_character_structure:
        require_character_structure = True

    result = check_novel_project(
        args.work_dir,
        min_file_bytes=args.min_file_bytes,
        require_tag_md=args.require_tag,
        require_manga_dir=args.require_manga_dir,
        require_meta_yaml=args.require_meta_yaml,
        require_illustration_plan=args.require_illustration_plan,
        require_character_structure=require_character_structure,
        character_profile=args.character_profile,
        character_strict=args.character_strict,
        character_suggest=args.character_suggest,
        require_text_lint=args.require_text_lint,
        text_lint_profile=args.text_lint_profile,
        require_slush_g3=args.require_slush_g3,
        check_story_sync=args.check_story_sync or args.strict_story_sync,
        strict_story_sync=args.strict_story_sync,
        check_inspection_layers=args.check_inspection_layers,
        check_layout=args.check_layout,
        new_work=args.new_work,
    )

    if args.check_image_layout:
        # novel_image_layout と連携して画像保存フォルダの完全性を検証
        try:
            # scaffold で作成すべきパスを列挙（実際には作成しない）
            nil_args = type("Args", (), {"novel": args.work_dir, "panels": 4, "verbose": False})()
            created = (
                nil.scaffold_tag_dirs(Path(args.work_dir))
                + nil.scaffold_manga_dirs(Path(args.work_dir), 4)
                + nil.scaffold_illustration_plans(Path(args.work_dir))
                + nil.scaffold_illustration_dirs(Path(args.work_dir))
            )
            result["optional"]["image_layout_checked"] = True
            result["optional"]["image_dirs_created_count"] = len(created)
        except Exception as e:
            result["optional"]["image_layout_error"] = str(e)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["ok"] else 1

    wd = result["work_dir"]
    print(f"作品: {wd}")
    nv = result.get("novel_code_verify") or {}
    if nv.get("ok"):
        print(
            f"  novel_ID / フォルダ番号: {nv.get('novel_id_from_config')} (一致)"
        )
    else:
        for i in nv.get("issues") or []:
            print(f"  NG [採番]: {i}")

    print("  必須ファイル:")
    for it in result["required_files"]:
        sym = "OK" if it["ok"] else "NG"
        sz = it.get("size", "-")
        print(f"    [{sym}] {it['name']}  ({sz} bytes)")

    print("  必須ディレクトリ:")
    for it in result["required_dirs"]:
        sym = "OK" if it["ok"] else "NG"
        print(f"    [{sym}] {it['name']}/")

    opt = result.get("optional") or {}
    print("  任意（参考）:")
    if not args.require_meta_yaml:
        meta_yaml_label = (
            "あり"
            if opt.get("meta_yaml_exists")
            else "なし（現行化・分岐は novel_scaffold.py --meta-only。画像生成時は --bootstrap も可）"
        )
        print(f"    _meta.yaml: {meta_yaml_label}")
    print(f"    tag/*.md: {opt.get('tag_md_count', 0)} 件")
    if opt.get("tag_romaji_dirs_missing"):
        print(
            "    WARN: tag/<romaji>/ 未作成のタグ: "
            + ", ".join(opt["tag_romaji_dirs_missing"])
        )
    print(
        f"    manga/: {'あり' if opt.get('manga_dir_exists') else 'なし'}"
    )
    ill_count = opt.get("illustration_page_yaml_count", 0)
    if ill_count:
        print(f"    illustrations/pages/*.yaml: {ill_count} 件")
    if args.require_illustration_plan:
        ip = opt.get("illustration_plan") or {}
        ch_ok = ip.get("chapter_plan_ok", False)
        print(
            "    挿絵計画 chapter_plan.md: "
            + ("OK" if ch_ok else "NG")
        )
        if ip.get("cover_plan_required"):
            cv_ok = ip.get("cover_plan_ok", False)
            print(
                "    挿絵計画 cover_plan.md: "
                + ("OK" if cv_ok else "NG")
            )
    if require_character_structure:
        ch = opt.get("character_structure") or {}
        print(
            "    character.md 構造: "
            + ("OK" if ch.get("ok") else "NG")
            + f"（profile: {ch.get('profile', args.character_profile)}）"
        )
        warnings = ch.get("warnings") or []
        if warnings:
            print(f"    character.md WARN: {len(warnings)} 件")
        hints = ch.get("hints") or []
        if hints:
            print(f"    character.md HINT: {len(hints)} 件")
            for hint in hints:
                print(f"      - {hint.get('message', '')}")
                command = hint.get("command")
                if command:
                    print(f"        $ {command}")

    if args.require_text_lint:
        tl = opt.get("text_lint") or {}
        lint_ok = tl.get("ok", False)
        cnt = tl.get("issues_count", 0)
        files = tl.get("files_checked", 0)
        print(
            f"    本文 lint（profile: {args.text_lint_profile} --strict）: "
            + ("OK" if lint_ok else f"NG — {cnt} 件")
            + f"  {files} ファイル確認"
        )

    if args.require_slush_g3:
        g3 = opt.get("slush_g3") or {}
        g3_ok = g3.get("ok", False)
        detail = g3.get("detail", "—")
        src = g3.get("source") or "—"
        print(
            f"    足切り G3: {'OK' if g3_ok else 'NG'} — {detail}  [{src}]"
        )

    if args.check_story_sync or args.strict_story_sync:
        ss = opt.get("story_sync") or {}
        written = ss.get("written_chapters") or []
        sched = ss.get("schedule_chapters") or []
        ss_warns = ss.get("warnings") or []
        print(
            "    本文・設計書同期: "
            + ("OK" if ss.get("ok") else f"要確認 — {len(ss_warns)} 件")
            + f"（本文章: {written} / スケジュール章: {sched}）"
        )
        for w in ss_warns:
            print(f"      - {w}")

    if args.check_inspection_layers:
        il = opt.get("inspection_layers") or {}
        if il.get("ok"):
            flags = il.get("flags") or {}
            print(
                "    検査レイヤ: "
                f"METRON={flags.get('METRON', 'OFF')}, "
                f"CHRONOS={flags.get('CHRONOS', 'OFF')}, "
                f"AUDIT_LOG={flags.get('AUDIT_LOG', 'ON')}"
            )
        else:
            print(f"    検査レイヤ: 設定エラー — {il.get('error', '設定エラー')}")
        for item in il.get("unmeasured_chapters") or []:
            missing = ", ".join(item.get("missing") or []) or "—"
            label = "計測が古い" if item.get("missing") == ["最新本文の計測"] else "未計測"
            print(
                f"      - {label} 第{item.get('chapter')}章: "
                f"{item.get('text_path')}（欠落: {missing}）"
            )
        excluded = il.get("excluded_chapters") or []
        if excluded:
            chapters = "・".join(f"第{c}章" for c in excluded)
            print(f"      - 計測対象外（METRON_FROM より前・下書き期）: {chapters}")

    cs_info = opt.get("chapter_status") or {}
    if cs_info.get("mode"):
        style = f"（型: {cs_info['style']}）" if cs_info.get("style") else ""
        origin = "" if cs_info.get("explicit") else "（行なし・既定）"
        print(f"    章末ステータス: {cs_info['mode']}{style}{origin}")

    if result.get("warnings"):
        print("\n  警告（WARNING・NG ではない）:")
        for line in result["warnings"]:
            print(f"    ! {line}")

    if result.get("infos"):
        print("\n  情報（INFO）:")
        for line in result["infos"]:
            print(f"    i {line}")

    if result["ok"] and not result.get("issues"):
        print("\n=== 結果: OK ===")
        print("執筆前の必須資料・ディレクトリは揃っています。")
        if opt.get("tag_romaji_dirs_missing"):
            print("補足: 以下の tag/<romaji>/ フォルダを作成してください →")
            for name in opt["tag_romaji_dirs_missing"]:
                print(f"   novel_image_layout.py scaffold で {name} フォルダを作成")
        if args.check_image_layout:
            print(f"画像レイアウトチェック: {opt.get('image_dirs_created_count', 0)} 個の保存フォルダを確認済み")
        print("\n次にすべきこと:")
        for index, step in enumerate(_next_steps(Path(wd), opt), start=1):
            print(f"  {index}. {step}")
        return 0

    print("\n=== 結果: NG ===")
    print("以下の問題を修正してから執筆してください:")
    for line in result.get("issues") or []:
        print(f"  • {line}")
    print("\n修正後、もう一度チェックを実行してください。")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
