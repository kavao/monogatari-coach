"""本文 lint の否定プロファイル（計画 20261207 Phase 3）。"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import novel_text_rewrite_lint as lint  # noqa: E402

EXAMPLE_YAML = ROOT / "_how_to.example" / "novel_text_rewrite_rules.yaml"
NOVEL_163_TEXT = ROOT / "novels" / "163_家では湯屋の話をしない" / "_novel_text"

AFFIRM = "　翔は板へ膝を落とした。"


def _work_text(tmp_path: Path, body: str, name: str = "novel_text02.md") -> Path:
    work = tmp_path / "work"
    folder = work / "_novel_text"
    folder.mkdir(parents=True)
    path = folder / name
    path.write_text(body if body.endswith("\n") else body + "\n", encoding="utf-8")
    return work


def _run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str, *, profile: str = "negation"):
    monkeypatch.setenv(lint.ENV_RULES, str(EXAMPLE_YAML))
    work = _work_text(tmp_path, body)
    return lint.run_lint(work, profile=profile, root=ROOT)


def _ids(result: dict, rule_id: str) -> list[dict]:
    return [item for item in result["issues"] if item["rule_id"] == rule_id]


def test_negation_ratio_exactly_fifteen_percent_is_quiet(tmp_path, monkeypatch):
    # 20文中3否定 = 15%。超えないので出さない。
    lines = [AFFIRM] * 17 + [
        "　入口までは進めない。",
        "　名前は呼ばない。",
        "　深さは足さない。",
    ]
    result = _run(tmp_path, monkeypatch, "\n\n".join(["# 第二章", ""] + lines))
    assert _ids(result, "negation_sentence_end") == []


def test_negation_ratio_over_fifteen_percent_warns(tmp_path, monkeypatch):
    lines = [AFFIRM] * 16 + [
        "　入口までは進めない。",
        "　名前は呼ばない。",
        "　深さは足さない。",
        "　理由を作らない。",
    ]
    result = _run(tmp_path, monkeypatch, "\n\n".join(["# 第二章", ""] + lines))
    hits = _ids(result, "negation_sentence_end")
    assert len(hits) == 1
    assert hits[0]["level"] == "warning"
    assert "20.0%" in hits[0]["matched"]
    assert "4/20" in hits[0]["matched"]


def test_dialogue_negation_is_not_counted(tmp_path, monkeypatch):
    lines = [AFFIRM] * 10 + [
        "「途中では出ない」",
        "「根元までは進めません」",
        "「奥へは行かないで」",
    ]
    result = _run(tmp_path, monkeypatch, "\n\n".join(["# 第二章", ""] + lines))
    assert _ids(result, "negation_sentence_end") == []


def test_author_note_leak_is_error(tmp_path, monkeypatch):
    body = "\n\n".join(
        [
            "# 第二章",
            "",
            AFFIRM,
            "　声は小さく、擬音には印を付けない。",
        ]
    )
    result = _run(tmp_path, monkeypatch, body)
    hits = _ids(result, "author_note_leak")
    assert len(hits) == 1
    assert hits[0]["level"] == "error"
    assert hits[0]["matched"] == "擬音には印を付けない"


def test_common_words_are_not_author_note_leak(tmp_path, monkeypatch):
    body = "\n\n".join(
        [
            "# 第二章",
            "",
            "　今回は湯屋の帰りが早い。",
            "　読者の列はまだいない。",
            "　上限まで札を足した。",
        ]
    )
    result = _run(tmp_path, monkeypatch, body)
    assert _ids(result, "author_note_leak") == []


def test_tense_mismatch_in_one_paragraph_is_info(tmp_path, monkeypatch):
    body = "\n\n".join(
        [
            "# 第二章",
            "",
            "　文香は息を二度吐いてから腰を下ろした。傘頭の先だけが入口に当たり、まだ中へ入らない。",
        ]
    )
    result = _run(tmp_path, monkeypatch, body)
    hits = _ids(result, "negation_tense_mismatch")
    assert len(hits) == 1
    assert hits[0]["level"] == "info"
    assert "下ろした" in hits[0]["matched"]
    assert "入らない" in hits[0]["matched"]


def test_same_tense_paragraph_is_quiet(tmp_path, monkeypatch):
    body = "\n\n".join(
        [
            "# 第二章",
            "",
            "　文香は息を二度吐いてから腰を下ろした。翔は当たった位置だけを確かめた。",
        ]
    )
    result = _run(tmp_path, monkeypatch, body)
    assert _ids(result, "negation_tense_mismatch") == []


def test_tamama_over_forty_percent_warns(tmp_path, monkeypatch):
    paras = [
        "　上がり湯の縁に手を置いたまま、翔は肩を確かめた。",
        "　皮はすっぽりかぶったままで、先だけが縁に乗る。",
        "　腰は浮いたままで、入口に触れたまま中へは進まない。",
        "　翔は板へ膝を落とした。",
        "　番台の男は時計を一度見た。",
    ]
    # 5段落中3件 = 60%
    result = _run(tmp_path, monkeypatch, "\n\n".join(["# 第二章", ""] + paras))
    hits = _ids(result, "repeat_tamama")
    assert len(hits) == 1
    assert hits[0]["level"] == "warning"
    assert "60.0%" in hits[0]["matched"]


def test_tamama_exactly_forty_percent_is_quiet(tmp_path, monkeypatch):
    paras = [
        "　上がり湯の縁に手を置いたまま、翔は肩を確かめた。",
        "　皮はすっぽりかぶったままで、先だけが縁に乗る。",
        "　翔は板へ膝を落とした。",
        "　番台の男は時計を一度見た。",
        "　文香は桶を下げた。",
    ]
    # 5段落中2件 = 40%。超えない。
    result = _run(tmp_path, monkeypatch, "\n\n".join(["# 第二章", ""] + paras))
    assert _ids(result, "repeat_tamama") == []


def test_howto_yaml_exposes_negation_without_env_override(tmp_path, monkeypatch):
    monkeypatch.delenv(lint.ENV_RULES, raising=False)
    work = _work_text(tmp_path, "# 第一章\n\n　兄は湯を汲んだ。\n")
    result = lint.run_lint(work, profile="negation", root=ROOT)
    assert "author_note_leak" in result["active_rules"]


def test_profiles_wire_negation_into_full_not_default(tmp_path, monkeypatch):
    monkeypatch.setenv(lint.ENV_RULES, str(EXAMPLE_YAML))
    work = _work_text(tmp_path, "# 第一章\n\n　兄は湯を汲んだ。\n")
    negation = lint.run_lint(work, profile="negation", root=ROOT)
    full = lint.run_lint(work, profile="full", root=ROOT)
    default = lint.run_lint(work, profile="default", root=ROOT)
    expected = {
        "negation_sentence_end",
        "negation_tense_mismatch",
        "author_note_leak",
        "repeat_tamama",
    }
    assert expected <= set(negation["active_rules"])
    assert expected <= set(full["active_rules"])
    assert expected.isdisjoint(default["active_rules"])


def test_163_chapter_two_and_three_as_fixtures(monkeypatch):
    """本作 163 の第2章・第3章。Phase 4 改稿後は漏れと 15% 超が無いこと。"""
    ch2 = NOVEL_163_TEXT / "novel_text02.md"
    ch3 = NOVEL_163_TEXT / "novel_text03.md"
    if not ch2.is_file() or not ch3.is_file():
        pytest.skip("163 の本文ファイルが無い")
    monkeypatch.setenv(lint.ENV_RULES, str(EXAMPLE_YAML))
    r2 = lint.run_lint(ch2, profile="negation", root=ROOT)
    r3 = lint.run_lint(ch3, profile="negation", root=ROOT)
    assert "擬音には印を付けない" not in ch2.read_text(encoding="utf-8")
    assert _ids(r2, "author_note_leak") == []
    assert _ids(r2, "negation_sentence_end") == []
    assert _ids(r3, "negation_sentence_end") == []
    assert _ids(r2, "negation_tense_mismatch") == []
    assert _ids(r3, "negation_tense_mismatch") == []


def test_prose_sentences_drop_quoted_negation():
    line = "　翔は膝を落とした。「途中では出ない」入口までの熱だけを受け取った。"
    parts = lint.prose_sentences(line)
    assert all("出ない" not in part for part in parts)
    assert lint.is_past_affirmative("翔は膝を落とした。")
    assert lint.is_past_affirmative("後ろから抱え込んだ。")
    assert lint.is_past_affirmative("腰巻きを脱いだ。")
    assert not lint.is_past_affirmative("そうなのだ。")
    assert not lint.is_past_affirmative("入口までなんだ。")
    assert lint.is_present_negation("まだ中へ入らない。")
    assert not lint.is_past_affirmative("まだ中へ入らない。")
    assert lint.is_negation_sentence("名前は求めなかった。")
    assert not lint.is_present_negation("名前は求めなかった。")
