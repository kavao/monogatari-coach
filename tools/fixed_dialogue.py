"""設計で原文を指定した発話だけを、通常の台詞から区別する。"""

from __future__ import annotations

import re
from collections.abc import Sequence


MARKER = re.compile(r"（確定台詞「([^「」\r\n]+)」）")


def writer_note(lines: Sequence[str]) -> str:
    if not lines:
        return ""
    return "この場面で原文を守る台詞（順に、一字一句そのまま）: " + "、".join(
        f"「{line}」" for line in lines
    )


def preserves_dialogue(text: str, lines: Sequence[str]) -> bool:
    """同じ台詞を複数回指定した場合も、出現を一度ずつ消費する。"""
    if MARKER.search(text):
        return False
    if not lines:
        return True
    spoken = iter(re.findall(r"「([^「」]*)」", text))
    for line in lines:
        # --fix が原文から作る表記も受け付ける。逆方向の句点追加は許可しない。
        variants = {line, line.removesuffix("。")} - {""}
        variants.update(re.sub(r"\.{2,}", "……", item) for item in tuple(variants))
        variants.update(re.sub(r"(?<![0-9A-Za-z]),", "、", item) for item in tuple(variants))
        if not any(actual in variants for actual in spoken):
            return False
    return True


def fixed_dialogue_mismatches(plan, clean_text, spans) -> list[str]:
    return [beat.id for beat, span in zip(plan.beats, spans.spans)
            if not preserves_dialogue(clean_text[span.start:span.end], beat.fixed_dialogue)]
