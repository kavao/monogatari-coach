"""prepare / receive / inspect / status。本文正本は書き換えない。"""

from __future__ import annotations

from pathlib import Path
import re
import shutil

from inspection_flags import InspectionConfigError, InspectionFlag, load_inspection_flags
from chronos.check import check_store
from chronos.models import Severity as ChronosSeverity
from chronos.store import ChronosLoadError, ChronosStore, load_store
from metron.analyze import analyze_marked_text
from metron.classify import CalibrationNotReady, classify_metrics, load_model_calibration
from metron.contract import load_beat_plan
from metron.models import GeneratorInfo, MetricsDocument, SpansDocument
from metron.regression import build_regression_observation
from metron.storage import atomic_write_model, atomic_write_text, load_model as load_metron_model

from .findings import (
    finding_codes,
    metron_auto_repair_label,
    next_action_for,
    partition_findings,
)
from .context_build import (
    build_candidate_links,
    build_context,
    collect_input_hashes,
    peek_model_calibrated,
    render_context_md,
)
from .errors import BridgeError, ErrorDocument, ErrorItem
from .hashes import (
    EMPTY_RAW_SHA256,
    EMPTY_TEXT_SHA256,
    normalize_body,
    raw_sha256,
    read_normalized,
    text_sha256,
)
from .links import raise_if_errors, union_scene_events, validate_links
from .locking import locked_scene, scene_lock
from .models import (
    SCHEMA,
    ArtifactRef,
    ArtifactRefsDocument,
    GenerationProvenance,
    Confirmation,
    ContextDocument,
    FlagPair,
    FlagValue,
    ItemStatus,
    JournalAction,
    JournalEntry,
    LinksDocument,
    ModelRef,
    ObservationsDocument,
    Permissions,
    ReportDocument,
    ReportFinding,
    RequestDocument,
    RequestKind,
    Selector,
    SelectorKind,
    Severity,
    TargetSpec,
)
from .observe import inspect_observations
from work_paths import kind_roots

from .paths import (
    canonical_rel,
    metron_scene_dir,
    resolve_work_path,
    unit_rel,
    work_rel_path,
    writing_scene_dir,
)
from .storage import (
    append_journal,
    load_json_model,
    load_model,
    next_index,
    now_iso,
    read_journal,
    write_model,
    write_text,
)

_STATUS_BLOCK_MARK = re.compile(r"<!--\s*status:(?:begin|end)\s*-->")
_BEAT_MARK = re.compile(r"<!--beat:[A-Za-z0-9_-]+-->")


def _plain_body(text: str) -> str:
    """印と空行を除いた本文（印つきの稿と印の無い稿を本文で照合するため）。"""
    return "\n".join(line for line in normalize_body(text).splitlines() if line.strip())


def matching_marked_drafts(root: Path, scene_id: str, text: str) -> list[str]:
    """本文が同じで Beat の印を持つ稿（METRON 場面の marked.*.md・adopted.*.md）。"""
    metron = metron_scene_dir(root, scene_id)
    if not metron.is_dir():
        return []
    target = _plain_body(text)
    names: list[str] = []
    for path in sorted([*metron.glob("marked.*.md"), *metron.glob("adopted.*.md")]):
        try:
            body = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if _BEAT_MARK.search(body) and _plain_body(body) == target:
            names.append(path.name)
    return names


def _unmarked_hint(matches: list[str]) -> str:
    if matches:
        return "a marked draft with the same body exists: " + ", ".join(matches)
    return "no marked draft with the same body was found; place the markers again (locate-quote)"


def _refuse_unmarked_candidate(root: Path, request: "RequestDocument", candidate: Path) -> None:
    """METRON ON の場面の候補は Beat の印を要る。印の無い稿は受け取らずに止める（計画 §14 案 A）。

    印の無い稿は検査で全 Beat が欠落になり、本文の欠陥と取り違えやすい。本文が同じ印つきの稿が
    残っていれば、その名前を出す。
    """
    text = candidate.read_text(encoding="utf-8")
    if _BEAT_MARK.search(text):
        return
    matches = matching_marked_drafts(root, request.scene_id, text)  # 走査は1回だけ
    raise BridgeError(
        "JOB_CONFLICT",
        "METRON candidates need Beat markers (<!--beat:ID-->); " + _unmarked_hint(matches),
        refs={"matches": matches},
    )


_UNCALIBRATED_NOTE = "V1 classify skipped; Beat mapping, truncation and fixed dialogue checked at publish"


def work_root_of(path: Path) -> Path:
    root = path.resolve()
    if (root / "config.md").is_file() or (root / "_novel_text").is_dir():
        return root
    raise BridgeError("UNKNOWN_REF", f"work root not found: {path}", refs={"path": str(path)})


def run_dir(work_root: Path, scene_id: str, run_id: str) -> Path:
    return writing_scene_dir(work_root, scene_id) / run_id


def allocate_run_id(work_root: Path, scene_id: str) -> str:
    parent = writing_scene_dir(work_root, scene_id)
    numbers: list[int] = []
    if parent.is_dir():
        for child in parent.iterdir():
            if child.is_dir() and child.name.startswith("run-"):
                suffix = child.name.removeprefix("run-")
                if suffix.isdigit():
                    numbers.append(int(suffix))
    return f"run-{next_index(numbers):04d}"


def allocate_request_id(work_root: Path) -> str:
    numbers: list[int] = []
    # 混在している間は、古い置き場と新しい置き場の両方を数えて番号がぶつからないようにする。
    for writing in kind_roots(work_root.resolve(), "writing"):
        for request in writing.glob("**/request.yaml"):
            try:
                loaded = load_model(request, RequestDocument)
            except BridgeError:
                continue
            suffix = loaded.request_id.removeprefix("WRQ-")
            if suffix.isdigit():
                numbers.append(int(suffix))
    return f"WRQ-{next_index(numbers):04d}"


def _fixed_dialogue_warning(root: Path, scene_id: str) -> str:
    """章の全場面を合算する。未設計の後続場面もあり得るので案内だけにする。"""
    from collections import Counter
    import yaml
    from story_reflection_op import chapter_fixed_dialogue
    from work_paths import iter_unit_ids

    match = re.fullmatch(r"ch(\d+)-\d+", scene_id)
    design = root / "design_specification.md"
    if not match or not design.is_file():
        return ""
    chapter = int(match[1])
    try:
        expected = Counter(chapter_fixed_dialogue(design.read_text(encoding="utf-8"), chapter))
        if not expected:
            return ""
        for name in iter_unit_ids(root, "metron"):
            sibling = re.fullmatch(r"ch(\d+)-\d+", name)
            if not sibling or int(sibling[1]) != chapter:
                continue
            path = metron_scene_dir(root, name) / "beats.yaml"
            if path.is_file():
                for beat in load_beat_plan(path).beats:
                    expected.subtract(beat.fixed_dialogue)
    except (OSError, ValueError, yaml.YAMLError, BridgeError):
        return f"\n警告　第{chapter}章の確定台詞を全場面と照合できませんでした。"
    missing = sum(count for count in expected.values() if count > 0)
    if not missing:
        return ""
    return (f"\n警告　第{chapter}章の確定台詞が{missing}件、Beat の fixed_dialogue に未登録です。"
            "未作成の場面に含まれる場合を除き、割り当てを確認してください。")


_CHAPTER_FIELD_KINDS = frozenset(
    {RequestKind.NEW, RequestKind.APPEND, RequestKind.LOCAL_EXPAND}
)
_SCENE_CHAPTER_RE = re.compile(r"^ch(\d+)")


def _guard_chapter_fields(
    root: Path,
    scene_id: str,
    request_kind: RequestKind,
    repo_root: Path,
) -> None:
    """本線の執筆（new / append / local_expand）で、必須の章欄が無ければ prepare を止める。"""
    if request_kind not in _CHAPTER_FIELD_KINDS:
        return
    match = _SCENE_CHAPTER_RE.match(scene_id)
    if match is None:
        return
    chapter = int(match.group(1))
    import format_manifest as nfm

    try:
        state = nfm.resolve_work_profiles(root, repo_root)
    except nfm.ManifestError as error:
        raise BridgeError(
            "FORMAT_MANIFEST_INVALID",
            f"フォーマット定義が読めない: {error}",
            refs={"path": nfm.MANIFEST_NAME},
        ) from error
    if state.declined or not state.active:
        return
    design_path = root / "design_specification.md"
    design_text = design_path.read_text(encoding="utf-8-sig") if design_path.is_file() else ""
    blocks, _dups = nfm.parse_chapter_blocks(design_text) if design_text else ({}, [])
    message = nfm.blocking_chapter_message(chapter, blocks.get(chapter, ""), state.active_profiles)
    if message:
        raise BridgeError(
            "CHAPTER_FIELDS",
            message,
            refs={"path": "design_specification.md", "chapter": chapter},
        )


def prepare(
    work_root: Path,
    *,
    scene_id: str,
    text_path: str,
    request_kind: RequestKind,
    model_id: str,
    selector: Selector | None,
    links_path: Path | None,
    repo_root: Path,
    dry_run: bool = False,
    allow_publish: bool = False,
) -> tuple[int, str]:
    def run(*, dry: bool) -> tuple[int, str]:
        return _prepare_locked(
            work_root,
            scene_id=scene_id,
            text_path=text_path,
            request_kind=request_kind,
            model_id=model_id,
            selector=selector,
            links_path=links_path,
            repo_root=repo_root,
            dry_run=dry,
            allow_publish=allow_publish,
        )

    if dry_run:
        # dry-run は何も書かないので、場面ロックを取らない。
        return run(dry=True)
    # 本番は場面ロックを取り、置き場を確かめ直してから番号を振って保存する
    # （解決したあとに場面が別の置き場へ移っていたら、古い置き場に run を作らずに止まる）。
    root = work_root_of(work_root)
    try:
        flags = load_inspection_flags(root / "config.md")
    except InspectionConfigError as error:
        raise BridgeError("CONFIG_ERROR", str(error), refs={"path": "config.md"}) from error
    if flags.metron is InspectionFlag.OFF and flags.chronos is InspectionFlag.OFF:
        # 両方 OFF は run を作らない（場面ロックのファイルも作らない）。
        return run(dry=False)
    # ロックを取る前に、dry-run と同じ入力の検査を済ませる。検査で失敗する依頼は場面ロックの
    # ファイルを作らない（ロックファイルは解放後も残す設計なので、作ってから消すことはしない）。
    run(dry=True)
    with scene_lock(root, scene_id):
        return run(dry=False)


def _prepare_locked(
    work_root: Path,
    *,
    scene_id: str,
    text_path: str,
    request_kind: RequestKind,
    model_id: str,
    selector: Selector | None,
    links_path: Path | None,
    repo_root: Path,
    dry_run: bool = False,
    allow_publish: bool = False,
) -> tuple[int, str]:
    root = work_root_of(work_root)
    try:
        flags = load_inspection_flags(root / "config.md")
    except InspectionConfigError as error:
        raise BridgeError("CONFIG_ERROR", str(error), refs={"path": "config.md"}) from error
    if flags.metron is InspectionFlag.OFF and flags.chronos is InspectionFlag.OFF:
        return 0, "skipped: METRON and CHRONOS are OFF; no run created"
    _guard_chapter_fields(root, scene_id, request_kind, repo_root)
    rel_text = work_rel_path(text_path, field="target.text_path")
    text_file = resolve_work_path(root, rel_text, field="target.text_path")
    text_exists = text_file.is_file()
    if Path(rel_text).parts[0].casefold() == "novels":
        raise BridgeError(
            "UNKNOWN_REF",
            "text path must be relative to the work folder, not novels/",
            refs={"path": rel_text},
        )
    if request_kind is RequestKind.STATUS_BLOCK:
        return _prepare_status_block(
            root,
            scene_id=scene_id,
            rel_text=rel_text,
            text_file=text_file,
            model_id=model_id,
            repo_root=repo_root,
            flags=flags,
            dry_run=dry_run,
            allow_publish=allow_publish,
        )
    if not text_exists and request_kind is not RequestKind.NEW:
        raise BridgeError(
            "UNKNOWN_REF",
            f"text file not found: {rel_text}",
            refs={"path": rel_text},
        )
    if text_exists:
        existing_text = text_file.read_text(encoding="utf-8")
        if selector is None and request_kind is not RequestKind.NEW:
            raise BridgeError("MISSING_FIELD", "selector is required for existing text")
        if selector is not None:
            _validate_selector(read_normalized(text_file), selector)
        elif (
            allow_publish
            and request_kind is RequestKind.NEW
            and existing_text.strip()
        ):
            from .publish import scene_anchor_span
            if scene_anchor_span(existing_text, scene_id) is None:
                raise BridgeError(
                    "MISSING_FIELD",
                    "existing text requires a selector, scene anchor, or append",
                    refs={"path": rel_text, "request_kind": request_kind.value},
                )
    run_id = allocate_run_id(root, scene_id)
    request_id = allocate_request_id(root)
    request = RequestDocument(
        schema=SCHEMA,
        request_id=request_id,
        run_id=run_id,
        work_rel=root.name,
        scene_id=scene_id,
        request_kind=request_kind,
        target=TargetSpec.model_validate({
            "text_path": rel_text,
            "selector": selector.model_dump(mode="json") if selector else None,
            "base_raw_sha256": raw_sha256(text_file) if text_exists else EMPTY_RAW_SHA256,
            "base_text_sha256": (
                text_sha256(text_file.read_text(encoding="utf-8"))
                if text_exists
                else EMPTY_TEXT_SHA256
            ),
            "base_exists": text_exists,
        }),
        model=ModelRef(
            id=model_id,
            calibrated=peek_model_calibrated(repo_root / "config" / "metron_models.yaml", model_id),
        ),
        permissions=Permissions(
            draft=True,
            repair=False,
            publish=allow_publish,
            event_patch=False,
        ),
        flags=FlagPair(
            metron=FlagValue(flags.metron.value),
            chronos=FlagValue(flags.chronos.value),
        ),
    )

    store = None
    if flags.chronos is InspectionFlag.ON:
        try:
            store = load_store(root)
        except ChronosLoadError as error:
            raise BridgeError("UNKNOWN_REF", str(error)) from error
    links = None
    if flags.chronos is InspectionFlag.ON:
        assert store is not None
        if selector is None:
            selector = Selector(kind=SelectorKind.HEADING, value=scene_id)
        if links_path is not None:
            links = load_model(links_path, LinksDocument)
            raise_if_errors(
                validate_links(
                    links,
                    store,
                    scene_id=scene_id,
                    metron_on=flags.metron is InspectionFlag.ON,
                )
            )
        else:
            links = build_candidate_links(
                request,
                store,
                selector,
                request.target.base_text_sha256,
            )
            raise_if_errors(
                validate_links(
                    links,
                    store,
                    scene_id=scene_id,
                    metron_on=flags.metron is InspectionFlag.ON,
                )
            )
    metron_dir = metron_scene_dir(root, scene_id) if flags.metron is InspectionFlag.ON else None
    warning = _fixed_dialogue_warning(root, scene_id) if metron_dir else ""
    extra = _input_rel_paths(root, request)
    dest = run_dir(root, scene_id, run_id)
    if dry_run:
        # Validate the same contract/Beat/CHRONOS inputs as a real prepare
        # without creating a run or its links/context files.
        build_context(
            root,
            request,
            store=store,
            links=links,
            metron_root=metron_dir,
            extra_hashes=extra,
        )
        return 0, f"would prepare: {dest}{warning}"

    dest.mkdir(parents=True, exist_ok=True)
    write_model(dest / "request.yaml", request)
    if links is not None:
        write_model(dest / "links.yaml", links)
    # The real run records its generated links file in input_hashes.  It is
    # intentionally absent from the dry-run preflight because dry-run writes
    # nothing.
    context = build_context(
        root,
        request,
        store=store,
        links=links,
        metron_root=metron_dir,
        extra_hashes=_input_rel_paths(root, request),
    )
    write_model(dest / "context.json", context, json_format=True)
    write_text(dest / "context.md", render_context_md(context))
    append_journal(
        dest / "journal.jsonl",
        JournalEntry(
            schema=SCHEMA,
            at=now_iso(),
            action=JournalAction.PREPARE,
            run_id=run_id,
            request_id=request_id,
        ),
    )
    return 0, f"prepared: {dest}{warning}"


def _prepare_status_block(
    root: Path,
    *,
    scene_id: str,
    rel_text: str,
    text_file: Path,
    model_id: str,
    repo_root: Path,
    flags,
    dry_run: bool,
    allow_publish: bool,
) -> tuple[int, str]:
    """章末ステータスのブロックだけを更新する run。契約・Beat・CHRONOS の入力は使わない。"""

    from .status_block import chapter_of

    if flags.metron is not InspectionFlag.ON:
        raise BridgeError(
            "CONFIG_ERROR",
            "status_block is for METRON ON works; use tools/novel_status_display.py write when METRON is OFF",
        )
    if not allow_publish:
        raise BridgeError("PERMISSION_DENIED", "status_block runs need --allow-publish")
    if not text_file.is_file():
        raise BridgeError("UNKNOWN_REF", f"text file not found: {rel_text}", refs={"path": rel_text})
    chapter_of(scene_id)
    run_id = allocate_run_id(root, scene_id)
    request_id = allocate_request_id(root)
    request = RequestDocument(
        schema=SCHEMA,
        request_id=request_id,
        run_id=run_id,
        work_rel=root.name,
        scene_id=scene_id,
        request_kind=RequestKind.STATUS_BLOCK,
        target=TargetSpec.model_validate({
            "text_path": rel_text,
            "selector": None,
            "base_raw_sha256": raw_sha256(text_file),
            "base_text_sha256": text_sha256(text_file.read_text(encoding="utf-8")),
            "base_exists": True,
        }),
        model=ModelRef(
            id=model_id,
            calibrated=peek_model_calibrated(repo_root / "config" / "metron_models.yaml", model_id),
        ),
        permissions=Permissions(draft=True, repair=False, publish=True, event_patch=False),
        flags=FlagPair(
            metron=FlagValue(flags.metron.value),
            chronos=FlagValue(flags.chronos.value),
        ),
    )
    dest = run_dir(root, scene_id, run_id)
    if dry_run:
        return 0, f"would prepare status_block: {dest}"
    dest.mkdir(parents=True, exist_ok=True)
    write_model(dest / "request.yaml", request)
    append_journal(
        dest / "journal.jsonl",
        JournalEntry(
            schema=SCHEMA,
            at=now_iso(),
            action=JournalAction.PREPARE,
            run_id=run_id,
            request_id=request_id,
            note="status_block",
        ),
    )
    return 0, f"prepared status_block: {dest}"


@locked_scene
def receive(
    work_root: Path,
    *,
    scene_id: str,
    run_id: str,
    candidate: Path,
    request_id: str | None,
    finish_reason: str | None = None,
) -> tuple[int, str]:
    root = work_root_of(work_root)
    dest = run_dir(root, scene_id, run_id)
    request = load_model(dest / "request.yaml", RequestDocument)
    if request_id and request.request_id != request_id:
        raise BridgeError(
            "UNKNOWN_REF",
            "request_id does not match the run",
            refs={"expected": request.request_id, "actual": request_id},
        )
    if not candidate.is_file():
        raise BridgeError("UNKNOWN_REF", f"candidate not found: {candidate}")
    _refuse_receive_after_publish(dest)
    if request.request_kind is not RequestKind.STATUS_BLOCK and _STATUS_BLOCK_MARK.search(
        candidate.read_text(encoding="utf-8")
    ):
        raise BridgeError(
            "JOB_CONFLICT",
            "scene candidates must not contain status:begin / status:end; use a status_block run",
        )
    incoming = raw_sha256(candidate)
    _refuse_receive_after_terminal_repair(dest, incoming)
    if request.flags.metron is FlagValue.ON and request.request_kind is not RequestKind.STATUS_BLOCK:
        _refuse_unmarked_candidate(root, request, candidate)
    refs_path = dest / "artifact_refs.json"
    refs = (
        load_json_model(refs_path, ArtifactRefsDocument)
        if refs_path.is_file()
        else ArtifactRefsDocument(
            schema=SCHEMA,
            request_id=request.request_id,
            model=request.model,
        )
    )
    history = list(refs.candidates)
    if refs.candidate is not None and all(
        item.raw_sha256 != refs.candidate.raw_sha256 for item in history
    ):
        history.append(refs.candidate)
    reused = next(
        (item for item in history if _edition_intact(root, item, incoming)),
        None,
    )
    if reused is not None:
        refs.candidate = reused
        refs.candidates = history
        _remember_metron_sources(root, request, refs, marked=reused)
        _apply_generation(refs, incoming, finish_reason, request.model.id)
        write_model(refs_path, refs, json_format=True)
        latest = dest / "candidate.md"
        source = resolve_work_path(root, reused.path)
        shutil.copyfile(source, latest)
        append_journal(
            dest / "journal.jsonl",
            JournalEntry(
                schema=SCHEMA,
                at=now_iso(),
                action=JournalAction.RECEIVE,
                run_id=request.run_id,
                request_id=request.request_id,
                hashes={"candidate": incoming},
                note="duplicate receive; existing edition reused",
            ),
        )
        return 0, f"received (unchanged): {source}"
    if request.flags.metron is FlagValue.ON and request.request_kind is not RequestKind.STATUS_BLOCK:
        metron = metron_scene_dir(root, request.scene_id)
        metron.mkdir(parents=True, exist_ok=True)
        stored = _next_versioned_path(metron, "marked", ".md")
    else:
        cand_dir = dest / "candidates"
        cand_dir.mkdir(parents=True, exist_ok=True)
        stored = _next_versioned_path(cand_dir, "candidate", ".md")
    shutil.copyfile(candidate, stored)
    latest = dest / "candidate.md"
    shutil.copyfile(stored, latest)
    ref = ArtifactRef(path=_rel(root, stored), raw_sha256=incoming)
    history.append(ref)
    refs.candidate = ref
    refs.candidates = history
    _remember_metron_sources(root, request, refs, marked=ref)
    _apply_generation(refs, incoming, finish_reason, request.model.id)
    write_model(refs_path, refs, json_format=True)
    append_journal(
        dest / "journal.jsonl",
        JournalEntry(
            schema=SCHEMA,
            at=now_iso(),
            action=JournalAction.RECEIVE,
            run_id=request.run_id,
            request_id=request.request_id,
            hashes={"candidate": incoming},
        ),
    )
    return 0, f"received: {stored}"


@locked_scene
def inspect(
    work_root: Path,
    *,
    scene_id: str,
    run_id: str,
    observations_path: Path | None,
    marked_path: Path | None,
    repo_root: Path,
    from_run: str | None = None,
    defer_c1: bool = False,
) -> tuple[int, str]:
    root = work_root_of(work_root)
    dest = run_dir(root, scene_id, run_id)
    request = load_model(dest / "request.yaml", RequestDocument)
    if request.request_kind is RequestKind.STATUS_BLOCK:
        raise BridgeError(
            "JOB_CONFLICT",
            "status_block runs are not inspected (the block is not a Beat); run publish directly",
        )
    _assert_base_text_current(root, request)
    _assert_received_candidates_current(root, dest)
    inspect_path, normalized, inspect_sha = _resolve_inspect_edition(
        root, request, dest, marked_path
    )
    if from_run:
        inherited = _observations_from_run(root, scene_id, from_run)
        if observations_path is None:
            observations_path = inherited
    context, refreshed = _refresh_context_if_stale(root, dest, request)
    errors: list[ErrorItem] = []
    metron_status = ItemStatus.SKIPPED
    chronos_status = ItemStatus.SKIPPED
    text_state = ItemStatus.SKIPPED

    metron_notes: list[ReportFinding] = []
    chronos_notes: list[ReportFinding] = []
    floor_met: bool | None = None
    if request.flags.metron is FlagValue.ON:
        metron_status, metro_errors, metron_notes, floor_met = _inspect_metron(
            root, request, dest, inspect_path, repo_root
        )
        errors.extend(metro_errors)

    if request.flags.chronos is FlagValue.ON:
        try:
            store = load_store(root)
        except ChronosLoadError as error:
            raise BridgeError("UNKNOWN_REF", str(error)) from error
        run_links = _validated_run_links(dest, request, store)
        scene_event_ids = union_scene_events(store, request.scene_id)
        if run_links is not None:
            scene_event_ids.update(item.event_id for item in run_links.items)
        findings = check_store(store)
        if any(item.severity is ChronosSeverity.ERROR for item in findings):
            chronos_status = ItemStatus.FAILED
            errors.append(
                ErrorItem(
                    schema=SCHEMA,
                    code="UNKNOWN_REF",
                    severity=Severity.ERROR,
                    message="CHRONOS registered check has errors",
                    refs={"count": len(findings)},
                )
            )
        elif findings or not scene_event_ids:
            chronos_status = ItemStatus.FINDINGS
        else:
            chronos_status = ItemStatus.SUCCESS
        if not scene_event_ids:
            chronos_notes.append(
                ReportFinding(
                    code="CHRONOS_NO_SCENE_EVENTS",
                    note=(
                        f"CHRONOS has no registered events for scene {request.scene_id}; "
                        "chronology was not evaluated for this scene (non-blocking)"
                    ),
                )
            )
        elif store.config.extract_gate is not None:
            for order_note in store.selection.order_unconfirmed:
                if order_note.scene_id != request.scene_id:
                    continue
                chronos_notes.append(
                    ReportFinding(
                        code="CHRONOS_ORDER_UNCONFIRMED",
                        note=(
                            f"scene {order_note.scene_id} has "
                            f"{order_note.edge_count} confirmed order edge(s) and "
                            f"{len(order_note.incomparable_pairs)} incomparable event pair(s); "
                            "chronology remains unconfirmed (non-blocking)"
                        ),
                    )
                )
        observations = None
        source = observations_path or dest / "observations.json"
        if source.is_file():
            observations = load_json_model(source, ObservationsDocument)
        observed, c1_errors = inspect_observations(
            observations,
            request_id=request.request_id,
            normalized=normalized,
            text_sha=inspect_sha,
            context=context,
            store=store,
        )
        errors.extend(c1_errors)
        write_model(dest / "observations.json", observed, json_format=True)
        text_state = _text_state_status(observed, context, c1_errors)

    text_save = ItemStatus.SKIPPED
    publish_state = dest / "publish_state.json"
    if publish_state.is_file():
        from .publish import read_publish_state
        published = read_publish_state(publish_state)
        refs_path = dest / "artifact_refs.json"
        current_hash = None
        if refs_path.is_file():
            refs = load_json_model(refs_path, ArtifactRefsDocument)
            if refs.candidate is not None:
                current_hash = refs.candidate.raw_sha256
        published_edition = (
            published.status == "completed" or published.stage in {"inspect", "done"}
        ) and current_hash == published.candidate_hash
        inspected_raw = raw_sha256(inspect_path)
        if published_edition and inspected_raw == published.candidate_hash:
            text_save = ItemStatus.SUCCESS
            inspect_sha = published.intended_text_sha256
        elif published.status == "completed":
            text_save = ItemStatus.UNRESOLVED
            findings_extra = ReportFinding(
                code="STALE_EVIDENCE",
                note="inspect candidate is not the published edition; start a new run",
            )
            metron_notes = [*metron_notes, findings_extra]
    report = ReportDocument(
        schema=SCHEMA,
        request_id=request.request_id,
        run_id=request.run_id,
        target_text_sha256=inspect_sha,
        text_save=text_save,
        metron=metron_status,
        chronos_registered=chronos_status,
        text_state=text_state,
        findings=[
            *metron_notes,
            *chronos_notes,
            *[ReportFinding(code=item.code, note=item.message) for item in errors],
        ],
        open_issues=[item.model_dump(mode="json", by_alias=True) for item in errors],
        next_action=None,
        length_status=(None if floor_met is None else "ok" if floor_met else "refine_pending"),
    )
    repair_active = False
    repair_tried = False
    repair_path = dest / "repair_state.json"
    if repair_path.is_file():
        from .repair import read_state
        from metron.repair_steps import history_summary
        repair = read_state(repair_path)
        repair_active = repair.status == "active"
        repair_tried = repair.status in {"completed", "escalated"}
        report.repair_history = history_summary(repair.session)
        for skipped in repair.skipped_jobs:
            report.repair_history.append({
                "job_id": skipped.job_id,
                "operation": skipped.operation,
                "beat_id": skipped.beat_id,
                "status": "skipped",
                "reason": skipped.reason,
                "prompt_hash": skipped.prompt_hash,
                "candidate_hash": skipped.candidate_hash,
            })
        for note in repair.notes:
            code, _, detail = note.partition(": ")
            report.findings.append(
                ReportFinding(code=code or "REPAIR_NOTE", note=detail or note)
            )
    blocking = [
        item
        for item in errors
        if item.severity is Severity.ERROR
        and not (defer_c1 and item.code == "TEXT_STATE_UNVERIFIED")
    ]
    report.next_action = next_action_for(
        floor_met=floor_met,
        findings=report.findings,
        text_state=report.text_state,
        blocking=bool(blocking),
        repair_active=repair_active,
        repair_tried=repair_tried,
    )
    write_model(dest / "report.json", report, json_format=True)
    write_text(dest / "report.md", _render_report_md(report))
    if errors:
        write_model(dest / "errors.json", ErrorDocument.from_items(errors), json_format=True)
    append_journal(
        dest / "journal.jsonl",
        JournalEntry(
            schema=SCHEMA,
            at=now_iso(),
            action=JournalAction.INSPECT,
            run_id=request.run_id,
            request_id=request.request_id,
            note="context rebuilt: input_hashes changed" if refreshed else None,
        ),
    )
    if blocking:
        return 1, f"inspect findings: {dest / 'report.json'}"
    if defer_c1 and any(item.code == "TEXT_STATE_UNVERIFIED" for item in errors):
        return 0, f"inspected (C1 deferred while repair active): {dest / 'report.json'}"
    pending = next((item.note for item in report.findings if item.code == "LENGTH_REFINE_PENDING"), None)
    uncalibrated = next((item.note for item in report.findings if item.code == "MODEL_UNCALIBRATED"), None)
    details = [item for item in (pending, uncalibrated) if item]
    return 0, f"inspected: {dest / 'report.json'}" + ("; " + "; ".join(details) if details else "")


def status(work_root: Path, *, scene_id: str, run_id: str) -> tuple[int, str]:
    root = work_root_of(work_root)
    dest = run_dir(root, scene_id, run_id)
    if not dest.is_dir():
        raise BridgeError("UNKNOWN_REF", f"run not found: {dest}")
    lines = [f"run: {dest}"]
    report_path = dest / "report.json"
    if report_path.is_file():
        report = load_json_model(report_path, ReportDocument)
        lines.append(f"text_save: {report.text_save.value}")
        lines.append(f"metron: {report.metron.value}")
        lines.append(f"chronos_registered: {report.chronos_registered.value}")
        lines.append(f"text_state: {report.text_state.value}")
        if report.metron is not ItemStatus.SKIPPED:
            required, advisory, _other = partition_findings(report.findings)
            lines.append(f"required_findings: {finding_codes(required)}")
            lines.append(f"advisory_findings: {finding_codes(advisory)}")
        chronos_findings = [
            item
            for item in report.findings
            if item.code == "CHRONOS_NO_SCENE_EVENTS"
        ]
        if chronos_findings:
            lines.append(f"chronos_findings: {finding_codes(chronos_findings)}")
        repair_label = metron_auto_repair_label(report)
        if repair_label:
            lines.append(f"metron_auto_repair: {repair_label}")
        if report.next_action:
            lines.append(report.next_action)
    journal = read_journal(dest / "journal.jsonl")
    if (dest / "repair_state.json").is_file():
        from .repair import read_state
        repair = read_state(dest / "repair_state.json")
        lines.append(f"repair: {repair.status}")
        lines.append(f"repair_attempts: {len(repair.session.history)}")
        if repair.session.pending:
            lines.append(f"pending_job: {repair.session.pending.job_id}")
        if repair.skipped_jobs:
            last = repair.skipped_jobs[-1]
            lines.append(f"skipped_jobs: {len(repair.skipped_jobs)}")
            lines.append(f"skipped_reason: {last.reason}")
    if (dest / "publish_state.json").is_file():
        from .publish import read_publish_state
        published = read_publish_state(dest / "publish_state.json")
        lines.append(f"publish: {published.status}")
        lines.append(f"publish_stage: {published.stage}")
    if journal:
        last = journal[-1]
        lines.append(f"last_action: {last.action.value} at {last.at}")
    return 0, "\n".join(lines)


def _inspect_metron(
    root: Path,
    request: RequestDocument,
    dest: Path,
    marked: Path,
    repo_root: Path,
) -> tuple[ItemStatus, list[ErrorItem], list[ReportFinding], bool]:
    metron = metron_scene_dir(root, request.scene_id)
    if not marked.is_file():
        raise BridgeError(
            "UNKNOWN_REF",
            "METRON is ON but no marked draft was received",
            refs={"path": str(marked)},
        )
    beats = load_beat_plan(metron / "beats.yaml")
    source_hash = raw_sha256(marked)
    reused = _matching_metron_edition(metron, source_hash)
    if reused is None:
        next_run = _next_metron_run(metron)
        result = analyze_marked_text(
            marked.read_text(encoding="utf-8"),
            beats,
            run=next_run,
            generator=GeneratorInfo(model=request.model.id, granularity="auto"),
        )
        inherited = _edition_finish_reason(root, dest, marked, result.metrics)
        if inherited:
            result.metrics.metrics.finish_reason = inherited
        result.metrics.metrics.source_raw_sha256 = source_hash
        result.metrics.metrics.source_text_sha256 = text_sha256(
            marked.read_text(encoding="utf-8")
        )
        atomic_write_text(metron / f"draft.{next_run:03d}.md", result.clean_text)
        atomic_write_model(metron / f"spans.{next_run:03d}.yaml", result.spans)
        atomic_write_model(metron / f"metrics.{next_run:03d}.yaml", result.metrics)
        atomic_write_model(
            metron / f"regression.{next_run:03d}.yaml",
            build_regression_observation(result.metrics, beats),
        )
        metrics = result.metrics
        spans = result.spans
        edition = next_run
    else:
        edition, metrics, spans = reused
    refs_path = dest / "artifact_refs.json"
    refs = (
        load_json_model(refs_path, ArtifactRefsDocument)
        if refs_path.is_file()
        else ArtifactRefsDocument(schema=SCHEMA, request_id=request.request_id, model=request.model)
    )
    refs.metron = refs.metron or {}
    for key, name in (
        ("metrics", f"metrics.{edition:03d}.yaml"),
        ("spans", f"spans.{edition:03d}.yaml"),
    ):
        path = metron / name
        refs.metron[key] = ArtifactRef(path=_rel(root, path), raw_sha256=raw_sha256(path))
    write_model(refs_path, refs, json_format=True)
    from fixed_dialogue import fixed_dialogue_mismatches
    from .repair import required_repair_reasons
    clean_text = (metron / f"draft.{edition:03d}.md").read_text(encoding="utf-8")
    # 校正なしで決まる必須（Beat の対応の崩れと打ち切り）。打ち切りは校正済みなら分類の指摘に出るので、
    # そちらでは重ねない。
    precheck = required_repair_reasons(metrics, beats, None, clean_text, spans)
    mapping_notes = [ReportFinding(code=reason, note="Beat mapping requires repair")
                     for reason in precheck if reason not in {"GenerationTruncated", "FixedDialogueMismatch"}]
    if "FixedDialogueMismatch" in precheck:
        ids = fixed_dialogue_mismatches(beats, clean_text, spans)
        mapping_notes.append(ReportFinding(code="FixedDialogueMismatch",
                                           note="確定台詞の原文と順番を確認する Beat: " + ", ".join(ids)))
    marked_text = marked.read_text(encoding="utf-8")
    if "coverage" in precheck and not _BEAT_MARK.search(marked_text):
        # 計画 §14 案 B: 受け取りで止める前の古い run に、印の無い稿が残っている場合の手がかり。
        mapping_notes.append(ReportFinding(
            code="BEAT_MARKERS_ABSENT",
            note="the received draft has no Beat markers, so every Beat reads as missing; "
                 + _unmarked_hint(matching_marked_drafts(root, request.scene_id, marked_text))))
    truncation_notes = [ReportFinding(code="GenerationTruncated",
                                      note=f"finish_reason={metrics.metrics.finish_reason!r}; generation was cut off")
                        for reason in precheck if reason == "GenerationTruncated"]
    floor_met = metrics.metrics.scene.chars >= beats.generation.chars_floor
    length_notes = [] if floor_met else [ReportFinding(
        code="LENGTH_REFINE_PENDING",
        note=f"分量は清書待ち（場面 {metrics.metrics.scene.chars} / 床 {beats.generation.chars_floor} 字）",
    )]
    if not request.model.calibrated:
        return ItemStatus.FINDINGS, [], [*mapping_notes, *truncation_notes, *length_notes, ReportFinding(
            code="MODEL_UNCALIBRATED", note=_UNCALIBRATED_NOTE)], floor_met
    try:
        calibration = load_model_calibration(
            repo_root / "config" / "metron_models.yaml",
            request.model.id,
        )
    except CalibrationNotReady:
        return (
            ItemStatus.FINDINGS,
            [],
            [*mapping_notes, *truncation_notes, *length_notes,
             ReportFinding(code="MODEL_UNCALIBRATED", note=_UNCALIBRATED_NOTE)],
            floor_met,
        )
    classified = classify_metrics(metrics, beats, calibration, spans=spans)
    notes = [
        ReportFinding(
            code=finding.failure.value,
            note=finding.reason,
            auto_repair=finding.auto_repair,
        )
        for finding in classified.findings
    ]
    return ItemStatus.FINDINGS if classified.findings or mapping_notes else ItemStatus.SUCCESS, [], [*notes, *mapping_notes, *length_notes], floor_met


def _refuse_receive_after_terminal_repair(dest: Path, incoming: str) -> None:
    path = dest / "repair_state.json"
    if not path.is_file():
        return
    from .repair import read_state
    state = read_state(path)
    if state.status not in {"completed", "escalated"}:
        return
    allowed = {state.source_hash, *state.output_hashes}
    if incoming in allowed:
        return
    raise BridgeError(
        "JOB_CONFLICT",
        "repair session is terminal; start a new run",
    )


def _refuse_receive_after_publish(dest: Path) -> None:
    path = dest / "publish_state.json"
    if not path.is_file():
        return
    from .publish import read_publish_state
    state = read_publish_state(path)
    if state.status == "completed":
        raise BridgeError(
            "JOB_CONFLICT",
            "this run already published; start a new run",
        )
    raise BridgeError(
        "JOB_CONFLICT",
        "publish is in progress; finish it before receiving another candidate",
    )


def _assert_base_text_current(root: Path, request: RequestDocument) -> None:
    text_file = resolve_work_path(root, request.target.text_path)
    exists = text_file.is_file()
    if exists != request.target.base_exists:
        raise BridgeError(
            "STALE_EVIDENCE",
            "text file existence changed since prepare",
            refs={
                "path": request.target.text_path,
                "expected_exists": request.target.base_exists,
                "actual_exists": exists,
            },
            exit_code=1,
        )
    if not exists:
        return
    current_raw = raw_sha256(text_file)
    current_text = text_sha256(text_file.read_text(encoding="utf-8"))
    if (
        current_raw != request.target.base_raw_sha256
        or current_text != request.target.base_text_sha256
    ):
        raise BridgeError(
            "STALE_EVIDENCE",
            "base hash does not match current text",
            refs={
                "path": request.target.text_path,
                "expected": request.target.base_text_sha256,
                "actual": current_text,
            },
            exit_code=1,
        )


def _assert_received_candidates_current(root: Path, dest: Path) -> None:
    refs_path = dest / "artifact_refs.json"
    if not refs_path.is_file():
        return
    refs = load_json_model(refs_path, ArtifactRefsDocument)
    item = refs.candidate
    if item is None:
        return
    path = resolve_work_path(root, item.path)
    if not path.is_file():
        raise BridgeError(
            "STALE_EVIDENCE",
            "received candidate is missing; receive it again",
            refs={"path": item.path, "expected": item.raw_sha256},
            exit_code=1,
        )
    actual = raw_sha256(path)
    if actual != item.raw_sha256:
        raise BridgeError(
            "STALE_EVIDENCE",
            "received candidate changed; receive it again",
            refs={
                "path": item.path,
                "expected": item.raw_sha256,
                "actual": actual,
            },
            exit_code=1,
        )


def _resolve_inspect_edition(
    root: Path,
    request: RequestDocument,
    dest: Path,
    marked_path: Path | None,
) -> tuple[Path, str, str]:
    if marked_path is not None:
        if not marked_path.is_file():
            raise BridgeError(
                "UNKNOWN_REF",
                f"inspect target not found: {marked_path}",
                refs={"path": str(marked_path)},
            )
        _assert_marked_matches_received(dest, marked_path)
        path = marked_path
    else:
        path = _latest_candidate_path(root, dest)
        if path is None:
            novel = resolve_work_path(root, request.target.text_path)
            if novel.is_file():
                path = novel
            else:
                raise BridgeError(
                    "UNKNOWN_REF",
                    "no received candidate and text file is missing",
                    refs={"path": request.target.text_path},
                )
    body = path.read_text(encoding="utf-8")
    return path, read_normalized(path), text_sha256(body)


def _latest_candidate_path(root: Path, dest: Path) -> Path | None:
    refs_path = dest / "artifact_refs.json"
    if refs_path.is_file():
        refs = load_json_model(refs_path, ArtifactRefsDocument)
        if refs.candidate is not None:
            path = resolve_work_path(root, refs.candidate.path)
            if path.is_file():
                return path
    legacy = dest / "candidate.md"
    if legacy.is_file():
        return legacy
    return None


def _assert_marked_matches_received(dest: Path, marked: Path) -> None:
    refs_path = dest / "artifact_refs.json"
    if not refs_path.is_file():
        return
    refs = load_json_model(refs_path, ArtifactRefsDocument)
    if refs.candidate is None:
        return
    actual = raw_sha256(marked)
    if actual == refs.candidate.raw_sha256:
        return
    raise BridgeError(
        "STALE_EVIDENCE",
        "inspect --marked does not match the received candidate",
        refs={
            "path": str(marked),
            "expected": refs.candidate.raw_sha256,
            "actual": actual,
        },
        exit_code=1,
    )


def _input_rel_paths(root: Path, request: RequestDocument) -> list[str]:
    extra: list[str] = []
    text_file = resolve_work_path(root, request.target.text_path)
    if text_file.is_file():
        extra.append(request.target.text_path)
    if request.flags.metron is FlagValue.ON:
        extra.extend(
            [
                unit_rel(root, "metron", request.scene_id, "contract.yaml"),
                unit_rel(root, "metron", request.scene_id, "beats.yaml"),
            ]
        )
    if request.flags.chronos is FlagValue.ON:
        extra.append("chronos/chronos.config.yaml")
        extra.extend(
            [
                "chronos/entities/characters.yaml",
                "chronos/entities/locations.yaml",
                "chronos/scenes.yaml",
            ]
        )
        entities = root / "chronos" / "entities"
        if entities.is_dir():
            extra.extend(
                path.relative_to(root).as_posix()
                for path in sorted(entities.glob("**/*.yaml"))
            )
        events = root / "chronos" / "events"
        if events.is_dir():
            extra.extend(
                path.relative_to(root).as_posix()
                for path in sorted(events.glob("**/*.yaml"))
            )
        extra.append(
            unit_rel(root, "writing", request.scene_id, request.run_id, "links.yaml")
        )
    return _unique_paths(extra)


def _unique_paths(paths: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for path in paths:
        if path in seen:
            continue
        seen.add(path)
        ordered.append(path)
    return ordered


def _refresh_context_if_stale(
    root: Path,
    dest: Path,
    request: RequestDocument,
) -> tuple[ContextDocument, bool]:
    context = load_json_model(dest / "context.json", ContextDocument)
    extra = _input_rel_paths(root, request)
    current = collect_input_hashes(root, extra)
    # 置き場の移行の前後で同じ組を同じものとして比べる（パスの文字列は置き場によらない形にそろえる）。
    recorded = {(canonical_rel(item.path), item.raw_sha256) for item in context.input_hashes}
    actual = {(canonical_rel(item.path), item.raw_sha256) for item in current}
    if recorded == actual:
        return context, False
    store = None
    links = None
    if request.flags.chronos is FlagValue.ON:
        try:
            store = load_store(root)
        except ChronosLoadError as error:
            raise BridgeError("UNKNOWN_REF", str(error)) from error
        links = _validated_run_links(dest, request, store)
    metron_dir = (
        metron_scene_dir(root, request.scene_id)
        if request.flags.metron is FlagValue.ON
        else None
    )
    context = build_context(
        root,
        request,
        store=store,
        links=links,
        metron_root=metron_dir,
        extra_hashes=extra,
    )
    write_model(dest / "context.json", context, json_format=True)
    write_text(dest / "context.md", render_context_md(context))
    return context, True


def _text_state_status(
    observed: ObservationsDocument,
    context: ContextDocument,
    c1_errors: list[ErrorItem],
) -> ItemStatus:
    if any(item.code in {"RANGE_MISMATCH", "UNKNOWN_REF"} for item in c1_errors):
        return ItemStatus.FAILED
    if any(item.code == "TEXT_STATE_MISMATCH" for item in c1_errors):
        return ItemStatus.FAILED
    if any(item.code == "TEXT_STATE_UNVERIFIED" for item in c1_errors):
        return ItemStatus.UNRESOLVED
    if observed.expected_total == 0:
        return ItemStatus.SKIPPED
    expected_keys = {
        (item.event_id, item.actor_id, item.dimension, item.state_at.value)
        for item in context.expected_checks
    }
    matches = [
        item
        for item in observed.items
        if item.confirmation is Confirmation.MATCH
        and (
            item.event_id,
            item.actor_id,
            item.dimension,
            item.state_at.value,
        )
        in expected_keys
    ]
    return (
        ItemStatus.SUCCESS
        if len(matches) == observed.expected_total
        else ItemStatus.UNRESOLVED
    )


def _apply_generation(
    refs: ArtifactRefsDocument,
    candidate_hash: str,
    finish_reason: str | None,
    model_id: str,
) -> None:
    if finish_reason:
        refs.generation = GenerationProvenance(
            candidate_raw_sha256=candidate_hash,
            finish_reason=finish_reason,
            model_id=model_id,
        )
        return
    if refs.generation is not None and refs.generation.candidate_raw_sha256 != candidate_hash:
        refs.generation = None


def _edition_finish_reason(
    root: Path,
    dest: Path,
    source: Path,
    measured: MetricsDocument | None = None,
) -> str | None:
    del measured
    refs_path = dest / "artifact_refs.json"
    if not refs_path.is_file():
        return None
    refs = load_json_model(refs_path, ArtifactRefsDocument)
    source_hash = raw_sha256(source)
    source_text = text_sha256(source.read_text(encoding="utf-8"))
    if refs.candidate is None or refs.candidate.raw_sha256 != source_hash:
        return None
    if (
        refs.generation is not None
        and refs.generation.candidate_raw_sha256 == source_hash
        and refs.generation.finish_reason
    ):
        return refs.generation.finish_reason
    metrics_ref = (refs.metron or {}).get("metrics")
    if metrics_ref is None:
        return None
    path = resolve_work_path(root, metrics_ref.path)
    if not path.is_file() or raw_sha256(path) != metrics_ref.raw_sha256:
        return None
    stored = load_metron_model(path, MetricsDocument)
    if stored.metrics.source_raw_sha256 != source_hash:
        return None
    if (
        stored.metrics.source_text_sha256
        and stored.metrics.source_text_sha256 != source_text
    ):
        return None
    return stored.metrics.finish_reason


def _remember_metron_sources(
    root: Path,
    request: RequestDocument,
    refs: ArtifactRefsDocument,
    *,
    marked: ArtifactRef,
) -> None:
    if request.flags.metron is not FlagValue.ON or request.request_kind is RequestKind.STATUS_BLOCK:
        return
    metron = metron_scene_dir(root, request.scene_id)
    refs.metron = refs.metron or {}
    previous = refs.metron.get("marked")
    refs.metron["marked"] = marked
    if previous is None or previous.raw_sha256 != marked.raw_sha256:
        refs.metron.pop("metrics", None)
        refs.metron.pop("spans", None)
    for key, name in (("contract", "contract.yaml"), ("beats", "beats.yaml")):
        path = metron / name
        if path.is_file():
            refs.metron[key] = ArtifactRef(
                path=_rel(root, path),
                raw_sha256=raw_sha256(path),
            )


def _next_versioned_path(directory: Path, prefix: str, suffix: str) -> Path:
    numbers: list[int] = []
    for path in directory.glob(f"{prefix}.*{suffix}"):
        mid = path.name.removeprefix(f"{prefix}.").removesuffix(suffix)
        if mid.isdigit():
            numbers.append(int(mid))
    return directory / f"{prefix}.{next_index(numbers):03d}{suffix}"


def _validated_run_links(
    dest: Path,
    request: RequestDocument,
    store: ChronosStore,
) -> LinksDocument | None:
    if request.flags.chronos is not FlagValue.ON:
        return None
    links_path = dest / "links.yaml"
    if not links_path.is_file():
        return None
    links = load_model(links_path, LinksDocument)
    raise_if_errors(
        validate_links(
            links,
            store,
            scene_id=request.scene_id,
            metron_on=request.flags.metron is FlagValue.ON,
        )
    )
    return links


def _edition_intact(root: Path, item: ArtifactRef, incoming: str) -> bool:
    if item.raw_sha256 != incoming:
        return False
    path = resolve_work_path(root, item.path)
    return path.is_file() and raw_sha256(path) == incoming


def _observations_from_run(root: Path, scene_id: str, from_run: str) -> Path:
    if not re.fullmatch(r"run-\d{4,}", from_run):
        raise BridgeError("BAD_ID", "invalid from-run")
    source = writing_scene_dir(root, scene_id) / from_run
    if not source.is_dir():
        raise BridgeError("UNKNOWN_REF", f"from-run not found: {source}")
    inherited = source / "observations.json"
    if not inherited.is_file():
        raise BridgeError("UNKNOWN_REF", "from-run has no observations.json")
    return inherited


def _next_metron_run(metron: Path) -> int:
    numbers: list[int] = []
    for path in metron.glob("metrics.*.yaml"):
        part = path.name.removeprefix("metrics.").removesuffix(".yaml")
        if part.isdigit():
            numbers.append(int(part))
    return next_index(numbers)


def _matching_metron_edition(
    metron: Path, source_hash: str
) -> tuple[int, MetricsDocument, SpansDocument] | None:
    matches: list[tuple[int, Path]] = []
    for path in metron.glob("metrics.*.yaml"):
        part = path.name.removeprefix("metrics.").removesuffix(".yaml")
        if not part.isdigit():
            continue
        stored = load_metron_model(path, MetricsDocument)
        if stored.metrics.source_raw_sha256 == source_hash:
            matches.append((int(part), path))
    if not matches:
        return None
    edition, metrics_path = max(matches, key=lambda item: item[0])
    spans_path = metron / f"spans.{edition:03d}.yaml"
    if not spans_path.is_file():
        return None
    return (
        edition,
        load_metron_model(metrics_path, MetricsDocument),
        load_metron_model(spans_path, SpansDocument),
    )


def _validate_selector(normalized: str, selector: Selector) -> None:
    if selector.kind is SelectorKind.OFFSET:
        if not re.fullmatch(r"\d+:\d+", selector.value):
            raise BridgeError("BAD_ID", "offset selector must be start:end")
        start, end = (int(part) for part in selector.value.split(":"))
        if not 0 <= start <= end <= len(normalized):
            raise BridgeError(
                "STALE_EVIDENCE",
                "offset selector is outside the current text",
                refs={"start": start, "end": end, "length": len(normalized)},
            )
        return
    if selector.kind is SelectorKind.HEADING and selector.value not in normalized:
        raise BridgeError(
            "UNKNOWN_REF",
            "selector heading was not found in the text",
            refs={"value": selector.value},
        )
    if selector.kind is SelectorKind.HTML_COMMENT and selector.value not in normalized:
        raise BridgeError(
            "UNKNOWN_REF",
            "selector comment was not found in the text",
            refs={"value": selector.value},
        )


def _rel(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _render_report_md(report: ReportDocument) -> str:
    required, advisory, other = partition_findings(report.findings)
    repair_label = metron_auto_repair_label(report)
    lines = [
        f"# report {report.run_id}",
        "",
        f"- 本文保存: {report.text_save.value}",
        f"- METRON計測・判定: {report.metron.value}",
        f"- CHRONOS登録データ検査: {report.chronos_registered.value}",
        f"- 本文状態照合: {report.text_state.value}",
    ]
    if report.length_status == "refine_pending":
        pending = next((item.note for item in report.findings if item.code == "LENGTH_REFINE_PENDING"), None)
        if pending:
            lines.append(f"- {pending}")
    if repair_label:
        lines.append(f"- 自動修復: {repair_label}")
    if report.next_action:
        lines.append(f"- 次手: {report.next_action}")
    lines.extend(["", "## required", "", _render_finding_block(required)])
    lines.extend(["", "## advisory", "", _render_finding_block(advisory)])
    if other:
        lines.extend(["", "## other", "", _render_finding_block(other)])
    return "\n".join(lines) + "\n"


def _render_finding_block(items: list[ReportFinding]) -> str:
    if not items:
        return "なし"
    rendered: list[str] = []
    for item in items:
        label = item.code or "note"
        rendered.append(f"- {label}: {item.note}")
    return "\n".join(rendered)
