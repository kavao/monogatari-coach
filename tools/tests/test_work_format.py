"""本番の版定義で段階移行を検証する。"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import novel_meta_check as meta
import novel_work_format as cli
import work_format as fmt


@pytest.fixture
def work(tmp_path):
    w = tmp_path / "novels" / "001_試験"
    w.mkdir(parents=True)
    files = {
        "config.md": "## 基本情報\n|項目|内容|\n|---|---|\n| novel_ID | 001 |\n"
                     "| METRON | OFF |\n| CHRONOS | OFF |\n| AUDIT_LOG | ON |\n",
        "proposal.md": "ターゲット層: 一般\n## あらすじ\n兄を探しに出る。\n## 作品の魅力\n兄の秘密\n",
        "design_specification.md": "## 章構成\n### 第1章 旅立ち\n**分量目安**：4000字\n"
                                   "**状態変化**: 兄の居場所が分かる\n1. 兄から届いた手紙を開く。\n",
        "character.md": "# 登場人物プロフィール\n\n## 試験 太郎（しけん たろう）\n- **名前**: 試験 太郎\n"
                        "- **身長**: 170cm\n- **外見**: 黒髪を耳の上で短く刈り、丸い赤縁の眼鏡を掛けている。\n- **外見の個性**:\n  - 赤い眼鏡\n  - 細い眉\n  - 丸い顔\n"
                        "- **性格**: 慎重で、初対面の人には人見知りをする。\n- **一人称**: 僕\n- **口調**: 誰にでも丁寧に話す。\n- **目標**: 行方が分からなくなった兄を捜す。\n",
        "world.md": "# 世界観\n\n## 用語\n\n| 用語ID | 正式名称 | 種別 | 定義・適用範囲 | 許容表記・略称 | 避ける表記 | 備考 |\n"
                    "|---|---|---|---|---|---|---|\n",
        "_meta.yaml": "schema_version: 1\n",
        "_meta.md": meta.init_text().replace("## 3.5 Plan Mode Gate B 記録",
                                              "## 3.5 Plan Mode Gate B 記録\n- **現行化**: 契約見送り（2026-12-21）"),
    }
    for name, text in files.items():
        (w / name).write_text(text, encoding="utf8")
    return w


def add_plan(work, expectation, scenes=None):
    path = work / "design_specification.md"
    original = path.read_text(encoding="utf8").split("## 読者の期待と回収計画")[0]
    scenes = scenes or ["兄の失踪を聞く", "手紙を受け取る", "封を切る", "兄の居場所を知る"]
    plan = ("## 読者の期待と回収計画\n| 読者の期待 | 提示 | 最初の回収 | 途中の変化 | 本格的な回収 |\n"
            "| --- | --- | --- | --- | --- |\n| " + expectation + " | "
            + " | ".join("第1章 " + scene for scene in scenes) + " |\n")
    path.write_text(plan + original, encoding="utf8")


@pytest.fixture
def versions(tmp_path):
    path = tmp_path / "versions.yaml"
    path.write_text(fmt.CATALOG.read_text(encoding="utf8"), encoding="utf8")
    return fmt.load_versions(path)


def test_read_only_and_scan(work, capsys):
    before = {p: p.read_bytes() for p in work.iterdir()}
    assert cli.main([str(work), "--dry-run", "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["created"] == "不明" and result["recorded"] == "—"
    assert result["actual"] == "1.0", result["issues"]
    assert "profile_config" in result["skipped"]
    assert cli.main(["--scan-all", "--novels-dir", str(work.parent), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["actual"] == "1.0"
    assert before == {p: p.read_bytes() for p in work.iterdir()}
    with pytest.raises(SystemExit):
        cli.main(["--scan-all", "--apply"])


def test_upgrade_in_stages(work, versions):
    path = work / "_meta.md"
    before = path.read_bytes()
    result = cli.save(work, versions, [])
    assert result["actual"] == "1.0", result["issues"]
    assert all(i["kind"] == "optional" for i in result["issues"])
    assert Path(result["backup"]).read_bytes() == before
    assert "backup" not in cli.save(work, versions, [])
    with (work / "proposal.md").open("a", encoding="utf8") as out:
        out.write("## 読者の期待\n失踪した兄の行方が分かる。\n")
    result = cli.save(work, versions, ["expectation"])
    assert result["state"] == "部分更新"
    assert result["saved"]["適合確認済みの版"] == "1.0"
    assert "payoff" in result["saved"]["残る差分"]
    design = work / "design_specification.md"
    with design.open("a", encoding="utf8") as out:
        out.write("## 読者の期待と回収計画\n<!-- 未記入 -->\n")
    with pytest.raises(ValueError):
        cli.save(work, versions, ["payoff"])
    add_plan(work, "失踪した兄の行方が分かる。")
    world = work / "world.md"
    original = world.read_bytes()
    world.unlink()
    assert cli.diagnose(work, versions)["mismatch"]
    world.write_bytes(original)
    final = cli.save(work, versions, ["payoff"])
    assert final["saved"]["適合確認済みの版"] == "1.1"
    assert final["history"][-1]["remaining"] == []
    assert final["saved"]["作成時の版"] == "不明"
    assert path.read_text(encoding="utf8").count(fmt.BEGIN) == 1
    assert meta.check_text(path.read_text(encoding="utf8")).form == "new"


@pytest.mark.parametrize("expectation,scenes", [
    ("追放された薬師が辺境の村をどう救うのか知りたい。",
     ["村に病が広がる", "最初の患者を救う", "村人が薬草を育てる", "全戸に薬が届く"]),
    ("母は本当に娘の絵を見なかったのか知りたい。",
     ["娘が母は来なかったと語る", "半券を見つける", "娘の確信が揺らぐ", "来場は明かさず娘が母のために絵を飾る"]),
])
def test_reader_payoffs(work, versions, expectation, scenes):
    with (work / "proposal.md").open("a", encoding="utf8") as out:
        out.write("## 読者の期待\n- " + expectation + "\n")
    add_plan(work, expectation, scenes)
    path = work / "design_specification.md"
    text = path.read_text(encoding="utf8").replace("第1章 " + scenes[-1], "第7章 " + scenes[-1])
    path.write_text(text, encoding="utf8")
    result = cli.diagnose(work, versions)
    assert result["state"] == "部分更新"
    assert any("第7章" in issue["reason"] for issue in result["issues"])
    text += "\n### 第7章 結末\n**分量目安**：4000字\n**状態変化**: 結末を迎える\n1. " + scenes[-1] + "。\n"
    path.write_text(text, encoding="utf8")
    assert "payoff" in cli.diagnose(work, versions)["passed"]
    path.write_text(text.replace(expectation, "別の期待"), encoding="utf8")
    assert "payoff" not in cli.diagnose(work, versions)["passed"]


@pytest.mark.parametrize("value", ["", "- 指定なし", "第一章で会う", "兄の行方\n- 指定なし", "確認待ち", "仮説：兄の行方", "指定なし", "第2章で兄に会う",
                                   "未検討", "兄の行方\n## 読者の期待\n兄の行方"])
def test_unconfirmed_expectations(work, versions, value):
    with (work / "proposal.md").open("a", encoding="utf8") as out:
        out.write(f"## 読者の期待\n{value}\n")
    assert "expectation" not in cli.diagnose(work, versions)["passed"]


@pytest.mark.parametrize("before,after,reason", [
    ("兄の失踪を聞く", "確認待ち", "確認待ち"),
    ("兄の失踪を聞く", "未返答", "確認待ち"),
    ("兄の失踪を聞く", "仮説：旅立つ", "確認待ち"),
    ("兄の失踪を聞く", "と第2章", "章と出来事"),
    ("## 章構成", "補足のメモ\n## 章構成", "5列"),
    ("## 章構成", "## 3. 全体の章構成", None),
    ("兄の失踪を聞く", "仮説を検証する", None),
])
def test_payoff_boundaries(work, versions, before, after, reason):
    with (work / "proposal.md").open("a", encoding="utf8") as out:
        out.write("## 読者の期待\n- 兄の行方\n")
    add_plan(work, "兄の行方")
    path = work / "design_specification.md"
    path.write_text(path.read_text(encoding="utf8").replace(before, after), encoding="utf8")
    result = cli.diagnose(work, versions)
    if reason:
        assert any(i["id"] == "payoff" and reason in i["reason"] for i in result["issues"])
    else:
        assert "payoff" in result["passed"]


@pytest.mark.parametrize("prefixes", [("", ""), ("- ", ""), ("", "* "), ("- ", "* ")])
def test_explicitly_unfixed(work, versions, prefixes):
    for name, heading in [("proposal.md", "読者の期待"), ("design_specification.md", "読者の期待と回収計画")]:
        path = work / name
        prefix = prefixes[0 if name == "proposal.md" else 1]
        section = f"## {heading}\n{prefix}指定なし（検討済み・固定しない）\n"
        original = path.read_text(encoding="utf8")
        path.write_text(original + section if name == "proposal.md" else section + original, encoding="utf8")
    assert cli.diagnose(work, versions)["actual"] == "1.1"


def test_new_work_and_corruption(work, versions):
    path = work / "_meta.md"
    text = fmt.put_record(path.read_text(encoding="utf8"), {"作成時の版": "1.1"})
    path.write_text(text, encoding="utf8")
    result = cli.diagnose(work, versions)
    assert {i["id"] for i in result["issues"] if i["kind"] == "gap"} >= {"expectation", "payoff"}
    assert cli.save(work, versions, [])["saved"]["作成時の版"] == "1.1"
    path.write_text(text + fmt.BEGIN, encoding="utf8")
    before = path.read_bytes()
    assert cli.main([str(work), "--apply"]) == 2
    assert path.read_bytes() == before


def test_history(tmp_path):
    path = tmp_path / "history.yaml"
    data = fmt.CATALOG.read_text(encoding="utf8") + """
  - version: "1.2"
    change:
      proposal: {file: proposal.md, section: 要約, migration: 要約を確認}
    remove:
      status: 設定を保全して検査対象から外す
"""
    path.write_text(data, encoding="utf8")
    versions = fmt.load_versions(path)
    assert "status" in versions["1.0"] and "status" not in versions["1.2"]
    assert "section" not in versions["1.0"]["proposal"]
    path.write_text(data.replace('"1.2"', '"1.0"'), encoding="utf8")
    with pytest.raises(ValueError):
        fmt.load_versions(path)


def test_blank_proposal_and_mixed_endings(work):
    path = work / "_meta.md"
    raw = b"\xef\xbb\xbf" + path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n", 4)
    path.write_bytes(raw)
    (work / "proposal.md").write_text("ターゲット層: 一般\n## あらすじ\n\n## 作品の魅力\n兄の秘密", encoding="utf8")
    result = cli.save(work, fmt.load_versions(), [])
    assert result["actual"] is None
    assert any(i["id"] == "proposal" for i in result["issues"])
    assert Path(result["backup"]).read_bytes() == raw
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")
    assert b"\r\n" in path.read_bytes()
    assert "backup" not in cli.save(work, fmt.load_versions(), [])


def test_inflight_reflection_blocks_save(work):
    sr = work / "_work" / "story_reflection"
    sr.mkdir(parents=True)
    (sr / "op.json").write_text(json.dumps({"status": "prepared"}), encoding="utf8")
    before = (work / "_meta.md").read_bytes()
    with pytest.raises(meta.MetaError):
        cli.save(work, fmt.load_versions(), [])
    assert (work / "_meta.md").read_bytes() == before


def test_old_work_meta_init_does_not_claim_creation_version(tmp_path):
    path, _ = meta.create_initial_meta(tmp_path)
    assert not fmt.parse_record(path.read_text(encoding="utf8"))


def test_scan_includes_unmatched_works(work, capsys):
    old = work.parent / "002_旧作"
    old.mkdir()
    (old / "_meta.md").write_text("旧作", encoding="utf8")
    assert cli.main(["--scan-all", "--novels-dir", str(work.parent), "--json"]) == 0
    current, previous = json.loads(capsys.readouterr().out)
    assert current["state"] == "旧版相当"
    assert previous["state"] == "適合未確認"
    assert not (old / "config.md").exists()


def test_status_and_migration_keep_version():
    status = "- **次回のタスク**: 章構成の確認"
    text = meta.init_text().replace("## 1. 執筆フェーズ・ステータス", "## 1. 執筆フェーズ・ステータス\n" + status)
    stamped = fmt.put_record(text, {"作成時の版": "1.0"})
    assert stamped.index(status) < stamped.index(fmt.BEGIN) < stamped.index("## 1.5")
    assert fmt.parse_record(meta.migrate_text(stamped).text) == fmt.parse_record(stamped)
    assert meta.machine_records(text) == meta.machine_records(stamped)


def test_cli_save_and_repeat(work, capsys):
    args = [str(work), "--updated", "world", "--json"]
    assert cli.main([*args, "--dry-run"]) == 0
    plan = json.loads(capsys.readouterr().out)["preview"]
    assert cli.main([*args, "--apply"]) == 0
    assert json.loads(capsys.readouterr().out)["saved"] == plan
    assert plan["最終現行化日"] == plan["最終診断日"] != "—"
    assert cli.main([*args, "--apply"]) == 0
    assert "backup" not in json.loads(capsys.readouterr().out)
    assert cli.main(["--scan-all", "--novels-dir", str(work.parent)]) == 0
    assert "旧版相当" in capsys.readouterr().out


def test_partial_at_intermediate_version(work, versions):
    versions["1.2"] = dict(versions["1.1"], viewpoint={
        "file": "proposal.md", "section": "視点", "when": "new", "migration": "視点を記入"})
    # 過去の現行化日だけでは、その後の版を部分更新としない。
    cli.save(work, versions, ["world"])
    old = cli.diagnose(work, versions)
    assert old["state"] == "旧版相当"
    assert [r["state"] for r in old["history"]] == ["適合済み", "未適用", "未適用"]
    with (work / "proposal.md").open("a", encoding="utf8") as out:
        out.write("## 読者の期待\n兄の行方を知る。\n")
    row = cli.diagnose(work, versions)
    assert row["state"] == "部分更新" and row["actual"] == "1.0"
    assert [r["state"] for r in row["history"]] == ["適合済み", "部分更新", "未適用"]
    assert row["history"][1]["applied"] == ["expectation"]
    assert row["history"][2]["remaining"] == ["payoff", "viewpoint"]
    add_plan(work, "兄の行方を知る。")
    row = cli.diagnose(work, versions)
    assert row["state"] == "旧版相当" and row["actual"] == "1.1"


def test_change_and_retirement(work, versions):
    with (work / "proposal.md").open("a", encoding="utf8") as out:
        out.write("## 読者の期待\n兄の行方を知る。\n")
    rules = versions["1.1"].copy()
    del rules["expectation"]
    rules["payoff"] = dict(rules["payoff"], when="always")
    versions["1.2"] = rules
    row = cli.diagnose(work, versions)
    assert row["history"][1]["state"] == "部分更新"
    assert row["history"][2]["removed"] == ["expectation"]
    assert row["state"] == "旧版相当"
    assert any(i["id"] == "payoff" and i["kind"] == "gap" for i in row["issues"])
    versions["1.3"] = dict(rules, payoff=dict(rules["payoff"], when="optional"))
    assert cli.diagnose(work, versions)["actual"] == "1.3"


def test_impact_by_item(work):
    for name in ("world.md", "_meta.yaml", "proposal.md"):
        (work / name).unlink()
    def impacts():
        return {i["id"]: i["impact"] for i in cli.diagnose(work, fmt.load_versions())["issues"]}
    assert impacts()["world"] == "今後の執筆に影響"
    folder = work / "_novel_text"
    folder.mkdir()
    (folder / "novel_text01.md").write_text("　封筒を開いた。", encoding="utf8")
    result = impacts()
    assert result["world"] == "既稿との照合が必要"
    assert result["proposal"] == "作者判断が必要"
    assert result["image_meta"] == "本文への直接的な影響なし"
    with pytest.raises(ValueError):
        fmt.validate_item("world", {"impact": "unknown"})


def test_no_baseline_even_with_partial_progress(work, versions):
    (work / "world.md").unlink()
    with (work / "proposal.md").open("a", encoding="utf8") as out:
        out.write("## 読者の期待\n兄の行方を知る。\n")
    row = cli.diagnose(work, versions)
    assert row["actual"] is None and row["state"] == "適合未確認"
    assert row["history"][1]["state"] == "部分更新"


@pytest.mark.parametrize("text,empty", [
    ("## 作品の魅力\n本文\n## 作品の魅力\n", True),
    ("## 魅力的な悪役\n本文\n## 作品の魅力\n", True),
    ("## 魅力的な悪役\n## 作品の魅力\n本文", False),
    ("## 魅力的な悪役\n本文", True),
    ("**魅力**\n\n<!-- 補足 -->\n\n本文", False),
    ("**魅力**\n\n- **その他**: 本文", True),
    ("## 魅力の3要素\n本文", False),
    ("## 魅力とセールスポイント\n本文", False),
    ("## 3. 作品の魅力\n### 1. 主人公\n本文", False),
])
def test_appeal_headings(text, empty):
    assert cli._empty_heading(text, "魅力") is empty


def test_meta_headings_and_synopsis():
    assert not cli._empty_heading("## あらすじ案\n本文", "あらすじ")
    assert cli._empty_heading("## 3.7 見せ方軸\n本文\n## 3.7 見せ方軸\n", "見せ方軸")
    assert not cli._empty_heading("- **ターゲット層**: 一般", "ターゲット層")


@pytest.mark.parametrize("start,end", [("<!--", "-->"), ("~~~md", "~~~"),
                                        ("\x60\x60\x60\x60md", "\x60\x60\x60\x60")])
def test_insert_after_hidden_headings(start, end):
    heading = "## 1. 執筆フェーズ・ステータス"
    head = f"{heading}\r\n{start}\r\n# 例\r\n{heading}\r\n### 作品フォーマット情報\r\n"
    with pytest.raises(ValueError, match="未閉鎖"):
        fmt.put_record(head, {})
    prefix = head + end + "\r\n- 状況\r\n"
    result = fmt.put_record(prefix + "### 章別文字数\r\n", {})
    assert result.startswith(prefix)
    assert result.index(end) < result.index(fmt.BEGIN) < result.index("### 章別文字数")
    assert fmt.put_record(result, {}) == result


def test_catalog_source_matches_input(work, versions, tmp_path):
    assert cli.diagnose(work, versions)["catalog"] == (tmp_path / "versions.yaml").resolve().as_posix()
    assert cli.diagnose(work, fmt.load_versions())["catalog"] == "_how_to.example/work_format.yaml"
    assert cli.diagnose(work, dict(versions))["catalog"] is None
