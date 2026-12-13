#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
作品フォルダの illustrations/pages/*.yaml から、挿絵・表紙の画像生成ジョブを作る。

保存先: illustrations/_assets/<illustration_stem>/ （file_prefix は <stem>_p<page>）。
前提: config/image_generation.json・各 provider の準備完了（tools/image_provider_generate.py と同じ）。

NovelAI Vibe / ポーション: 漫画・キャラタグと同型。
  優先 CLI > 作品 _meta.yaml > .env MONOCRI_MANGA_NOVELAI_REFERENCE_*
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

from image_provider_novel_manga_batch import (  # noqa: E402
    DEFAULT_NEGATIVE,
    PROVIDER_CHOICES,
    STYLE_PREFIX,
    as_list,
    join_tags,
    load_character_ir_map,
    load_dotenv,
    load_yaml,
    merge_panel_negative_prompt,
    NovelaiReferenceResolution,
    novelai_reference_job_fields,
    repo_root,
    resolve_novelai_reference,
    validate_provider,
    yaml_panel_tags,
)
from manga_prompt_ir.schemas.manga_page import MangaPagePrompt  # noqa: E402
from manga_prompt_ir.prompt_formatters import (  # noqa: E402
    format_illustration_prompt,
    provider_config_from_root,
    resolve_prompt_formatter,
)
from tag_prompt_mask import (  # noqa: E402
    apply_negative_omit,
    load_novel_negative_omit,
    MaskRuleSet,
    apply_mask,
    load_novel_mask_rules,
    parse_cli_replace_tags,
)


ILLUSTRATION_PROVIDER_ENV = "MONOCRI_ILLUSTRATION_PROVIDER_DEFAULT"
ILLUSTRATION_MODEL_ENV = "MONOCRI_ILLUSTRATION_MODEL_DEFAULT"
ILLUSTRATION_ASPECT_RATIO_ENV = "MONOCRI_ILLUSTRATION_ASPECT_RATIO_DEFAULT"
ILLUSTRATION_RESOLUTION_ENV = "MONOCRI_ILLUSTRATION_RESOLUTION_DEFAULT"
_GROK_FAMILY = frozenset({"grok", "grok_pro"})


def safe_print(text: str, *, stderr: bool = False) -> None:
    if not text:
        return
    stream = sys.stderr if stderr else sys.stdout
    try:
        print(text, file=stream)
    except UnicodeEncodeError:
        enc = getattr(stream, "encoding", None) or "utf-8"
        print(text.encode(enc, errors="backslashreplace").decode(enc), file=stream)


def yaml_page_number(path: Path, fallback: int) -> int:
    match = re.search(r"_p(\d+)$", path.stem)
    if match:
        return int(match.group(1))
    return fallback


def illustration_asset_stem(path: Path, page: dict[str, Any]) -> str:
    stem = str(page.get("stem") or path.stem)
    return re.sub(r"_p\d+$", "", stem)


def iter_illustration_paths(novel_dir: Path, only_stem: str | None) -> list[Path]:
    pages_dir = novel_dir / "illustrations" / "pages"
    if not pages_dir.is_dir():
        raise FileNotFoundError(f"illustrations/pages/ がありません: {pages_dir}")
    paths = sorted(pages_dir.glob("illustration_*.yaml"))
    if only_stem:
        paths = [
            path
            for path in paths
            if re.match(rf"{re.escape(only_stem)}(?:_p\d+)?$", path.stem)
        ]
        if not paths:
            raise FileNotFoundError(
                f"illustrations/pages/{only_stem}_p*.yaml が見つかりません: {pages_dir}"
            )
    return paths


def page_prompt_tags(page: dict[str, Any], characters: dict[str, Any]) -> list[str]:
    tags: list[str] = []
    manga = page.get("manga") or {}
    tags.extend(as_list(manga.get("genre_tags")))
    tags.extend(as_list(manga.get("visual_tags")))
    for panel in as_list(page.get("panels")):
        if isinstance(panel, dict):
            tags.extend(yaml_panel_tags(page, panel, characters, single_panel=True))
    return tags


def iter_illustration_jobs(
    novel_dir: Path,
    only_stem: str | None,
    *,
    cli_negative_prompt: str,
    provider: str,
    prompt_formatter: str,
    mask_rules: MaskRuleSet | None = None,
    negative_omit: tuple[str, ...] = (),
) -> list[dict[str, Any]]:
    characters = load_character_ir_map(novel_dir)
    pages_dir = novel_dir / "illustrations"
    rules = mask_rules or MaskRuleSet.empty()
    jobs: list[dict[str, Any]] = []
    for index, path in enumerate(iter_illustration_paths(novel_dir, only_stem), start=1):
        page = load_yaml(path)
        model = MangaPagePrompt.model_validate(page)
        if model.meta.intent != "illustration":
            raise ValueError(f"{path}: meta.intent は illustration である必要があります")
        stem = illustration_asset_stem(path, page)
        page_num = yaml_page_number(path, index)
        tag_list = page_prompt_tags(page, characters)
        if rules != MaskRuleSet.empty():
            tag_list = apply_mask(tag_list, rules).tags
        tags = join_tags(tag_list)
        if not tags:
            continue
        technical = page.get("technical") or {}
        negative_prompt = merge_panel_negative_prompt(
            cli_negative_prompt,
            as_list(technical.get("negative_tags")),
            [],
            [],
        )
        negative_prompt, negative_omitted = apply_negative_omit(negative_prompt, negative_omit)
        bundle = format_illustration_prompt(
            page,
            tag_prompt=tags,
            negative_prompt=negative_prompt,
            formatter=prompt_formatter,
            style_prefix=STYLE_PREFIX,
        )
        jobs.append(
            {
                "stem": stem,
                "page": str(page_num),
                "prefix": f"{stem}_p{page_num:02d}",
                "prompt": bundle.prompt,
                "negative_prompt": bundle.negative_prompt,
                "negative_omitted": negative_omitted,
                "prompt_formatter": bundle.formatter,
                "negative_mode": bundle.negative_mode,
                "output_dir": (pages_dir / "_assets" / stem).resolve().as_posix(),
            }
        )
    return jobs


def dotenv_or_env(root: Path, name: str) -> str | None:
    value = os.environ.get(name)
    if value and value.strip():
        return value.strip()
    dotenv_map = load_dotenv(root / ".env")
    value = dotenv_map.get(name)
    if value and value.strip():
        return value.strip()
    return None


def resolve_illustration_provider(root: Path, args_provider: str | None) -> str:
    if args_provider:
        return validate_provider(args_provider, source="CLI --provider")
    env_provider = dotenv_or_env(root, ILLUSTRATION_PROVIDER_ENV)
    if env_provider:
        return validate_provider(env_provider, source=f".env {ILLUSTRATION_PROVIDER_ENV}")
    return validate_provider("grok_pro", source="illustration default")


def resolve_illustration_option(
    root: Path,
    cli_value: str | None,
    env_name: str,
    default: str | None = None,
) -> str | None:
    if cli_value is not None:
        return cli_value
    env_value = dotenv_or_env(root, env_name)
    if env_value:
        return env_value
    return default


def build_job_payload(
    provider: str,
    job: dict[str, str],
    *,
    aspect_ratio: str | None,
    model: str | None,
    resolution: str | None,
    novelai_ref_fields: dict[str, Any],
    grok_image_quality: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "provider": provider,
        "prompt": job["prompt"],
        "negative_prompt": job["negative_prompt"],
        "prompt_formatter": job["prompt_formatter"],
        "negative_mode": job["negative_mode"],
        "output_dir": job["output_dir"],
        "file_prefix": job["prefix"],
        "count": 1,
        "seed": None,
    }
    if model is not None:
        payload["model"] = model
    if grok_image_quality is not None:
        payload["grok_image_quality"] = grok_image_quality
    if aspect_ratio is not None:
        payload["aspect_ratio_preset"] = aspect_ratio
    if resolution is not None and provider in _GROK_FAMILY:
        payload["resolution"] = resolution
    if provider == "novelai" and novelai_ref_fields:
        payload.update(novelai_ref_fields)
    return payload


def preview_merged_params(
    root: Path,
    provider: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    from image_provider_generate import (  # noqa: E402
        get_provider_cfg,
        load_root_config,
        merge_provider_defaults,
    )

    root_cfg = load_root_config(root / "config" / "image_generation.json")
    dotenv_map = {} if "precise_references" in payload else load_dotenv(root / ".env")
    provider_cfg = get_provider_cfg(root_cfg, provider, dotenv_map=dotenv_map)
    return merge_provider_defaults(provider, provider_cfg, payload, root=root)


def print_provider_param_notes(
    provider: str,
    *,
    aspect_ratio: str | None,
    resolution: str | None,
) -> None:
    if provider == "novelai":
        if resolution is not None:
            print(
                f"warning: resolution={resolution!r} は NovelAI では未使用です"
                "（Grok 系 provider のみ）",
                file=sys.stderr,
            )
        if aspect_ratio is not None:
            print(
                f"note: NovelAI は aspect_ratio_preset={aspect_ratio!r} を"
                " width/height に変換します（config novelai.aspect_ratio_presets）",
                file=sys.stderr,
            )
    elif provider in _GROK_FAMILY and aspect_ratio is None:
        print(
            "warning: aspect_ratio 未指定 — .env MONOCRI_ILLUSTRATION_ASPECT_RATIO_DEFAULT"
            " または --aspect-ratio を確認してください",
            file=sys.stderr,
        )


def run_provider_job(
    root: Path,
    provider_cli: Path,
    provider: str,
    job: dict[str, str],
    *,
    aspect_ratio: str | None,
    model: str | None,
    resolution: str | None,
    novelai_ref_fields: dict[str, Any],
    dry_run: bool,
    precise_args=None,
    job_count: int = 1,
    grok_image_quality: str | None = None,
) -> int:
    payload = build_job_payload(
        provider,
        job,
        aspect_ratio=aspect_ratio,
        model=model,
        resolution=resolution,
        novelai_ref_fields=novelai_ref_fields,
        grok_image_quality=grok_image_quality,
    )

    approval = []
    if "precise_references" in payload:
        import novelai_precise

        if precise_args is None:
            return 2
        try:
            merged = preview_merged_params(root, provider, payload)
            novelai_precise.check_job(root, payload, precise_args, job_count, merged=merged)
        except (OSError, ValueError, KeyError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        approval = novelai_precise.approval_args(precise_args.approve_sha256, precise_args.measure_anlas)
    if dry_run:
        print(f"  [{job['prefix']}] -> {job['output_dir']}")
        print(f"    prompt_formatter: {job['prompt_formatter']}")
        print(f"    negative_mode: {job['negative_mode']}")
        omitted = job.get("negative_omitted", [])
        print(f"    negative omitted: {', '.join(omitted) if omitted else '(none)'}")
        try:
            if "precise_references" not in payload:
                merged = preview_merged_params(root, provider, payload)
            print(f"    width×height: {merged.get('width')}×{merged.get('height')}")
            if merged.get("model"):
                print(f"    resolved_model: {merged['model']}")
            ref_count = len(merged.get("precise_references") or merged.get("reference_image_multiple") or [])
            if provider == "novelai":
                print(f"    novelai_reference_images: {ref_count}")
                if ref_count:
                    rs = merged.get("reference_strength_multiple") or []
                    ri = merged.get("reference_information_extracted_multiple") or []
                    if rs:
                        print(f"    reference_strength_multiple={rs}")
                    if ri:
                        print(f"    reference_information_extracted_multiple={ri}")
        except (ValueError, KeyError, FileNotFoundError) as exc:
            print(f"error: provider merge に失敗しました ({job['prefix']}): {exc}", file=sys.stderr)
            return 2
        print(f"    prompt[:100]: {payload['prompt'][:100]}...")
        neg_show = str(payload["negative_prompt"])
        if len(neg_show) > 160:
            neg_show = neg_show[:160] + "..."
        print(f"    negative: {neg_show}")
        return 0

    Path(job["output_dir"]).mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        suffix=".json",
        delete=False,
        encoding="utf-8",
    ) as tf:
        json.dump(payload, tf, ensure_ascii=False, indent=2)
        tf_path = Path(tf.name)

    try:
        result = subprocess.run(
            [
                sys.executable,
                str(provider_cli),
                "--params",
                str(tf_path),
                "--json",
                *approval,
            ],
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    finally:
        tf_path.unlink(missing_ok=True)

    if result.returncode != 0:
        safe_print(result.stderr or result.stdout, stderr=True)
        print(
            f"error: image provider が失敗しました ({job['prefix']}) code={result.returncode}",
            file=sys.stderr,
        )
        return result.returncode or 1
    safe_print(result.stdout.strip())
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="illustrations/pages/*.yaml から挿絵・表紙の画像生成ジョブを作る"
    )
    parser.add_argument("novel_dir", type=Path, help="作品フォルダ（例: novels/051_タイトル）")
    parser.add_argument("--dry-run", action="store_true", help="image provider に送らず、抽出したジョブだけ表示")
    parser.add_argument("--illustration-stem", default=None, metavar="STEM", help="1 系列だけ（例: illustration_01）")
    parser.add_argument("--negative-prompt", default=DEFAULT_NEGATIVE, help="negative_prompt（既定は汎用）")
    parser.add_argument("--provider", choices=PROVIDER_CHOICES, default=None, help="生成プロバイダ")
    parser.add_argument("--prompt-formatter", default=None, help="provider 別プロンプト整形を上書き")
    parser.add_argument("--model", default=None, help="provider に渡すモデル名または alias（例: quality / v2）")
    parser.add_argument(
        "--grok-image-quality",
        default=None,
        dest="grok_image_quality",
        help="Grok Imagine 2.0 専用 quality（low / medium / auto）",
    )
    parser.add_argument("--aspect-ratio", default=None, help="比率 preset 名（book_cover 等）または比率文字列")
    parser.add_argument("--resolution", default=None, help="Grok 用の解像度（例: 1k, 2k）")
    parser.add_argument("--min-page", type=int, default=None, help="処理する Page 番号の下限（含む）")
    parser.add_argument("--max-page", type=int, default=None, help="処理する Page 番号の上限（含む）")
    parser.add_argument(
        "--novelai-reference-image-path",
        action="append",
        default=None,
        dest="novelai_reference_image_paths",
        metavar="PATH",
        help="NovelAI Vibe bundle / 参照画像（複数可）。未指定時は _meta.yaml > .env MONOCRI_MANGA_NOVELAI_*",
    )
    parser.add_argument(
        "--novelai-portion-id",
        default=None,
        metavar="ID",
        help="NovelAI ポーション ID（_meta.yaml の novelai.portions）。none で参照なし",
    )
    parser.add_argument(
        "--novelai-reference-strength",
        type=float,
        default=None,
        metavar="FLOAT",
        help="NovelAI Vibe strength 乗数（例: 0.5）",
    )
    parser.add_argument(
        "--novelai-reference-information-extracted",
        type=float,
        default=None,
        metavar="FLOAT",
        help="NovelAI information_extracted 乗数",
    )
    parser.add_argument(
        "--omit-tags",
        action="append",
        default=None,
        metavar="TAGS",
        help="生成時に除外するタグ（カンマ区切り可・複数指定可）。_meta.yaml に後勝ちマージ",
    )
    parser.add_argument(
        "--omit-negative-tags", nargs="*", default=None, metavar="TAG",
        help="生成時に negative から除外（カンマ区切り可）",
    )
    parser.add_argument(
        "--replace-tag",
        action="append",
        default=None,
        metavar="OLD=NEW",
        help="生成時タグ置換（例: childlike_mature=toddler）。複数指定可",
    )
    import novelai_precise

    args = novelai_precise.parse_batch_args(parser, argv)
    precise = args.novelai_precise_reference_id is not None
    if precise and not args.dry_run and not args.approve_sha256:
        print(novelai_precise.BLOCKED, file=sys.stderr)
        return 2
    if precise:
        args.model = args.model or "v5-full"
        args.aspect_ratio = args.aspect_ratio or "book_cover"
        args.resolution = args.resolution or "2k"

    root = repo_root()
    novel = args.novel_dir
    if not novel.is_absolute():
        novel = (root / novel).resolve()
    if not novel.is_dir():
        print(f"error: ディレクトリがありません: {novel}", file=sys.stderr)
        return 2

    try:
        provider = resolve_illustration_provider(root, args.provider)
        prompt_formatter = resolve_prompt_formatter(
            provider,
            "illustration",
            provider_cfg=provider_config_from_root(root, provider),
            cli_formatter=args.prompt_formatter,
        )
        model = resolve_illustration_option(root, args.model, ILLUSTRATION_MODEL_ENV)
        aspect_ratio = resolve_illustration_option(
            root,
            args.aspect_ratio,
            ILLUSTRATION_ASPECT_RATIO_ENV,
            default="book_cover",
        )
        resolution = resolve_illustration_option(
            root,
            args.resolution,
            ILLUSTRATION_RESOLUTION_ENV,
            default="2k",
        )
        # illustration_tag_batch があれば後勝ち。無ければ character_tag_batch を下敷き。
        novel_mask = load_novel_mask_rules(
            novel,
            primary_key="illustration_tag_batch",
            fallback_key="character_tag_batch",
        )
        cli_replace = tuple(parse_cli_replace_tags(args.replace_tag))
        cli_omit: list[str] = []
        for raw in args.omit_tags or []:
            for part in str(raw).split(","):
                token = part.strip()
                if token:
                    cli_omit.append(token)
        cli_mask = MaskRuleSet(
            omit_tags=tuple(dict.fromkeys(cli_omit)),
            replace_pairs=cli_replace,
        )
        mask_rules = novel_mask.merge(cli_mask)
        negative_omit = tuple(dict.fromkeys([
            *load_novel_negative_omit(novel, primary_key="illustration_tag_batch", fallback_key="character_tag_batch"),
            *(part.strip() for raw in (args.omit_negative_tags or []) for part in raw.split(",") if part.strip()),
        ]))
        jobs = iter_illustration_jobs(
            novel,
            args.illustration_stem,
            cli_negative_prompt=args.negative_prompt,
            provider=provider,
            prompt_formatter=prompt_formatter,
            mask_rules=mask_rules,
            negative_omit=negative_omit,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    jobs = [
        job for job in jobs
        if (
            (args.min_page is None or int(job["page"]) >= args.min_page)
            and (args.max_page is None or int(job["page"]) <= args.max_page)
        )
    ]
    if not jobs:
        print("error: ジョブが0件です（illustrations/pages/*.yaml の panels/prompt_tags を確認）", file=sys.stderr)
        return 2

    provider_cli = root / "tools" / "image_provider_generate.py"
    if not provider_cli.is_file():
        print(f"error: {provider_cli} がありません", file=sys.stderr)
        return 2

    novelai_ref_fields: dict[str, Any] = {}
    novelai_ref_source = ""
    try:
        precise_fields = novelai_precise.batch_fields(args, novel, provider)
        if precise:
            novelai_ref = NovelaiReferenceResolution([], 1.0, 1.0, "Vibe off (precise)")
        else:
            novelai_ref = resolve_novelai_reference(
                list(args.novelai_reference_image_paths or []),
                root,
                novel_dir=novel,
                portion_id=args.novelai_portion_id,
                cli_strength=args.novelai_reference_strength,
                cli_information_extracted=args.novelai_reference_information_extracted,
            )
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if provider == "novelai":
        novelai_ref_fields = novelai_reference_job_fields(
            novelai_ref.paths,
            strength=novelai_ref.strength,
            information_extracted=novelai_ref.information_extracted,
            root=root,
        )
        novelai_ref_source = novelai_ref.source
    elif novelai_ref.paths:
        print(
            f"warning: NovelAI reference は provider={provider} では無視します",
            file=sys.stderr,
        )

    print(f"novel: {novel}")
    print("input: yaml")
    print(f"provider: {provider}")
    print(f"prompt_formatter: {prompt_formatter}")
    if model is not None:
        print(f"model: {model}")
    if getattr(args, "grok_image_quality", None) is not None:
        print(f"grok_image_quality: {args.grok_image_quality}")
    if aspect_ratio is not None:
        print(f"aspect_ratio: {aspect_ratio}")
    if resolution is not None and provider in _GROK_FAMILY:
        print(f"resolution: {resolution}")
    print_provider_param_notes(provider, aspect_ratio=aspect_ratio, resolution=resolution)
    if provider == "novelai" and not precise:
        ref_n = len(novelai_ref.paths)
        print(f"novelai_reference: {ref_n} file(s) (source={novelai_ref_source})")
        if ref_n:
            print(
                f"  strength_multiplier={novelai_ref.strength} "
                f"ie_multiplier={novelai_ref.information_extracted}"
            )
    if mask_rules != MaskRuleSet.empty():
        if mask_rules.replace_pairs:
            pairs = ", ".join(f"{src}→{dst}" for src, dst in mask_rules.replace_pairs)
            print(f"replace_tags: {pairs}")
        if mask_rules.omit_tags:
            print(f"omit_tags: {', '.join(mask_rules.omit_tags)}")
        conflicts = mask_rules.conflict_from_in_omit()
        if conflicts:
            print(
                "warning: replace の from が omit_tags にもあります "
                f"（{', '.join(conflicts)}）。replace 後に omit されます",
                file=sys.stderr,
            )
    if precise:
        try:
            novelai_precise.check_batch(root, precise_fields, len(jobs), args)
        except (ValueError, KeyError, OSError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        novelai_ref_fields = precise_fields
    print(f"jobs: {len(jobs)}")
    if negative_omit:
        print(f"omit_negative_tags: {', '.join(negative_omit)}")

    for job in jobs:
        code = run_provider_job(
            root,
            provider_cli,
            provider,
            job,
            aspect_ratio=aspect_ratio,
            model=model,
            resolution=resolution,
            novelai_ref_fields=novelai_ref_fields,
            dry_run=args.dry_run,
            precise_args=args,
            job_count=len(jobs),
            grok_image_quality=args.grok_image_quality,
        )
        if code != 0:
            return code
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
