#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""新規作品のオンボーディング: 採番→フォルダ作成→scaffold→check→次の一言。

Usage:
    # 作品名から自動採番してフォルダを作成する
    python tools/novel_onboard.py "作品名"

    # フルパスを指定（コードはパスから取得）
    python tools/novel_onboard.py novels/067_作品名

    # 実行前に採番とフォルダパスだけ確認する
    python tools/novel_onboard.py "作品名" --dry-run

    # 新規作成時に検査レイヤを明示的に止める
    python tools/novel_onboard.py "作品名" --metron OFF --chronos OFF
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

from novel_code_allocate import parse_folder_name, scan_novels  # noqa: E402
from novel_scaffold import bootstrap_novel   # noqa: E402
from novel_meta_check import MetaError, create_initial_meta  # noqa: E402
from inspection_bootstrap import (          # noqa: E402
    InspectionBootstrapError,
    decision_label,
    default_for,
    initialize_new_layers,
    validate_layer_pair,
)
from novel_status import (                  # noqa: E402
    _run_project_check,
    determine_next_step,
)

_W = 52


def _encode_fix() -> None:
    from console_io import configure_stdio_utf8

    configure_stdio_utf8()


def repo_root() -> Path:
    return _TOOLS_DIR.parent


def _title_to_dirname(title: str) -> str:
    """作品名を novels/ フォルダ名に使える形に変換する（空白→_）。"""
    return re.sub(r"[\s　]+", "_", title.strip())


def resolve_target(raw: str, root: Path) -> tuple[int, Path]:
    """入力文字列から (novel_code, novel_dir) を決定する。

    - "novels/067_作品名" のようなパス → コードをパスから取得
    - "作品名" のような文字列 → novels/ を走査して次のコードを採番
    """
    p = Path(raw)

    # novels/ 配下のパスとして解釈できるか試みる
    if "/" in raw or "\\" in raw or (p.parts and p.parts[0] == "novels"):
        resolved = (root / p).resolve() if not p.is_absolute() else p.resolve()
        parsed = parse_folder_name(resolved.name)
        if parsed:
            if parsed.branch and not resolved.exists():
                # 改訂枝は新規作品として起こさない（元から複製する）
                raise ValueError(
                    f"改訂枝 {resolved.name} はまだありません。新規作品としては起こしません。\n"
                    f"元から分岐するときは: uv run python tools/novel_branch.py fork "
                    f"--from novels/<{parsed.digits}_元フォルダ>（既定で dry-run）"
                )
            return parsed.code, resolved
        # パスが与えられたが NNN_ 形式でない → エラー
        raise ValueError(
            f"フォルダ名が 'NNN_タイトル' 形式ではありません: {resolved.name}\n"
            "例: novels/067_新作タイトル"
        )

    # 作品名として扱い、自動採番する
    novels_root = root / "novels"
    scan = scan_novels(novels_root)
    next_code: int = scan["next_code"]
    dirname = f"{next_code:03d}_{_title_to_dirname(raw)}"
    return next_code, (novels_root / dirname).resolve()


def main(argv: list[str] | None = None) -> int:
    _encode_fix()

    p = argparse.ArgumentParser(
        description=(
            "新規作品のオンボーディング: "
            "採番→フォルダ作成→scaffold→project check→次の一言"
        )
    )
    p.add_argument(
        "target",
        help=(
            "作品名（例: '霧の彼方の灯台'）または作品フォルダパス"
            "（例: novels/067_霧の彼方の灯台）"
        ),
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="採番とフォルダパスを表示するだけで、実際には何も作成しない",
    )
    p.add_argument(
        "--metron",
        choices=("ON", "OFF"),
        default=None,
        help="新規作品の METRON（省略時: 未応答・既定 ON。OFF は明示指定）",
    )
    p.add_argument(
        "--chronos",
        choices=("ON", "OFF"),
        default=None,
        help="新規作品の CHRONOS（省略時: 休止中・既定 OFF。ON は METRON も ON のときだけ）",
    )
    p.add_argument(
        "--character-preview",
        choices=("IMAGE", "TAG", "OFF"),
        default=None,
        help="本編起草前の人物プレビュー（省略時: 未応答・既定 OFF）",
    )
    p.add_argument(
        "--character-preview-scope",
        choices=("MAIN", "ALL"),
        default=None,
        help="人物プレビューの対象範囲（IMAGE/TAG の省略時は MAIN。OFF では書かない）",
    )
    args = p.parse_args(argv)
    metron_value = args.metron or default_for("METRON").value
    chronos_value = args.chronos or default_for("CHRONOS").value
    preview_mode = (args.character_preview or "OFF").upper()
    if preview_mode == "OFF" and args.character_preview_scope is not None:
        print(
            "error: CHARACTER_PREVIEW が OFF（または未指定）のときは --character-preview-scope を指定できません",
            file=sys.stderr,
        )
        return 2
    preview_scope = None if preview_mode == "OFF" else (args.character_preview_scope or "MAIN")
    try:
        validate_layer_pair(args.metron, args.chronos)
    except InspectionBootstrapError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    root = repo_root()

    try:
        novel_code, novel_dir = resolve_target(args.target, root)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    print(f"\n  {'═' * _W}")
    print(f"  novel onboard")
    print(f"  {'═' * _W}")
    print(f"  novel_code : {novel_code:03d}")
    print(f"  フォルダ   : {novel_dir.relative_to(root)}")

    is_new_target = not novel_dir.exists()
    inspection_decision = ""
    if is_new_target:
        inspection_decision = (
            "（"
            f"METRON={decision_label(args.metron)}、"
            f"CHRONOS={decision_label(args.chronos, name='CHRONOS')}、"
            f"CHARACTER_PREVIEW={decision_label(args.character_preview, name='CHARACTER_PREVIEW')}"
            "）"
        )
    print(
        "  検査レイヤ : "
        f"METRON={metron_value}, CHRONOS={chronos_value}"
        + inspection_decision
    )
    if is_new_target:
        scope_part = f", SCOPE={preview_scope}" if preview_scope else ""
        print(
            "  人物確認   : "
            f"CHARACTER_PREVIEW={preview_mode}{scope_part}"
            f"（{decision_label(args.character_preview, name='CHARACTER_PREVIEW')}）"
        )

    if args.dry_run:
        if is_new_target:
            print("  作成予定: config.md（検査レイヤ設定・META_FORM の印）、_meta.md（必須見出しのそろった形）、_work/metron/・chronos/（ON の場合）")
        else:
            print("  既存フォルダ: config.md と検査レイヤ設定は変更しません。")
        print(f"\n  [dry-run] 上記フォルダを作成して scaffold を実行します。")
        print(f"  実行するには --dry-run を外してください。")
        print(f"\n  {'═' * _W}\n")
        return 0

    print()

    # ── フォルダ作成 + scaffold
    # 新規作成の判定と初期設定を同じ所有者に結び付ける。別プロセスが先に
    # 同じ作品フォルダを作った場合は、既存作品として設定を変更しない。
    creation_version: str | None = None
    if is_new_target:
        from work_format import load_versions
        import yaml

        try:
            creation_version = next(reversed(load_versions()))
        except (ValueError, OSError, yaml.YAMLError) as error:
            print(f"error: 作品版の定義を読み込めません: {error}", file=sys.stderr)
            return 2
        try:
            novel_dir.mkdir(parents=True, exist_ok=False)
        except FileExistsError:
            is_new_target = False
            novel_dir.mkdir(parents=True, exist_ok=True)
    else:
        novel_dir.mkdir(parents=True, exist_ok=True)
    try:
        actions = bootstrap_novel(novel_dir, root)
        if is_new_target:
            novel_parsed = parse_folder_name(novel_dir.name)
            if novel_parsed is None:
                print(f"error: 作品フォルダ名の規則外です: {novel_dir.name!r}", file=sys.stderr)
                return 2
            actions.extend(
                initialize_new_layers(
                    novel_dir,
                    novel_code,
                    novel_parsed.title,
                    metron=args.metron,
                    chronos=args.chronos,
                    character_preview=args.character_preview,
                    character_preview_scope=args.character_preview_scope,
                )
            )
            # _meta.md は手で一から書かず、必須見出しのそろった形で始める（既存は書き換えない）
            meta_path, meta_status = create_initial_meta(novel_dir, creation_version=creation_version)
            actions.append((meta_path.name, meta_status))
            from character_preview import offer_status
            offer_status(novel_dir, preview_mode if args.character_preview else "default")
    except MetaError as e:
        print(f"error: _meta.md の作成失敗: {e}", file=sys.stderr)
        return 2
    except FileNotFoundError as e:
        print(f"error: scaffold 失敗: {e}", file=sys.stderr)
        return 2
    except InspectionBootstrapError as e:
        print(f"error: 検査レイヤ初期化失敗: {e}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"error: 初期ファイル作成失敗: {e}", file=sys.stderr)
        return 2

    print("  scaffold")
    print(f"  {'─' * (_W - 2)}")
    for rel, status in actions:
        mark = "+" if "created" in status else "="
        print(f"  [{mark}] {rel}  ({status})")

    # ── project check
    print(f"\n  プロジェクト状態")
    print(f"  {'─' * (_W - 2)}")
    check = _run_project_check(novel_dir, check_inspection_layers=True)
    if check.get("ok"):
        print("  [OK]  必須ファイル・ディレクトリが揃っています")
    else:
        print("  [NG]")
        for f in check.get("required_files", []):
            if not f.get("ok"):
                print(f"    ! 不足: {f['name']}")
        for d in check.get("required_dirs", []):
            if not d.get("ok"):
                print(f"    ! 不足: {d['name']}/")
        if check.get("issues"):
            for issue in check["issues"]:
                print(f"    ! {issue}")

    # ── 次の一言
    print(f"\n  次の一言")
    print(f"  {'─' * (_W - 2)}")
    label, suggestion = determine_next_step(novel_dir)
    print(f"  [{label}]")
    print(f"  → {suggestion}")

    print(f"\n  {'═' * _W}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
