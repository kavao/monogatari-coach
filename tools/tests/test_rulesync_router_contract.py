from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[2]
RULES = ROOT / ".rulesync" / "rules"

# Codex CLI は AGENTS.md をルートから作業ディレクトリまで連結し、既定 32 KiB
# （project_doc_max_bytes）を超えた分を警告なしで切り捨てる。サブディレクトリの
# AGENTS.md や将来の追記の余地を残すため、生成後の見積もりは 24 KiB までとする。
CODEX_PROJECT_DOC_MAX_BYTES = 32 * 1024
AGENTS_MD_BUDGET_BYTES = 24 * 1024
# concepts.md は Claude / Cursor / Copilot では glob 条件付き、Kilo では常時読込になる。
# 日本語は UTF-8 で 1 字約 3 バイトなので、文字数ではなくバイト数で管理する。
CONCEPTS_MAX_BYTES = 24 * 1024


def load_rulesync_runner():
    spec = importlib.util.spec_from_file_location("monocri_rulesync_runner", ROOT / "tools" / "rulesync.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def frontmatter(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    return text.split("---", 2)[1]


def test_rulesync_target_owner_and_toolchain_are_fixed() -> None:
    config = json.loads((ROOT / "rulesync.jsonc").read_text(encoding="utf-8"))
    toolchain = json.loads((ROOT / "config" / "rulesync_toolchain.json").read_text(encoding="utf-8"))
    assert config["targets"][-1] == "agentsmd"
    assert config["delete"] is False
    assert toolchain["version"] == "43.18.2"
    assert toolchain["url"].endswith("/v43.18.2/rulesync-windows-x64.exe")
    assert toolchain["cache_path"] == ".tools/rulesync/43.18.2/rulesync.exe"
    assert re.fullmatch(r"[0-9a-f]{64}", toolchain["sha256"])


def test_router_and_constant_rules_stay_small() -> None:
    overview = RULES / "overview.md"
    concepts = RULES / "concepts.md"
    roots = [path for path in RULES.glob("*.md") if "root: true" in frontmatter(path)]
    assert roots == [overview]
    assert len(overview.read_text(encoding="utf-8").splitlines()) <= 250
    assert len(overview.read_text(encoding="utf-8")) <= 10_000
    assert len(concepts.read_text(encoding="utf-8").splitlines()) <= 200
    assert len(concepts.read_bytes()) <= CONCEPTS_MAX_BYTES
    assert 'globs: ["**/*"]' not in frontmatter(concepts)



def split_rule(path: Path) -> tuple[dict, str]:
    _, meta, body = path.read_text(encoding="utf-8").split("---", 2)
    return yaml.safe_load(meta) or {}, body


def estimate_agents_md_bytes() -> int:
    """agentsmd target が書く AGENTS.md の大きさを正本から多めに見積もる。

    AGENTS.md には root ルールの本文と、非 root ルールの参照リスト（パス・説明・glob）だけが入る。
    Rulesync の Windows バイナリは CI で動かせないため、生成物ではなく正本から見積もる。
    """
    header_overhead = 1024
    total = header_overhead
    for path in sorted(RULES.glob("*.md")):
        meta, body = split_rule(path)
        targets = meta.get("targets") or ["*"]
        if "*" not in targets and "agentsmd" not in targets:
            continue
        if meta.get("root"):
            total += len(body.encode("utf-8"))
            continue
        entry = f"@.agents/memories/{path.name} {meta.get('description', '')} {meta.get('globs', '')}"
        total += len(entry.encode("utf-8")) + 64
    return total


def test_generated_agents_md_fits_codex_project_doc_limit() -> None:
    assert AGENTS_MD_BUDGET_BYTES < CODEX_PROJECT_DOC_MAX_BYTES
    estimate = estimate_agents_md_bytes()
    assert estimate <= AGENTS_MD_BUDGET_BYTES, (
        f"AGENTS.md の見積もり {estimate} B が予算 {AGENTS_MD_BUDGET_BYTES} B を超えます。"
        "root ルール（overview.md）の本文を skill や非 root ルールへ移してください。"
    )


def test_local_agents_md_fits_codex_project_doc_limit() -> None:
    agents_md = ROOT / "AGENTS.md"
    if not agents_md.exists():
        pytest.skip("AGENTS.md は未生成（Git 管理外）")
    size = len(agents_md.read_bytes())
    assert size <= AGENTS_MD_BUDGET_BYTES, (
        f"AGENTS.md が {size} B あり、Codex の既定上限 {CODEX_PROJECT_DOC_MAX_BYTES} B に近すぎます。"
    )


def test_long_workflow_specification_is_not_sent_to_codexcli() -> None:
    specification = RULES / "workflow-specification.md"
    metadata = frontmatter(specification)
    assert "codexcli" not in metadata
    assert "novels/**" in metadata


# Kilo v7 は kilo.jsonc の instructions に並んだファイルを glob に関係なく常時読み込む。
# 長い詳細仕様と開発者向けルールは Kilo へ送らず、AGENTS.md の参照リストから読ませる。
KILO_EXCLUDED_RULES = ("workflow-specification.md", "docs-writing.md", "rule-authoring.md")


@pytest.mark.parametrize("name", KILO_EXCLUDED_RULES)
def test_heavy_or_developer_rules_are_not_always_loaded_by_kilo(name: str) -> None:
    meta, _ = split_rule(RULES / name)
    targets = meta.get("targets") or []
    assert "*" not in targets
    assert "kilo" not in targets
    assert "agentsmd" in targets


def test_workflow_specification_keeps_relocated_mode_contracts() -> None:
    specification = (RULES / "workflow-specification.md").read_text(encoding="utf-8")
    required_headings = (
        "小説ファイル (novels/[novel_code]_[novel_title]/)",
        "Source Material Intake Mode",
        "Tag Mode",
        "Manga Tag Mode",
        "Illustration Tag Mode",
        "Cover Composition Mode",
        "Publication Package Mode",
        "Writing Mode",
        "執筆接続の起動判定",
        "Meta Management Mode",
        "First Reader Mode",
        "Editor Score Mode",
        "Consistency Audit Mode",
        "Reader Walk Mode",
        "画像生成（txt2img）の事前確認",
    )
    missing = [heading for heading in required_headings if heading not in specification]
    assert not missing, f"workflow-specification.md に必要なモード仕様がありません: {missing}"


def test_legacy_floating_rulesync_command_is_not_used() -> None:
    for path in (ROOT / "readme.md", ROOT / "sync_rules.py"):
        assert "pnpm dlx rulesync" not in path.read_text(encoding="utf-8")


def test_codex_check_detects_same_name_in_different_folders(tmp_path, capsys) -> None:
    runner = load_rulesync_runner()
    current = tmp_path / ".agents/skills/forge-txt2img/SKILL.md"
    legacy = tmp_path / ".codex/skills/other/SKILL.md"
    current.parent.mkdir(parents=True)
    current.write_text("---\nname: image-provider\n---\ncurrent", encoding="utf-8")
    assert runner.check_codex_skills(tmp_path)
    legacy.parent.mkdir(parents=True)
    legacy.write_text("---\nname: 'image-provider'\n---\nlegacy", encoding="utf-8-sig")
    before = legacy.read_bytes()
    assert not runner.check_codex_skills(tmp_path)
    message = capsys.readouterr().err
    assert "Duplicate Codex skill image-provider" in message
    assert all(str(path.relative_to(tmp_path)) in message for path in (current, legacy))
    assert legacy.read_bytes() == before


def test_codex_check_allows_distinct_local_skill(tmp_path) -> None:
    runner = load_rulesync_runner()
    for folder, name in [(".agents", "current"), (".codex", "custom")]:
        path = tmp_path / folder / "skills/example/SKILL.md"
        path.parent.mkdir(parents=True)
        path.write_text(f"---\nname: {name}\n---\n", encoding="utf-8")
    assert runner.check_codex_skills(tmp_path)


def test_runner_suppresses_only_known_agentsmd_compatibility_notices() -> None:
    runner = load_rulesync_runner()
    known = "Target 'agentsmd' does not support the feature 'mcp'. Skipping.\n"
    assert runner.is_expected_agentsmd_notice(known)
    overwrite = "Target 'agentsmd' overwrites AGENTS.md, the file target 'codexcli' folds every non-root rule"
    assert any(notice.startswith(overwrite) for notice in runner.AGENTSMD_COMPATIBILITY_NOTICES)
    assert len(runner.AGENTSMD_COMPATIBILITY_NOTICES) == 4
    assert not runner.is_expected_agentsmd_notice("Target 'agentsmd' failed to write AGENTS.md.\n")
    assert not runner.is_expected_agentsmd_notice("A future Rulesync warning.\n")
    folded = (
        "The generated codexcli root instruction file (AGENTS.md) is 32845 bytes, over the 32768-byte default limit. "
        "Codex CLI stops reading project `AGENTS.md` files once their combined size reaches the limit.\n"
    )
    assert runner.is_expected_agentsmd_notice(folded)
    assert not runner.is_expected_agentsmd_notice("The generated AGENTS.md is 40000 bytes.\n")


# Sections relocated from concepts.md into workflow-specification.md.
# Skills must not cite these as living under concepts.md.
RELOCATED_SECTIONS = (
    "Illustration Tag Mode 作品メタ",
    "Manga Tag Mode ワークフロー",
    "Manga `summary_en` の翻訳経路",
    "Tag Mode テンプレート一式",
    "Tag Mode バリアント階層",
    "Tag Mode 作品メタ",
    "Tag Mode 汎用テンプレートとカスタム要素",
    "Tag Mode 身体的正本",
    "タイトル命名ゲート",
    "プロジェクト・インテリジェンス",
    "公式スキルとユーザスキルの接続",
    "出版完成目安",
    "挿絵IR",
    "挿絵計画",
    "漫画IRと互換Markdown",
    "漫画互換Markdownの完了条件",
    "生成モード用語",
    "画像保存先",
    "画像生成: dry-run から本番まで",
    "画像生成失敗時の provider 切替",
    "表紙合成と題字",
    "計画書チェック更新ゲート",
    "評価ファイル命名と役割",
    "評価作業一時領域",
    "評価出力の保存先",
    "足切りと深掘り評価の住み分け",
    "選定レジストリ",
    "長文評価の閾値と前処理",
)

KEEP_CONCEPT_SECTIONS = (
    "完了扱い条件",
    "正本と副本",
    "ルールとドキュメント",
    "詳細仕様の参照先",
    "執筆接続（writing_bridge）",
)


def _reference_sources() -> list[Path]:
    skills = list((ROOT / ".rulesync" / "skills").rglob("SKILL.md"))
    rules = [
        RULES / "workflow-specification.md",
        RULES / "rule-authoring.md",
    ]
    docs = list((ROOT / "docs").rglob("*.md"))
    return skills + rules + docs


def test_relocated_sections_are_not_cited_as_concepts() -> None:
    concepts = (RULES / "concepts.md").read_text(encoding="utf-8")
    workflow = (RULES / "workflow-specification.md").read_text(encoding="utf-8")
    for section in RELOCATED_SECTIONS:
        assert section not in concepts or section in KEEP_CONCEPT_SECTIONS
        assert section in workflow, f"relocated section missing from workflow-specification.md: {section}"

    attributed = re.compile(
        r"(?:\.rulesync/rules/)?concepts\.md[^。\n「『]{0,80}[「『]([^」』]+)[」』]|concepts[「『]([^」』]+)[」』]"
    )
    stale: list[str] = []
    for path in _reference_sources():
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for match in attributed.finditer(line):
                name = match.group(1) or match.group(2)
                if any(section in name or name in section for section in RELOCATED_SECTIONS):
                    stale.append(f"{path.relative_to(ROOT)}:{line_no}: {name}")
                elif name not in KEEP_CONCEPT_SECTIONS and name in workflow and name not in concepts:
                    stale.append(f"{path.relative_to(ROOT)}:{line_no}: {name}")
    assert not stale, "relocated sections still cited as concepts.md:\n" + "\n".join(stale)


def test_quoted_section_refs_resolve_to_existing_headings() -> None:
    concepts = (RULES / "concepts.md").read_text(encoding="utf-8")
    workflow = (RULES / "workflow-specification.md").read_text(encoding="utf-8")
    skip_names = {
        "執筆した",
        "本文を出した",
        "ファイルに保存した",
        "同一ターンで進める",
        "画像生成が完了した",
        "すべて出力した",
        "どの計画のどの項目を完了にしたか",
        "興味を持つか",
        "読み飛ばすか",
        "TPO → variant 対応表",
        "生成モードとプロバイダの対応",
        "`_how_to/tag.md` §3 に従う",
    }
    attributed = re.compile(
        r"(?:\.rulesync/rules/)?(concepts|workflow-specification)\.md[^。\n「『]{0,80}[「『]([^」』]+)[」』]"
    )
    missing: list[str] = []
    for path in _reference_sources():
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for match in attributed.finditer(line):
                label, name = match.group(1), match.group(2)
                if len(name) < 4 or name in skip_names:
                    continue
                target = concepts if label == "concepts" else workflow
                if name not in target:
                    missing.append(f"{path.relative_to(ROOT)}:{line_no}: {label}.md「{name}」")
    assert not missing, "quoted section refs do not resolve:\n" + "\n".join(missing)


def test_legacy_overview_mode_anchors_are_not_cited() -> None:
    stale: list[str] = []
    for path in _reference_sources():
        text = path.read_text(encoding="utf-8")
        if re.search(r"overview(?:\.md)?[^。\n]{0,80}§\s*\d+(?:\.\d+)*", text):
            stale.append(str(path.relative_to(ROOT)))
    assert not stale, f"dead overview mode anchors remain in: {stale}"


def test_workflow_specification_does_not_use_concepts_as_a_tag_source() -> None:
    specification = (RULES / "workflow-specification.md").read_text(encoding="utf-8")
    assert "concepts の一覧" not in specification
    assert "concepts にある" not in specification


def test_scene_planning_and_explicit_redraft_routes() -> None:
    skills = ROOT / ".rulesync" / "skills"
    planning = (skills / "novel-planning/SKILL.md").read_text(encoding="utf-8")
    writing = (skills / "novel-text-file-output/SKILL.md").read_text(encoding="utf-8")
    branch = (skills / "novel-revision-branch/SKILL.md").read_text(encoding="utf-8")
    checklist = writing.split("## 必須（執筆ターンごと）", 1)[1].split("\n## ", 1)[0]
    standard = "_how_to.example/novelcore.md"
    section = "章項を場面にまとめる"
    assert f"### {section}" in (ROOT / standard).read_text(encoding="utf-8")
    for entry in (planning, checklist):
        assert standard in entry and section in entry
    assert checklist.index("契約再読") < checklist.index("場面表") < checklist.index("書き込み")
    assert "Beat" in checklist and "OFF" in checklist
    triggers = branch.split("## 起動条件", 1)[1].split("\n## ", 1)[0]
    assert "再起草" in triggers and "compare" in triggers
    assert "novel-project-readiness" in triggers and "novel-text-file-output" in triggers


def _section(text: str, heading: str) -> str:
    assert heading in text, heading
    return text.split(heading, 1)[1].split("\n## ", 1)[0]


PLACEMENT = "章項から本文への配置"


def test_scene_table_reaches_every_drafting_entry() -> None:
    skills = ROOT / ".rulesync" / "skills"
    friendly = (skills / "friendly-entry/SKILL.md").read_text(encoding="utf-8")
    loop = (skills / "novel-review-loop/SKILL.md").read_text(encoding="utf-8")
    goal = (skills / "novel-goal-mode/SKILL.md").read_text(encoding="utf-8")
    writing = (skills / "novel-text-file-output/SKILL.md").read_text(encoding="utf-8")

    write_row = next(line for line in friendly.splitlines() if line.startswith("| 「次を書いて」「第N章を書いて」"))
    assert PLACEMENT in write_row
    draft_row = next(line for line in loop.splitlines() if line.startswith("| 1.起草 |"))
    assert PLACEMENT in draft_row
    running = _section(goal, "## 実行中")
    assert PLACEMENT in running and "章ごと" in running

    done = _section(writing, "## 完了の定義（本文出力での適用）")
    assert done.index("**句読点ゲート**") < done.index("3a. **配置の照合**") < done.index("**ストーリー反映**")
    assert "開示順" in done and "未完了" in done
    checklist = _section(writing, "## 必須（執筆ターンごと）")
    assert checklist.index("1a. **場面表") < checklist.index("1b. **保存前の照合") < checklist.index("2. **書き込み")

    append = _section(writing, "## 追記・挿入・シーン追加")
    assert PLACEMENT in append and "開示順" in append and "対象外" in append
    trial = _section(writing, "## 試し書き・書き比べ（正本へ載せない）")
    assert trial.index(PLACEMENT) < trial.index("`tools/ai_writer_compare_cli.py plan")
    assert "Beat の割り方が場面表" in trial


def test_drafting_routes_reach_placement_with_metron_on_off_and_redraft() -> None:
    skills = ROOT / ".rulesync" / "skills"
    writing = (skills / "novel-text-file-output/SKILL.md").read_text(encoding="utf-8")
    friendly = (skills / "friendly-entry/SKILL.md").read_text(encoding="utf-8")
    branch = (skills / "novel-revision-branch/SKILL.md").read_text(encoding="utf-8")
    readiness = (skills / "novel-project-readiness/SKILL.md").read_text(encoding="utf-8")

    off = writing.split("### 従来経路（METRON OFF）", 1)[1].split("\n### ", 1)[0]
    assert off.index("契約再読") < off.index(PLACEMENT)
    on = writing.split("### writing_bridge 経路（METRON ON）", 1)[1].split("\n### ", 1)[0]
    assert on.index("契約再読は `prepare` の前") < on.index(PLACEMENT) < on.index("`beats.yaml` の章項番号のコメント")
    placement = _section(writing, f"## {PLACEMENT}（初稿・再起草）")
    assert "METRON ON" in placement and "`beats.yaml` のコメント" in placement and "新しい YAML 欄は作らない" in placement

    redraft_row = next(line for line in friendly.splitlines() if "「第N章を再起草」" in line)
    assert redraft_row.index("novel-revision-branch") < redraft_row.index("novel-project-readiness") < redraft_row.index("既存作品の再起草")
    triggers = _section(branch, "## 起動条件")
    assert triggers.index("novel-project-readiness") < triggers.index("既存作品の再起草")
    assert "## 比較枝で再起草する前に" in readiness
    redraft = _section(writing, "## 既存作品の再起草（明示時の書き比べ）")
    assert "上の場面表" in redraft and "compare" in redraft and "元の本文を保持" in redraft


def test_placement_checks_showing_axes_before_save_and_lets_author_choose() -> None:
    skills = ROOT / ".rulesync" / "skills"
    writing = (skills / "novel-text-file-output/SKILL.md").read_text(encoding="utf-8")
    placement = _section(writing, f"## {PLACEMENT}（初稿・再起草）")
    step3 = placement.split("\n3. ", 1)[1].split("\n4. ", 1)[0]
    assert "外の動作・物・相手の反応" in step3 and "山の下限だけを積み増さない" in step3
    # 書き足しは場面の意味に触れるものだけ。足せなければ清書待ちに任せ、言い換えで埋めない。
    for phrase in ("答えること・伏せることに触れる", "意味に触れない物の並び", "言い換えで埋めない", "分量は清書待ち"):
        assert phrase in step3, phrase
    step4 = placement.split("\n4. ", 1)[1]
    assert "**見せ方軸との照合**" in step4
    for phrase in ("自動で戻さない", "引用", "見せ方軸の限定更新", "Gate B は再実施しない", "次回のタスク", "節がある作品だけ"):
        assert phrase in step4, phrase
    # 照合の対象は推測・評価・理由の内心。視点人物が知っている事実（前振り）は対象外。
    for phrase in ("推測・評価・理由の内心", "前から知っている事実", "照合の対象にしない", "削らずに残す"):
        assert phrase in step4, phrase
    planning = (skills / "novel-planning/SKILL.md").read_text(encoding="utf-8")
    assert "### 見せ方軸の限定更新" in planning
    core = (ROOT / "_how_to.example/novelcore.md").read_text(encoding="utf-8")
    scenes = _section(core, "### 章項を場面にまとめる")
    assert "外の動作・物・相手の反応で書く" in scenes
    for phrase in ("推測・評価・理由の内心だけ", "前から知っている事実は残す", "場面の意味に触れない物", "清書の段に任せる"):
        assert phrase in scenes, phrase


def test_generated_skills_and_docs_carry_scene_table_guidance() -> None:
    generated = [
        ROOT / base / "skills/novel-text-file-output/SKILL.md"
        for base in (".claude", ".agents")
        if (ROOT / base / "skills/novel-text-file-output/SKILL.md").exists()
    ]
    if not generated:
        pytest.skip("generated skills are not present in this checkout")
    for path in generated:
        text = path.read_text(encoding="utf-8")
        assert "3a. **配置の照合**" in text and "1b. **保存前の照合" in text, path
    guide = (ROOT / "docs/workflow/novel-revision-branch.md").read_text(encoding="utf-8")
    redraft = _section(guide, "## 再起草で同じ章の演出を書き比べる")
    for phrase in ("「清書だけ」", "「深めて」", "再起草してください", "自動で写ることはありません"):
        assert phrase in redraft, phrase


def test_scene_table_rules_do_not_depend_on_workingspace() -> None:
    sources = [
        ROOT / ".rulesync/skills/novel-text-file-output/SKILL.md",
        ROOT / ".rulesync/skills/novel-planning/SKILL.md",
        ROOT / ".rulesync/skills/novel-revision-branch/SKILL.md",
        ROOT / ".rulesync/skills/friendly-entry/SKILL.md",
        ROOT / ".rulesync/skills/novel-goal-mode/SKILL.md",
        ROOT / ".rulesync/skills/novel-review-loop/SKILL.md",
        ROOT / "_how_to.example/novelcore.md",
        ROOT / "tools/tests/test_novel_redraft.py",
    ]
    temporary = ("experiments/synopsis-to-prose", "20261215_synopsis-to-prose")
    leaking = [
        str(p.relative_to(ROOT))
        for p in sources
        if any(mark in p.read_text(encoding="utf-8") for mark in temporary)
    ]
    assert not leaking, leaking


def test_writing_bridge_routing_is_single_path() -> None:
    concepts = (RULES / "concepts.md").read_text(encoding="utf-8")
    workflow = (RULES / "workflow-specification.md").read_text(encoding="utf-8")
    writing = (ROOT / ".rulesync" / "skills" / "novel-text-file-output" / "SKILL.md").read_text(encoding="utf-8")
    refinement = (ROOT / ".rulesync" / "skills" / "novel-refinement-output" / "SKILL.md").read_text(encoding="utf-8")
    reflection = (ROOT / ".rulesync" / "skills" / "novel-story-reflection" / "SKILL.md").read_text(encoding="utf-8")
    assert "執筆接続（writing_bridge）" in concepts
    assert "執筆接続の起動判定" in workflow
    assert "経路を一つ選ぶ" in writing
    assert "手編集で `_novel_text` を置換しない" in writing
    assert "同じ版へ `metron_cli.py analyze`" in writing
    assert "本スキルの正本更新を重ねない" in refinement
    assert "自動の再計測・イベント更新を起動しない" in refinement
    assert "CLIは `_meta.md` を書き換えない" in reflection
    assert "修復中" in reflection


def _cli_commands(block: str) -> list[str]:
    commands: list[str] = []
    buf = ""
    for raw in block.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            if buf:
                commands.append(" ".join(buf.split()))
                buf = ""
            continue
        if line.endswith("\\"):
            buf += line[:-1].rstrip() + " "
            continue
        buf += line
        commands.append(" ".join(buf.split()))
        buf = ""
    if buf:
        commands.append(" ".join(buf.split()))
    return commands


def _run_id(command: str) -> str | None:
    match = re.search(r"--run-id\s+(\S+)", command)
    return match.group(1) if match else None


def _assert_allow_publish_prepare_selector(command: str, *, path: Path | str = "") -> None:
    """未作成/空の new は selector なし。既存非空の refine は selector 必須。"""
    if "writing_bridge_cli.py prepare" not in command or "--allow-publish" not in command:
        return
    kind_match = re.search(r"--request-kind\s+(\S+)", command)
    kind = kind_match.group(1) if kind_match else "new"
    has_selector = "--selector-kind" in command
    loc = f" ({path})" if path else ""
    if kind == "new":
        assert not has_selector, f"レシピ1の new に selector がある{loc}: {command}"
        return
    if kind == "refine":
        assert has_selector, f"レシピ2の refine に selector が無い{loc}: {command}"
        return
    if kind == "append":
        return
    raise AssertionError(f"未定義の request-kind {kind}{loc}: {command}")


def test_docs_prepare_dry_run_is_not_followed_by_receive() -> None:
    text = (ROOT / "docs" / "tools" / "index.md").read_text(encoding="utf-8")
    start = text.index("### `writing_bridge_cli.py`")
    end = text.index("### `book_review.py`")
    for block in re.findall(r"```bash\n(.*?)```", text[start:end], re.S):
        pending_dry = False
        for command in _cli_commands(block):
            if "writing_bridge_cli.py prepare" in command and "--dry-run" in command:
                pending_dry = True
                continue
            if not pending_dry:
                continue
            if "writing_bridge_cli.py prepare" in command and "--dry-run" not in command:
                pending_dry = False
                continue
            if "writing_bridge_cli.py" in command:
                raise AssertionError(
                    "prepare --dry-run の次に本番 prepare 以外の writing_bridge コマンドがある: "
                    + command
                )


def test_instruction_driven_draft_prepare_omits_allow_publish() -> None:
    text = (ROOT / "docs" / "workflow" / "instruction-driven.md").read_text(encoding="utf-8")
    start = text.index("### B. 執筆する")
    end = text.index("### C. 清書")
    blocks = re.findall(r"```bash\n(.*?)```", text[start:end], re.S)
    assert len(blocks) >= 2
    draft = _cli_commands(blocks[0])
    save_blocks = [_cli_commands(block) for block in blocks[1:]]
    assert all("--allow-publish" not in command for command in draft)
    assert all("writing_bridge_cli.py publish" not in command for command in draft)
    assert save_blocks
    for save in save_blocks:
        assert any(
            "writing_bridge_cli.py prepare" in command and "--allow-publish" in command
            for command in save
        )
        assert any("writing_bridge_cli.py receive" in command for command in save)
        assert any("writing_bridge_cli.py inspect" in command for command in save)
        for command in save:
            _assert_allow_publish_prepare_selector(command)
        kinds = []
        for command in save:
            if "writing_bridge_cli.py receive" in command:
                kinds.append("receive")
            elif "writing_bridge_cli.py inspect" in command:
                kinds.append("inspect")
            elif "writing_bridge_cli.py publish" in command:
                kinds.append("publish")
        assert kinds.index("receive") < kinds.index("inspect") < kinds.index("publish")
        publish_ids = {_run_id(command) for command in save if "writing_bridge_cli.py publish" in command}
        receive_ids = {_run_id(command) for command in save if "writing_bridge_cli.py receive" in command}
        inspect_ids = {_run_id(command) for command in save if "writing_bridge_cli.py inspect" in command}
        assert publish_ids and publish_ids <= receive_ids
        assert inspect_ids == receive_ids
        assert "run-0001" not in publish_ids


def test_docs_publish_recipe_does_not_reuse_draft_run() -> None:
    pages = (
        (
            ROOT / "docs" / "tools" / "index.md",
            "### `writing_bridge_cli.py`",
            "### `book_review.py`",
            "bash",
        ),
        (
            ROOT / "docs" / "workflow" / "instruction-driven.md",
            "### B. 執筆する",
            "### C. 清書",
            "bash",
        ),
        (
            ROOT / "docs" / "architecture" / "writing-bridge.md",
            "## 本文正本への反映",
            "## 中断と再開",
            "powershell",
        ),
    )
    for path, start_mark, end_mark, fence in pages:
        text = path.read_text(encoding="utf-8")
        section = text[text.index(start_mark) : text.index(end_mark)]
        for block in re.findall(rf"```{fence}\n(.*?)```", section, re.S):
            commands = _cli_commands(block)
            publishes = [
                command
                for command in commands
                if "writing_bridge_cli.py publish" in command
            ]
            if not publishes:
                assert all("--allow-publish" not in command for command in commands), path
                continue
            assert any(
                "writing_bridge_cli.py prepare" in command
                and "--allow-publish" in command
                and "--dry-run" not in command
                for command in commands
            ), path
            assert not any(
                "writing_bridge_cli.py prepare" in command
                and "--allow-publish" not in command
                and "--dry-run" not in command
                for command in commands
            ), path
            assert any("writing_bridge_cli.py receive" in command for command in commands), path
            assert any("writing_bridge_cli.py inspect" in command for command in commands), path
            kinds = []
            for command in commands:
                if "writing_bridge_cli.py receive" in command:
                    kinds.append("receive")
                elif "writing_bridge_cli.py inspect" in command:
                    kinds.append("inspect")
                elif "writing_bridge_cli.py publish" in command:
                    kinds.append("publish")
            assert kinds.index("receive") < kinds.index("inspect") < kinds.index("publish"), path
            for command in commands:
                _assert_allow_publish_prepare_selector(command, path=path)
            publish_ids = {_run_id(command) for command in publishes}
            receive_ids = {
                _run_id(command)
                for command in commands
                if "writing_bridge_cli.py receive" in command
            }
            assert publish_ids and None not in publish_ids, path
            assert publish_ids <= receive_ids, path
            assert "run-0001" not in publish_ids, path


def test_sequential_chapter_contract_is_explicit() -> None:
    """複数章依頼の章境界と、次章へ進む根拠を正本・docs間で固定する。"""
    concepts = (RULES / "concepts.md").read_text(encoding="utf-8")
    workflow = (RULES / "workflow-specification.md").read_text(encoding="utf-8")
    writing = (ROOT / ".rulesync" / "skills" / "novel-text-file-output" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    refinement = (ROOT / ".rulesync" / "skills" / "novel-refinement-output" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    instruction = (ROOT / "docs" / "workflow" / "instruction-driven.md").read_text(encoding="utf-8")

    # F1: 単一章は停止し、明示範囲・列挙は章ごとに直列継続して終端で止める。
    assert "第X章だけを指定したときは1章で停止する" in concepts
    assert "第X〜Y章の明示範囲または複数章の列挙は各章を1章ずつ直列に完了させ" in concepts
    assert "指定範囲内を1章ずつ順に処理" in instruction
    assert "範囲の最後で停止" in instruction
    assert "batch_manifest" in writing
    assert "各章の完了後に `batch_manifest` の次章へ自動遷移する" in writing
    assert "バッチ全体を止め" in writing

    # F2: 「次」の解決元をチャット記憶にしない。
    assert "_meta.md" in writing
    assert "完了している最新章" in writing
    assert "チャットの記憶だけで決めず" in writing

    # F4/F5: 未完了前章と全対象完了の条件を保持する。
    assert "前章が未完了のまま後続章を指定された場合" in writing
    assert "分割本文・複数sceneは一覧の全対象が完了するまで章完了にしない" in writing
    assert "本文と準備を始めず未完了理由" in instruction

    # F9: 章境界と経路の責任分界を別の正本へ向ける。
    assert "章境界は `concepts.md` の「完了扱い条件」" in workflow
    assert "経路の短い不変条件は `concepts.md` の「執筆接続（writing_bridge）」" in workflow
    assert "章境界の詳細は **`novel-text-file-output`**" in refinement


def test_sequential_chapter_bridge_grammar_contract_is_explicit() -> None:
    """F7: bridge候補を受領前に校正し、publish後の正本を直接fixしない。"""
    writing = (ROOT / ".rulesync" / "skills" / "novel-text-file-output" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    workflow = (RULES / "workflow-specification.md").read_text(encoding="utf-8")
    assert "`receive` 前に候補へ `grammar --fix-dry-run`" in writing
    assert "publish後の正本へこの節の `--fix` を直接適用しない" in writing
    assert "writing_bridge の候補は `receive` 前に校正" in workflow


SUB_EPISODE_HELD = "保留（子エピソード・承認待ち）"


def test_sub_episode_proposal_contract_reaches_entry_loop_goal_and_docs() -> None:
    """起草のあとに床へ届かない章へ子エピソードの案を出す（計画 20261216_friendly-sub-episode-proposal）。"""
    skills = ROOT / ".rulesync" / "skills"
    loop = (skills / "novel-review-loop/SKILL.md").read_text(encoding="utf-8")
    section = _section(loop, "## 子エピソードの案（床に届かない章）")
    for phrase in (
        "novel_sub_episode_need.py", SUB_EPISODE_HELD, "第N章 提案<回>-<番号>", "承認（子エピソード）",
        "却下（子エピソード）", "「足さない」", "再提案（子エピソード）", "過去の出来事を新しく作らない",
        "肯定形", "novel_sub_episode_sync_check.py", "--require-complete", "--expect-eol",
        "story_reflection_op.py evidence", "追加後の再判定", "2回まで", "指示加筆の手順は使わない",
    ):
        assert phrase in section, phrase
    # 数値は length.py が正。スキルへ写さない
    for number in ("7%", "0.07", "220字"):
        assert number not in section, number
    # 確認待ちの名指しと次の段の語に新しい区分が入る
    assert SUB_EPISODE_HELD in _section(loop, "## 確認への返答")
    assert "追加後の再判定" in _section(loop, "## 作業記録と再開")
    assert "追加後の再判定" in _section(loop, "## METRON ON")
    # 子エピソードの反映のあとは仕上げへ進まない。保留でも分量が足りたと読まない。--target は字数。
    answer = _section(loop, "## 確認への返答")
    assert "子エピソード以外は、反映したあと" in answer and "必ず `追加後の再判定` へ" in answer
    assert "保留を「分量は足りた」と読まない" in section and "--target <章の目標字数>" in section
    assert "CHRONOS ON の作品は、当該場面のイベントに子エピソードを" in section
    assert "子エピソードは仕上げ3小段にせず、いつも `追加後の再判定`" in _section(loop, "## METRON ON")
    assert "--intended-design <staging の設計書>" in section
    # P3.1: 保存は場面と run の組、確認待ちが解けたら再判定待ちを先に見る、評価2のあとは評価し直さない、
    # 終了コード 2 は推測で進まない、章の不足は相殺しない、uv run で起動する
    for phrase in ("`[段] 保存: <場面>/<run>`", "`再判定待ち: あり`", "最後の返答が承認でも却下でも",
                   "評価をし直さず（評価3はしない）", "推測で進めずその段で止め", "相殺しない",
                   "`uv run python tools/novel_beat_intent_check.py"):
        assert phrase in section, phrase
    assert "\n4. ON: `python " not in section
    assert "再判定待ち（あり / なし" in _section(loop, "## 作業記録と再開")
    # P4b: 保存の前の段の印、再提案の行の置き場、山の印
    for phrase in ("`[段] 着手: <変更前の版>`", "`[段] 設計: OK`", "保存の段を飛ばさない",
                   "`loop.md` の無いフォルダに採否表だけを置かない"):
        assert phrase in section, phrase
    assert "`[段] 着手: <変更前の版>`" in _section(loop, "## 採否表の行の記録")
    text_output = (skills / "novel-text-file-output/SKILL.md").read_text(encoding="utf-8")
    assert "山の Beat の注には「（章の山）」を足す" in text_output

    friendly = (skills / "friendly-entry/SKILL.md").read_text(encoding="utf-8")
    assert "使う番号を教えてください（使わないなら『足さない』）" in friendly
    goal = (skills / "novel-goal-mode/SKILL.md").read_text(encoding="utf-8")
    auto = _section(goal, "## 子エピソード（goal の既定）")
    for phrase in (
        "条件を満たすものを全部採る",
        "採れる案が一つも無ければその章で止まる",
        "執筆前の設計密度の承認は採らない",
        "前に必ず再判定を通す",
        "切り捨て",
        "止まる・確認する・足さない",
    ):
        assert phrase in auto, phrase
    delegate = _section(goal, "## お任せ（判断を任せて書き切る）")
    for phrase in ("起草のあとの子エピソードの案", "**子エピソードの案**"):
        assert phrase in delegate, phrase

    spec = (RULES / "workflow-specification.md").read_text(encoding="utf-8")
    assert "案を出す判定とは別" in spec and "novel_sub_episode_need.py" in spec
    length_ops = (ROOT / "_how_to.example/length_ops.md").read_text(encoding="utf-8")
    assert "**起草のあとの提案**" in length_ops and "過去の出来事を新しく作らない" in length_ops
    writing = (skills / "novel-text-file-output/SKILL.md").read_text(encoding="utf-8")
    density = _section(writing, "## 執筆前の設計密度（分量は出来事の数で用意する）")
    assert "過去の出来事を新しく作らない" in density and "肯定形" in density
    assert "書いて保存したあとの床への不足は" in density  # 起草前の止まりと起草後の提案を分ける
    refinement = (skills / "novel-refinement-output/SKILL.md").read_text(encoding="utf-8")
    assert SUB_EPISODE_HELD in refinement
    assert "承認した子エピソードの反映は直接更新せず" in refinement

    docs = (ROOT / "docs/workflow/friendly-entry.md").read_text(encoding="utf-8")
    assert "## 書いた章が短いとき（足せる出来事の案）" in docs
    tools_doc = (ROOT / "docs/tools/index.md").read_text(encoding="utf-8")
    for tool in ("novel_sub_episode_need.py", "novel_sub_episode_sync_check.py", "story_reflection_op.py evidence"):
        assert tool in tools_doc, tool


def test_response_intent_routes() -> None:
    """正本の参照先と文面だけを検査する。LLM の反映結果は別に試読する。"""
    def skill(name: str) -> str:
        return (ROOT / ".rulesync" / "skills" / name / "SKILL.md").read_text(encoding="utf-8")

    entry = skill("friendly-entry")
    assert any("第N章を清書して" in row and "novel-review-loop" in row for row in entry.splitlines())
    assert any("Native の「清書して」" in row and "novel-refinement-output" in row for row in entry.splitlines())
    loop = skill("novel-review-loop")
    assert "見送り（理由）" in loop and "novel-refinement-output" in loop
    assert "novel-review-loop" in skill("novel-goal-mode")
    refinement = skill("novel-refinement-output")
    assert "allowed_repeats" in refinement
    for guide in (refinement, loop, skill("novel-story-reflection")):
        assert "後の出来事・決定・相手の理解・関係" in guide
    for guide in (loop, skill("novel-goal-mode")):
        assert "1件1行" in _section(guide, "## 完了報告")
    writing = skill("novel-text-file-output")
    assert "相手の理解" in writing
    assert "応答の因果" in _section(writing, "## 既存作品の再起草（明示時の書き比べ）")


def test_synopsis_opening_ending_routes() -> None:
    """正本の参照と順序の検査。章同士が似ているかは判定しない。"""
    def skill(name: str) -> str:
        return (ROOT / ".rulesync" / "skills" / name / "SKILL.md").read_text(encoding="utf-8")

    entry = skill("friendly-entry")
    assert any("昔のあらすじ" in row or "前に作ったあらすじ" in row
               for row in entry.splitlines() if "novel-planning" in row)
    planning = skill("novel-planning")
    common = planning.split("## あらすじの作成・改善", 1)[1].split("\n## ", 1)[0]
    assert "限定依頼を優先" in common and "指定章" in common and "承認を待つ" in common
    assert "2章未満" in common and "意図が不明" in common
    assert "Gate B 完了記録" in common and "承認状況が不明" in common
    assert "範囲外の変更は承認まで行わない" in common and "別案" in common
    router = (RULES / "overview.md").read_text(encoding="utf-8")
    assert any("あらすじを作る・改善する" in row and "novel-planning" in row for row in router.splitlines())
    b3 = planning.index("### B3.")
    b4 = planning.index("### B4.")
    assert "A12" in planning[b3:b4]
    assert b4 < planning.index("6. **口語化**", b4) < planning.index("（A12）", b4) < planning.index("### B4.5.")
    arrange = skill("novel-plot-arrange")
    assert "既存のあらすじを改善するとき" in _section(arrange, "### 8. 案として見せる")
    assert "入りと締め" in _section(arrange, "### 9. 反映する")
    assert "前後章と入り方" in skill("novel-text-file-output")
    leaf = (ROOT / "_how_to.example/synopsis_presentation.md").read_text(encoding="utf-8")
    assert leaf.count("| A12 |") == 1
    assert "A12" in _section(leaf, "## 6. 章出来事（設計書のあらすじ）")


def test_chapter_arrange_separates_consultation_and_approved_design() -> None:
    """入口の分担と比較範囲を確認する。提案の得失は架空例で別途確認する。"""
    skills = ROOT / ".rulesync" / "skills"
    name = "novel-chapter-arrange"
    assert name in (RULES / "overview.md").read_text(encoding="utf-8")
    entry = (skills / "friendly-entry/SKILL.md").read_text(encoding="utf-8")
    row = next(line for line in entry.splitlines() if "ここで切っていい？" in line)
    assert name in row and "novel-plot-arrange" in row and "比較のみ" in row
    assert "章構成の相談は比較で終了" in entry
    goal = (skills / "novel-goal-mode/SKILL.md").read_text(encoding="utf-8")
    section = _section(goal, "## 完了後の章構成相談")
    assert "完了後の章構成相談" in entry and "作者が明示した場合だけ" in section
    assert name in section and name not in goal.replace(section, "")
    assert "連続執筆中の自動採用は禁止" in section
    for flag in ("--review-request", "--review-check", "--review-done", "--review-cancel"):
        assert flag in section
    for other in ("novel-text-file-output", "novel-refinement-output", "novel-review-loop"):
        assert name not in (skills / other / "SKILL.md").read_text(encoding="utf-8")
    skill = (skills / name / "SKILL.md").read_text(encoding="utf-8")
    approval = next(line for line in entry.splitlines() if "採用した分割案" in line)
    assert name in approval and "既稿が動く場合は設計だけを変更しない" in approval
    assert any(name in line and "本文と設計の両方" in line for line in entry.splitlines())
    batch = _section(skill, "## 既稿の再構成")
    for step in ("novel_chapter_batch.py", "prepare", "check", "apply --approved", "recover", "publish"):
        assert step in batch
    assert "chapter_arrange" in entry and "未解決・読取エラー" in entry
    consultation, apply = skill.split("## 採用案を未執筆章の設計に反映する", 1)
    assert "novel_chapter_arrange.py" not in consultation
    assert "薄い" in consultation and "描写の補修" in consultation
    assert "novel-plot-arrange" in consultation and "新事件" in consultation
    assert "changes.json" in apply and "--changes" in apply
    assert "章をまとめる承認だけでは" in apply
    plot = (skills / "novel-plot-arrange/SKILL.md").read_text(encoding="utf-8")
    assert "novel-chapter-arrange" in _section(plot, "### 9. 反映する")
    for rule in ("mapping.md", "_work/chapter_arrange/", "状態: 準備中", "状態: 未完了", "現行化", "before/", "after/", "novel_chapter_arrange.py", "novel_pending_work.py",
                 "確定台詞", "CHAPTER_STATUS", "未完了", "承認範囲"):
        assert rule in apply
    boundary = next(line for line in skill.splitlines() if line.startswith("| ここで切って"))
    assert boundary.endswith("| A | — | — |")
    for rule in ("次章未設計", "合計3案", "別枠1案", "最大4案", "片側だけを動かさない", "novel_char_count.py"):
        assert rule in skill


def test_motive_deepening_routes_and_stops_before_writing() -> None:
    skills = ROOT / ".rulesync" / "skills"
    for path in (RULES / "overview.md", skills / "friendly-entry" / "SKILL.md"):
        routes = path.read_text(encoding="utf-8").splitlines()
        row, = [line for line in routes if "プロットを深めたい" in line]
        assert "novel-motive-deepen" in row
        assert "因果検査" in row
        assert "「深めて」" in row and "本文の深化" in row

    skill = (skills / "novel-motive-deepen" / "SKILL.md").read_text(encoding="utf-8")
    assert "episode_motive_deepening.md" in skill
    first, second = skill.split("### 2. ")
    second, apply = second.split("### 3. ")
    for phase, marker, decision in (
        (first, "**停止1**", "方向選択"),
        (second, "**停止2**", "反映範囲の承認"),
    ):
        stop = phase.split(marker)[-1]
        assert marker in phase and decision in stop
        assert "作品ファイルは変更しない" in stop
    assert "執筆済みの章に及ぶ案は設計も本文も変更せず" in apply

    assert "`_how_to/` の同じ相対パスを優先" in skill
    assert "一部でも本文がある章は執筆済み" in first
    checks, edits = apply.split("1. 編集前に")
    for guard in ("--advise edit", "novel_pending_work.py", "chapter_arrange", "beats.yaml"):
        assert guard in checks
    assert "反映を止める" in checks
    assert "chapter_review" in edits
