#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""作品の見せ方軸から、書き手に渡す口語の方針だけを取り出す。

計画 _workingspace/plans/20261215_synopsis-to-prose.md 追加 P4。

- `_meta.md` の「見せ方軸」節の「執筆方針への訳」を使う。無ければ「実効方針」の各系統の行
  （「指定なし」を除く）を使う。
- 軸の ID（INTERIORITY など）とプリセット名（relation_slice_style など）は設計層の語なので外す
  （concepts.md「見せ方軸」）。括弧の中が ID だけなら括弧ごと外す。
- 節が無い作品・取り出せる行が無い作品では空のリストを返す（書き手には何も渡さない）。
"""

from __future__ import annotations

import re

_SECTION_RE = re.compile(r"^(#{2,6})\s+(?:[0-9.]+\s+)?見せ方軸\s*$")
_HEADING_RE = re.compile(r"^(#{1,6})\s")
_TRANSLATION_RE = re.compile(r"^-\s*\*\*執筆方針への訳\*\*\s*[:：]\s*(.*)$")
_EFFECTIVE_RE = re.compile(r"^-\s*\*\*実効方針\*\*")
_SUB_BULLET_RE = re.compile(r"^\s{2,}-\s*(.+)$")
_TOP_BULLET_RE = re.compile(r"^-\s")
# 括弧の中が軸の ID と記号だけ（「（INTERIORITY +）」「（POV_DISTANCE 0）」「（TONE_MODE ironic）」）
_ID_PAREN_RE = re.compile(r"[（(]\s*[A-Z][A-Z_]{2,}\s*[^（）()、。]*[）)]")
_ID_TOKEN_RE = re.compile(r"\b[A-Z][A-Z_]{2,}\b\s*(?:\+\+|--|\+|-|0)?")
_PRESET_RE = re.compile(r"\b[a-z]+(?:_[a-z]+)+\b")
_UNSET_RE = re.compile(r"^(?:[^:：]{1,8}[:：]\s*)?指定なし")


SHORTFALL_GUIDANCE = (
    "下限に届かない分は、この約束の外の内心・推測で埋めない。"
    "場面の意味に関わるときだけ、外の動作・物・相手の反応で書く。"
    "足せなければ清書待ちにする。"
)


def showing_section(meta_text: str) -> list[str]:
    """「見せ方軸」節の本文の行（見出しを除く）。無ければ空。"""
    lines = meta_text.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    level = None
    for line in lines:
        if level is None:
            match = _SECTION_RE.match(line)
            if match:
                level = len(match.group(1))
            continue
        heading = _HEADING_RE.match(line)
        if heading and len(heading.group(1)) <= level:
            break
        out.append(line)
    return out


def _clean(text: str) -> str:
    text = _ID_PAREN_RE.sub("", text)
    text = _ID_TOKEN_RE.sub("", text)
    text = _PRESET_RE.sub("", text)
    text = re.sub(r"[（(]\s*[）)]", "", text)
    text = re.sub(r"\s+([、。）)])", r"\1", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip(" 　")


def writer_policy(meta_text: str) -> list[str]:
    """書き手に渡す見せ方の方針（口語）。軸の ID・プリセット名を含まない。"""
    section = showing_section(meta_text)
    if not section:
        return []
    for line in section:
        match = _TRANSLATION_RE.match(line.strip())
        if match:
            text = _clean(match.group(1))
            if text and not _UNSET_RE.match(text):
                return [text]
    policies: list[str] = []
    inside = False
    for line in section:
        if _EFFECTIVE_RE.match(line.strip()) and not line.startswith(" "):
            inside = True
            continue
        if not inside:
            continue
        if _TOP_BULLET_RE.match(line):
            break
        sub = _SUB_BULLET_RE.match(line)
        if not sub:
            continue
        text = sub.group(1).strip()
        if _UNSET_RE.match(text):
            continue
        cleaned = _clean(text)
        if cleaned:
            policies.append(cleaned)
    return policies
