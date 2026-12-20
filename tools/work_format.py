"""作品フォーマットの版履歴と _meta.md 内の記録。プロファイル定義とは独立。"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

CATALOG = Path(__file__).resolve().parents[1] / "_how_to.example" / "work_format.yaml"
BEGIN = "<!-- work-format:begin -->"
END = "<!-- work-format:end -->"
FIELDS = ("作成時の版", "適合確認済みの版", "最終現行化日", "最終診断日", "適用項目", "残る差分")
# 現行化診断が返す指摘ID。定義の綴り違いを「指摘なし」と扱わない。
AUDIT_IDS = frozenset("""
proposal_target proposal_synopsis proposal_appeal design_outline design_chapter_fields
design_chapter_dup design_volume design_state schedule_no_heading schedule_unreadable
schedule_missing_entry config_table inspection_flags config_chapter_status character_structure
world_glossary meta_form contract_selected contract_showing contract_mix meta_yaml
profile_config profile_config_blank format_manifest_invalid format_manifest_missing
profile_chapter profile_chapter_blank profile_chapter_extra profile_chapter_extra_blank
""".split())
IMPACTS = {
    "none": "本文への直接的な影響なし",
    "future": "今後の執筆に影響",
    "compare": "既稿との照合が必要",
    "author": "作者判断が必要",
}
FILES = {"proposal.md", "config.md", "design_specification.md", "world.md",
         "character.md", "_meta.md", "_meta.yaml"}


class Versions(dict[str, dict]):
    """版の辞書と、実際に読み込んだ定義ファイル。"""

    def __init__(self, path: Path):
        super().__init__()
        self.source = path.resolve()


def load_versions(path: Path = CATALOG) -> Versions:
    """各版の項目を復元。後の版の変更を旧版に遡及させない。"""
    data = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or set(data) != {"versions"} or not isinstance(data["versions"], list):
        raise ValueError("作品版の versions が必要です")
    versions = Versions(path)
    items = {}
    previous = (-1, -1)
    for release in data["versions"]:
        if not isinstance(release, dict) or set(release) - {"version", "add", "change", "remove"}:
            raise ValueError("作品版の定義が不正です")
        version = release.get("version")
        if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+", version):
            raise ValueError("版番号は文字列 major.minor で指定してください")
        number = tuple(map(int, version.split(".")))
        if number <= previous:
            raise ValueError("版番号の重複または順序違反")
        previous = number
        seen = set()
        for op in ("add", "change", "remove"):
            entries = release.get(op, {})
            if not isinstance(entries, dict):
                raise ValueError(f"{op} は項目名と定義の対応表です")
            for key, spec in entries.items():
                if not isinstance(key, str) or not re.fullmatch(r"[a-z][a-z0-9_]*", key):
                    raise ValueError(f"項目名が不正です: {key}")
                if key in seen or (key in items) == (op == "add"):
                    raise ValueError(f"{version} {op} の対象が不正です: {key}")
                seen.add(key)
                if op == "remove":
                    if not isinstance(spec, str) or not spec.strip():
                        raise ValueError(f"{key} の廃止手順が必要です")
                    del items[key]
                    continue
                validate_item(key, spec)
                items[key] = spec
        if not items or not seen:
            raise ValueError(f"{version} の項目が空です")
        versions[version] = items.copy()
    if not versions:
        raise ValueError("版履歴が空です")
    return versions


def validate_item(key: str, spec: dict) -> None:
    if not isinstance(spec, dict) or set(spec) - {"file", "when", "check", "section", "migration", "impact"}:
        raise ValueError(f"{key} の定義が不正です")
    if spec.get("impact", "author") not in tuple(IMPACTS):
        raise ValueError(f"{key} の本文への影響区分が不正です")
    if spec.get("file") not in FILES or spec.get("when", "always") not in (
        "always", "written", "selected", "contract", "optional", "recommended", "new"
    ):
        raise ValueError(f"{key} の対象が不正です")
    if not isinstance(spec.get("migration"), str) or not spec["migration"].strip():
        raise ValueError(f"{key} の移行手順が必要です")
    checks = spec.get("check", [])
    section = spec.get("section", "")
    if (not isinstance(checks, list) or not all(isinstance(c, str) and c in AUDIT_IDS for c in checks)
            or not isinstance(section, str) or bool(checks) == bool(section.strip())):
        raise ValueError(f"{key} は診断項目か節名の片方を指定してください")


def parse_record(text: str) -> dict[str, str]:
    if BEGIN not in text and END not in text:
        return {}
    if text.count(BEGIN) != 1 or text.count(END) != 1 or text.index(END) < text.index(BEGIN):
        raise ValueError("作品フォーマット情報の印が重複または破損しています")
    block = text.split(BEGIN)[1].split(END)[0].strip().splitlines()
    if not block or block[0] != "### 作品フォーマット情報":
        raise ValueError("作品フォーマット情報の見出しが不正です")
    result = {}
    for line in block[1:]:
        name, _, value = line.removeprefix("- ").partition(": ")
        if name not in FIELDS or name in result or not value.strip():
            raise ValueError("作品フォーマット情報の記録が不正です")
        result[name] = value.strip()
    if set(result) != set(FIELDS):
        raise ValueError("作品フォーマット情報が不完全です")
    return result


def visible_markdown(text: str, *, for_insert: bool = False) -> str:
    """コメント・コードフェンスを空白に置換し、元の文字位置と改行を保つ。"""
    result = []
    fence = ""
    comment = False
    for line in text.splitlines(keepends=True):
        opening = None if comment or fence else re.match(r"^ {0,3}(\x60{3,}|~{3,})", line)
        if opening or fence:
            if opening:
                fence = opening[1]
            elif re.fullmatch(r" {0,3}" + fence + fence[0] + r"*[ \t]*", line.rstrip("\r\n")):
                fence = ""
            result.append(re.sub(r"[^\r\n]", " ", line))
            continue
        start = 0
        while start < len(line):
            pos = start if comment else line.find("<!--", start)
            if pos < 0:
                result.append(line[start:])
                break
            result.append(line[start:pos])
            end = line.find("-->", pos if comment else pos + 4)
            comment = end < 0
            start = len(line) if comment else end + 3
            result.append(re.sub(r"[^\r\n]", " ", line[pos:start]))
    if for_insert and (comment or fence):
        raise ValueError("未閉鎖のコメントまたはコードフェンスがあるため版情報を挿入できません")
    return "".join(result)


def put_record(text: str, record: dict[str, str]) -> str:
    """管理範囲だけを更新し、既存の行の改行コードは維持する。"""
    newline = "\r\n" if "\r\n" in text else "\n"
    block = newline.join([BEGIN, "### 作品フォーマット情報",
                       *(f"- {name}: {record.get(name, '—')}" for name in FIELDS), END])
    if parse_record(text):
        if visible_markdown(text).count("### 作品フォーマット情報") != 1:
            raise ValueError("作品フォーマット情報の見出しが重複しています")
        return text[:text.index(BEGIN)] + block + text[text.index(END) + len(END):]
    from novel_meta_check import SLOT_BY_KEY, _slot_of

    visible = visible_markdown(text, for_insert=True)
    heads = [m for m in re.finditer(r"(?m)^##[ \t]+[^\r\n]*", visible)
             if _slot_of(m[0]) == SLOT_BY_KEY["I.1"]]
    if len(heads) != 1 or "### 作品フォーマット情報" in visible:
        raise ValueError("内部メタの執筆フェーズ節を一意に特定できません。先にメタ構造を確認してください")
    following = re.compile(r"(?m)^#{1,3}[ \t]+").search(visible, heads[0].end())
    pos = following.start() if following else len(text)
    return text[:pos] + newline + block + newline * 2 + text[pos:]
