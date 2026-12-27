#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本編起草前の人物プレビュー（CHARACTER_PREVIEW）の設定・進行記録。

Usage:
    uv run python tools/character_preview.py load novels/012_作品名
    uv run python tools/character_preview.py pending novels/012_作品名
    uv run python tools/character_preview.py snapshot --output-dir DIR --prefix PREFIX
    uv run python tools/character_preview.py classify --before JSON --after JSON --exit-code N --prefix PREFIX
    uv run python tools/character_preview.py save-state novels/012_作品名 --from-json PATH
    uv run python tools/character_preview.py list-subjects novels/012_作品名

未知値・重複・読込失敗は設定エラー。既存作品の行なしは暗黙 OFF（一括追記しない）。
IMAGE / TAG の進行は `_work/character_preview/state.json`（NEW_ONLY）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

from inspection_flags import _basic_info_table_rows  # noqa: E402
from work_paths import WorkPathError, new_only_location  # noqa: E402

MODES = ("IMAGE", "TAG", "OFF")
SCOPES = ("MAIN", "ALL")
SCHEMA_VERSION = 1
STATE_NAME = "state.json"
GROUP = "character_preview"

STATUSES = (
    "not_started",
    "subjects_confirmed",
    "tags_ready",
    "generate_approval_pending",
    "generating",
    "image_review_pending",
    "complete",
    "skipped",
)
TAG_TERMINAL = frozenset({"tags_ready", "complete", "skipped"})
IMAGE_TERMINAL = frozenset({"complete", "skipped"})

STATUS_NEXT = {
    "not_started": "対象の確認",
    "subjects_confirmed": "タグ作成",
    "tags_ready": "画像生成の dry-run と承認",
    "generate_approval_pending": "dry-run を承認して生成",
    "generating": "生成結果の確認",
    "image_review_pending": "姿の確認",
    "complete": "",
    "skipped": "",
}

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
_H2_RE = re.compile(r"^##\s+(.+?)\s*$")
_H3_RE = re.compile(r"^###\s+(.+?)\s*$")
_PROFILE_LABEL_RE = re.compile(r"^\s*[-*]\s*\*\*[^*]+\*\*\s*[:：]")
_NAME_CUT_RE = re.compile(r"[（(]")
_SKIP_HEADINGS = frozenset({
    "備考",
    "設定メモ",
    "用語集",
    "相関図",
    "関係図",
    "キャラクター相関図",
    "人物相関図",
    "登場人物一覧",
    "概要",
    "メモ",
})
_FIELD_SUBHEADINGS = frozenset({
    "基本情報",
    "基本プロフィール",
    "プロフィール",
    "外見",
    "容姿",
    "外見・服装",
    "性格",
    "性格・内面",
    "内面",
    "口調",
    "話し方",
    "一人称",
    "背景",
    "背景・課題",
    "過去",
    "課題",
    "目的",
    "目標",
    "目的・欲求",
    "好き・嫌い",
    "好きなもの",
    "嫌いなもの",
    "趣味",
    "服装",
    "普段着",
    "衣装",
    "能力",
    "スキル",
    "関係",
    "人間関係",
    "役割",
    "存在感",
    "ボディーの特徴",
    "備考",
    "補足",
    "その他",
})
_STOP_HTTP = re.compile(r"\b(401|403|429)\b")
_STOP_BILLING = re.compile(
    r"billing|payment|quota|insufficient.?funds|insufficient.?credit|課金|残高|支払い",
    re.IGNORECASE,
)


class CharacterPreviewError(ValueError):
    """CHARACTER_PREVIEW の設定または進行記録が読めない。"""


@dataclass(frozen=True)
class CharacterPreviewSettings:
    mode: str
    scope: str
    explicit: frozenset[str]
    source: str

    @property
    def enabled(self) -> bool:
        return self.mode in ("IMAGE", "TAG")

    def as_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "scope": self.scope,
            "explicit": sorted(self.explicit),
            "source": self.source,
        }


def parse_character_preview(text: str, *, source: str = "config.md") -> CharacterPreviewSettings:
    """基本情報表から CHARACTER_PREVIEW / SCOPE を読む。行なしは暗黙 OFF。"""

    seen: set[str] = set()
    raw: dict[str, str] = {}
    for cells in _basic_info_table_rows(text.splitlines()):
        if not cells:
            continue
        key = cells[0]
        normalized = key.upper()
        if normalized not in ("CHARACTER_PREVIEW", "CHARACTER_PREVIEW_SCOPE"):
            continue
        if key != normalized:
            raise CharacterPreviewError(f"{source}: 項目名は大文字にしてください: {key!r}")
        if len(cells) != 2:
            raise CharacterPreviewError(f"{source}: {key} の列数が 2 ではありません")
        if key in seen:
            raise CharacterPreviewError(f"{source}: {key} が重複しています")
        seen.add(key)
        raw[key] = cells[1].strip()

    if "CHARACTER_PREVIEW" not in raw:
        if "CHARACTER_PREVIEW_SCOPE" in raw:
            raise CharacterPreviewError(
                f"{source}: CHARACTER_PREVIEW_SCOPE だけがあり、CHARACTER_PREVIEW がありません"
            )
        return CharacterPreviewSettings(
            mode="OFF",
            scope="MAIN",
            explicit=frozenset(),
            source="implicit:no-row",
        )

    mode = raw["CHARACTER_PREVIEW"]
    if mode not in MODES:
        raise CharacterPreviewError(
            f"{source}: CHARACTER_PREVIEW の値が不正です: {mode!r}（IMAGE / TAG / OFF）"
        )

    explicit = {"CHARACTER_PREVIEW"}
    if "CHARACTER_PREVIEW_SCOPE" in raw:
        if mode == "OFF":
            raise CharacterPreviewError(
                f"{source}: CHARACTER_PREVIEW が OFF のときは CHARACTER_PREVIEW_SCOPE を書けません"
            )
        scope = raw["CHARACTER_PREVIEW_SCOPE"]
        if scope not in SCOPES:
            raise CharacterPreviewError(
                f"{source}: CHARACTER_PREVIEW_SCOPE の値が不正です: {scope!r}（MAIN / ALL）"
            )
        explicit.add("CHARACTER_PREVIEW_SCOPE")
    else:
        scope = "MAIN"

    return CharacterPreviewSettings(
        mode=mode,
        scope=scope,
        explicit=frozenset(explicit),
        source=source,
    )


def load_character_preview(config_path: Path) -> CharacterPreviewSettings:
    path = Path(config_path)
    if not path.exists():
        return CharacterPreviewSettings(
            mode="OFF",
            scope="MAIN",
            explicit=frozenset(),
            source="implicit:missing-config",
        )
    if not path.is_file():
        raise CharacterPreviewError(f"{path}: config.md がファイルではありません")
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as error:
        raise CharacterPreviewError(f"{path}: 読めません: {error}") from error
    except UnicodeDecodeError as error:
        raise CharacterPreviewError(f"{path}: UTF-8 で読めません: {error}") from error
    return parse_character_preview(text, source=str(path))


def config_rows(*, mode: str, scope: str | None = None) -> list[tuple[str, str]]:
    """config.md へ書く行。OFF は SCOPE を書かない（指定されたらエラー）。IMAGE/TAG で省略時は MAIN。"""

    mode_u = str(mode).strip().upper()
    if mode_u not in MODES:
        raise CharacterPreviewError(f"CHARACTER_PREVIEW の値が不正です: {mode!r}")
    rows = [("CHARACTER_PREVIEW", mode_u)]
    if mode_u == "OFF":
        if scope is not None and str(scope).strip():
            raise CharacterPreviewError(
                "CHARACTER_PREVIEW が OFF のときは CHARACTER_PREVIEW_SCOPE を指定できません"
            )
        return rows
    scope_u = "MAIN" if scope is None or not str(scope).strip() else str(scope).strip().upper()
    if scope_u not in SCOPES:
        raise CharacterPreviewError(f"CHARACTER_PREVIEW_SCOPE の値が不正です: {scope!r}")
    rows.append(("CHARACTER_PREVIEW_SCOPE", scope_u))
    return rows


def _extract_name(heading: str) -> str:
    return _NAME_CUT_RE.split(heading.strip(), 1)[0].strip()


def _is_skip_heading(heading: str) -> bool:
    raw = heading.strip()
    base = _extract_name(raw)
    return raw in _SKIP_HEADINGS or base in _SKIP_HEADINGS


def _is_field_subheading(heading: str) -> bool:
    raw = _extract_name(heading)
    if raw in _FIELD_SUBHEADINGS:
        return True
    parts = re.split(r"[・／/・\s　]+", raw)
    return bool(parts) and all(p in _FIELD_SUBHEADINGS for p in parts if p)


def list_profiled_names(character_md: Path | str) -> list[str]:
    """character.md から個別設定のある人物名を拾う。

    標準形式（`## 名前（…）`、配下に `### 基本情報` 等がある場合を含む）と
    カテゴリ下の `### 名前` 形式の両方に対応する。備考・相関図等の非人物見出しは除く。
    """

    path = Path(character_md)
    if not path.is_file():
        return []
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        raise CharacterPreviewError(f"{path}: character.md が読めません")

    lines = text.splitlines()
    sections: list[tuple[str | None, list[str]]] = []
    cur_h2: str | None = None
    cur_lines: list[str] = []
    for line in lines:
        m2 = _H2_RE.match(line)
        if m2:
            if cur_h2 is not None or cur_lines:
                sections.append((cur_h2, cur_lines))
            cur_h2 = m2.group(1).strip()
            cur_lines = []
        else:
            cur_lines.append(line)
    if cur_h2 is not None or cur_lines:
        sections.append((cur_h2, cur_lines))

    names: list[str] = []
    seen: set[str] = set()

    def _add(heading: str) -> None:
        if _is_skip_heading(heading) or _is_field_subheading(heading):
            return
        name = _extract_name(heading)
        if name and name not in seen:
            seen.add(name)
            names.append(name)

    for h2, body in sections:
        if h2 is not None and _is_skip_heading(h2):
            continue
        h3_headings = [m.group(1).strip() for line in body if (m := _H3_RE.match(line))]
        if h3_headings:
            if h2 is not None and any(_is_field_subheading(h3) for h3 in h3_headings):
                _add(h2)
            else:
                for h3 in h3_headings:
                    _add(h3)
            continue
        if h2 is None:
            continue
        has_paren = "（" in h2 or "(" in h2
        has_profile = any(_PROFILE_LABEL_RE.match(line) for line in body)
        if has_paren or has_profile:
            _add(h2)
    return names


def has_draft_text(work: Path) -> bool:
    text_dir = Path(work) / "_novel_text"
    if not text_dir.is_dir():
        return False
    for path in text_dir.glob("novel_text*.md"):
        if path.is_file() and any(
            line.strip() and not re.match(r"^#{1,6}(?:\s|$)", line.strip())
            for line in path.read_text(encoding="utf-8-sig").splitlines()
        ):
            return True
    return False


def state_dir(work: Path) -> Path:
    return new_only_location(Path(work), GROUP)


def state_path(work: Path) -> Path:
    return state_dir(work) / STATE_NAME


def empty_state(*, mode: str, scope: str) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "mode": mode,
        "scope": scope,
        "status": "not_started",
        "subjects": [],
        "confirmation": None,
        "updated_at": _now_iso(),
    }


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_state(work: Path) -> dict[str, Any] | None:
    path = state_path(work)
    if not path.exists():
        return None
    if not path.is_file():
        raise CharacterPreviewError(f"{path}: 進行記録がファイルではありません")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CharacterPreviewError(f"{path}: 進行記録が読めません: {error}") from error
    if not isinstance(raw, dict):
        raise CharacterPreviewError(f"{path}: 進行記録は JSON オブジェクトである必要があります")
    status = raw.get("status")
    if status not in STATUSES:
        raise CharacterPreviewError(f"{path}: status が不正です: {status!r}")
    return raw


def validate_state(state: dict[str, Any]) -> None:
    if not isinstance(state, dict):
        raise CharacterPreviewError("進行記録は JSON オブジェクトである必要があります")
    status = state.get("status")
    if status not in STATUSES:
        raise CharacterPreviewError(f"status が不正です: {status!r}")
    mode = state.get("mode")
    if mode is not None and mode not in MODES:
        raise CharacterPreviewError(f"mode が不正です: {mode!r}")
    scope = state.get("scope")
    if scope is not None and scope not in SCOPES:
        raise CharacterPreviewError(f"scope が不正です: {scope!r}")
    subjects = state.get("subjects")
    if subjects is not None and not isinstance(subjects, list):
        raise CharacterPreviewError("subjects は配列である必要があります")


def save_state(work: Path, state: dict[str, Any]) -> Path:
    validate_state(state)
    path = state_path(work)
    path.parent.mkdir(parents=True, exist_ok=True)
    body = dict(state)
    body["schema_version"] = SCHEMA_VERSION
    body["updated_at"] = _now_iso()
    path.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def is_terminal(mode: str, status: str) -> bool:
    if mode == "TAG":
        return status in TAG_TERMINAL
    if mode == "IMAGE":
        return status in IMAGE_TERMINAL
    return True


def next_step_for(mode: str, status: str) -> str:
    if mode == "TAG" and status == "tags_ready":
        return ""
    return STATUS_NEXT.get(status, "")


def offer_status(work: Path, action: str = "check") -> dict[str, Any]:
    """Friendly only, after both gates and unfinished chapter checks."""
    settings = load_character_preview(work / "config.md")
    path = state_dir(work) / "offer.json"
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        if (not isinstance(data, dict) or data.get("origin") not in
                ("default", "missing", "explicit", "unknown") or
                "answer" not in data or data["answer"] not in (*MODES, None)
                or "shown_at" not in data or "answered_at" not in data):
            raise CharacterPreviewError("offer.json の形式が不正です")
    else:
        origin = "missing" if not settings.explicit else "unknown"
        meta = work / "_meta.md"
        if settings.enabled:
            origin = "explicit"
        elif settings.explicit and meta.is_file():
            lines = [line for line in meta.read_text(encoding="utf-8").splitlines()
                     if "本編起草前の人物プレビュー" in line or "CHARACTER_PREVIEW" in line]
            if lines:
                if "未応答・既定 OFF" in lines[-1]:
                    origin = "default"
                elif "OFF" in lines[-1]:
                    origin = "explicit"
        data = dict(origin=origin, shown_at=None, answered_at=None,
                    answer=settings.mode if origin == "explicit" else None)
    from novel_code_allocate import parse_folder_name
    folder = parse_folder_name(work.name)
    eligible = (not (folder and folder.branch) and not settings.enabled and data["origin"] in ("default", "missing")
                and not data["answer"] and not data["shown_at"]
                and not has_draft_text(work) and load_state(work) is None)
    if action != "check":
        now = datetime.now(timezone.utc).isoformat()
        if action == "shown":
            if not eligible:
                raise CharacterPreviewError("案内対象外です")
            data["shown_at"] = now
        elif action == "default":
            if path.exists() or settings.enabled:
                raise CharacterPreviewError("既存の回答を初期化できません")
            data["origin"] = "default"
            data["answer"] = None
        elif action in MODES and action == settings.mode:
            data.update(answer=action, answered_at=now)
            if not path.exists() and not data["shown_at"]:
                data["origin"] = "explicit"
        else:
            raise CharacterPreviewError("config.md の選択と一致しません")
        path.parent.mkdir(parents=True, exist_ok=True)
        from tempfile import NamedTemporaryFile
        with NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as tmp:
            json.dump(data, tmp, ensure_ascii=False, indent=2)
        Path(tmp.name).replace(path)
    return {**data, "offer": eligible and action == "check"}


def _cmd_offer(args: argparse.Namespace) -> int:
    print(json.dumps(offer_status(Path(args.novel), args.action), ensure_ascii=False))
    return 0


def pending_work_item(work: Path, settings: CharacterPreviewSettings | None = None) -> tuple[dict[str, str] | None, str | None]:
    """途中作業があれば (item, None)、設定エラーなら (None, error)。OFF や既稿あり未着手は (None, None)。"""

    try:
        current = settings or load_character_preview(Path(work) / "config.md")
    except CharacterPreviewError as error:
        return None, str(error)
    if not current.enabled:
        return None, None
    try:
        state = load_state(work)
    except CharacterPreviewError as error:
        return None, str(error)
    if state is None:
        if has_draft_text(work):
            return None, None
        status = "not_started"
        source = "config.md"
    else:
        status = str(state.get("status") or "not_started")
        source = state_path(work).relative_to(Path(work)).as_posix()
        if is_terminal(current.mode, status):
            return None, None
    return {
        "kind": "character_preview",
        "status": status,
        "next_step": next_step_for(current.mode, status),
        "source": source,
        "detail": f"CHARACTER_PREVIEW={current.mode} SCOPE={current.scope} 状態: {status}",
    }, None


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def matches_prefix(name: str, prefix: str) -> bool:
    return name.startswith(prefix + "_") or name.startswith(prefix + ".")


def list_prefix_images(output_dir: Path, prefix: str) -> list[Path]:
    directory = Path(output_dir)
    if not directory.is_dir():
        return []
    found: list[Path] = []
    for path in directory.iterdir():
        if not path.is_file():
            continue
        if path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        if matches_prefix(path.name, prefix):
            found.append(path)
    return sorted(found)


def snapshot_prefix(output_dir: Path, prefix: str) -> dict[str, str]:
    """接頭辞に当たる既存画像の相対名 → sha256。"""

    snapshot: dict[str, str] = {}
    for path in list_prefix_images(output_dir, prefix):
        snapshot[path.name] = sha256_file(path)
    return snapshot


def attributable_files(before: dict[str, str], after: dict[str, str]) -> list[str]:
    changed: list[str] = []
    for name, digest in after.items():
        if before.get(name) != digest:
            changed.append(name)
    return sorted(changed)


def stop_rest_reason(exit_code: int, stderr_text: str = "") -> str | None:
    if exit_code == 0:
        return None
    if exit_code in (2, 3):
        return "auth_or_health" if exit_code == 2 else "health"
    if exit_code not in (4, 5):
        return "unknown"
    text = stderr_text or ""
    if _STOP_HTTP.search(text):
        return "http_auth_or_rate"
    if _STOP_BILLING.search(text):
        return "billing"
    return None


def classify_generation(
    *,
    before: dict[str, str],
    after: dict[str, str],
    exit_code: int,
    prefix: str,
    stderr_text: str = "",
) -> dict[str, Any]:
    """終了コード0かつ今回の出力と特定できる新規・更新が1枚だけなら success。"""

    stop = stop_rest_reason(exit_code, stderr_text)
    attributable = attributable_files(before, after)
    if stop:
        return {
            "result": "failed" if exit_code != 0 else "needs_review",
            "stop_rest": True,
            "stop_reason": stop,
            "attributable": attributable,
            "detail": f"後続停止: {stop}（exit={exit_code}）",
        }
    if exit_code in (4, 5):
        return {
            "result": "failed",
            "stop_rest": False,
            "stop_reason": None,
            "attributable": attributable,
            "detail": f"個別失敗（exit={exit_code}）。承認済みの次の人物へ進んでよい",
        }
    if exit_code != 0:
        return {
            "result": "failed",
            "stop_rest": True,
            "stop_reason": "unknown",
            "attributable": attributable,
            "detail": f"原因不明（exit={exit_code}）。後続を止める",
        }
    if len(attributable) != 1:
        if not attributable:
            detail = "既存画像だけ、または新規・更新が特定できない（成功としない）"
        else:
            detail = f"今回の出力候補が {len(attributable)} 件あり特定できない"
        return {
            "result": "needs_review",
            "stop_rest": False,
            "stop_reason": None,
            "attributable": attributable,
            "detail": detail,
        }
    name = attributable[0]
    if not matches_prefix(name, prefix):
        return {
            "result": "needs_review",
            "stop_rest": False,
            "stop_reason": None,
            "attributable": attributable,
            "detail": f"接頭辞 {prefix!r} と一致しないファイル: {name}",
        }
    return {
        "result": "success",
        "stop_rest": False,
        "stop_reason": None,
        "attributable": attributable,
        "detail": f"今回の出力: {name}",
    }


def _print_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _cmd_load(args: argparse.Namespace) -> int:
    work = Path(args.novel).resolve()
    config = work / "config.md"
    try:
        settings = load_character_preview(config)
    except CharacterPreviewError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    payload = settings.as_dict()
    payload["has_draft_text"] = has_draft_text(work)
    payload["profiled_names"] = list_profiled_names(work / "character.md")
    try:
        payload["state"] = load_state(work)
    except CharacterPreviewError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    _print_json(payload)
    return 0


def _cmd_pending(args: argparse.Namespace) -> int:
    work = Path(args.novel).resolve()
    item, error = pending_work_item(work)
    if error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    _print_json({"pending": item})
    return 0


def _cmd_snapshot(args: argparse.Namespace) -> int:
    _print_json(snapshot_prefix(Path(args.output_dir), args.prefix))
    return 0


def _cmd_classify(args: argparse.Namespace) -> int:
    before = json.loads(Path(args.before).read_text(encoding="utf-8")) if args.before else {}
    after = json.loads(Path(args.after).read_text(encoding="utf-8")) if args.after else {}
    if not isinstance(before, dict) or not isinstance(after, dict):
        print("error: before / after は JSON オブジェクトである必要があります", file=sys.stderr)
        return 2
    result = classify_generation(
        before={str(k): str(v) for k, v in before.items()},
        after={str(k): str(v) for k, v in after.items()},
        exit_code=int(args.exit_code),
        prefix=args.prefix,
        stderr_text=args.stderr_text or "",
    )
    _print_json(result)
    return 0


def _cmd_save_state(args: argparse.Namespace) -> int:
    work = Path(args.novel).resolve()
    raw = json.loads(Path(args.from_json).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        print("error: state は JSON オブジェクトである必要があります", file=sys.stderr)
        return 2
    path = save_state(work, raw)
    print(path.as_posix())
    return 0


def _cmd_list_subjects(args: argparse.Namespace) -> int:
    work = Path(args.novel).resolve()
    _print_json({"names": list_profiled_names(work / "character.md")})
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="CHARACTER_PREVIEW の設定と進行記録")
    sub = parser.add_subparsers(dest="command", required=True)

    offer = sub.add_parser("offer", help="初稿前の案内判定と回答記録")
    offer.add_argument("novel")
    offer.add_argument("action", nargs="?", default="check", choices=["check", "shown", *MODES])
    offer.set_defaults(func=_cmd_offer)

    load_p = sub.add_parser("load", help="config と進行記録を JSON で出す")
    load_p.add_argument("novel")
    load_p.set_defaults(func=_cmd_load)

    pending_p = sub.add_parser("pending", help="未完了なら途中作業を JSON で出す")
    pending_p.add_argument("novel")
    pending_p.set_defaults(func=_cmd_pending)

    snap_p = sub.add_parser("snapshot", help="接頭辞の既存画像ハッシュを出す")
    snap_p.add_argument("--output-dir", required=True)
    snap_p.add_argument("--prefix", required=True)
    snap_p.set_defaults(func=_cmd_snapshot)

    class_p = sub.add_parser("classify", help="生成前後のスナップショットから成功判定する")
    class_p.add_argument("--before", required=True)
    class_p.add_argument("--after", required=True)
    class_p.add_argument("--exit-code", type=int, required=True)
    class_p.add_argument("--prefix", required=True)
    class_p.add_argument("--stderr-text", default="")
    class_p.set_defaults(func=_cmd_classify)

    save_p = sub.add_parser("save-state", help="進行記録を書く")
    save_p.add_argument("novel")
    save_p.add_argument("--from-json", required=True)
    save_p.set_defaults(func=_cmd_save_state)

    list_p = sub.add_parser("list-subjects", help="character.md の個別設定名を出す")
    list_p.add_argument("novel")
    list_p.set_defaults(func=_cmd_list_subjects)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except CharacterPreviewError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except WorkPathError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
