#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from novel_punctuation_metrics import (  # noqa: E402
    GATE_MIN_NARRATION_CHARS,
    evaluate_gate,
    extract_body,
    iter_sentences,
    measure_text,
    merge_metrics,
    split_narration_dialogue,
)


def _pad_narration(sentence: str, minimum: int = GATE_MIN_NARRATION_CHARS) -> str:
    parts = [sentence]
    while sum(len(part) for part in parts) < minimum:
        parts.append(sentence)
    return "".join(parts)


def test_split_keeps_nested_quotes_inside_dialogue() -> None:
    narration, dialogues = split_narration_dialogue(
        "地の文。「外『内』続き」また地の文。"
    )
    assert narration == "地の文。また地の文。"
    assert dialogues == ["外『内』続き"]


def test_extract_body_drops_heading_and_front_matter() -> None:
    text = "---\ntitle: x\n---\n# 第1章\n　本文である。\n"
    assert extract_body(text) == "　本文である。"


def test_iter_sentences_splits_on_japanese_terminators() -> None:
    sentences = iter_sentences("短い。長い文だ！終わり？残り")
    assert sentences == ["短い。", "長い文だ！", "終わり？", "残り"]


def test_measure_text_density_and_conjunction_rate() -> None:
    text = (
        "　彼は窓を開けて、風を入れて、それから椅子に座った。\n"
        "「そうね。私たちなら大丈夫」\n"
        "　雨が、屋根を叩いていた。\n"
    )
    metrics = measure_text(text)
    assert metrics["comma_narration"] == 3
    assert metrics["chars_narration"] > 0
    expected = 3 / metrics["chars_narration"] * 1000
    assert metrics["comma_density_narration"] == expected
    assert metrics["conjunction_after_comma_count"] == 3
    assert metrics["period_before_close"] == 0
    assert metrics["period_inside_dialogue"] == 1
    assert metrics["commas_per_sentence"]["max"] == 2


def test_measure_text_counts_trailing_period_before_close() -> None:
    metrics = measure_text("　彼は言った。\n「こんにちは。」\n")
    assert metrics["period_before_close"] == 1
    assert metrics["period_inside_dialogue"] == 1


def test_merge_metrics_pools_sentence_commas() -> None:
    first = measure_text("　短い。\n")
    second = measure_text("　長く、長く、長く、続く文である。\n")
    merged = merge_metrics([first, second], label="合計")
    assert merged["file_count"] == 2
    assert merged["comma_narration"] == 3
    assert merged["commas_per_sentence"]["max"] == 3
    assert merged["commas_per_sentence"]["median"] == 1.5


def test_cli_json_omits_private_keys(tmp_path: Path, monkeypatch) -> None:
    novel = tmp_path / "novels" / "001_demo" / "_novel_text"
    novel.mkdir(parents=True)
    (novel / "novel_text01.md").write_text("　彼は歩き、止まって、見た。\n", encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "novel_punctuation_metrics.py",
            str(novel.parent),
            "--json",
            "--repo-root",
            str(tmp_path),
        ],
    )
    from novel_punctuation_metrics import main

    monkeypatch.chdir(tmp_path)
    # repo_root は novels の親である必要がある
    import io
    from contextlib import redirect_stdout

    buf = io.StringIO()
    with redirect_stdout(buf):
        code = main()
    assert code == 0
    payload = json.loads(buf.getvalue())
    assert "totals" in payload
    assert payload["totals"]["comma_narration"] == 2
    assert not any(key.startswith("_") for key in payload["files"][0])


def test_evaluate_gate_fails_short_high_density() -> None:
    text = _pad_narration("　朝の光は、白い。身体は、軽い。")
    result = evaluate_gate(measure_text(text))
    assert result["status"] == "fail"
    assert result["comma_density_narration"] > 36
    assert result["sentence_mean_len_narration"] < 28


def test_evaluate_gate_passes_long_sentences_even_with_commas() -> None:
    sentence = (
        "　東向きの窓から差し込む朝の光は、昨夜の薄い間接照明とは対照的に白く澄み、"
        "カーテンの端を伝って床まで届いた涼しさが時計の針と重なって部屋を開いていた。"
    )
    result = evaluate_gate(measure_text(_pad_narration(sentence)))
    assert result["status"] == "pass"
    assert result["sentence_mean_len_narration"] >= 28


def test_evaluate_gate_passes_short_sentences_with_low_density() -> None:
    result = evaluate_gate(measure_text(_pad_narration("　朝の光は白い。身体は軽い。")))
    assert result["status"] == "pass"
    assert result["comma_density_narration"] <= 36


def test_evaluate_gate_skips_short_narration() -> None:
    result = evaluate_gate(measure_text("　朝の光は、白い。"))
    assert result["status"] == "skip"


def test_cli_gate_fails_on_short_high_density(tmp_path: Path, monkeypatch) -> None:
    novel = tmp_path / "novels" / "001_demo" / "_novel_text"
    novel.mkdir(parents=True)
    (novel / "novel_text01.md").write_text(
        _pad_narration("　朝の光は、白い。身体は、軽い。"),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "novel_punctuation_metrics.py",
            str(novel / "novel_text01.md"),
            "--gate",
            "--repo-root",
            str(tmp_path),
        ],
    )
    from novel_punctuation_metrics import main

    monkeypatch.chdir(tmp_path)
    assert main() == 1


def test_no_chain_rate_counts_narration_sentences_only() -> None:
    from novel_punctuation_metrics import NO_CHAIN_MIN

    chained = "村の" * NO_CHAIN_MIN + "端に立った。"
    plain = "悠希は桶を運んだ。"
    metrics = measure_text("# 第1章\n\n" + chained + plain + "「村の村の村の村の村の話です」\n")

    assert metrics["no_chain_sentence_count"] == 1
    assert metrics["no_chain_sentence_rate"] == 0.5


def test_no_chain_advisory_does_not_touch_gate() -> None:
    from novel_punctuation_metrics import NO_CHAIN_MIN, NO_CHAIN_MIN_SENTENCES, evaluate_no_chain

    chained = "村の" * NO_CHAIN_MIN + "端に長いあいだ立ったまま動かなかった。"
    text = "# 第1章\n\n" + chained * NO_CHAIN_MIN_SENTENCES
    metrics = measure_text(text)

    advice = evaluate_no_chain(metrics)
    gate = evaluate_gate(metrics)
    assert advice["status"] == "advise"
    assert "no_chain_sentence_rate" not in gate  # 合否の記録は変えない
    assert gate["status"] in {"pass", "skip"}


def test_no_chain_advisory_skips_short_text_and_merges() -> None:
    from novel_punctuation_metrics import evaluate_no_chain

    metrics = measure_text("# 第1章\n\n悠希は桶を運んだ。\n")
    assert evaluate_no_chain(metrics)["status"] == "skip"

    merged = merge_metrics([metrics, metrics], label="合計")
    assert merged["no_chain_sentence_count"] == 0
    assert merged["no_chain_sentence_rate"] == 0.0


def test_scoped_exception(tmp_path, monkeypatch, capsys):
    from novel_punctuation_metrics import main

    work = tmp_path / "novels" / "001_demo"
    folder = work / "_novel_text"
    folder.mkdir(parents=True)
    chapter = folder / "novel_text01.md"
    chapter.write_text("---\ntitle: x\n---\n" + _pad_narration("　朝の光は、白い。身体は、軽い。"), encoding="utf8")
    args = ["metrics", str(chapter), "--repo-root", str(tmp_path), "--gate", "--json"]
    monkeypatch.setattr(sys, "argv", args)
    assert main() == 1
    result = json.loads(capsys.readouterr().out)
    record = dict(path=result["files"][0]["path"], sha256=result["gate"]["sha256"],
                  line=4, reviewer="agent", reason="動作の間を残す", comparison="結合すると間が失われる")
    evidence = tmp_path / "decision.json"
    args.extend(["--exception-file", str(evidence)])
    for change in ({"line": 0}, {"line": 2}, {"reason": " "}, {"comparison": ""}, {"path": "other.md"}):
        evidence.write_text(json.dumps(record | change), encoding="utf8")
        assert main() == 1
        assert json.loads(capsys.readouterr().out)["gate"]["decision"] == "rejected_exception"
    evidence.write_text(json.dumps(record), encoding="utf8")
    assert main() == 0
    gate = json.loads(capsys.readouterr().out)["gate"]
    assert gate["status"] == "fail" and gate["fail_count"] == 1
    assert gate["decision"] == "accepted_exception" and gate["exception"] == record
    config = work / "config.md"
    config.write_text("## 基本情報\n| 項目 | 値 |\n| --- | --- |\n| METRON | ON |\n", encoding="utf8")
    assert main() == 1
    config.write_text("## 基本情報\n| 項目 | 値 |\n| --- | --- |\n| METRON | OFF |\n", encoding="utf8")
    chapter.write_bytes(chapter.read_bytes() + b"\n")
    assert main() == 1
