from pathlib import Path
import base64
import hashlib
import json
import sys
import io
import contextlib
import subprocess
import zipfile

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import image_provider_generate as gen  # noqa: E402
import image_provider_novel_illustration_batch as ill  # noqa: E402
import image_provider_novel_manga_batch as manga  # noqa: E402
import image_provider_novel_tag_batch as tag  # noqa: E402
import novelai_precise as pr  # noqa: E402

CFG = gen.get_provider_cfg(
    gen.load_root_config(ROOT / "config/image_generation.json"), "novelai"
)


@pytest.fixture
def sample(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("unexpected environment, Vibe or network access")

    for module in (gen, manga, ill, tag):
        monkeypatch.setattr(module, "load_dotenv", forbidden)
    monkeypatch.setattr(gen.urllib.request, "urlopen", forbidden)
    monkeypatch.setattr(gen, "load_novelai_reference_images", forbidden)
    for module in (manga, ill):
        monkeypatch.setattr(module, "resolve_novelai_reference", forbidden)
    Image.new("RGB", (8, 16), "red").save(tmp_path / "a.png")
    items = [
        {"path": "a.png", "type": "character"},
        {"path": "a.png", "type": "outfit"},
    ]
    (tmp_path / "_meta.yaml").write_text(
        json.dumps(
            {
                "version": 1,
                "novelai": {
                    "portion_default": "missing",
                    "precise_reference_sets": {
                        "demo": items,
                        "standard_style": [{"path": "a.png", "type": "style"}],
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    return items


@pytest.mark.parametrize(
    "size,expected",
    [
        ((8, 16), pr.SIZES[0]),
        ((16, 8), pr.SIZES[1]),
        ((6, 6), pr.SIZES[2]),
        ((1, 4000), pr.SIZES[0]),
    ],
)
def test_fit(size, expected):
    canvas = pr.fit_reference(Image.new("RGB", size, "red"))
    assert canvas.size == expected
    assert canvas.getpixel((0, 0)) == ((255, 0, 0) if size == (6, 6) else (0, 0, 0))
    if size == (8, 16):
        assert canvas.getbbox() == (128, 0, 896, 1536)


def test_prepare(sample, tmp_path):
    items = sample + [
        {"path": "a.png", "type": "character_style", "strength": 5},
        {"path": "a.png", "type": "style", "strength": -1},
    ]
    merged = gen.merge_provider_defaults(
        "novelai", CFG, {"precise_references": items, "model": "v5-curated"}, tmp_path
    )
    assert merged["model"] == "nai-diffusion-5-curated"
    assert not merged.get("reference_image_multiple")
    rows = merged["precise_references"]
    assert [r["type"] for r in rows] == [r["type"] for r in items]
    assert (
        rows[0]["prefer_same_outfit"] is False and rows[2]["prefer_same_outfit"] is True
    )
    assert "prefer_same_outfit" not in rows[1]
    assert len({r["png_sha256"] for r in rows}) == 1
    assert "混ざ" in str(pr.preview(rows, merged["model"], 1))
    with pytest.raises(ValueError, match="dry-run"):
        gen.build_novelai_payload(merged, seed_for_request=1)


@pytest.mark.parametrize(
    "extra",
    [
        {"model": "v4-5-full"},
        {"action": "infill"},
        {"reference_image_paths": ["x"]},
        {"reference_image_multiple": ["SENSITIVE"]},
        {"director_reference_images": ["SENSITIVE"]},
        {"precise_references": []},
    ],
)
def test_reject(sample, tmp_path, extra):
    with pytest.raises(ValueError) as exc:
        gen.merge_provider_defaults(
            "novelai", CFG, {"precise_references": sample, **extra}, tmp_path
        )
    assert "SENSITIVE" not in str(exc.value)


@pytest.mark.parametrize(
    "change",
    [
        {"type": "unknown"},
        {"strength": 6},
        {"strength": float("nan")},
        {"strength": True},
        {"fidelity": 0},
        {"prefer_same_outfit": 1},
        {"path": "missing.png"},
        {"path": "a.naiv4vibebundle"},
        {"type": "outfit", "prefer_same_outfit": True},
    ],
)
def test_bad_item(sample, tmp_path, change):
    with pytest.raises(ValueError):
        pr.prepare(
            [{**sample[0], **change}], tmp_path, "nai-diffusion-5-full", "generate"
        )


def test_duplicate(sample, tmp_path):
    with pytest.raises(ValueError, match="重複"):
        pr.prepare(
            [sample[0], dict(sample[0], path="./a.png", strength=3)],
            tmp_path,
            "nai-diffusion-5-full",
            "generate",
        )


def test_opt_in_and_corrupt_file(sample, tmp_path):
    items = [dict(sample[0], prefer_same_outfit=True, strength=0)]
    rows = pr.prepare(items, tmp_path, "nai-diffusion-5-full", "generate")
    assert rows[0]["prefer_same_outfit"] and rows[0]["strength"] == 0
    with pytest.raises(ValueError, match="NovelAI"):
        gen.merge_provider_defaults(
            "forge", {}, {"precise_references": sample}, tmp_path
        )
    (tmp_path / "a.png").write_bytes(b"SENSITIVE")
    with pytest.raises(ValueError) as exc:
        pr.prepare(sample, tmp_path, "nai-diffusion-5-full", "generate")
    assert "SENSITIVE" not in str(exc.value)


def test_verified_v5_full_style_fields(sample, tmp_path):
    model = "nai-diffusion-5-full"
    refs = pr.prepare(
        [dict(sample[0], type="style", strength=1.0)], tmp_path, model, "generate"
    )
    fields = pr.v5_full_style_fields(model, refs)
    (encoded,) = fields.pop("director_reference_images")
    assert (
        hashlib.sha256(base64.b64decode(encoded)).hexdigest() == refs[0]["png_sha256"]
    )
    assert fields == {
        "director_reference_descriptions": [
            {"caption": {"base_caption": "style", "char_captions": []}}
        ],
        "director_reference_strength_values": [1.0],
        "director_reference_secondary_strength_values": [0.0],
        "director_reference_information_extracted": [1.0],
    }
    for invalid in (
        refs * 2,
        [dict(refs[0], type="character")],
        [dict(refs[0], strength=2)],
    ):
        with pytest.raises(ValueError):
            pr.v5_full_style_fields(model, invalid)
    with pytest.raises(ValueError):
        pr.v5_full_style_fields("nai-diffusion-5-curated", refs)
    (tmp_path / "a.png").write_bytes(b"changed")
    with pytest.raises(ValueError, match="変更"):
        pr.v5_full_style_fields(model, refs)


def test_single(sample, tmp_path, capsys):
    params = tmp_path / "params.json"
    for item in sample:
        item["path"] = str(tmp_path / "a.png")
    params.write_text(
        json.dumps(
            {
                "provider": "novelai",
                "prompt": "test",
                "output_dir": "out",
                "count": 2,
                "precise_references": sample,
            }
        ),
        encoding="utf-8",
    )
    args = ["--params", str(params)]
    assert gen.main(args) == 2
    assert gen.main(args + ["--dry-run"]) == 0
    raw = capsys.readouterr().out
    report = json.loads(raw)
    assert "iVBOR" not in raw and report["additional_anlas"] == 20
    assert report["model"] == "nai-diffusion-5-full"
    Image.new("RGB", (3, 4), "blue").save(tmp_path / "a.png")
    assert gen.main(args + ["--dry-run"]) == 0
    assert json.loads(capsys.readouterr().out)["plan_sha256"] != report["plan_sha256"]


@pytest.fixture
def batch_jobs(tmp_path, monkeypatch):
    job = dict(
        char_id="edith",
        prompt="test",
        negative_prompt="",
        output_dir=str(tmp_path),
        prefix="test",
        page=1,
        koma=1,
        prompt_formatter="tag_csv",
        negative_mode="native",
        neg_extra=[],
        tag_layers=tag.TagBatchLayers.empty(),
    )
    jobs = [job]
    monkeypatch.setattr(tag, "iter_tag_jobs", lambda *a, **kw: jobs)
    monkeypatch.setattr(ill, "iter_illustration_jobs", lambda *a, **kw: jobs)
    monkeypatch.setattr(manga, "iter_jobs_by_input", lambda *a, **kw: ("yaml", jobs))
    return jobs


@pytest.mark.parametrize("module", [tag, manga, ill])
def test_batch(module, sample, batch_jobs, tmp_path, capsys):
    args = [str(tmp_path), "--novelai-precise-reference-id", "demo"]
    assert module.main(args) == 2
    args.append("--dry-run")
    assert module.main(args + ["--novelai-portion-id", "other"]) == 2
    assert module.main(args + ["--novelai-portion-id", "none"]) == 0
    raw = capsys.readouterr().out
    report = json.JSONDecoder().raw_decode(raw[raw.index('{\n  "model"') :])[0]
    assert report["additional_anlas"] == 10
    assert report["precise_references"] == pr.prepare(
        sample, tmp_path, "nai-diffusion-5-full", "generate"
    )


@pytest.fixture
def transport(monkeypatch):
    posts = []
    balances = iter((8, 3))

    def get(url, *args, **kwargs):
        assert url == pr.BALANCE_URL
        return (
            200,
            json.dumps(
                {
                    "trainingStepsLeft": {
                        "fixedTrainingStepsLeft": next(balances),
                        "purchasedTrainingSteps": 1,
                    }
                }
            ).encode(),
            {},
        )

    def post(url, payload, *args, **kwargs):
        assert url == pr.IMAGE_URL
        params = payload["parameters"]
        posts.append(params)
        data, archive = io.BytesIO(), io.BytesIO()
        Image.new("RGB", (params["width"], params["height"]), "blue").save(
            data, format="PNG"
        )
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("test.png", data.getvalue())
        return 200, archive.getvalue(), {}

    monkeypatch.setattr(gen, "load_dotenv", lambda path: {})
    monkeypatch.setattr(gen, "resolve_env_value", lambda *a: "mock-only")
    monkeypatch.setattr(gen, "http_get_bytes", get)
    monkeypatch.setattr(gen, "http_post_json", post)
    return posts


@pytest.fixture
def local_child(monkeypatch):
    def child(cmd, **kwargs):
        assert cmd[1].endswith("image_provider_generate.py")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = gen.main(cmd[2:])
        return subprocess.CompletedProcess(cmd, code, out.getvalue(), err.getvalue())

    monkeypatch.setattr(subprocess, "run", child)


@pytest.mark.parametrize("module", [tag, ill, manga])
def test_style_approval(
    module, sample, batch_jobs, tmp_path, local_child, capsys, transport
):
    args = [
        str(tmp_path),
        "--novelai-precise-reference-id",
        "standard_style",
        "--seed",
        "164102",
        "--measure-anlas",
    ]
    assert module.main(args + ["--dry-run"]) == 0
    raw = capsys.readouterr().out
    plan = json.JSONDecoder().raw_decode(raw[raw.index('{\n  "model"') :])[0]
    assert plan["sendable"] and plan["steps"] == 24 and not transport
    approved = args + ["--approve-sha256", plan["plan_sha256"]]
    batch_jobs.append(dict(batch_jobs[0], prefix="second"))
    assert module.main(approved) == 2
    batch_jobs.pop()
    batch_jobs[0]["prompt"] = "changed"
    assert module.main(approved) == 2 and not transport
    batch_jobs[0]["prompt"] = "test"
    assert module.main(approved) == 0
    result = capsys.readouterr().out
    assert '"anlas_delta": 5' in result
    assert module.main(approved) != 0
    assert len(transport) == 1 and not transport[0]["reference_image_multiple"]
    assert transport[0]["director_reference_strength_values"] == [1.0]
    assert transport[0]["seed"] == 164102
    metadata = next(tmp_path.glob("test_*.json")).read_text(encoding="utf-8")
    assert "director_reference_images" not in metadata
    assert "director_reference_descriptions" in metadata
    assert (
        "iVBOR" not in metadata + raw + result
        and "mock-only" not in metadata + raw + result
    )
    with Image.open(next(tmp_path.glob("test_*.png"))) as image:
        image.verify()


def test_style_failed_request_is_not_repeated(
    sample, transport, tmp_path, monkeypatch, capsys
):
    params = tmp_path / "config.json"
    params.write_text(
        json.dumps(
            dict(
                provider="novelai",
                prompt="test",
                output_dir=str(tmp_path),
                precise_references=[dict(path=str(tmp_path / "a.png"), type="style")],
            )
        ),
        encoding="utf-8",
    )
    args = ["--params", str(params)]
    assert gen.main(args + ["--dry-run"]) == 0
    approval = json.loads(capsys.readouterr().out)["plan_sha256"]

    def fail(*a, **kw):
        transport.append(1)
        raise RuntimeError("SENSITIVE")

    monkeypatch.setattr(gen, "http_post_json", fail)
    approved = args + ["--approve-sha256", approval]
    assert gen.main(approved + ["--measure-anlas"]) == 2
    assert not transport
    assert gen.main(approved) == 5
    assert gen.main(approved) == 2
    assert transport == [1]
    assert "SENSITIVE" not in capsys.readouterr().err
    assert gen.main(args + ["--dry-run"]) == 0
    assert not json.loads(capsys.readouterr().out)["sendable"]


def test_balance_failure_before_and_after(
    sample, transport, tmp_path, monkeypatch, capsys
):
    config = tmp_path / "single.json"
    config.write_text(
        json.dumps(
            {
                "provider": "novelai",
                "output_dir": str(tmp_path),
                "prompt": "garden",
                "precise_references": [
                    {"path": str(tmp_path / "a.png"), "type": "style"}
                ],
            }
        ),
        encoding="utf-8",
    )
    args = ["--params", str(config), "--measure-anlas", "--json"]
    assert gen.main(args + ["--dry-run"]) == 0
    report = json.loads(capsys.readouterr().out)
    approved = args + ["--approve-sha256", report["plan_sha256"]]
    replies = iter(
        [
            {},
            {
                "trainingStepsLeft": {
                    "fixedTrainingStepsLeft": 5,
                    "purchasedTrainingSteps": 0,
                }
            },
            {},
        ]
    )
    monkeypatch.setattr(
        gen,
        "http_get_bytes",
        lambda *a, **kw: (200, json.dumps(next(replies)).encode(), {}),
    )
    assert gen.main(approved) == 2 and not transport
    assert gen.main(approved) == 0 and len(transport) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["anlas_delta"] is None and Path(result["saved"][0]["png"]).is_file()


def preview_plan(module, args, capsys):
    assert module.main(args + ["--dry-run"]) == 0
    raw = capsys.readouterr().out
    return json.JSONDecoder().raw_decode(raw[raw.index('{\n  "model"') :])[0]


@pytest.mark.parametrize("module", [tag, ill, manga])
def test_multi_plan(
    module, sample, batch_jobs, local_child, tmp_path, monkeypatch, capsys, transport
):
    batch_jobs.append(
        dict(batch_jobs[0], prefix="other", char_id="other", prompt="second", koma=2)
    )
    args = [
        str(tmp_path),
        "--novelai-precise-reference-id",
        "standard_style",
        "--seed",
        "31",
        "--count",
        "2",
    ]
    report = preview_plan(module, args, capsys)
    assert report["count"] == 4 and report["additional_anlas"] == 20
    assert [r["seed"] for r in report["items"]] == [31, 32, 31, 32]
    approved = args + ["--approve-sha256", report["plan_sha256"]]
    batch_jobs[-1]["prompt"] = "changed"
    assert module.main(approved + ["--item", "1"]) == 2 and not transport
    batch_jobs[-1]["prompt"] = "second"
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda: "")
    assert module.main(approved) == 0
    assert [p["seed"] for p in transport] == [31, 32, 31, 32]
    assert all(
        p["n_samples"] == 1 and not p["reference_image_multiple"] for p in transport
    )
    assert module.main(approved + ["--item", "3"]) == 2 and len(transport) == 4
    assert len(list(tmp_path.glob("test_*.png"))) == 2
    assert len(list(tmp_path.glob("other_*.png"))) == 2


def test_resume_single_prompt(sample, tmp_path, capsys, transport, monkeypatch):
    params = tmp_path / "params.json"
    params.write_text(
        json.dumps(
            dict(
                provider="novelai",
                prompt="test",
                output_dir=str(tmp_path),
                count=3,
                precise_references=[dict(path=str(tmp_path / "a.png"), type="style")],
            )
        ),
        encoding="utf-8",
    )
    args = ["--params", str(params)]
    plan = preview_plan(gen, args, capsys)
    approved = args + ["--approve-sha256", plan["plan_sha256"]]
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    assert gen.main(approved) == 2 and not transport
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda: "q")
    assert gen.main(approved) == 2 and len(transport) == 1
    assert gen.main(approved + ["--item", "1"]) == 2
    assert gen.main(approved + ["--item", "4"]) == 2
    assert gen.main(approved + ["--item", "2"]) == 0
    assert [p["seed"] for p in transport] == [r["seed"] for r in plan["items"][:2]]


@pytest.mark.parametrize("module", [ill, manga])
def test_page_range_and_total(module, sample, tmp_path, batch_jobs, capsys):
    batch_jobs.append(dict(batch_jobs[0], prefix="page2", page=2))
    args = [str(tmp_path), "--novelai-precise-reference-id", "standard_style"]
    assert module.main(args + ["--dry-run"]) == 2
    args += ["--min-page", "1", "--max-page", "2", "--count"]
    assert module.main(args + ["6", "--dry-run"]) == 2
    assert preview_plan(module, args + ["5"], capsys)["count"] == 10


def test_paid_failure_stops_remaining_images(
    sample, tmp_path, batch_jobs, local_child, transport, capsys, monkeypatch
):
    args = [
        str(tmp_path),
        "--novelai-precise-reference-id",
        "standard_style",
        "--count",
        "3",
    ]
    report = preview_plan(tag, args, capsys)
    approved = args + ["--approve-sha256", report["plan_sha256"]]
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda: "")
    post = gen.http_post_json
    calls = []

    def fail_second(*args, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise TimeoutError("private")
        return post(*args, **kwargs)

    monkeypatch.setattr(gen, "http_post_json", fail_second)
    assert tag.main(approved) == 5
    assert "private" not in capsys.readouterr().err
    assert tag.main(approved + ["--item", "2"]) == 2
    assert len(calls) == 2
    assert len(transport) == 1
