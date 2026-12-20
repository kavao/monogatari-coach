"""作品の版を比較する。書き込みは単作の _meta.md の版記録だけ。"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

import yaml

import novel_meta_check as meta
import novel_migration_audit as audit
import novel_project_check as project
import work_format as fmt


def _has_content(text: str) -> bool:
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    for line in text.splitlines():
        value = line.strip().strip("- *|　")
        if not value or value.startswith("#") or value in {"未記入", "未検討", "未定", "TBD", "TODO", "—", "仮"}:
            continue
        if not value.endswith((":", "：")) and re.search(r"\w", value):
            return True
    return False


def _section_state(text: str, title: str) -> str:
    text = fmt.visible_markdown(text)
    sections = re.split(r"(?m)^#{1,6}[ \t]+(.+?)\s*$", text)
    bodies = [sections[i + 1] for i in range(1, len(sections), 2)
              if re.sub(r"^[\d.]+[ \t]*", "", sections[i]) == title]
    if not bodies:
        return "gap"
    return "ok" if len(bodies) == 1 and _has_content(bodies[0]) else "confirm"


def _empty_heading(text: str, label: str) -> bool:
    """同名欄をすべて確認する。別の見出しや次のラベルの値を借りない。"""
    title = {
        "魅力": (r"(?:本作の|作品の)?(?:[\d一二三四五]+つの)?魅力"
               r"(?:の[\d一二三四五]+要素|とセールスポイント)?"),
        "あらすじ": r"(?:作品の)?あらすじ案?",
        "ターゲット層": r"(?:想定)?ターゲット層",
    }.get(label, re.escape(label))
    field = re.compile(r"(?:[\d.]+[、.)）]?\s*)?" + title + r"(?:\s*[（(].*?[）)])?")
    lines = fmt.visible_markdown(text).splitlines()
    found = False
    for index, line in enumerate(lines):
        if label not in line:
            continue
        heading = re.match(r"^(#{1,6})[ \t]+", line)
        value = line[heading.end():] if heading else line
        value = value.strip().strip("#*- |　")
        name, _, inline = value.replace("：", ":").replace("|", ":").partition(":")
        if not field.fullmatch(name.strip("* 　")):
            continue
        found = True
        if _has_content(inline):
            continue
        body = []
        for following in lines[index + 1:]:
            other = re.match(r"^(#{1,6})[ \t]+", following)
            if other and (not heading or len(other[1]) <= len(heading[1])):
                break
            if not heading and re.match(r"^\s*(?:[-*]\s+)?(?:\*\*[^*]+\*\*|[^：:|]+[：:]|\|)", following):
                break
            body.append(following)
            if not heading and following.strip():
                break
        if not _has_content("\n".join(body)):
            return True
    return not found


def _check(spec, files, findings):
    item = files[spec["file"]]
    if item.state == "missing" and spec["file"] == "_meta.yaml" and any(
        f.id == "meta_yaml" and f.file == "_meta.yml" for f in findings
    ):
        return "confirm", "_meta.yml を使用中"
    if item.state == "missing":
        return "gap", "ファイルなし"
    if item.state != "ok" or not _has_content(item.text):
        return "confirm", "読取不可または内容なし"
    if spec["file"] == "_meta.yaml":
        try:
            values = yaml.safe_load(item.text)
        except yaml.YAMLError:
            return "confirm", "YAML の書式を確認"
        if not isinstance(values, dict) or not values:
            return "confirm", "画像メタの設定なし"
    if "section" in spec:
        state = _section_state(item.text, spec["section"])
        return state, spec["section"] + (" の節なし" if state == "gap" else " の内容・重複を確認")
    hits = [f for f in findings if f.id in spec["check"]]
    if hits:
        return ("gap" if any(f.severity == "gap" for f in hits) else "confirm",
                " / ".join(f.message for f in hits))
    # 見出しだけの欄は、構造の診断に通っても確認済みとしない。
    required = {"proposal_synopsis": "あらすじ", "proposal_appeal": "魅力",
                "proposal_target": "ターゲット層", "contract_showing": "見せ方軸",
                "contract_mix": "表現ミックス"}
    for check in spec["check"]:
        if check in required and _empty_heading(item.text, required[check]):
            return "confirm", required[check] + " の内容を確認"
    if "design_volume" in spec["check"]:
        blocks, _ = audit.parse_chapter_blocks(item.text)
        for number, body in blocks.items():
            for label in ("分量目安", "状態変化"):
                if not any(label in line and _has_content(line.split(label, 1)[1].strip("* ：:|"))
                           for line in body.splitlines()):
                    return "confirm", f"第{number}章の{label}の内容を確認"
    return "ok", ""


def diagnose(work: Path, versions: dict, *, updated=()) -> dict:
    work = work.resolve()
    files = {name: audit.read_file(work / name) for name in sorted(fmt.FILES)}
    written = sorted(project._written_chapter_map(project._novel_text_files(work)))
    common, leaves, profile = audit.inspect_format(work, files)
    schedule = audit.inspect_schedule(files["design_specification.md"].text, written)
    findings = common + schedule["findings"]
    error = ""
    try:
        record = fmt.parse_record(files["_meta.md"].text or "")
    except ValueError as exc:
        record, error = {}, str(exc)
    created = record.get("作成時の版", "不明")
    recorded = record.get("適合確認済みの版", "—")
    if created not in {*versions, "不明"} or recorded not in {*versions, "—"}:
        error = "未対応の版が記録されています"
    latest = next(reversed(versions))
    order = list(versions)
    declined = any(f.id == "contract_declined" for f in findings)
    selected = bool(profile["active_profiles"]) or (bool(leaves) and not declined and not profile["manifest"])
    conditions = {"written": bool(written), "contract": not declined,
                  "selected": selected, "recommended": selected}
    # 過去の記録日時には依存せず、同じ作品を各版の定義に照らす。
    history = []
    compatible = []
    previous = {}
    introduced = {}
    created_index = order.index(created) if created in versions else -1
    for index, (version, rules) in enumerate(versions.items()):
        issues, passed, skipped, delta = [], [], [], []
        for key, spec in rules.items():
            when = spec.get("when", "always")
            if key not in previous or previous[key].get("when", "always") != when:
                introduced[key] = index
            if not conditions.get(when, True):
                skipped.append(key)
                continue
            if previous.get(key) != spec and when not in {"optional", "recommended"}:
                delta.append(key)
            state, reason = _check(spec, files, findings)
            if state == "ok":
                passed.append(key)
                continue
            legacy = when == "new" and created_index < introduced[key]
            optional = when in {"optional", "recommended"} or legacy
            impact = spec.get("impact", "author")
            if impact == "compare" and not written:
                impact = "future"
            issues.append(dict(id=key, file=spec["file"], kind="optional" if optional else state,
                               reason=reason, migration=spec["migration"], legacy=legacy,
                               impact=fmt.IMPACTS[impact]))
        # 適合は累積条件、進捗はこの版で追加・変更した項目だけで測る。
        remaining = [i["id"] for i in issues if i["kind"] != "optional" or i["legacy"]]
        applied = [key for key in delta if key in passed]
        if not remaining:
            compatible.append(version)
            status = "適合済み"
        elif not index:
            status = "適合未確認"
        elif len(applied) == len(delta):
            status = "前版からの差分あり"
        elif applied:
            status = "部分更新"
        else:
            status = "未適用"
        history.append(dict(version=version, state=status, delta=delta, applied=applied,
                            remaining=remaining, removed=sorted(previous.keys() - rules.keys())))
        previous = rules
    actual = compatible[-1] if compatible else None
    unknown = set(updated) - set(passed)
    if unknown:
        raise ValueError("未確認・対象外の項目は適用済みにできません: " + ", ".join(sorted(unknown)))
    mismatch = recorded != "—" and recorded not in compatible
    # 後続版で廃止・置換された条件を現在の部分更新に含めない。
    start = order.index(actual) + 1 if actual else 1
    pending_changes = {key for release in history[start:] for key in release["delta"]
                       if rules.get(key) == versions[release["version"]][key] and key not in skipped}
    # 適合済みの版がなければ、後続版の進捗は history にだけ示す。
    partial = actual is not None and bool(pending_changes.intersection(passed))
    if error or mismatch:
        state = "記録要確認"
    elif actual == latest:
        state = "最新相当"
    elif partial:
        state = "部分更新"
    elif actual:
        state = "旧版相当"
    else:
        state = "適合未確認"
    profile_info = profile["manifest"] or {}
    source = getattr(versions, "source", None)
    if source and source.is_relative_to(audit.repo_root()):
        source = source.relative_to(audit.repo_root())
    return dict(work=work.name, created=created, recorded=recorded, actual=actual, latest=latest,
                state=state, history=history, mismatch=mismatch, error=error, record=record, passed=passed,
                skipped=skipped, issues=issues, profile_source=profile_info.get("source_kind"),
                catalog=source.as_posix() if source else None, written=written,
                impact="本文変更なし")


def planned_record(report, updated):
    old = report["record"]
    today = date.today().isoformat()
    if report["error"]:
        raise ValueError(report["error"])
    return {
        "作成時の版": report["created"],
        "適合確認済みの版": report["actual"] or "—",
        "最終現行化日": today if updated else old.get("最終現行化日", "—"),
        "最終診断日": today,
        "適用項目": "、".join(report["passed"]) or "—",
        "残る差分": "、".join(i["id"] + "(" + i["kind"] + ")" for i in report["issues"]) or "—",
    }


def save(work, versions, updated):
    if (work / "_meta.md").is_symlink():
        raise ValueError("リンク先の _meta.md は更新できません")
    with meta._StoryReflectionGuard(work):
        path, text, raw = meta._read_meta(work)
        report = diagnose(work, versions, updated=updated)
        record = planned_record(report, updated)
        output = fmt.put_record(raw.decode("utf-8"), record)
        after = output.replace("\r\n", "\n")
        if fmt.parse_record(after) != record or meta.check_text(after).form != meta.check_text(text).form:
            raise ValueError("版情報の検証に失敗しました")
        if meta.machine_records(text) != meta.machine_records(after):
            raise ValueError("版記録以外の機械記録が変化しました")
        if text != after:
            if path.read_bytes() != raw:
                raise ValueError("診断後に _meta.md が変更されました")
            report["backup"] = str(meta._backup(work, raw))
            meta._write(path, output, "")
            if fmt.parse_record(path.read_text(encoding="utf-8-sig")) != record:
                raise ValueError("保存した版情報が一致しません")
        report["saved"] = record
        return report


def show(row):
    print(f"{row['work']}  作成 {row['created']} / 記録 {row['recorded']} / "
          f"実態 {row['actual'] or '未確認'} / 最新 {row['latest']}  {row['state']}")
    print(f"  {row['impact']} / プロファイル {row['profile_source'] or '未使用・未取得'}")
    for release in row["history"]:
        total = len(release["delta"])
        count = f"（追加・変更 {len(release['applied'])}/{total}）" if total else ""
        print(f"  {release['version']}  {release['state']}{count}")
    if row["error"]:
        print("  要確認", row["error"])
    for item in row["issues"]:
        label = {"gap": "不足", "confirm": "要確認", "optional": "任意"}[item["kind"]]
        print(f"  {label} {item['file']} [{item['id']}] {item['impact']} / {item['reason']} → {item['migration']}")
    for key in ("preview", "saved"):
        if key in row:
            print("  保存済み" if key == "saved" else "  保存予定")
            for name, value in row[key].items():
                print(f"    {name}  {value}")
    if "backup" in row:
        print(f"  退避先  {row['backup']}")


def show_scan(rows):
    print(f"作品版一覧（読み取り専用） {len(rows)}作品")
    print("作品\t作成\t記録\t実態\t最新\t判定\t不足\t要確認\t任意\tプロファイル\t版別判定")
    for row in rows:
        groups = ["、".join(i["id"] for i in row["issues"] if i["kind"] == kind) or "—"
                  for kind in ("gap", "confirm", "optional")]
        print("\t".join([row["work"], row["created"], row["recorded"], row["actual"] or "未確認",
                         row["latest"], row["state"], *groups, row["profile_source"] or "—",
                         "、".join(r["version"] + " " + r["state"] for r in row["history"])]))



def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("work", nargs="?", type=Path)
    group.add_argument("--scan-all", action="store_true")
    parser.add_argument("--novels-dir", type=Path, default=audit.repo_root() / "novels")
    parser.add_argument("--json", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="版記録の保存予定を表示")
    mode.add_argument("--apply", action="store_true", help="単作の診断結果を _meta.md に保存")
    parser.add_argument("--updated", action="append", default=[], help="今回現行化した項目ID（複数指定可）")
    args = parser.parse_args(argv)
    if args.scan_all and (args.dry_run or args.apply or args.updated):
        parser.error("一覧は読み取り専用です")
    if args.updated and not (args.dry_run or args.apply):
        parser.error("--updated は --dry-run または --apply と組み合わせます")
    directory = args.novels_dir if args.scan_all else args.work
    if not directory.is_dir():
        parser.error(f"フォルダがありません: {directory}")
    try:
        versions = fmt.load_versions()
        rows = []
        for work in audit._iter_work_dirs(directory) if args.scan_all else [directory.resolve()]:
            if args.apply:
                row = save(work, versions, args.updated)
            else:
                row = diagnose(work, versions, updated=args.updated)
                if args.dry_run:
                    row["preview"] = planned_record(row, args.updated)
                    fmt.put_record(meta._read_meta(work)[1], row["preview"])
            rows.append(row)
        if args.json:
            print(json.dumps(rows if args.scan_all else rows[0], ensure_ascii=False, indent=2))
        elif args.scan_all:
            show_scan(rows)
        else:
            show(rows[0])
        return 0
    except (OSError, ValueError, meta.MetaError, yaml.YAMLError) as exc:
        print(f"作品版の確認失敗: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    from console_io import configure_stdio_utf8

    configure_stdio_utf8()
    raise SystemExit(main())
