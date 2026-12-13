#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""作品フォルダ ``_meta.yaml`` の読み込み（画像生成の機械可読メタ）。

現行スコープ: ``novelai.portions``（Vibe Transfer / ポーション）、
``character_tag_batch``（キャラタグ一括の前後タグ挿入・生成時マスク）、
``manga_lettering``（後載せ写植の有無）、``workflows`` など。
散文・進捗は ``_meta.md`` のまま。
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

META_YAML_FILENAME = "_meta.yaml"
LEGACY_META_YML_FILENAME = "_meta.yml"
SUPPORTED_VERSION = 1
META_YAML_TEMPLATE = Path("_how_to.example") / "_meta.yaml.example"
DISABLED_NOVELAI_PORTION_IDS = frozenset({"none", "off", "false", "0", "disabled"})


def novelai_portion_id_token(value: Any) -> str:
    """CLI / YAML のポーション ID を比較用トークンに正規化する。

    PyYAML は ``off`` / ``false`` を bool False、``Null`` / ``~`` を None にする。
    未引用の ``none`` は文字列のまま残る。V5（Vibe なし）ではこれらを
    ``DISABLED_NOVELAI_PORTION_IDS`` と同一視し、先頭ポーションへ落とさない。
    """
    if value is None:
        return "none"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value == 0:
        return "0"
    return str(value).strip()


def yaml_novelai_portion_choice(novelai: dict[str, Any], key: str) -> str:
    """``novelai[key]`` が無いときは空文字。在るときは正規化トークン。"""
    if key not in novelai:
        return ""
    return novelai_portion_id_token(novelai.get(key))


def is_disabled_novelai_portion_id(value: Any) -> bool:
    token = novelai_portion_id_token(value)
    return bool(token) and token.lower() in DISABLED_NOVELAI_PORTION_IDS


@dataclass(frozen=True)
class NovelaiPortion:
    id: str
    paths: list[str]
    strength: float
    information_extracted: float
    label: str = ""
    source: str = "_meta.yaml"


@dataclass(frozen=True)
class MangaLetteringPolicy:
    """Work-level lettering switch. None means the key is unset."""

    enabled: bool | None
    clear_native_glyphs: bool = True
    source: str = "_meta.yaml"


def find_meta_yaml_path(novel_dir: Path) -> Path | None:
    yaml_path = novel_dir / META_YAML_FILENAME
    if yaml_path.is_file():
        return yaml_path
    legacy = novel_dir / LEGACY_META_YML_FILENAME
    if legacy.is_file():
        return legacy
    return None


def load_meta_yaml(novel_dir: Path) -> dict[str, Any] | None:
    path = find_meta_yaml_path(novel_dir)
    if path is None:
        return None
    if path.name == LEGACY_META_YML_FILENAME:
        warnings.warn(
            f"{path} は非推奨です。{META_YAML_FILENAME} にリネームしてください。",
            DeprecationWarning,
            stacklevel=2,
        )
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"{path}: root must be a mapping")
    version = data.get("version", 1)
    if int(version) != SUPPORTED_VERSION:
        raise ValueError(
            f"{path}: unsupported version={version!r} (supported: {SUPPORTED_VERSION})"
        )
    return data


def resolve_precise_set(novel_dir: Path, key: str) -> list[dict[str, Any]]:
    meta = load_meta_yaml(novel_dir) or {}
    config = meta.get("novelai")
    sets = config.get("precise_reference_sets") if isinstance(config, dict) else None
    items = sets.get(key) if isinstance(sets, dict) and key.strip() else None
    if not isinstance(items, list) or not items:
        raise ValueError("精密参照セットが未登録または空です")
    result = []
    for item in items:
        path = item.get("path") if isinstance(item, dict) else None
        if not isinstance(path, str) or not path.strip():
            raise ValueError("精密参照セットに画像 path が必要です")
        result.append({**item, "path": (novel_dir / path).resolve().as_posix()})
    return result


def _as_bool(value: Any, *, field: str, path: Path) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        text = value.strip().lower()
        if text in {"true", "yes", "1", "on"}:
            return True
        if text in {"false", "no", "0", "off"}:
            return False
    raise ValueError(f"{path}: manga_lettering.{field} は true/false です: {value!r}")


def load_manga_lettering(novel_dir: Path) -> MangaLetteringPolicy:
    """Return work lettering policy. Missing file or key leaves enabled unset."""
    path = find_meta_yaml_path(novel_dir)
    if path is None:
        return MangaLetteringPolicy(enabled=None, source="unset")
    data = load_meta_yaml(novel_dir) or {}
    raw = data.get("manga_lettering")
    if raw is None:
        return MangaLetteringPolicy(enabled=None, source="unset")
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: manga_lettering は mapping である必要があります")
    enabled: bool | None
    if "enabled" not in raw:
        enabled = None
    else:
        enabled = _as_bool(raw.get("enabled"), field="enabled", path=path)
    clear = True
    if "clear_native_glyphs" in raw:
        clear = _as_bool(
            raw.get("clear_native_glyphs"),
            field="clear_native_glyphs",
            path=path,
        )
    return MangaLetteringPolicy(
        enabled=enabled,
        clear_native_glyphs=clear,
        source=str(path),
    )


NATIVE_BALLOON_PROVIDERS = frozenset({"grok", "grok_pro", "openai", "openrouter"})


def suggest_text_mode_for_lettering(
    novel_dir: Path,
    *,
    provider: str,
    requested: str | None,
) -> str | None:
    """Choose omitted text_mode for Grok / GPT Image from work lettering policy.

    CLI or caller ``requested`` always wins. Unset or disabled policy leaves
    the compiler default (generate; 写植なし). NovelAI assignment stays generate;
    this helper does not change it.
    """
    if requested is not None:
        return requested
    policy = load_manga_lettering(novel_dir)
    if policy.enabled is None:
        return None
    if provider not in NATIVE_BALLOON_PROVIDERS:
        return None
    return "letter_later" if policy.enabled else "generate"


# 後方互換エイリアス
load_meta_yml = load_meta_yaml


def resolve_meta_path(raw: str, *, novel_dir: Path, root: Path) -> Path:
    text = str(raw).strip()
    if not text:
        raise ValueError("empty path")
    path = Path(text)
    if path.is_absolute():
        return path.resolve()
    if text.replace("\\", "/").startswith("_how_to/"):
        return (root / path).resolve()
    return (novel_dir / path).resolve()


def _portion_entry(
    portion_id: str,
    entry: dict[str, Any],
    *,
    novel_dir: Path,
    root: Path,
) -> NovelaiPortion:
    if not isinstance(entry, dict):
        raise ValueError(f"portion {portion_id!r}: must be a mapping")

    raw_paths = entry.get("paths")
    if raw_paths is None:
        single = entry.get("path")
        raw_paths = [single] if single else []
    if isinstance(raw_paths, str):
        raw_paths = [raw_paths]
    if not isinstance(raw_paths, list) or not raw_paths:
        raise ValueError(f"portion {portion_id!r}: path or paths is required")

    resolved: list[str] = []
    for raw in raw_paths:
        p = resolve_meta_path(str(raw), novel_dir=novel_dir, root=root)
        if not p.is_file():
            raise FileNotFoundError(f"portion {portion_id!r}: file not found: {p}")
        resolved.append(p.as_posix())

    strength = float(entry.get("strength", 1.0))
    ie = float(entry.get("information_extracted", 1.0))
    label = str(entry.get("label", "") or "").strip()
    return NovelaiPortion(
        id=portion_id,
        paths=resolved,
        strength=strength,
        information_extracted=ie,
        label=label,
    )


def list_workflows(novel_dir: Path) -> dict[str, Any]:
    """``_meta.yaml`` の ``workflows`` セクション全体を返す（なければ空 dict）。"""
    data = load_meta_yaml(novel_dir)
    if data is None:
        return {}
    return dict(data.get("workflows", {}) or {})


def resolve_workflow(novel_dir: Path, workflow_id: str) -> dict[str, Any]:
    """``_meta.yaml`` の ``workflows[workflow_id]`` を返す。

    Raises:
        FileNotFoundError: _meta.yaml が存在しない
        ValueError: workflows セクションが未定義
        KeyError: workflow_id が見つからない
    """
    path = find_meta_yaml_path(novel_dir)
    if path is None:
        raise FileNotFoundError(
            f"{novel_dir / META_YAML_FILENAME} が見つかりません"
        )
    data = load_meta_yaml(novel_dir) or {}
    workflows = data.get("workflows", {}) or {}
    if not workflows:
        raise ValueError(
            f"{path}: workflows セクションが定義されていません"
        )
    if workflow_id not in workflows:
        available = ", ".join(workflows.keys())
        raise KeyError(
            f"workflow {workflow_id!r} が見つかりません。"
            f"利用可能: {available}"
        )
    entry = workflows[workflow_id]
    return dict(entry) if isinstance(entry, dict) else {}


def resolve_novelai_portion(
    novel_dir: Path,
    root: Path,
    *,
    portion_id: str | None = None,
) -> NovelaiPortion | None:
    """``_meta.yaml`` から NovelAI ポーションを解決。無ければ ``None``。"""
    meta = load_meta_yaml(novel_dir)
    if meta is None:
        return None

    novelai = meta.get("novelai")
    if not isinstance(novelai, dict):
        return None

    portions = novelai.get("portions")
    if not isinstance(portions, dict) or not portions:
        return None

    default_id = yaml_novelai_portion_choice(novelai, "portion_default")
    fallback_id = yaml_novelai_portion_choice(novelai, "portion_fallback")
    if portion_id is not None and novelai_portion_id_token(portion_id) != "":
        chosen = novelai_portion_id_token(portion_id)
    else:
        chosen = default_id
    if is_disabled_novelai_portion_id(chosen):
        # V5 など Vibe 非対応モデル向け。fallback の cross_flat へ落とさない。
        return None
    if not chosen:
        chosen = next(iter(portions.keys()))

    try_ids: list[str] = [chosen]
    if (
        fallback_id
        and fallback_id not in try_ids
        and not is_disabled_novelai_portion_id(fallback_id)
    ):
        try_ids.append(fallback_id)
    if (
        default_id
        and default_id not in try_ids
        and not is_disabled_novelai_portion_id(default_id)
    ):
        try_ids.append(default_id)

    last_err: FileNotFoundError | None = None
    for pid in try_ids:
        entry = portions.get(pid)
        if entry is None:
            continue
        try:
            return _portion_entry(pid, entry, novel_dir=novel_dir, root=root)
        except FileNotFoundError as e:
            last_err = e
            continue

    meta_path = find_meta_yaml_path(novel_dir) or (novel_dir / META_YAML_FILENAME)
    if last_err is not None:
        raise last_err
    raise ValueError(
        f"{meta_path}: portion {chosen!r} not found in novelai.portions"
    )


def resolve_novelai_portion_strict(
    novel_dir: Path,
    root: Path,
    *,
    portion_id: str,
) -> NovelaiPortion:
    """Resolve an explicitly named portion without fallback.

    Existing batch callers keep the historical ``portion_fallback`` behavior
    through :func:`resolve_novelai_portion`.  The explicit image-edit/restyle
    path uses this function so a missing or broken named reference cannot be
    silently replaced by another style.
    """
    chosen = str(portion_id or "").strip()
    if not chosen:
        raise ValueError("strict portion resolution requires an explicit portion_id")
    meta = load_meta_yaml(novel_dir)
    meta_path = find_meta_yaml_path(novel_dir) or (novel_dir / META_YAML_FILENAME)
    if meta is None:
        raise FileNotFoundError(f"{meta_path} が見つかりません")
    novelai = meta.get("novelai")
    if not isinstance(novelai, dict):
        raise ValueError(f"{meta_path}: novelai セクションがありません")
    portions = novelai.get("portions")
    if not isinstance(portions, dict) or not portions:
        raise ValueError(f"{meta_path}: novelai.portions がありません")
    if chosen not in portions:
        raise ValueError(
            f"{meta_path}: portion {chosen!r} が見つかりません。fallback/defaultは使用しません"
        )
    return _portion_entry(
        chosen,
        portions[chosen],
        novel_dir=novel_dir,
        root=root,
    )
