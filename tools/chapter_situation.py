"""設計書の四要素を比較し、まとまって反復する範囲だけを返す。"""

import re
import unicodedata

AXES = ("場所", "時間帯", "姿勢", "役割")


def _axes(value: str) -> dict[str, set[str]]:
    value = unicodedata.normalize("NFKC", value)
    value = re.sub(r"\([^()]*\)", "", value)
    parts = re.split(r"[/|]", value)
    fields = {}
    for i, part in enumerate(parts):
        part = re.sub(r"\s+", "", part)
        named = re.match(r"^(場所|時間帯|姿勢|役割)[:=](.*)$", part)
        if named:
            axis, part = named.groups()
        elif len(parts) == 4:
            axis = AXES[i]
        else:
            continue
        if axis == "役割" or "側と" in part:
            part = re.sub(r"側と", "側・", part)
        tokens = set(re.split(r"[、・,→+]", part)) - {"", "-", "—", "なし", "未定", "不明", "対象外"}
        if tokens:
            fields.setdefault(axis, set()).update(tokens)
    return fields


def repeated_situations(values: dict[int, str]) -> list[str]:
    """隣接する2章で3軸以上、または3章以上で同じ2軸以上の値が共通。"""
    rows = {n: _axes(value) for n, value in values.items()}
    keys = {n: re.sub(r"\s+", "", unicodedata.normalize("NFKC", v)) for n, v in values.items()}
    groups = []
    for n in sorted(rows):
        if n - 1 not in rows:
            continue
        common = {}
        for axis in AXES:
            shared = rows[n].get(axis, set()) & rows[n - 1].get(axis, set())
            if shared:
                common[axis] = shared
        start = n - 1
        repeated = set(common) if len(common) >= 3 else set()
        if keys[n] == keys[n - 1]:
            repeated.add("欄全体")
        if n - 2 in rows:
            triple = {k for k, v in common.items() if v & rows[n - 2].get(k, set())}
            if len(triple) >= 2:
                start = n - 2
                repeated.update(triple)
        if not repeated:
            continue
        if groups and groups[-1][1] >= start:
            first, _, prior = groups.pop()
            start = min(first, start)
            repeated.update(prior)
        groups.append((start, n, repeated))
    return [
        f"第{start}〜{end}章 反復候補（区間内で重なる要素: "
        + "・".join(k for k in (*AXES, "欄全体") if k in axes) + "）。連続場面・意図した固定は維持"
        for start, end, axes in groups
    ]
