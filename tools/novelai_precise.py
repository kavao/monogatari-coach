"""NovelAI V5 reference validation, offline previews and ordered generation plans."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageOps

MAX_IMAGES = 10
SIZES = ((1024, 1536), (1536, 1024), (1472, 1472))
OUTFIT_DEFAULTS = {"character": False, "character_style": True}
BLOCKED = "送信は V5 Full・絵柄1参照・強度1.0のみ。--dry-run 後に --approve-sha256 が必要です。"
IMAGE_URL = "https://image.novelai.net/ai/generate-image"
BALANCE_URL = "https://image.novelai.net/user/subscription"


def fit_reference(image: Image.Image) -> Image.Image:
    image = ImageOps.exif_transpose(image)
    ratio = image.width / image.height
    w, h = min(SIZES, key=lambda s: abs(math.log(ratio * s[1] / s[0])))
    scale = min(w / image.width, h / image.height)
    size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    fitted = image.convert("RGBA").resize(size, Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (w, h), "black")
    canvas.paste(fitted, ((w - fitted.width) // 2, (h - fitted.height) // 2), fitted)
    return canvas


def image_record(path: Path) -> dict:
    if path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise ValueError("精密参照には PNG / JPEG / WebP を指定してください")
    try:
        data = path.read_bytes()
        with Image.open(io.BytesIO(data), formats=("PNG", "JPEG", "WEBP")) as source:
            canvas = fit_reference(source)
        buf = io.BytesIO()
        canvas.save(buf, format="PNG")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise ValueError("精密参照画像が見つからないか、読み込めません") from None
    return {
        "path": path.as_posix(),
        "size": list(canvas.size),
        "sha256": hashlib.sha256(data).hexdigest(),
        "png_sha256": hashlib.sha256(buf.getvalue()).hexdigest(),
    }


def prepare(items: list, root: Path, model: str, action: str) -> list[dict]:
    if (
        model not in ("nai-diffusion-5-full", "nai-diffusion-5-curated")
        or action != "generate"
    ):
        raise ValueError("精密参照は NovelAI V5 Full / Curated の generate 専用です")
    if not isinstance(items, list) or not items:
        raise ValueError("precise_references は空でない配列にしてください")
    records, images, seen = [], {}, set()
    for item in items:
        if not isinstance(item, dict) or item.keys() - {
            "path",
            "type",
            "strength",
            "prefer_same_outfit",
        }:
            raise ValueError("精密参照の項目が不正です。Fidelity は指定できません")
        kind = item.get("type")
        if kind not in ("character", "character_style", "style", "outfit"):
            raise ValueError("精密参照の type が不正です")
        strength = item.get("strength", 1.0)
        if (
            type(strength) not in (int, float)
            or strength > 5
            or (isinstance(strength, float) and not math.isfinite(strength))
        ):
            raise ValueError("精密参照の強度は 5 以下の有限数です")
        raw = item.get("path")
        if not isinstance(raw, str) or not raw.strip():
            raise ValueError("精密参照の画像 path が必要です")
        try:
            path = (root / raw).resolve()
        except (OSError, ValueError, RuntimeError):
            raise ValueError("精密参照の画像 path が不正です") from None
        if (path, kind) in seen:
            raise ValueError("精密参照の同一 path・type が重複しています")
        seen.add((path, kind))
        if path not in images:
            images[path] = image_record(path)
        record = dict(
            images[path],
            type=kind,
            strength=strength,
            provisional="strength" not in item,
        )
        if kind in OUTFIT_DEFAULTS:
            flag = item.get("prefer_same_outfit", OUTFIT_DEFAULTS[kind])
            if type(flag) is not bool:
                raise ValueError("prefer_same_outfit は真偽値です")
            record["prefer_same_outfit"] = flag
        elif "prefer_same_outfit" in item:
            raise ValueError("衣装優先はキャラ・キャラ＋絵柄のみです")
        records.append(record)
    return records


def v5_full_style_fields(model: str, records: list[dict]) -> dict:
    """Build only the single style request verified on 2026-12-14. Never log the result."""
    if model != "nai-diffusion-5-full" or len(records) != 1:
        raise ValueError("検証済みの条件は V5 Full の絵柄参照1枚です")
    ref = records[0]
    if ref["type"] != "style" or ref["strength"] != 1.0:
        raise ValueError("検証済みの条件は style 強度1.0 です")
    data = Path(ref["path"]).read_bytes()
    if hashlib.sha256(data).hexdigest() != ref["sha256"]:
        raise ValueError("参照画像が変更されました")
    png = io.BytesIO()
    with Image.open(io.BytesIO(data)) as source:
        fit_reference(source).save(png, format="PNG")
    if hashlib.sha256(png.getvalue()).hexdigest() != ref["png_sha256"]:
        raise ValueError("整形結果が変更されました")
    return {
        "director_reference_images": [base64.b64encode(png.getvalue()).decode("ascii")],
        "director_reference_descriptions": [
            {"caption": {"base_caption": "style", "char_captions": []}}
        ],
        "director_reference_strength_values": [1.0],
        "director_reference_secondary_strength_values": [0.0],
        "director_reference_information_extracted": [1.0],
    }


def supported(records: list[dict], model: str, count: int) -> bool:
    return (
        model == "nai-diffusion-5-full"
        and count == 1
        and len(records) == 1
        and records[0]["type"] == "style"
        and records[0]["strength"] == 1.0
    )


def preview(records: list[dict], model: str, count: int) -> dict:
    notes = ["ポーションなし。基本生成料は別途。"]
    if not supported(records, model, count):
        notes.append(BLOCKED)
    if any(r["provisional"] for r in records):
        notes.append("省略した強度は 1.0（中央）")
    if any(r["strength"] < 0 for r in records):
        notes.append("負の強度の下限は実機で未確認")
    if sum(r["type"] in OUTFIT_DEFAULTS for r in records) > 1:
        notes.append(
            "複数のキャラ参照は特徴が混ざります。人物別の割り当てはできません。"
        )
    return {
        "model": model,
        "precise_references": records,
        "count": count,
        "additional_anlas": 5 * len(records) * count,
        "sendable": supported(records, model, count),
        "notes": notes,
    }


def add_approval_options(parser):
    parser.add_argument(
        "--item", type=int, help="承認済みの計画から1枚だけ生成する番号（1始まり）"
    )
    parser.add_argument(
        "--approve-sha256", help="承認済みの精密参照 dry-run の plan_sha256"
    )
    parser.add_argument(
        "--measure-anlas", action="store_true", help="精密参照の生成前後に残高差を測定"
    )


def approval_args(approval, measure):
    return (["--approve-sha256", approval] if approval else []) + (
        ["--measure-anlas"] if measure else []
    )


def parse_batch_args(parser, argv, *, has_seed=False):
    add_approval_options(parser)
    parser.add_argument(
        "--count", type=int, help="精密参照で各プロンプトから生成する枚数"
    )
    if not has_seed:
        parser.add_argument("--seed", type=int, help="精密参照用の生成 seed")
    parser.add_argument(
        "--novelai-precise-reference-id",
        help="_meta.yaml の精密参照セット",
    )
    args = parser.parse_args(argv)
    if args.novelai_precise_reference_id is not None:
        args.provider = args.provider or "novelai"
        if args.count is None:
            args.count = 1
    elif (
        args.approve_sha256 is not None
        or args.measure_anlas
        or args.count is not None
        or args.item is not None
        or (not has_seed and args.seed is not None)
    ):
        parser.error("精密参照セットを指定してください")
    return args


def batch_fields(args, novel: Path, provider: str) -> dict:
    from novel_meta_yaml import is_disabled_novelai_portion_id, resolve_precise_set

    key = args.novelai_precise_reference_id
    if key is None:
        return {}
    if not args.dry_run and not args.approve_sha256:
        raise ValueError(BLOCKED)
    if provider != "novelai":
        raise ValueError("精密参照は --provider novelai 専用です")
    if (
        (
            args.novelai_portion_id is not None
            and not is_disabled_novelai_portion_id(args.novelai_portion_id)
        )
        or getattr(args, "novelai_reference_image_paths", None)
        or args.novelai_reference_strength is not None
        or args.novelai_reference_information_extracted is not None
    ):
        raise ValueError("精密参照とポーションの指定は併用できません")
    return {
        "precise_references": resolve_precise_set(novel, key),
        "model": getattr(args, "model", None) or "v5-full",
        "seed": args.seed,
    }


def validate_scope(jobs, args):
    if args.novelai_precise_reference_id is None:
        return
    if args.count < 1 or not 1 <= len(jobs) * args.count <= MAX_IMAGES:
        raise ValueError(f"合計枚数は1～{MAX_IMAGES}枚に分けてください")
    if hasattr(args, "min_page") and (args.min_page is None or args.max_page is None):
        if len({job["page"] for job in jobs}) > 1:
            raise ValueError(
                "複数ページは --min-page と --max-page で範囲を指定してください"
            )


def plan_images(root, inputs, copies, args):
    """Validate every final request before dispatch. Keep image bytes out of the plan."""
    from image_provider_generate import precise_plan

    if copies < 1 or not 1 <= len(inputs) * copies <= MAX_IMAGES:
        raise ValueError(f"合計枚数は1～{MAX_IMAGES}枚に分けてください")
    entries = []
    reports = []
    for index, merged in enumerate(inputs):
        single = dict(merged, count=1)
        for offset in range(copies):
            if offset:
                single = dict(single, seed=(reports[-1]["seed"] + 1) % 2**32)
            report, _ = precise_plan(single, root, args.measure_anlas)
            reports.append(report)
            entries.append((index, single, report["plan_sha256"]))
    hashes = [r["plan_sha256"] for r in reports]
    if len(set(hashes)) != len(hashes):
        raise ValueError(
            "同一の出力条件が重複しています。候補枚数は count で指定してください"
        )
    summary = reports[0]
    if len(reports) > 1:
        for number, report in enumerate(reports, 1):
            report["item"] = number
        summary = {
            "model": reports[0]["model"],
            "count": len(reports),
            "additional_anlas": sum(r["additional_anlas"] for r in reports),
            "sendable": all(r["sendable"] for r in reports),
            "plan_sha256": hashlib.sha256(json.dumps(hashes).encode()).hexdigest(),
            "items": reports,
        }
    if args.item is not None:
        if args.dry_run or not 1 <= args.item <= len(entries):
            raise ValueError("--item は承認済みの計画内の番号を指定してください")
        entries = [entries[args.item - 1]]
        sendable = reports[args.item - 1]["sendable"]
    else:
        sendable = summary["sendable"]
    if args.dry_run:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    elif not sendable or args.approve_sha256 != summary["plan_sha256"]:
        raise ValueError(
            "承認条件の不一致、未対応または試行済みです。再度 --dry-run を行ってください。"
        )
    return entries


def confirm_next(index, total, prefix):
    """The approved command starts image one. Subsequent sends require a human action."""
    if total > 1 and index == 0 and not sys.stdin.isatty():
        print("非対話実行では --item で生成する1枚を選んでください", file=sys.stderr)
        return False
    if index == 0:
        return True
    print(
        f"{index + 1}/{total} {prefix} を生成するには Enter、終了は q", file=sys.stderr
    )
    try:
        return input().strip() == ""
    except (EOFError, OSError):
        return False


def batch_plan(root, prepared, args):
    """Rows are (payload, job context). Only precise jobs need a per-image approval."""
    if args.novelai_precise_reference_id is None:
        return [(payload, context, None) for payload, context in prepared]
    from image_provider_generate import (
        get_provider_cfg,
        load_root_config,
        merge_provider_defaults,
    )

    cfg = get_provider_cfg(
        load_root_config(root / "config/image_generation.json"), "novelai"
    )
    inputs = [
        merge_provider_defaults("novelai", cfg, payload, root=root)
        for payload, _ in prepared
    ]
    entries = plan_images(root, inputs, args.count, args)
    return [
        (dict(prepared[i][0], seed=single["seed"]), prepared[i][1], approval)
        for i, single, approval in entries
    ]
