"""how_to 側の軽量フォーマット・マニフェストを読む。

欄名・順序・別名・発火葉はマニフェストが正。tools 側に作業固有の欄名を置かない。
作業用 `_how_to/format_manifest.yaml` があればそれを読み、無ければ
`_how_to.example/format_manifest.yaml` を読む。どちらも無ければ未定義。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

SCHEMA_VERSION = 1
MANIFEST_NAME = "format_manifest.yaml"
KNOWN_PROFILE_KEYS = frozenset(
    {
        "id",
        "source",
        "match",
        "config_rows",
        "chapter_fields",
        "chapter_extra_fields",
        "aliases",
        "skip_when",
        "filler",
    }
)
KNOWN_ROOT_KEYS = frozenset({"schema_version", "updated_at", "profiles"})
DEFAULT_FILLER = "（未記入・要確認）"
BLANK_VALUES = frozenset(
    {
        "",
        "（未記入）",
        "（未記入・要確認）",
        "（移行で追加。未記入）",
    }
)
DEPTH_LEVEL = re.compile(r"(?:深度)?Lv\.(\d+)")
STATE_MISSING = "missing"
STATE_BLANK = "blank"
STATE_FILLED = "filled"


class ManifestError(ValueError):
    """マニフェストの形が読めない。"""


@dataclass(frozen=True)
class FormatProfile:
    id: str
    source: str
    selected_any: tuple[str, ...]
    config_rows: tuple[str, ...]
    chapter_fields: tuple[str, ...]
    chapter_extra_fields: tuple[str, ...]
    aliases: dict[str, tuple[str, ...]]
    skip_extra_field: str
    skip_extra_when: str
    filler: str
    design_chapter_fields_any: tuple[str, ...] = ()


@dataclass(frozen=True)
class FormatManifest:
    schema_version: int
    updated_at: str
    source_path: Path
    source_kind: str  # working / standard / fixture
    profiles: tuple[FormatProfile, ...]


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def resolve_manifest_path(root: Path | None = None) -> Path | None:
    root = root or repo_root()
    working = root / "_how_to" / MANIFEST_NAME
    if working.is_file():
        return working
    standard = root / "_how_to.example" / MANIFEST_NAME
    if standard.is_file():
        return standard
    return None


def _as_str_tuple(value: Any, *, key: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value):
        raise ManifestError(f"{key} は空でない文字列の配列である")
    return tuple(item.strip() for item in value)


def _load_aliases(value: Any, *, ident: str) -> dict[str, tuple[str, ...]]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ManifestError(f"{ident}: aliases は写像である")
    result: dict[str, tuple[str, ...]] = {}
    for key, raw_list in value.items():
        if not isinstance(key, str) or not key.strip():
            raise ManifestError(f"{ident}: aliases のキーは空でない文字列である")
        result[key.strip()] = _as_str_tuple(raw_list, key=f"{ident}.aliases.{key}")
    return result


def _load_profile(raw: Any) -> FormatProfile:
    if not isinstance(raw, dict):
        raise ManifestError("profiles の各要素は写像である")
    unknown = set(raw) - KNOWN_PROFILE_KEYS
    if unknown:
        raise ManifestError("未知のキー: " + ", ".join(sorted(unknown)))
    ident = raw.get("id")
    source = raw.get("source")
    if not isinstance(ident, str) or not ident.strip():
        raise ManifestError("id が無い")
    if source not in ("working", "standard"):
        raise ManifestError(f"{ident}: source は working か standard")
    match = raw.get("match") or {}
    if not isinstance(match, dict):
        raise ManifestError(f"{ident}: match は写像である")
    selected_any = _as_str_tuple(match.get("selected_any"), key=f"{ident}.match.selected_any")
    if not selected_any:
        raise ManifestError(f"{ident}: match.selected_any が空")
    design_chapter_fields_any = _as_str_tuple(
        match.get("design_chapter_fields_any"),
        key=f"{ident}.match.design_chapter_fields_any",
    )
    extra_match = set(match) - {"selected_any", "design_chapter_fields_any"}
    if extra_match:
        raise ManifestError(f"{ident}: match の未知のキー: " + ", ".join(sorted(extra_match)))
    skip_when = raw.get("skip_when") or {}
    if skip_when and not isinstance(skip_when, dict):
        raise ManifestError(f"{ident}: skip_when は写像である")
    skip_extra = ""
    skip_field = ""
    if skip_when:
        extra = skip_when.get("extra")
        if extra is not None and extra != "depth_all_zero":
            raise ManifestError(f"{ident}: skip_when.extra は depth_all_zero のみ")
        skip_extra = extra or ""
        raw_field = skip_when.get("field")
        if raw_field is not None:
            if not isinstance(raw_field, str) or not raw_field.strip():
                raise ManifestError(f"{ident}: skip_when.field は空でない文字列である")
            skip_field = raw_field.strip()
        extra_skip = set(skip_when) - {"extra", "field"}
        if extra_skip:
            raise ManifestError(f"{ident}: skip_when の未知のキー: " + ", ".join(sorted(extra_skip)))
    filler = raw.get("filler", DEFAULT_FILLER)
    if not isinstance(filler, str) or not filler.strip():
        raise ManifestError(f"{ident}: filler は空でない文字列である")
    return FormatProfile(
        id=ident.strip(),
        source=source,
        selected_any=selected_any,
        config_rows=_as_str_tuple(raw.get("config_rows"), key=f"{ident}.config_rows"),
        chapter_fields=_as_str_tuple(raw.get("chapter_fields"), key=f"{ident}.chapter_fields"),
        chapter_extra_fields=_as_str_tuple(
            raw.get("chapter_extra_fields"), key=f"{ident}.chapter_extra_fields"
        ),
        aliases=_load_aliases(raw.get("aliases"), ident=ident),
        skip_extra_field=skip_field,
        skip_extra_when=skip_extra,
        filler=filler.strip(),
        design_chapter_fields_any=design_chapter_fields_any,
    )


def load_manifest(path: Path, *, source_kind: str = "fixture") -> FormatManifest:
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, yaml.YAMLError) as error:
        raise ManifestError(f"読めない: {path} ({error})") from error
    if not isinstance(raw, dict):
        raise ManifestError("根は写像である")
    unknown = set(raw) - KNOWN_ROOT_KEYS
    if unknown:
        raise ManifestError("未知のキー: " + ", ".join(sorted(unknown)))
    version = raw.get("schema_version")
    if version != SCHEMA_VERSION:
        raise ManifestError(f"schema_version は {SCHEMA_VERSION}")
    updated_at = raw.get("updated_at")
    if not isinstance(updated_at, str) or not updated_at.strip():
        raise ManifestError("updated_at が無い")
    profiles_raw = raw.get("profiles")
    if not isinstance(profiles_raw, list) or not profiles_raw:
        raise ManifestError("profiles が空")
    profiles = tuple(_load_profile(item) for item in profiles_raw)
    ids = [item.id for item in profiles]
    dup = sorted({ident for ident in ids if ids.count(ident) > 1})
    if dup:
        raise ManifestError("id が重複: " + ", ".join(dup))
    return FormatManifest(
        schema_version=int(version),
        updated_at=updated_at.strip(),
        source_path=path,
        source_kind=source_kind,
        profiles=profiles,
    )


def load_repo_manifest(root: Path | None = None) -> FormatManifest | None:
    root = root or repo_root()
    working = root / "_how_to" / MANIFEST_NAME
    if working.is_file():
        return load_manifest(working, source_kind="working")
    standard = root / "_how_to.example" / MANIFEST_NAME
    if standard.is_file():
        return load_manifest(standard, source_kind="standard")
    return None


def _norm_id(value: str) -> str:
    return value.replace("\\", "/").lower()


def profile_active(
    selected: list[str],
    profile: FormatProfile,
    *,
    design_text: str = "",
) -> bool:
    have = {_norm_id(item) for item in selected}
    for want in profile.selected_any:
        key = _norm_id(want)
        if key in have or any(item.endswith("/" + key) for item in have):
            return True
    if design_text and profile.design_chapter_fields_any:
        for label in profile.design_chapter_fields_any:
            if find_label_match(design_text, label, aliases=profile.aliases) is not None:
                return True
    return False


def names_for_label(label: str, aliases: dict[str, tuple[str, ...]] | None = None) -> tuple[str, ...]:
    if not aliases:
        return (label,)
    extra = aliases.get(label) or ()
    return (label,) + tuple(item for item in extra if item != label)


def label_line_re(label: str) -> re.Pattern[str]:
    """単一行のラベル行に一致する。改行はまたがない。"""
    flags = re.M
    if label.upper() == "ZENGI":
        flags |= re.I
    return re.compile(rf"^[^\S\r\n]*[-*]?[^\S\r\n]*\*{{0,2}}{re.escape(label)}\*{{0,2}}[^\S\r\n]*[:：]([^\r\n]*)\r?$", flags)


def find_label_match(
    body: str,
    label: str,
    *,
    aliases: dict[str, tuple[str, ...]] | None = None,
) -> re.Match[str] | None:
    for name in names_for_label(label, aliases):
        match = label_line_re(name).search(body)
        if match:
            return match
    return None


def field_state(
    body: str,
    label: str,
    *,
    filler: str = DEFAULT_FILLER,
    aliases: dict[str, tuple[str, ...]] | None = None,
) -> str:
    match = find_label_match(body, label, aliases=aliases)
    if not match:
        return STATE_MISSING
    value = match.group(1).strip()
    blanks = BLANK_VALUES | {filler.strip()}
    if value in blanks:
        return STATE_BLANK
    return STATE_FILLED


def config_table_has_row(text: str, label: str) -> bool:
    """基本情報表の行名だけを見る。本文の部分一致や『治療深度上限』は数えない。"""
    return re.search(rf"^[^\S\r\n]*\|[^\S\r\n]*{re.escape(label)}[^\S\r\n]*\|", text, re.M) is not None


def depth_levels(
    body: str,
    *,
    field_name: str,
    aliases: dict[str, tuple[str, ...]] | None = None,
) -> list[int]:
    levels: list[int] = []
    for name in names_for_label(field_name, aliases):
        for match in label_line_re(name).finditer(body):
            levels.extend(int(num) for num in DEPTH_LEVEL.findall(match.group(0)))
    return levels


def skip_extra_fields(body: str, profile: FormatProfile) -> bool:
    """推奨欄を見ないか。skip_when.field が未指定ならスキップしない。"""
    if not profile.skip_extra_field:
        return False
    if field_state(body, profile.skip_extra_field, filler=profile.filler, aliases=profile.aliases) != STATE_FILLED:
        return True
    if profile.skip_extra_when != "depth_all_zero":
        return False
    levels = depth_levels(body, field_name=profile.skip_extra_field, aliases=profile.aliases)
    return bool(levels) and all(num == 0 for num in levels)
