#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_novel_text/*.md の rewrite 機械 lint。

rewrite.md（§1・§9）の機械判定しやすい体裁規則を YAML 定義に基づいて検出し、
行番号付きで報告する。安全な機械置換は --fix で自動修正できる。

使い方:
    python tools/novel_text_rewrite_lint.py novels/069_成長の前兆父の手の下で
    python tools/novel_text_rewrite_lint.py novels/069_…/_novel_text/novel_text03_2.md
    python tools/novel_text_rewrite_lint.py novels/069_… --strict
    python tools/novel_text_rewrite_lint.py novels/069_… --json
    python tools/novel_text_rewrite_lint.py novels/069_… --profile minimal
    python tools/novel_text_rewrite_lint.py novels/069_… --fix
    python tools/novel_text_rewrite_lint.py novels/069_… --fix --fix-dry-run

終了コード:
    0: error なし（--strict なしなら warning のみも 0）
    1: error あり（--strict 時は warning も 1）
    2: 引数・設定ファイル不正

環境変数:
    MONOCRI_TEXT_REWRITE_RULES: ルール YAML のパスを上書き
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover
    print("error: PyYAML が必要です。pip install pyyaml", file=sys.stderr)
    raise


DEFAULT_RULES = Path("_how_to.example") / "novel_text_rewrite_rules.yaml"
USER_RULES = Path("_how_to") / "novel_text_rewrite_rules.yaml"
ENV_RULES = "MONOCRI_TEXT_REWRITE_RULES"
NOVEL_RULES_NAME = "novel_text_rewrite_rules.yaml"

# 安全な機械置換のみ。章メタ（A ルール）は自動修正しない。
# 各関数は「行末改行なし」の行文字列を受け取り、修正後の文字列を返す。
_ASCII_COMMA_IN_PROSE = re.compile(r"(?<![0-9A-Za-z]),")

# book.yaml が参照する場面・挿絵のアンカー。本文の体裁規則ではなく、出版用の
# 構造情報なので、通常の Markdown 非本文要素と同様に lint 対象から除外する。
_PUBLISHING_DIRECTIVE_LINE = re.compile(
    r"^\s*<!--\s*(?:"
    r"scene:\s*ch\d{2,}-\d{3,}"
    r"|illustration:\s*[a-z][a-z0-9_]*"
    r")\s*-->\s*$"
)


STATUS_NUMBER_RULE = "status_number_in_prose"
NEGATION_STATEFUL_RULES = frozenset(
    {
        "negation_sentence_end",
        "negation_tense_mismatch",
        "repeat_tamama",
    }
)
HOOK_STATEFUL_RULES = frozenset({"hook_paragraph_end"})
# 章をまたいで同一表現の重複を info で返す汎用ルール。語彙と文脈は YAML 側で定義する。
DETACH_SOUND_RULE = "detach_sound_repeat"
DETACH_STATEFUL_RULES = frozenset({DETACH_SOUND_RULE})
# ファイル内の地の文で、否定文末の比率がこれを超えたら warning（計画 Phase 3）
NEGATION_END_RATIO = 0.15
# 「たまま」を含む段落の比率がこれを超えたら warning
TAMAMA_PARAGRAPH_RATIO = 0.40
# 地の文の段落末が引き型に当たる比率がこれを超えたら warning（計画 20261208）
HOOK_PARAGRAPH_RATIO = 0.25
# 仕上げで散らす判断。lint は 25% 以下でも件数と比率を info で出す
HOOK_PARAGRAPH_SCATTER_RATIO = 0.20
_HOOK_LAST_SENTENCE = [
    re.compile(pattern)
    for pattern in (
        r"だけが",
        r"が先(?:に|です|だ|にある)",
        r"残(?:る|った|って|いる|いた)",
        r"(?:動かない|止まっている|止まる|消えた|消える)",
        r"(?:手元に|外にある|(?<!そ)のまま)",
        r"より先に",
    )
]
_HOOK_SENTENCE_SPLIT = re.compile(r"(?<=[。！？」])")
# 段落末の文から、行内の台詞を除く（台詞で閉じるのは散らしであり、偏りではない）
_HOOK_INLINE_DIALOGUE = re.compile(r"「[^」]*」|『[^』]*』")
_DIALOGUE_SPAN = re.compile(r"「[^」]*」|『[^』]*』")
_SENTENCE_SPLIT = re.compile(r"(?<=[。！？])")
_TRAILING_PUNCT = re.compile(r"[。！？]+$")
_NEGATION_CORE = re.compile(
    r"(?:なかった|ませんでした|ません|ない|ぬ|ず)(?:のだ|のである|んだ|です|でした)?$"
)
_PRESENT_NEG_CORE = re.compile(
    r"(?:ない|ぬ|ず|ません)(?:のだ|のである|んだ|です)?$"
)
# 濁音化した過去（進んだ・脱いだ）。漢字の直後に限り、「のだ／なんだ／きれいだ」を拾わない。
_PAST_TA_CORE = re.compile(r"(?:た(?:のだ|のである|んだ)?|[一-龥々](?:ん|い)だ)$")
_PAST_NEG_CORE = re.compile(r"(?:なかった|ませんでした)(?:のだ|のである|んだ|です)?$")


def _mask_spans(line: str, spans: list[tuple[int, int]]) -> str:
    chars = list(line)
    for start, end in spans:
        for index in range(start, end):
            chars[index] = " "
    return "".join(chars)


_FIXERS: dict[str, Any] = {
    "dialogue_leading_indent": lambda line: (
        line[1:] if (line.startswith("　「") or line.startswith("　『")) else line
    ),
    "dialogue_trailing_period": lambda line: line.replace("。」", "」"),
    "ellipsis_ascii": lambda line: re.sub(r"\.{2,}", "……", line),
    "ascii_comma_in_prose": lambda line: _ASCII_COMMA_IN_PROSE.sub("、", line),
    "paragraph_indent": lambda line: "　" + line,
}
FIXABLE_RULE_IDS: frozenset[str] = frozenset(_FIXERS)


# ──────────────────────────────────────────────────────────────────────────────
# データ構造
# ──────────────────────────────────────────────────────────────────────────────


@dataclass
class Issue:
    level: str          # "error" | "warning" | "info"
    rule_id: str
    message: str
    file: str
    line: int
    matched: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "level": self.level,
            "rule_id": self.rule_id,
            "file": self.file,
            "line": self.line,
            "matched": self.matched,
            "message": self.message,
        }

    def format_text(self) -> str:
        return (
            f"{self.file}:{self.line} {self.level} [{self.rule_id}]"
            f" 「{self.matched}」 — {self.message}"
        )


@dataclass
class RuleDef:
    id: str
    level: str          # "error" | "warning" | "info"
    patterns: list[re.Pattern[str]]
    message: str
    raw_patterns: list[str] = field(default_factory=list)
    context_pattern: re.Pattern[str] | None = None


# ──────────────────────────────────────────────────────────────────────────────
# YAML 読み込み・マージ
# ──────────────────────────────────────────────────────────────────────────────


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def load_yaml(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"{path}: YAML ルートがオブジェクトではありません")
    return data


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for key, value in override.items():
        if key in out and isinstance(out[key], list) and isinstance(value, list):
            # リストは追記マージ（重複除去）
            seen = {json.dumps(x, ensure_ascii=False) for x in out[key]}
            out[key] = list(out[key])
            for item in value:
                k = json.dumps(item, ensure_ascii=False)
                if k not in seen:
                    out[key].append(item)
                    seen.add(k)
        elif key in out and isinstance(out[key], dict) and isinstance(value, dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def resolve_config(root: Path, novel_dir: Path | None) -> tuple[dict[str, Any], list[str]]:
    sources: list[str] = []
    env_value = os.environ.get(ENV_RULES)
    if env_value:
        base_path = Path(env_value)
        if not base_path.is_absolute():
            base_path = root / base_path
    else:
        user_path = root / USER_RULES
        base_path = user_path if user_path.is_file() else root / DEFAULT_RULES

    if not base_path.is_file():
        raise FileNotFoundError(f"ルール YAML が見つかりません: {base_path}")

    config = load_yaml(base_path)
    sources.append(str(base_path))

    if novel_dir:
        novel_rules = novel_dir / NOVEL_RULES_NAME
        if novel_rules.is_file():
            config = deep_merge(config, load_yaml(novel_rules))
            sources.append(str(novel_rules))

    return config, sources


# ──────────────────────────────────────────────────────────────────────────────
# ルール解決
# ──────────────────────────────────────────────────────────────────────────────


def _compile(pattern_str: str) -> re.Pattern[str]:
    return re.compile(pattern_str)


def build_all_rules(config: dict[str, Any]) -> dict[str, RuleDef]:
    """config から全 RuleDef を id → RuleDef で返す。"""
    all_rules: dict[str, RuleDef] = {}

    # ellipsis.forbidden → RuleDef
    ellipsis_cfg = config.get("ellipsis") or {}
    for entry in ellipsis_cfg.get("forbidden") or []:
        if not isinstance(entry, dict):
            continue
        rid = str(entry.get("id") or "")
        if not rid:
            continue
        raw = [str(entry["pattern"])] if "pattern" in entry else []
        level = str(entry.get("level") or "warning").lower()
        msg = str(entry.get("message") or "")
        compiled = [_compile(p) for p in raw]
        all_rules[rid] = RuleDef(id=rid, level=level, patterns=compiled, message=msg, raw_patterns=raw)

    # rules[] → RuleDef
    for rule in config.get("rules") or []:
        if not isinstance(rule, dict):
            continue
        rid = str(rule.get("id") or "")
        if not rid:
            continue
        raw = [str(p) for p in (rule.get("patterns") or [])]
        level = str(rule.get("level") or "warning").lower()
        msg = str(rule.get("message") or "")
        compiled = [_compile(p) for p in raw]
        raw_ctx = rule.get("context_pattern")
        ctx_compiled = _compile(str(raw_ctx)) if raw_ctx else None
        all_rules[rid] = RuleDef(
            id=rid,
            level=level,
            patterns=compiled,
            message=msg,
            raw_patterns=raw,
            context_pattern=ctx_compiled,
        )

    return all_rules


def resolve_profile(config: dict[str, Any], profile_name: str) -> list[str]:
    """profile_name から有効な rule_id リストを返す。"""
    profiles = config.get("profiles") or {}
    if not isinstance(profiles, dict) or profile_name not in profiles:
        known = ", ".join(sorted(profiles)) if isinstance(profiles, dict) else ""
        raise KeyError(
            f"profile が見つかりません: {profile_name}"
            + (f"（候補: {known}）" if known else "")
        )

    seen: set[str] = set()

    def collect(name: str) -> list[str]:
        if name in seen:
            raise ValueError(f"profile extends が循環しています: {name}")
        seen.add(name)
        spec = profiles.get(name)
        if not isinstance(spec, dict):
            raise ValueError(f"profiles.{name} はオブジェクトである必要があります")
        ids: list[str] = []
        extends = spec.get("extends")
        for parent in ([extends] if isinstance(extends, str) else extends or []):
            for rid in collect(str(parent)):
                if rid not in ids:
                    ids.append(rid)
        for rid in spec.get("rules") or []:
            rid = str(rid)
            if rid not in ids:
                ids.append(rid)
        seen.remove(name)
        return ids

    return collect(profile_name)


# ──────────────────────────────────────────────────────────────────────────────
# ファイル走査
# ──────────────────────────────────────────────────────────────────────────────


def should_skip_line(line: str, skip_patterns: list[re.Pattern[str]]) -> bool:
    if _PUBLISHING_DIRECTIVE_LINE.fullmatch(line):
        return True
    for pat in skip_patterns:
        if pat.search(line):
            return True
    return False


def allowlist_suppresses(line: str, allowlist: list[re.Pattern[str]]) -> bool:
    """allowlist のいずれかがマッチする行は検出を免除する。"""
    for pat in allowlist:
        if pat.search(line):
            return True
    return False


_INDENT_CHAR = "　"          # 全角スペース（U+3000）
_DIALOGUE_OPEN = ("「", "『")    # インデント不要の行頭文字


def _check_paragraph_indent(
    lines: list[str],
    rule: RuleDef,
    skip_patterns: list[re.Pattern[str]],
    allowlist: list[re.Pattern[str]],
    rel_path: str,
) -> list[Issue]:
    """
    段落インデントの stateful チェック。

    ルール（rewrite.md §1）:
      - 見出し行（# で始まる）: チェック対象外
      - 「 または 『 で始まる行: インデント不要
      - skip_patterns にマッチする行（Markdown リスト・表・太字見出し等）: 非本文のためスキップ
      - それ以外の本文行（見出し直後の第1行を含む）: 全角スペース 1 字（U+3000）で始まること
    """
    issues: list[Issue] = []

    for lineno, raw_line in enumerate(lines, start=1):
        # 見出し → チェック対象外
        if re.match(r"^\s*#", raw_line):
            continue

        # 空行・front matter → スキップ
        stripped = raw_line.strip()
        if not stripped or stripped == "---":
            continue

        # skip_patterns にマッチする行（Markdown 非本文要素）→ スキップ
        if should_skip_line(raw_line, skip_patterns):
            continue

        # allowlist にマッチする行はスキップ
        if allowlist_suppresses(raw_line, allowlist):
            continue

        # 「 または 『 で直接始まる行: インデント不要（§1 の除外規定）
        if raw_line.startswith(_DIALOGUE_OPEN):
            continue

        # インデントチェック本体: 全角スペースで始まっていない
        if not raw_line.startswith(_INDENT_CHAR):
            matched = raw_line[:24] + ("…" if len(raw_line) > 24 else "")
            issues.append(
                Issue(
                    level=rule.level,
                    rule_id=rule.id,
                    message=rule.message,
                    file=rel_path,
                    line=lineno,
                    matched=matched,
                )
            )

    return issues


def _body_lines(lines, skip_patterns, allowlist):
    """非本文を空行に置き換え、行番号を保つ。"""
    text = re.sub(r"<!--.*?-->", lambda m: "\n" * m[0].count("\n"), "\n".join(lines), flags=re.S)
    body = text.split("\n")
    if (body[0].lstrip("\ufeff").strip() == "---" and "---" in body[1:]
            and any(re.match(r"^[\w-]+:", s) for s in body[1:body.index("---", 1)])):
        end = body.index("---", 1) + 1
        body[:end] = [""] * end
    fence = ""
    for i, line in enumerate(body):
        if fence:
            if line.strip().startswith(fence):
                fence = ""
        elif line.strip().startswith(("\x60\x60\x60", "~~~")):
            fence = line.strip()[:3]
        elif _usable_line(line, skip_patterns, allowlist) and not re.match(
            r"^\s*(?:[*+-]\s|\d+[.)]\s|---|___|\*\*\*|!\[)", line
        ):
            continue
        body[i] = ""
    return body


def _check_paragraph_length(lines, limits, rules, rel_path):
    issues = []
    count = long_chars = long_sentences = 0
    maximum = (0, 0, 0)
    for number, raw in enumerate(lines, 1):
        line = raw.strip()
        if not line or is_dialogue_line(line):
            continue
        chars = len(line)
        # 段落長の基準値は句点で測定。疑問符・感嘆符は加算しない。
        sentences = line.count("。")
        count += 1
        long_chars += chars > limits["guide_chars"]
        long_sentences += sentences > limits["guide_sentences"]
        if chars > maximum[0]:
            maximum = chars, sentences, number
        if (rule := rules.get("paragraph_too_long")) and (
            chars > limits["warning_chars"] or sentences > limits["warning_sentences"]
        ):
            issues.append(Issue(rule.level, rule.id, rule.message, rel_path, number,
                                f"{chars}字・{sentences}文"))
    if count and (rule := rules.get("paragraph_length_stats")):
        chars, sentences, number = maximum
        summary = (f"{limits['guide_chars']}字超 {long_chars}/{count}（{long_chars/count:.1%}）、"
                   f"{limits['guide_sentences']}文超 {long_sentences}、最大 L{number}（{chars}字・{sentences}文）")
        issues.append(Issue(rule.level, rule.id, summary, rel_path, number, f"地の文{count}段落"))
    return issues


def _check_writer_slips(lines, rule, config, rel_path, work):
    from metron.writer_slips import detect_slip_locations, is_third_person

    third = False
    if work:
        try:
            third = is_third_person((work / "config.md").read_text(encoding="utf-8"))
        except (OSError, UnicodeError):
            pass
    allowed = config.get("honorific_allowlist") or []
    if not isinstance(allowed, list) or not all(isinstance(item, str) for item in allowed):
        raise ValueError("honorific_allowlist は呼称のリストで指定してください")
    leak = build_all_rules(config).get("author_note_leak")
    issues = []
    for group, number, label in detect_slip_locations("\n".join(lines), third_person=third):
        kind, _, word = group.partition(":")
        if kind == "honorific" and word in allowed:
            continue
        if kind == "leak" and leak and leak.level == "error" and any(
            word in m[0] or m[0] in word
            for pattern in leak.patterns for m in pattern.finditer(lines[number - 1])
        ):
            continue
        issues.append(Issue(rule.level, rule.id, label, rel_path, number, kind))
    return issues


def lint_file(
    path: Path,
    *,
    config: dict[str, Any] | None = None,
    active_rules: list[RuleDef],
    skip_patterns: list[re.Pattern[str]],
    allowlist: list[re.Pattern[str]],
    rel_path: str,
    allowed_repeats: tuple[str, ...] = (),
) -> list[Issue]:
    issues: list[Issue] = []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        return [Issue("error", "file_read", str(e), rel_path, 0)]

    from chapter_status import (
        bracketed_spans,
        load_notice_definition,
        status_line_numbers,
        work_dir_for,
    )

    # 章末ステータスのブロック（status:begin〜end）と通知の行（status:line）は本文として検査しない。
    # 空行に置き換えて行番号を保つ。
    status_skip = status_line_numbers(text)
    lines = ["" if number in status_skip else line
             for number, line in enumerate(text.splitlines(), start=1)]
    notice = load_notice_definition(work_dir_for(path))

    selected = {r.id: r for r in active_rules}
    extra = {"paragraph_length_stats", "paragraph_too_long", "writer_slips"}
    if config and extra.intersection(selected):
        body = _body_lines(lines, skip_patterns, allowlist)
        if "paragraph_length_stats" in selected or "paragraph_too_long" in selected:
            issues.extend(_check_paragraph_length(body, config["paragraph_length"], selected, rel_path))
        if "writer_slips" in selected:
            issues.extend(_check_writer_slips(body, selected["writer_slips"], config, rel_path, work_dir_for(path)))

    # paragraph_indent / padding_repeated_phrase / 否定系 / 段落末引き型 / 離脱音重複は stateful
    stateful = (
        {"paragraph_indent", "padding_repeated_phrase"}
        | NEGATION_STATEFUL_RULES
        | extra
        | HOOK_STATEFUL_RULES
        | DETACH_STATEFUL_RULES
    )
    regex_rules = [r for r in active_rules if r.id not in stateful]
    indent_rule = next((r for r in active_rules if r.id == "paragraph_indent"), None)
    repeat_rule = next((r for r in active_rules if r.id == "padding_repeated_phrase"), None)
    negation_end_rule = next((r for r in active_rules if r.id == "negation_sentence_end"), None)
    tense_rule = next((r for r in active_rules if r.id == "negation_tense_mismatch"), None)
    tamama_rule = next((r for r in active_rules if r.id == "repeat_tamama"), None)
    hook_rule = next((r for r in active_rules if r.id == "hook_paragraph_end"), None)

    for lineno, raw_line in enumerate(lines, start=1):
        if should_skip_line(raw_line, skip_patterns):
            continue
        if allowlist_suppresses(raw_line, allowlist):
            continue
        for rule in regex_rules:
            target_line = raw_line
            if rule.id == STATUS_NUMBER_RULE and notice.usable and notice.brackets:
                # 作品の status_display.md で定義した通知の括弧の中は、織り込んだ通知として外す。
                target_line = _mask_spans(raw_line, bracketed_spans(raw_line, notice.brackets))
            for pat in rule.patterns:
                m = pat.search(target_line)
                if m:
                    issues.append(
                        Issue(
                            level=rule.level,
                            rule_id=rule.id,
                            message=rule.message,
                            file=rel_path,
                            line=lineno,
                            matched=m.group(),
                        )
                    )
                    break  # 同ルール内で1マッチあれば十分

    if indent_rule:
        issues.extend(_check_paragraph_indent(lines, indent_rule, skip_patterns, allowlist, rel_path))
    if repeat_rule:
        issues.extend(_check_repeated_phrases(lines, repeat_rule, skip_patterns, rel_path, allowed_repeats))
    if negation_end_rule:
        issues.extend(
            _check_negation_sentence_end(
                lines, negation_end_rule, skip_patterns, allowlist, rel_path
            )
        )
    if tense_rule:
        issues.extend(
            _check_negation_tense_mismatch(
                lines, tense_rule, skip_patterns, allowlist, rel_path
            )
        )
    if tamama_rule:
        issues.extend(
            _check_repeat_tamama(lines, tamama_rule, skip_patterns, allowlist, rel_path)
        )
    if hook_rule:
        issues.extend(
            _check_hook_paragraph_end(lines, hook_rule, skip_patterns, allowlist, rel_path)
        )

    return issues


def _strip_dialogue(text: str) -> str:
    return _DIALOGUE_SPAN.sub("", text)


def _sentence_core(sentence: str) -> str:
    return _TRAILING_PUNCT.sub("", sentence.strip())


def prose_sentences(line: str) -> list[str]:
    """地の文だけを文に分ける。カギ括弧の中は数えない。"""
    prose = _strip_dialogue(line).strip()
    if not prose:
        return []
    parts = [part.strip() for part in _SENTENCE_SPLIT.split(prose) if part.strip()]
    return parts


def is_negation_sentence(sentence: str) -> bool:
    return bool(_NEGATION_CORE.search(_sentence_core(sentence)))


def is_present_negation(sentence: str) -> bool:
    core = _sentence_core(sentence)
    if _PAST_NEG_CORE.search(core):
        return False
    return bool(_PRESENT_NEG_CORE.search(core))


def is_past_affirmative(sentence: str) -> bool:
    core = _sentence_core(sentence)
    if _PAST_NEG_CORE.search(core):
        return False
    return bool(_PAST_TA_CORE.search(core))


def _usable_line(
    line: str,
    skip_patterns: list[re.Pattern[str]],
    allowlist: list[re.Pattern[str]],
) -> bool:
    if should_skip_line(line, skip_patterns):
        return False
    if allowlist_suppresses(line, allowlist):
        return False
    return True


def _body_paragraphs(
    lines: list[str],
    skip_patterns: list[re.Pattern[str]],
    allowlist: list[re.Pattern[str]],
) -> list[tuple[int, list[str]]]:
    """空行で区切った段落（先頭行番号, 行リスト）。見出し等は落とす。"""
    paragraphs: list[tuple[int, list[str]]] = []
    current: list[str] = []
    start = 0
    for lineno, raw_line in enumerate(lines, start=1):
        if not raw_line.strip() or should_skip_line(raw_line, skip_patterns):
            if current:
                paragraphs.append((start, current))
                current = []
            continue
        if allowlist_suppresses(raw_line, allowlist):
            continue
        if not current:
            start = lineno
        current.append(raw_line)
    if current:
        paragraphs.append((start, current))
    return paragraphs


def _check_negation_sentence_end(
    lines: list[str],
    rule: RuleDef,
    skip_patterns: list[re.Pattern[str]],
    allowlist: list[re.Pattern[str]],
    rel_path: str,
) -> list[Issue]:
    """地の文の否定文末がファイル内 15% を超えたら 1 件。"""
    total = 0
    negated = 0
    first_line = 0
    first_matched = ""
    for lineno, raw_line in enumerate(lines, start=1):
        if not _usable_line(raw_line, skip_patterns, allowlist):
            continue
        for sentence in prose_sentences(raw_line):
            total += 1
            if is_negation_sentence(sentence):
                negated += 1
                if first_line == 0:
                    first_line = lineno
                    first_matched = sentence
    if total == 0 or (negated / total) <= NEGATION_END_RATIO:
        return []
    ratio = negated / total
    return [
        Issue(
            level=rule.level,
            rule_id=rule.id,
            message=rule.message,
            file=rel_path,
            line=first_line,
            matched=f"{ratio:.1%}（{negated}/{total}） {first_matched}",
        )
    ]


def _check_negation_tense_mismatch(
    lines: list[str],
    rule: RuleDef,
    skip_patterns: list[re.Pattern[str]],
    allowlist: list[re.Pattern[str]],
    rel_path: str,
) -> list[Issue]:
    """同じ段落に過去形の肯定と現在形の否定が混在したら段落先頭へ 1 件。"""
    issues: list[Issue] = []
    for start, para_lines in _body_paragraphs(lines, skip_patterns, allowlist):
        sentences: list[str] = []
        for raw_line in para_lines:
            sentences.extend(prose_sentences(raw_line))
        if not sentences:
            continue
        past = [s for s in sentences if is_past_affirmative(s)]
        present_neg = [s for s in sentences if is_present_negation(s)]
        if past and present_neg:
            issues.append(
                Issue(
                    level=rule.level,
                    rule_id=rule.id,
                    message=rule.message,
                    file=rel_path,
                    line=start,
                    matched=f"{past[0]} / {present_neg[0]}",
                )
            )
    return issues


def _check_repeat_tamama(
    lines: list[str],
    rule: RuleDef,
    skip_patterns: list[re.Pattern[str]],
    allowlist: list[re.Pattern[str]],
    rel_path: str,
) -> list[Issue]:
    """「たまま」を含む段落が段落数の 40% を超えたら 1 件。"""
    paragraphs = _body_paragraphs(lines, skip_patterns, allowlist)
    if not paragraphs:
        return []
    hits = 0
    first_line = 0
    for start, para_lines in paragraphs:
        text = _strip_dialogue("".join(para_lines))
        if "たまま" in text:
            hits += 1
            if first_line == 0:
                first_line = start
    total = len(paragraphs)
    if (hits / total) <= TAMAMA_PARAGRAPH_RATIO:
        return []
    ratio = hits / total
    return [
        Issue(
            level=rule.level,
            rule_id=rule.id,
            message=rule.message,
            file=rel_path,
            line=first_line,
            matched=f"{ratio:.1%}（{hits}/{total}）",
        )
    ]


def is_dialogue_line(line: str) -> bool:
    stripped = line.lstrip(_INDENT_CHAR + " \t")
    return stripped.startswith(_DIALOGUE_OPEN)


def last_sentence(text: str) -> str:
    """地の文の最後の文を返す。行内の台詞は除く（台詞で閉じるのは散らしであり偏りではない）。"""
    prose = _HOOK_INLINE_DIALOGUE.sub("", text).strip()
    parts = [part.strip() for part in _HOOK_SENTENCE_SPLIT.split(prose) if part.strip()]
    return parts[-1] if parts else ""


def is_hook_sentence(sentence: str) -> bool:
    return any(pattern.search(sentence) for pattern in _HOOK_LAST_SENTENCE)


def _check_hook_paragraph_end(
    lines: list[str],
    rule: RuleDef,
    skip_patterns: list[re.Pattern[str]],
    allowlist: list[re.Pattern[str]],
    rel_path: str,
) -> list[Issue]:
    """地の文の段落末が引き型に当たる比率。25%超で warning、それ以外は info（0件含む）。"""
    total = 0
    hits = 0
    first_line = 0
    first_matched = ""
    for lineno, raw_line in enumerate(lines, start=1):
        if not raw_line.strip():
            continue
        if not _usable_line(raw_line, skip_patterns, allowlist):
            continue
        if is_dialogue_line(raw_line):
            continue
        total += 1
        last = last_sentence(raw_line.strip())
        if last and is_hook_sentence(last):
            hits += 1
            if first_line == 0:
                first_line = lineno
                first_matched = last
    if total == 0:
        return []
    ratio = hits / total
    matched = f"{ratio:.1%}（{hits}/{total}）"
    if first_matched:
        matched = f"{matched} {first_matched}"
    if ratio > HOOK_PARAGRAPH_RATIO:
        return [
            Issue(
                level=rule.level,
                rule_id=rule.id,
                message=rule.message,
                file=rel_path,
                line=first_line or 1,
                matched=matched,
            )
        ]
    return [
        Issue(
            level="info",
            rule_id=rule.id,
            message=(
                f"地の文段落末の引き型 {ratio:.1%}（{hits}/{total}）。"
                f"仕上げの散らし判断は {HOOK_PARAGRAPH_SCATTER_RATIO:.0%} 超。"
                f"警告は {HOOK_PARAGRAPH_RATIO:.0%} 超。"
            ),
            file=rel_path,
            line=first_line or 1,
            matched=matched,
        )
    ]


def _check_detach_sound_repeat(
    pairs: list[tuple[Path, str]],
    rule: RuleDef,
    skip_patterns: list[re.Pattern[str]],
    allowlist: list[re.Pattern[str]],
) -> list[Issue]:
    """YAML の patterns / context_pattern を使い、章をまたぐ同一表現の重複を info で返す。"""
    if not rule.patterns:
        return []
    occurrences: dict[str, list[tuple[str, int, str]]] = {}
    for abs_path, rel_path in pairs:
        text = abs_path.read_text(encoding="utf-8")
        lines = text.splitlines()
        for lineno, raw_line in enumerate(lines, start=1):
            if should_skip_line(raw_line, skip_patterns):
                continue
            if allowlist_suppresses(raw_line, allowlist):
                continue
            if is_dialogue_line(raw_line):
                continue
            if rule.context_pattern is not None and not rule.context_pattern.search(raw_line):
                continue
            seen_in_line: set[str] = set()
            for pat in rule.patterns:
                for m in pat.finditer(raw_line):
                    term = m.group(0)
                    if term in seen_in_line:
                        continue
                    seen_in_line.add(term)
                    occurrences.setdefault(term, []).append(
                        (rel_path, lineno, raw_line.strip())
                    )

    issues: list[Issue] = []
    for term, hits in occurrences.items():
        if len(hits) < 2:
            continue
        locations = "、".join(f"{Path(rel).name}:{ln}" for rel, ln, _ in hits)
        first_rel, first_line, _ = hits[0]
        issues.append(
            Issue(
                level="info",
                rule_id=rule.id,
                message=(
                    f"「{term}」が {len(hits)} 回重複（{locations}）。"
                    f"{rule.message}" if rule.message else f"「{term}」が {len(hits)} 回重複（{locations}）。"
                ),
                file=first_rel,
                line=first_line,
                matched=f"{term}×{len(hits)}",
            )
        )
    return issues


def _check_repeated_phrases(
    lines: list[str],
    rule: RuleDef,
    skip_patterns: list[re.Pattern[str]],
    rel_path: str,
    allowed_repeats: tuple[str, ...] = (),
) -> list[Issue]:
    """ファイル内で同じ10字の語句が3回以上出る箇所（候補。3回目の行に1件だけ出す）。"""
    from metron.repetition import repeated_phrase_lines

    body = [(number, line) for number, line in enumerate(lines, start=1)
            if not should_skip_line(line, skip_patterns)]
    return [
        Issue(level=rule.level, rule_id=rule.id, message=rule.message, file=rel_path,
              line=line_no, matched=f"{phrase}（{count}回）")
        for phrase, count, line_no in repeated_phrase_lines(body, allowed=allowed_repeats)
    ]


def collect_target_files(target: Path, globs: list[str], root: Path) -> list[tuple[Path, str]]:
    """走査対象 (絶対パス, 相対表示パス) のリストを返す。"""
    pairs: list[tuple[Path, str]] = []

    if target.is_file():
        rel = str(target.relative_to(root)) if target.is_absolute() else str(target)
        pairs.append((target.resolve(), rel))
        return pairs

    # ディレクトリ → glob パターンで展開
    for pattern in globs:
        for matched in sorted(target.glob(pattern)):
            if matched.is_file():
                try:
                    rel = str(matched.relative_to(root))
                except ValueError:
                    rel = str(matched)
                pairs.append((matched.resolve(), rel))

    return pairs


def fix_file(
    path: Path,
    *,
    active_rules: list[RuleDef],
    skip_patterns: list[re.Pattern[str]],
    allowlist: list[re.Pattern[str]],
    rel_path: str,
    dry_run: bool = False,
) -> dict[str, Any]:
    """ファイルを lint し、修正可能な issue を in-place（または dry-run）で修正する。"""
    issues_before = lint_file(
        path,
        active_rules=active_rules,
        skip_patterns=skip_patterns,
        allowlist=allowlist,
        rel_path=rel_path,
    )

    fixable_by_line: dict[int, list[Issue]] = {}
    unfixable: list[Issue] = []
    for issue in issues_before:
        if issue.rule_id in FIXABLE_RULE_IDS:
            fixable_by_line.setdefault(issue.line, []).append(issue)
        else:
            unfixable.append(issue)

    if not fixable_by_line:
        return {
            "file": rel_path,
            "fixed_count": 0,
            "unfixed_issues": [i.to_dict() for i in unfixable],
            "modified": False,
            "dry_run": dry_run,
        }

    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        return {
            "file": rel_path,
            "error": str(e),
            "fixed_count": 0,
            "unfixed_issues": [i.to_dict() for i in issues_before],
            "modified": False,
            "dry_run": dry_run,
        }

    lines = text.splitlines(keepends=True)
    fixed_count = 0

    for lineno, line_issues in fixable_by_line.items():
        idx = lineno - 1
        if idx < 0 or idx >= len(lines):
            continue
        raw = lines[idx]
        # 行末改行を分離して内容だけ修正
        stripped = raw.rstrip("\r\n")
        eol = raw[len(stripped):]
        content = stripped
        for issue in line_issues:
            fixer = _FIXERS.get(issue.rule_id)
            if fixer:
                content = fixer(content)
        if content != stripped:
            lines[idx] = content + eol
            fixed_count += 1

    new_text = "".join(lines)
    modified = new_text != text

    if not dry_run and modified:
        path.write_text(new_text, encoding="utf-8")

    return {
        "file": rel_path,
        "fixed_count": fixed_count,
        "unfixed_issues": [i.to_dict() for i in unfixable],
        "modified": modified,
        "dry_run": dry_run,
    }


# ──────────────────────────────────────────────────────────────────────────────
# 出力
# ──────────────────────────────────────────────────────────────────────────────


def print_text_result(result: dict[str, Any], *, verbose: bool = False) -> None:
    if verbose:
        print(f"target: {result['target']}")
        print(f"profile: {result['profile']}")
        print(f"strict: {result['strict']}")
        print("rules:")
        print(f"  config: {result.get('config_sources')}")
        print(f"  active: {result.get('active_rules')}")
        print()

    issues = result.get("issues") or []
    errors = [i for i in issues if i["level"] == "error"]
    warnings = [i for i in issues if i["level"] == "warning"]
    infos = [i for i in issues if i["level"] == "info"]

    for issue in issues:
        level_label = issue["level"].upper()
        print(
            f"{issue['file']}:{issue['line']} {level_label} [{issue['rule_id']}]"
            f" 「{issue['matched']}」 — {issue['message']}"
        )

    if issues:
        print()
    print(
        f"=== 結果: {'NG' if not result['ok'] else 'OK'}"
        f"  error={len(errors)}  warning={len(warnings)}  info={len(infos)} ==="
    )


def print_fix_summary(fix_results: list[dict[str, Any]], final_result: dict[str, Any]) -> None:
    total_fixed = sum(r.get("fixed_count", 0) for r in fix_results)
    total_modified = sum(1 for r in fix_results if r.get("modified"))
    dry_run = any(r.get("dry_run") for r in fix_results)

    label = "（dry-run）" if dry_run else ""
    for r in fix_results:
        if r.get("error"):
            print(f"  ERROR {r['file']}: {r['error']}")
        elif r.get("fixed_count", 0) > 0:
            action = "修正対象" if dry_run else "修正"
            print(f"  {action}: {r['file']}  {r['fixed_count']} 件")

    print()
    if dry_run:
        print(f"=== dry-run: {total_fixed} 件を修正できます（{total_modified} ファイル）===")
        print("実際に修正するには --fix （--fix-dry-run なし）で実行してください。")
    else:
        print(f"=== fix 完了{label}: {total_fixed} 件修正（{total_modified} ファイル更新）===")

    # 残存 issue を表示
    remaining = final_result.get("issues") or []
    if remaining:
        print()
        print(f"残存 issue: {len(remaining)} 件（--fix では自動修正できないもの、または修正後に再検出されたもの）")
        for issue in remaining:
            level_label = issue["level"].upper()
            print(
                f"  {issue['file']}:{issue['line']} {level_label} [{issue['rule_id']}]"
                f" 「{issue['matched']}」 — {issue['message']}"
            )


# ──────────────────────────────────────────────────────────────────────────────
# エントリーポイント
# ──────────────────────────────────────────────────────────────────────────────


def run_lint(
    target: Path,
    *,
    allowed_repeats: tuple[str, ...] = (),
    profile: str = "default",
    strict: bool = False,
    root: Path | None = None,
) -> dict[str, Any]:
    root = root or repo_root()

    # ターゲット解決
    if not target.is_absolute():
        target = (root / target).resolve()
    else:
        target = target.resolve()

    novel_dir: Path | None = None
    if allowed_repeats and target.is_dir():
        raise ValueError("場面の反復許可は単一ファイルに限定してください")
    if target.is_dir():
        novel_dir = target
    elif target.is_file():
        # ファイルが _novel_text/ 直下なら 2 階層上が作品フォルダ
        if target.parent.name == "_novel_text":
            novel_dir = target.parent.parent

    # 設定読み込み
    config, config_sources = resolve_config(root, novel_dir)

    # 旧作業用 YAML に新プロファイルがない場合も、既存プロファイルは変更しない。
    if profile in {"layout", "slips"} and profile not in config.get("profiles", {}) and not os.environ.get(ENV_RULES):
        standard = root / DEFAULT_RULES
        base = load_yaml(standard)
        spec = base["profiles"][profile]
        config.setdefault("profiles", {})[profile] = spec
        rules = config.setdefault("rules", [])
        configured = {r.get("id") for r in rules}
        rules.extend(r for r in base["rules"] if r["id"] in spec["rules"] and r["id"] not in configured)
        config["paragraph_length"] = {**base["paragraph_length"], **config.get("paragraph_length", {})}
        config_sources.append(str(standard))

    # デフォルト設定
    defaults = config.get("defaults") or {}
    target_globs: list[str] = [str(g) for g in (defaults.get("target_globs") or ["_novel_text/novel_text*.md"])]
    skip_raw: list[str] = [str(p) for p in (defaults.get("skip_line_patterns") or [])]
    skip_patterns = [_compile(p) for p in skip_raw]

    allowlist_raw: list[str] = [str(p) for p in (config.get("allowlist_patterns") or [])]
    allowlist = [_compile(p) for p in allowlist_raw]

    # ルール解決
    all_rules = build_all_rules(config)
    try:
        active_ids = resolve_profile(config, profile)
    except KeyError as e:
        raise KeyError(str(e)) from e

    if {"paragraph_length_stats", "paragraph_too_long"}.intersection(active_ids):
        limits = config.get("paragraph_length")
        if not isinstance(limits, dict):
            raise ValueError("layout には YAML の paragraph_length が必要です")
        for key in ("guide_chars", "guide_sentences", "warning_chars", "warning_sentences"):
            if type(limits.get(key)) is not int or limits[key] < 0:
                raise ValueError(f"paragraph_length.{key} に0以上の整数を指定してください")

    active_rules: list[RuleDef] = []
    for rid in active_ids:
        rule = all_rules.get(rid)
        if rule is None:
            # 未定義 rule_id は警告のみ（strict_all の paragraph_indent など未実装分）
            continue
        r = RuleDef(
            id=rule.id,
            level="error" if (strict and rule.level == "warning") else rule.level,
            patterns=rule.patterns,
            message=rule.message,
            raw_patterns=rule.raw_patterns,
            context_pattern=rule.context_pattern,
        )
        active_rules.append(r)

    # ファイル収集
    pairs = collect_target_files(target, target_globs, root)

    # lint 実行
    all_issues: list[Issue] = []
    for abs_path, rel in pairs:
        all_issues.extend(
            lint_file(
                abs_path,
                active_rules=active_rules,
                config=config,
                skip_patterns=skip_patterns,
                allowlist=allowlist,
                rel_path=rel,
                allowed_repeats=allowed_repeats,
            )
        )

    detach_rule = next((r for r in active_rules if r.id == DETACH_SOUND_RULE), None)
    if detach_rule is not None:
        all_issues.extend(
            _check_detach_sound_repeat(pairs, detach_rule, skip_patterns, allowlist)
        )

    errors = [i for i in all_issues if i.level == "error"]
    ok = len(errors) == 0

    return {
        "ok": ok,
        "target": str(target),
        "profile": profile,
        "strict": strict,
        "config_sources": config_sources,
        "active_rules": active_ids,
        "files_checked": [rel for _, rel in pairs],
        "issues": [i.to_dict() for i in all_issues],
    }


def run_fix(
    target: Path,
    *,
    profile: str = "default",
    strict: bool = False,
    dry_run: bool = False,
    root: Path | None = None,
) -> dict[str, Any]:
    """ファイルを lint し、修正可能な issue を in-place で修正してから再 lint する。"""
    root = root or repo_root()

    if not target.is_absolute():
        target = (root / target).resolve()
    else:
        target = target.resolve()

    novel_dir: Path | None = None
    if target.is_dir():
        novel_dir = target
    elif target.is_file():
        if target.parent.name == "_novel_text":
            novel_dir = target.parent.parent

    config, config_sources = resolve_config(root, novel_dir)

    defaults = config.get("defaults") or {}
    target_globs: list[str] = [str(g) for g in (defaults.get("target_globs") or ["_novel_text/novel_text*.md"])]
    skip_raw: list[str] = [str(p) for p in (defaults.get("skip_line_patterns") or [])]
    skip_patterns = [_compile(p) for p in skip_raw]
    allowlist_raw: list[str] = [str(p) for p in (config.get("allowlist_patterns") or [])]
    allowlist = [_compile(p) for p in allowlist_raw]

    all_rules = build_all_rules(config)
    try:
        active_ids = resolve_profile(config, profile)
    except KeyError as e:
        raise KeyError(str(e)) from e

    active_rules: list[RuleDef] = []
    for rid in active_ids:
        rule = all_rules.get(rid)
        if rule is None:
            continue
        r = RuleDef(
            id=rule.id,
            level="error" if (strict and rule.level == "warning") else rule.level,
            patterns=rule.patterns,
            message=rule.message,
            raw_patterns=rule.raw_patterns,
        )
        active_rules.append(r)

    pairs = collect_target_files(target, target_globs, root)

    fix_results: list[dict[str, Any]] = []
    for abs_path, rel in pairs:
        fix_results.append(
            fix_file(
                abs_path,
                active_rules=active_rules,
                skip_patterns=skip_patterns,
                allowlist=allowlist,
                rel_path=rel,
                dry_run=dry_run,
            )
        )

    # 修正後の lint（dry_run の場合は元ファイルを再 lint するため残存 issue は before と同じ）
    remaining_lint = run_lint(target, profile=profile, strict=strict, root=root)

    return {
        "fix_results": fix_results,
        "final_lint": remaining_lint,
        "total_fixed": sum(r.get("fixed_count", 0) for r in fix_results),
        "dry_run": dry_run,
    }


def main(argv: list[str] | None = None) -> int:
    from console_io import configure_stdio_utf8

    configure_stdio_utf8()

    root = repo_root()
    parser = argparse.ArgumentParser(
        description="_novel_text/*.md を rewrite ルールに基づいて lint する"
    )
    parser.add_argument(
        "target",
        type=Path,
        help="novels/NNN_作品名（ディレクトリ）または novel_textXX.md（単一ファイル）",
    )
    parser.add_argument(
        "--profile",
        default="default",
        help="使用するルールプロファイル（既定: default）",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="warning も error 扱いにする（清書完了ゲートに使用）",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="結果を JSON で出力",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="設定ファイルパス・有効ルール一覧を表示",
    )
    parser.add_argument(
        "--fix",
        action="store_true",
        help="修正可能な issue を in-place で自動修正し、残存 issue を報告する（章メタは対象外）",
    )
    parser.add_argument(
        "--fix-dry-run",
        action="store_true",
        help="--fix と同じ対象を確認するが、ファイルを変更しない",
    )
    parser.add_argument("--scene-contract", type=Path, help="単一場面の原稿用。契約の意図した反復を候補から除外する")
    args = parser.parse_args(argv)
    allowed_repeats = ()
    if args.scene_contract:
        if args.fix or args.fix_dry_run or not args.target.is_file():
            parser.error("--scene-contract は場面単体のファイルの検査時だけ指定できます")
        from metron.contract import load_scene_contract
        try:
            allowed_repeats = tuple(load_scene_contract(args.scene_contract).scene.allowed_repeats)
        except (OSError, ValueError, yaml.YAMLError) as exc:
            parser.error(str(exc))

    if (args.fix or args.fix_dry_run) and args.profile in {"layout", "slips"}:
        parser.error("layout / slips は検出専用です")
    if args.fix or args.fix_dry_run:
        try:
            fix_result = run_fix(
                args.target,
                profile=args.profile,
                strict=args.strict,
                dry_run=args.fix_dry_run,
                root=root,
            )
        except FileNotFoundError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        except (KeyError, ValueError, yaml.YAMLError) as e:
            print(f"error: {e}", file=sys.stderr)
            return 2

        if args.json:
            print(json.dumps(fix_result, ensure_ascii=False, indent=2))
        else:
            print_fix_summary(fix_result["fix_results"], fix_result["final_lint"])

        return 0 if fix_result["final_lint"]["ok"] else 1

    try:
        result = run_lint(
            args.target,
            allowed_repeats=allowed_repeats,
            profile=args.profile,
            strict=args.strict,
            root=root,
        )
    except FileNotFoundError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except (KeyError, ValueError, yaml.YAMLError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print_text_result(result, verbose=args.verbose)

    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
