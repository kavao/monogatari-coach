"""任意の人物ペア節を、人物見出しとチェックリストの語彙で照合する。"""

import re


def _key(name):
    return "".join(name.split())


def _names(headings):
    index = {}
    for i, heading in enumerate(headings):
        name = heading.split("（", 1)[0].strip()
        for alias in (name, name.split()[-1] if name else ""):
            if alias:
                index.setdefault(_key(alias), set()).add(i)
    return index


def _symmetry(a, b, spec):
    if a == b:
        return "一致"
    if (a in spec["clash"]) != (b in spec["clash"]):
        return "片側"
    if {a, b} == set(spec["complement"]):
        return "補完"
    return "ズレ"


def _direction(text, name, spec):
    text = re.sub(r"（[^（）]*）", "", text).strip()
    match = re.fullmatch(re.escape(name) + r"\s+(\S+)", text)
    if not match:
        return None
    parts = match[1].split("＋")
    valid = spec["directions"] + spec["clash"]
    if len(parts) <= 2 and all(d in valid for d in parts):
        return parts[0]
    return None


def _check_value(value, left, right, spec):
    fields = re.split(r"\s*[／/]\s*(?![^（）]*）)", value)
    if len(fields) != 3 or not fields[0].startswith("身体 ") or not fields[1].startswith("思い合い "):
        return "身体・双方の思い合い・対称を記入"
    body = re.sub(r"（[^（）]*）", "", fields[0][3:]).strip()
    if body != "無し":
        types, _, strength = body.rpartition("・")
        types = types.split("＋")
        if len(types) > 2 or not all(t in spec["types"] for t in types) or strength not in spec["strengths"]:
            return "身体の型・強度を確認"
    a = _direction(fields[1].removeprefix("思い合い ").strip(), left, spec)
    b = _direction(fields[2], right, spec)
    if not a or not b:
        return "左右の人物名と各人の向きを確認"
    if any(set(pair) == {a, b} for pair in spec["forbidden"]):
        return f"禁止組 {a}×{b}"
    expected = _symmetry(a, b, spec)
    suffix = re.findall(r"（(一致|ズレ|片側|補完)(?:・[^（）]+)?）", fields[2])
    if suffix != [expected]:
        return f"対称は「{expected}」"
    return None


def _pair_note(line):
    """ペア行の下に続く字下げ注記。組の記号が無い行だけを注記とみなす。"""
    return bool(line[:1] in " \t" and line.strip() and "×" not in line)


def chapter_context(text, chapter, heading):
    """章に両名が明示された組を優先する。略称等で特定できなければ原文を保つ。"""
    lines = text.splitlines(keepends=True)
    rows = set()
    notes = {}
    focus = set()
    active = False
    last_pair = None
    for i, line in enumerate(lines):
        if re.match(r"^#{1,2}\s", line):
            active = line.strip() == "## " + heading
            last_pair = None
        if not active:
            continue
        match = re.match(r"^\s*[-*]\s*([^×:：]+?)\s*×\s*([^×:：]+?)\s*[:：]", line)
        if match:
            rows.add(i)
            notes[i] = []
            last_pair = i
            if all(_key(name) in _key(chapter) for name in match.groups()):
                focus.add(i)
        elif last_pair is not None and _pair_note(line):
            notes[last_pair].append(i)
    if not rows:
        return text
    keep = focus or rows
    drop = set()
    for pair in rows:
        if pair not in keep:
            drop.add(pair)
            drop.update(notes.get(pair, ()))
    note = ("（設計用。場面の当事者だけに適用し、主となる組は一つ。"
            "章時点より後の発覚・自覚を先取りせず、分類語を本文に写さない。）\n")
    lines[min(keep)] = note + lines[min(keep)]
    return "".join(line for i, line in enumerate(lines) if i not in drop)


def check_pairs(text, headings, spec):
    """省略時は指摘なし。副型などで隣接する2行は同じ組として扱う。"""
    names = _names(headings)
    seen = set()
    active = found = False
    last_pair = False
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if re.match(r"^#{1,2}\s", line):
            active = line.strip() == "## " + spec["heading"]
            last_pair = False
            if active and found:
                yield f"{i+1}行 ペア節の重複"
            found |= active
            continue
        if not active or not line.strip() or line.strip().startswith("<!--"):
            continue
        match = re.fullmatch(r"\s*[-*]\s*([^×:：]+?)\s*×\s*([^×:：]+?)\s*[:：]\s*(.*)", line)
        if not match:
            if last_pair and _pair_note(line):
                continue
            yield f"{i+1}行 ペアは「- A×B: …」の形で記入"
            continue
        left, right, value = match.groups()
        last_pair = True
        prefix = f"{i+1}行 {left}×{right}"
        ids = [names.get(_key(name), set()) for name in (left, right)]
        if any(len(s) != 1 for s in ids):
            yield f"{prefix} 人物が未登録または同名で曖昧"
            continue
        a, b = (next(iter(s)) for s in ids)
        if a == b:
            yield f"{prefix} 同一人物"
            continue
        pair = tuple(sorted((a, b)))
        if pair in seen:
            yield f"{prefix} ペア重複（逆順を含む）"
            continue
        seen.add(pair)
        if a > b:
            yield f"{prefix} 人物表の登場順に並べる"
        if value.startswith("身体 ") and not re.search("[／/]", value) and i + 1 < len(lines):
            continuation = re.fullmatch(
                r"\s*[-*]\s*" + re.escape(left) + r"\s*×\s*" + re.escape(right)
                + r"\s*[:：]\s*(思い合い\s+.+)", lines[i+1]
            )
            if continuation:
                value += " ／ " + continuation[1]
                lines[i+1] = ""
        error = _check_value(value, left, right, spec)
        if error:
            yield f"{prefix} {error}"
