from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import character_preview as cp  # noqa: E402
from image_provider_generate import resolve_effective_model  # noqa: E402
from inspection_bootstrap import create_initial_config, initial_config_text  # noqa: E402
from work_paths import new_only_location  # noqa: E402


def _config(*rows: str) -> str:
    body = "\n".join(rows)
    return (
        "# config.md\n\n"
        "## 基本情報\n\n"
        "| 項目 | 内容 |\n"
        "|------|------|\n"
        f"{body}\n\n"
        "## キーワード\n"
    )


def test_missing_rows_are_implicit_off() -> None:
    settings = cp.parse_character_preview(_config("| novel_ID | 001 |"))
    assert settings.mode == "OFF"
    assert settings.scope == "MAIN"
    assert settings.explicit == frozenset()
    assert settings.source == "implicit:no-row"
    assert not settings.enabled


def test_missing_config_is_implicit_off(tmp_path: Path) -> None:
    settings = cp.load_character_preview(tmp_path / "config.md")
    assert settings.mode == "OFF"
    assert settings.source == "implicit:missing-config"


def test_image_main_and_omitted_scope() -> None:
    settings = cp.parse_character_preview(_config("| CHARACTER_PREVIEW | IMAGE |"))
    assert settings.mode == "IMAGE"
    assert settings.scope == "MAIN"
    assert settings.explicit == frozenset({"CHARACTER_PREVIEW"})


def test_tag_all() -> None:
    settings = cp.parse_character_preview(
        _config("| CHARACTER_PREVIEW | TAG |", "| CHARACTER_PREVIEW_SCOPE | ALL |")
    )
    assert settings.mode == "TAG"
    assert settings.scope == "ALL"
    assert settings.explicit == frozenset({"CHARACTER_PREVIEW", "CHARACTER_PREVIEW_SCOPE"})


@pytest.mark.parametrize(
    "rows",
    [
        "| CHARACTER_PREVIEW | Yes |",
        "| CHARACTER_PREVIEW | image |",
        "| CHARACTER_PREVIEW | ON |",
        "| CHARACTER_PREVIEW | IMAGE | extra |",
        "| character_preview | IMAGE |",
        "| CHARACTER_PREVIEW | IMAGE |\n| CHARACTER_PREVIEW | TAG |",
        "| CHARACTER_PREVIEW_SCOPE | MAIN |",
        "| CHARACTER_PREVIEW | OFF |\n| CHARACTER_PREVIEW_SCOPE | MAIN |",
        "| CHARACTER_PREVIEW | IMAGE |\n| CHARACTER_PREVIEW_SCOPE | everyone |",
    ],
)
def test_unknown_duplicate_and_scope_only_are_errors(rows: str) -> None:
    with pytest.raises(cp.CharacterPreviewError):
        cp.parse_character_preview(_config(rows))


def test_config_rows_rejects_off_with_scope() -> None:
    with pytest.raises(cp.CharacterPreviewError):
        cp.config_rows(mode="OFF", scope="MAIN")


def test_load_character_preview_bom_and_directory(tmp_path: Path) -> None:
    bom_config = tmp_path / "config.md"
    bom_config.write_bytes(
        ("\ufeff" + _config("| CHARACTER_PREVIEW | IMAGE |")).encode("utf-8")
    )
    settings = cp.load_character_preview(bom_config)
    assert settings.mode == "IMAGE"
    assert settings.scope == "MAIN"

    bad_dir = tmp_path / "dir_config.md"
    bad_dir.mkdir()
    with pytest.raises(cp.CharacterPreviewError, match="ファイルではありません"):
        cp.load_character_preview(bad_dir)


def test_new_config_unanswered_writes_off_without_scope() -> None:
    text = initial_config_text(12, "銭湯")
    assert "| CHARACTER_PREVIEW | OFF |" in text
    assert "CHARACTER_PREVIEW_SCOPE" not in text
    assert "CHARACTER_PREVIEW=未応答・既定 OFF" in text
    settings = cp.parse_character_preview(text)
    assert settings.mode == "OFF"


def test_new_config_image_writes_scope(tmp_path: Path) -> None:
    work = tmp_path / "013_絵"
    path, status = create_initial_config(
        work, 13, "絵", character_preview="IMAGE", character_preview_scope="ALL"
    )
    assert status.startswith("created")
    text = path.read_text(encoding="utf-8")
    assert "| CHARACTER_PREVIEW | IMAGE |" in text
    assert "| CHARACTER_PREVIEW_SCOPE | ALL |" in text
    assert "CHARACTER_PREVIEW=ユーザー明示 IMAGE" in text


def test_list_profiled_names(tmp_path: Path) -> None:
    path = tmp_path / "character.md"
    path.write_text(
        "# 登場人物\n\n"
        "### 佐藤健一（30歳・店主）\n\n- **役割**: 店主\n\n"
        "### 柚葉\n\n- **役割**: 妖精\n\n"
        "## 集団\n\n### 常連客（まとめて）\n",
        encoding="utf-8",
    )
    assert cp.list_profiled_names(path) == ["佐藤健一", "柚葉", "常連客"]


def test_pending_missing_record_starts_from_config(tmp_path: Path) -> None:
    work = tmp_path / "012_銭湯"
    work.mkdir()
    (work / "config.md").write_text(
        _config("| CHARACTER_PREVIEW | IMAGE |", "| CHARACTER_PREVIEW_SCOPE | MAIN |"),
        encoding="utf-8",
    )
    item, error = cp.pending_work_item(work)
    assert error is None
    assert item is not None
    assert item["status"] == "not_started"
    assert item["source"] == "config.md"


def test_pending_off_and_implicit_are_empty(tmp_path: Path) -> None:
    work = tmp_path / "001_静"
    work.mkdir()
    (work / "config.md").write_text(_config("| novel_ID | 001 |"), encoding="utf-8")
    item, error = cp.pending_work_item(work)
    assert error is None
    assert item is None


@pytest.mark.parametrize("status", ["complete", "skipped"])
def test_pending_terminal_image(tmp_path: Path, status: str) -> None:
    work = tmp_path / "012_完了"
    work.mkdir()
    (work / "config.md").write_text(_config("| CHARACTER_PREVIEW | IMAGE |"), encoding="utf-8")
    cp.save_state(work, {"mode": "IMAGE", "scope": "MAIN", "status": status, "subjects": []})
    item, error = cp.pending_work_item(work)
    assert error is None
    assert item is None


def test_pending_tag_ready_is_terminal(tmp_path: Path) -> None:
    work = tmp_path / "012_タグ"
    work.mkdir()
    (work / "config.md").write_text(_config("| CHARACTER_PREVIEW | TAG |"), encoding="utf-8")
    cp.save_state(work, {"mode": "TAG", "scope": "MAIN", "status": "tags_ready", "subjects": []})
    item, error = cp.pending_work_item(work)
    assert error is None
    assert item is None


def test_unreadable_state_is_error_not_not_started(tmp_path: Path) -> None:
    work = tmp_path / "012_壊"
    work.mkdir()
    (work / "config.md").write_text(_config("| CHARACTER_PREVIEW | IMAGE |"), encoding="utf-8")
    path = new_only_location(work, "character_preview")
    path.mkdir(parents=True)
    (path / "state.json").write_bytes(b"\xff\xfe not json")
    item, error = cp.pending_work_item(work)
    assert item is None
    assert error and "読めません" in error


def test_classify_success_one_new(tmp_path: Path) -> None:
    out = tmp_path / "tag" / "yuzuha"
    out.mkdir(parents=True)
    prefix = "yuzuha_001_normal"
    before = {}
    image = out / f"{prefix}_20261221_01.png"
    image.write_bytes(b"png-one")
    after = cp.snapshot_prefix(out, prefix)
    result = cp.classify_generation(before=before, after=after, exit_code=0, prefix=prefix)
    assert result["result"] == "success"
    assert result["stop_rest"] is False
    assert result["attributable"] == [image.name]


def test_classify_existing_only_is_needs_review(tmp_path: Path) -> None:
    out = tmp_path / "tag" / "yuzuha"
    out.mkdir(parents=True)
    prefix = "yuzuha_001_normal"
    image = out / f"{prefix}_old.png"
    image.write_bytes(b"old")
    snap = cp.snapshot_prefix(out, prefix)
    result = cp.classify_generation(before=snap, after=snap, exit_code=0, prefix=prefix)
    assert result["result"] == "needs_review"
    assert "既存" in result["detail"] or "特定できない" in result["detail"]


def test_classify_multiple_is_needs_review() -> None:
    result = cp.classify_generation(
        before={},
        after={"a_001_1.png": "aa", "a_001_2.png": "bb"},
        exit_code=0,
        prefix="a_001",
    )
    assert result["result"] == "needs_review"
    assert result["stop_rest"] is False


def test_classify_individual_fail_continues() -> None:
    result = cp.classify_generation(
        before={}, after={}, exit_code=4, prefix="a_001", stderr_text="HTTP 500"
    )
    assert result["result"] == "failed"
    assert result["stop_rest"] is False


@pytest.mark.parametrize(
    ("code", "stderr", "reason"),
    [
        (2, "", "auth_or_health"),
        (3, "", "health"),
        (4, "HTTP 401 unauthorized", "http_auth_or_rate"),
        (5, "billing quota exceeded", "billing"),
        (9, "", "unknown"),
    ],
)
def test_classify_common_failures_stop_rest(code: int, stderr: str, reason: str) -> None:
    result = cp.classify_generation(
        before={}, after={}, exit_code=code, prefix="a_001", stderr_text=stderr
    )
    assert result["stop_rest"] is True
    assert result["stop_reason"] == reason


def test_resolve_effective_model_uses_aliases() -> None:
    cfg = {"default_model": "v5", "model_aliases": {"v5": "nai-diffusion-5-full"}}
    assert resolve_effective_model("novelai", cfg, {}) == "nai-diffusion-5-full"
    assert (
        resolve_effective_model("novelai", cfg, {"model": "v5"}, merged={"model": "nai-diffusion-5-full"})
        == "nai-diffusion-5-full"
    )


def test_resolve_effective_model_unknown_is_none() -> None:
    assert resolve_effective_model("forge", {}, {}) is None


def test_state_dir_is_new_only(tmp_path: Path) -> None:
    work = tmp_path / "012"
    assert new_only_location(work, "character_preview") == work / "_work" / "character_preview"


def test_cli_load_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    work = tmp_path / "012_銭湯"
    work.mkdir()
    (work / "config.md").write_text(_config("| CHARACTER_PREVIEW | TAG |"), encoding="utf-8")
    (work / "character.md").write_text("### 柚葉\n", encoding="utf-8")
    assert cp.main(["load", str(work)]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["mode"] == "TAG"
    assert data["profiled_names"] == ["柚葉"]
    assert data["state"] is None


def test_list_profiled_names_standard_and_field_subheadings(tmp_path: Path) -> None:
    path = tmp_path / "character.md"
    path.write_text(
        "# 登場人物\n\n"
        "## 中瀬 茜（なかせ あかね）\n\n"
        "### 基本情報\n- **年齢**: 24歳\n\n"
        "### 外見\n- **髪**: 黒髪\n\n"
        "## 三島 義雄（みしま よしお）\n\n"
        "- **役割**: 隣人\n\n"
        "## 相関図\n\n- 茜 → 義雄\n\n"
        "## 備考\n\n- メモ\n",
        encoding="utf-8",
    )
    assert cp.list_profiled_names(path) == ["中瀬 茜", "三島 義雄"]


def test_save_state_rejects_invalid_status(tmp_path: Path) -> None:
    work = tmp_path / "012_検証"
    work.mkdir()
    with pytest.raises(cp.CharacterPreviewError, match="status"):
        cp.save_state(work, {"mode": "IMAGE", "scope": "MAIN", "status": "bogus", "subjects": []})


def test_pending_with_existing_draft_and_no_state_is_empty(tmp_path: Path) -> None:
    work = tmp_path / "012a_枝"
    (work / "_novel_text").mkdir(parents=True)
    (work / "config.md").write_text(_config("| CHARACTER_PREVIEW | IMAGE |"), encoding="utf-8")
    (work / "_novel_text" / "novel_text_00.md").write_text("# プロローグ\n本文。\n", encoding="utf-8")
    item, error = cp.pending_work_item(work)
    assert error is None
    assert item is None


def test_classify_billing_typo_fixed_and_exit0_ignores_stderr_numbers() -> None:
    billing = cp.classify_generation(
        before={},
        after={},
        exit_code=5,
        prefix="a_001",
        stderr_text="Error: insufficient funds in account",
    )
    assert billing["stop_rest"] is True
    assert billing["stop_reason"] == "billing"

    ok = cp.classify_generation(
        before={},
        after={"a_001_1.png": "hash1"},
        exit_code=0,
        prefix="a_001",
        stderr_text="info: request_id=401 finished",
    )
    assert ok["result"] == "success"
    assert ok["stop_rest"] is False
    assert ok["stop_reason"] is None


# --- §5 受け入れ基準（全11シナリオ） ---


def _write_tag_yaml(char_dir: Path, char_id: str, variants: list[tuple[str, str]]) -> Path:
    lines = [
        f"character_id: {char_id}",
        "prompt_variants:",
        "  - variant_id: 000_base",
        "    danbooru_tags: [1girl, black hair, brown eyes]",
    ]
    for vid, tag in variants:
        lines.extend([
            f"  - variant_id: {vid}",
            f"    danbooru_tags: [1girl, black hair, {tag}]",
        ])
    lines.extend([
        "  - variant_id: 100_intro",
        "    danbooru_tags: [1girl, waving]",
        "  - variant_id: 101_turnaround",
        "    danbooru_tags: [1girl, multiple views]",
        "  - variant_id: 102_signature_pose",
        "    danbooru_tags: [1girl, dynamic pose]",
    ])
    path = char_dir / f"{char_id}.yaml"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _stub_no_external(monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace
    import image_provider_novel_manga_batch as manga

    monkeypatch.setattr(
        manga,
        "resolve_novelai_reference",
        lambda *a, **kw: SimpleNamespace(
            paths=[], source="none", strength=0.5, information_extracted=0.5
        ),
    )


def test_acceptance_01_off_or_no_row_skips_preview(tmp_path: Path) -> None:
    import novel_pending_work as npw

    for name, body in (
        ("001_オフ", _config("| CHARACTER_PREVIEW | OFF |")),
        ("002_既存", _config("| novel_ID | 002 |")),
    ):
        work = tmp_path / name
        work.mkdir()
        (work / "config.md").write_text(body, encoding="utf-8")
        report = npw.collect(work)
        assert report.work_items == []
        assert report.errors == []


def test_acceptance_02_tag_mode_terminates_at_tags_ready(tmp_path: Path) -> None:
    import novel_pending_work as npw

    work = tmp_path / "010_タグのみ"
    work.mkdir()
    (work / "config.md").write_text(
        _config("| CHARACTER_PREVIEW | TAG |", "| CHARACTER_PREVIEW_SCOPE | MAIN |"),
        encoding="utf-8",
    )
    cp.save_state(
        work,
        {
            "mode": "TAG",
            "scope": "MAIN",
            "status": "tags_ready",
            "subjects": [
                {
                    "character_id": "a",
                    "name": "A",
                    "usual_variant_id": "001_normal",
                    "tag_ready": True,
                    "status": "pending",
                    "review": "ok",
                }
            ],
        },
    )
    report = npw.collect(work)
    assert report.work_items == []
    assert not (work / "tag" / "a").exists()


def test_acceptance_03_image_main_vs_all_single_char_commands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import image_provider_novel_tag_batch as tag_batch

    _stub_no_external(monkeypatch)
    work = tmp_path / "020_規模検証"
    char_dir = work / "tag" / "characters"
    char_dir.mkdir(parents=True)
    all_chars = ["a", "b", "c", "d", "e"]
    main_chars = ["a", "b", "c"]
    for cid in all_chars:
        _write_tag_yaml(
            char_dir,
            cid,
            [("001_normal", "school uniform"), ("002_casual", "casual clothes")],
        )

    def _run_scope(targets: list[str]) -> list[str]:
        job_lines: list[str] = []
        for cid in targets:
            rc = tag_batch.main([
                str(work),
                "--provider", "grok",
                "--only-char", cid,
                "--variant-id", "001_normal",
                "--prepend-tags", "solo",
                "--dry-run",
            ])
            assert rc == 0
            out = capsys.readouterr().out
            assert "jobs  : 1" in out
            assert "002_casual" not in out
            assert "100_intro" not in out
            assert "101_turnaround" not in out
            assert "102_signature_pose" not in out
            job_lines.append(out)
        return job_lines

    assert len(_run_scope(main_chars)) == 3
    assert len(_run_scope(all_chars)) == 5


def test_acceptance_04_resume_before_generation_approval(tmp_path: Path) -> None:
    import novel_pending_work as npw

    work = tmp_path / "021_承認待ち"
    work.mkdir()
    (work / "config.md").write_text(
        _config("| CHARACTER_PREVIEW | IMAGE |", "| CHARACTER_PREVIEW_SCOPE | MAIN |"),
        encoding="utf-8",
    )
    cp.save_state(
        work,
        {
            "mode": "IMAGE",
            "scope": "MAIN",
            "status": "generate_approval_pending",
            "provider": "grok",
            "resolved_model": "grok-imagine-image",
            "subjects": [
                {
                    "character_id": "a",
                    "name": "A",
                    "usual_variant_id": "001_normal",
                    "tag_ready": True,
                    "status": "pending",
                    "review": "pending",
                }
            ],
        },
    )
    report = npw.collect(work)
    assert len(report.work_items) == 1
    item = report.work_items[0]
    assert item.kind == "character_preview"
    assert item.next_step == "dry-run を承認して生成"
    assert "generate_approval_pending" in item.detail


def test_acceptance_05_distinct_usual_variants_and_resolved_model_matches_generate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from PIL import Image
    from types import SimpleNamespace
    import image_provider_generate as gen
    import image_provider_novel_manga_batch as manga
    import image_provider_novel_tag_batch as tag_batch

    work = tmp_path / "022_衣装差とモデル解決"
    char_dir = work / "tag" / "characters"
    char_dir.mkdir(parents=True)
    for cid in ("a", "b"):
        _write_tag_yaml(
            char_dir,
            cid,
            [("001_normal", "school uniform"), ("002_casual", "hoodie")],
        )

    _stub_no_external(monkeypatch)
    # A -> 001_normal, B -> 002_casual (each 1 job, other outfit excluded)
    for cid, usual, excluded in (("a", "001_normal", "002_casual"), ("b", "002_casual", "001_normal")):
        rc = tag_batch.main([
            str(work),
            "--provider", "grok",
            "--only-char", cid,
            "--variant-id", usual,
            "--dry-run",
        ])
        assert rc == 0
        out = capsys.readouterr().out
        assert "jobs  : 1" in out
        assert f"{cid}_{usual}" in out
        assert excluded not in out

    # dry-run resolved_model matches image_provider_generate --dry-run across providers
    monkeypatch.setattr(gen, "load_dotenv", lambda _p: {})
    root_cfg = gen.load_root_config(ROOT / "config" / "image_generation.json")
    out_dir = str(work / "tag" / "a")
    for provider in ("grok", "novelai"):
        rc = tag_batch.main([
            str(work),
            "--provider", provider,
            "--only-char", "a",
            "--variant-id", "001_normal",
            "--dry-run",
        ])
        assert rc == 0
        batch_out = capsys.readouterr().out
        payload_file = tmp_path / f"{provider}_payload.json"
        payload_file.write_text(
            json.dumps({"prompt": "1girl", "output_dir": out_dir}), encoding="utf-8"
        )
        assert gen.main(["--provider", provider, "--params", str(payload_file), "--dry-run"]) == 0
        gen_out = capsys.readouterr().out
        expected_model = resolve_effective_model(
            provider, gen.get_provider_cfg(root_cfg, provider), {"prompt": "1girl"}
        )
        assert expected_model is not None
        assert f"resolved_model: {expected_model}" in batch_out
        assert json.loads(gen_out)["resolved_model"] == expected_model

    # NovelAI Vibe ref pins model to nai-diffusion-4-5-full in both batch and generate dry-run
    ref_img = work / "ref.png"
    Image.new("RGB", (8, 8), "blue").save(ref_img)
    monkeypatch.setattr(
        manga,
        "resolve_novelai_reference",
        lambda *a, **kw: SimpleNamespace(
            paths=[ref_img], source="test-vibe", strength=0.6, information_extracted=0.7
        ),
    )
    rc = tag_batch.main([
        str(work),
        "--provider", "novelai",
        "--only-char", "a",
        "--variant-id", "001_normal",
        "--dry-run",
    ])
    assert rc == 0
    vibe_batch_out = capsys.readouterr().out
    assert "resolved_model: nai-diffusion-4-5-full" in vibe_batch_out
    vibe_payload = tmp_path / "novelai_vibe.json"
    vibe_payload.write_text(
        json.dumps({"prompt": "1girl", "output_dir": out_dir, "reference_image_path": str(ref_img)}),
        encoding="utf-8",
    )
    assert gen.main(["--provider", "novelai", "--params", str(vibe_payload), "--dry-run"]) == 0
    assert json.loads(capsys.readouterr().out)["resolved_model"] == "nai-diffusion-4-5-full"


def test_acceptance_06_existing_tag_preserved_and_solo_only_at_generation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import image_provider_novel_tag_batch as tag_batch

    _stub_no_external(monkeypatch)
    work = tmp_path / "023_既存タグ"
    char_dir = work / "tag" / "characters"
    char_dir.mkdir(parents=True)
    yaml_path = _write_tag_yaml(char_dir, "a", [("001_normal", "uniform")])
    original = yaml_path.read_text(encoding="utf-8")
    assert "solo" not in original

    rc = tag_batch.main([
        str(work),
        "--provider", "grok",
        "--only-char", "a",
        "--variant-id", "001_normal",
        "--prepend-tags", "solo",
        "--dry-run",
    ])
    assert rc == 0
    out = capsys.readouterr().out
    assert "prepend_tags: solo" in out
    assert "100_intro" not in out
    assert yaml_path.read_text(encoding="utf-8") == original


def test_acceptance_07_partial_failure_keeps_successes_and_retries_only_failed(
    tmp_path: Path,
) -> None:
    work = tmp_path / "024_一部失敗"
    work.mkdir()
    (work / "config.md").write_text(_config("| CHARACTER_PREVIEW | IMAGE |"), encoding="utf-8")

    # 1st succeeds, 2nd fails individually (HTTP 500), 3rd succeeds
    res1 = cp.classify_generation(before={}, after={"a_001_1.png": "h1"}, exit_code=0, prefix="a_001")
    res2 = cp.classify_generation(before={}, after={}, exit_code=4, prefix="b_001", stderr_text="HTTP 500")
    res3 = cp.classify_generation(before={}, after={"c_001_1.png": "h3"}, exit_code=0, prefix="c_001")
    assert res1["result"] == "success"
    assert res2["result"] == "failed" and res2["stop_rest"] is False
    assert res3["result"] == "success"

    cp.save_state(
        work,
        {
            "mode": "IMAGE",
            "scope": "MAIN",
            "status": "generating",
            "subjects": [
                {"character_id": "a", "name": "A", "usual_variant_id": "001_normal", "status": "success", "image_path": "tag/a/a_001_1.png", "review": "pending"},
                {"character_id": "b", "name": "B", "usual_variant_id": "001_normal", "status": "failed", "image_path": None, "review": "pending"},
                {"character_id": "c", "name": "C", "usual_variant_id": "001_normal", "status": "success", "image_path": "tag/c/c_001_1.png", "review": "pending"},
            ],
        },
    )
    loaded = cp.load_state(work)
    assert loaded is not None
    failed_only = [s["character_id"] for s in loaded["subjects"] if s["status"] == "failed"]
    succeeded = {s["character_id"]: s["image_path"] for s in loaded["subjects"] if s["status"] == "success"}
    assert failed_only == ["b"]
    assert succeeded == {"a": "tag/a/a_001_1.png", "c": "tag/c/c_001_1.png"}


def test_acceptance_08_past_image_only_and_interrupted_exit_not_success(tmp_path: Path) -> None:
    out = tmp_path / "tag" / "a"
    out.mkdir(parents=True)
    prefix = "a_001_normal"
    (out / f"{prefix}_old.png").write_bytes(b"past")
    before = cp.snapshot_prefix(out, prefix)

    unchanged = cp.classify_generation(before=before, after=before, exit_code=0, prefix=prefix)
    assert unchanged["result"] == "needs_review"

    # Even if a partial file was written before non-zero exit, it must not be marked success
    (out / f"{prefix}_partial.png").write_bytes(b"partial")
    after = cp.snapshot_prefix(out, prefix)
    interrupted = cp.classify_generation(before=before, after=after, exit_code=1, prefix=prefix)
    assert interrupted["result"] == "failed"


def test_acceptance_09_skip_keeps_config_and_does_not_reenter_pending(tmp_path: Path) -> None:
    import novel_pending_work as npw

    work = tmp_path / "025_スキップ"
    work.mkdir()
    config_text = _config("| CHARACTER_PREVIEW | IMAGE |", "| CHARACTER_PREVIEW_SCOPE | MAIN |")
    (work / "config.md").write_text(config_text, encoding="utf-8")
    cp.save_state(work, {"mode": "IMAGE", "scope": "MAIN", "status": "skipped", "subjects": []})

    assert (work / "config.md").read_text(encoding="utf-8") == config_text
    report = npw.collect(work)
    assert report.work_items == []


def test_acceptance_10_revise_single_subject_preserves_others(tmp_path: Path) -> None:
    work = tmp_path / "026_一人差し替え"
    work.mkdir()
    (work / "config.md").write_text(_config("| CHARACTER_PREVIEW | IMAGE |"), encoding="utf-8")
    initial = {
        "mode": "IMAGE",
        "scope": "MAIN",
        "status": "image_review_pending",
        "subjects": [
            {"character_id": "a", "name": "A", "usual_variant_id": "001_normal", "status": "success", "image_path": "tag/a/a_001_1.png", "review": "ok"},
            {"character_id": "b", "name": "B", "usual_variant_id": "001_normal", "status": "success", "image_path": "tag/b/b_001_1.png", "review": "revise"},
        ],
    }
    cp.save_state(work, initial)
    state = cp.load_state(work)
    assert state is not None
    for subj in state["subjects"]:
        if subj["character_id"] == "b":
            subj["image_path"] = "tag/b/b_001_2.png"
            subj["review"] = "ok"
    cp.save_state(work, state)
    reloaded = cp.load_state(work)
    assert reloaded is not None
    by_id = {s["character_id"]: s for s in reloaded["subjects"]}
    assert by_id["a"]["image_path"] == "tag/a/a_001_1.png"
    assert by_id["a"]["review"] == "ok"
    assert by_id["b"]["image_path"] == "tag/b/b_001_2.png"
    assert by_id["b"]["review"] == "ok"


def test_acceptance_11_complete_does_not_return_to_pending(tmp_path: Path) -> None:
    import novel_pending_work as npw

    work = tmp_path / "027_起草へ"
    work.mkdir()
    (work / "config.md").write_text(_config("| CHARACTER_PREVIEW | IMAGE |"), encoding="utf-8")
    cp.save_state(
        work,
        {
            "mode": "IMAGE",
            "scope": "MAIN",
            "status": "complete",
            "subjects": [
                {"character_id": "a", "name": "A", "usual_variant_id": "001_normal", "status": "success", "image_path": "tag/a/a_001_1.png", "review": "ok"}
            ],
        },
    )
    report = npw.collect(work)
    assert report.work_items == []
    assert report.errors == []
