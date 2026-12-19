"""METRON の永続データモデル。

Pydantic モデルを実行時の契約とし、YAML は ``storage.py`` 経由で保存する。
"""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


_SCENE_ID_PATTERN = r"^ch\d{2,}-\d{3,}$"
_BEAT_ID_PATTERN = r"^[A-Za-z][A-Za-z0-9_-]*$"

DEFAULT_SCENE_CHARS_FLOOR = 4000
INSTRUCTION_OVERSHOOT = 1.4


def instruction_target_chars(
    floor: int,
    *,
    overshoot: float = INSTRUCTION_OVERSHOOT,
) -> int:
    """検査の床以上の指示目標を返す。生成は控えめで足りなくなるため。

    ``round(floor * 1.4)`` が床と同じになる極小床（例: 1）では床そのものを返す。
    """

    if floor < 1:
        raise ValueError("floor must be positive")
    if overshoot < 1:
        raise ValueError("overshoot must be at least 1")
    return max(floor, round(floor * overshoot))


class StrictModel(BaseModel):
    """未知キーを黙って捨てず、契約の typo を検出する基底モデル。"""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        validate_assignment=True,
    )


class NarrativeDistance(str, Enum):
    CLOSE = "close"
    MEDIUM = "medium"
    SUMMARY = "summary"


class Failure(str, Enum):
    BEAT_MISSING = "BeatMissing"
    BEAT_THIN = "BeatThin"
    SUMMARY_COLLAPSE = "SummaryCollapse"
    ENDING_RUSH = "EndingRush"
    TOO_SHORT = "TooShort"
    GENERATION_TRUNCATED = "GenerationTruncated"
    POV_DRIFT = "POVDrift"
    CONTINUITY_ERROR = "ContinuityError"


class SceneState(StrictModel):
    location: str | None = None
    action: str | None = None
    emotion: str | None = None


class SceneDefinition(StrictModel):
    id: str = Field(pattern=_SCENE_ID_PATTERN)
    pov: str = Field(min_length=1)
    narrative_distance: NarrativeDistance = NarrativeDistance.CLOSE
    chronos_span: tuple[str, str] | None = None
    start_state: SceneState | None = None
    end_state: SceneState | None = None
    forbidden: list[str] = Field(default_factory=list)
    # 意図した反復（モチーフ）。場面単位の反復検査（D18）で、この語句を含む反復は許す。
    allowed_repeats: list[str] = Field(default_factory=list)


class SceneContract(StrictModel):
    scene: SceneDefinition


class BeatBudget(StrictModel):
    paragraphs: tuple[int, int | None]
    dialogue_turns: tuple[int, int | None]
    sensory: int = Field(ge=0)
    interiority: int = Field(ge=0)
    new_facts: int = Field(ge=0)
    chars_hint: int = Field(gt=0)

    @model_validator(mode="after")
    def validate_ranges(self) -> "BeatBudget":
        for lower, upper in (self.paragraphs, self.dialogue_turns):
            if lower < 0 or (upper is not None and upper < lower):
                raise ValueError("budget range must be non-negative and ordered")
        return self


class PromptBudget(StrictModel):
    """Writer に渡す離散要素予算と分量の床・指示目標。"""

    paragraphs: tuple[int, int | None]
    dialogue_turns: tuple[int, int | None]
    sensory: int = Field(ge=0)
    interiority: int = Field(ge=0)
    new_facts: int = Field(ge=0)
    chars_floor: int = Field(gt=0)
    chars_instruction: int = Field(gt=0)

    @model_validator(mode="after")
    def validate_instruction_at_least_floor(self) -> "PromptBudget":
        if self.chars_instruction < self.chars_floor:
            raise ValueError("chars_instruction must be at least chars_floor")
        return self


class Beat(StrictModel):
    id: str = Field(pattern=_BEAT_ID_PATTERN)
    type: Literal["action", "dialogue", "discovery", "hook", "transition"]
    intent: str = Field(min_length=1)
    fixed_dialogue: list[str] = Field(default_factory=list)
    weight: Literal["light", "normal", "heavy"] = "normal"
    isolated: bool = False
    expandable: bool = True
    budget: BeatBudget
    # ジャンルの芯（genre 葉の「起草での芯」）のうち、この Beat で使う項の名前。
    # None（欄なし）は全部の行、[] は芯を使わない（「芯の使い方」「避けること」だけ）。
    core: list[str] | None = None

    @model_validator(mode="before")
    @classmethod
    def validate_fixed_dialogue(cls, data):
        if isinstance(data, dict) and isinstance(data.get("fixed_dialogue"), (list, tuple)):
            for line in data["fixed_dialogue"]:
                if not isinstance(line, str) or not line or line != line.strip() or any(c in line for c in "「」\r\n"):
                    raise ValueError("fixed_dialogue は外側の鍵括弧・前後の空白を除き、一発話ずつ指定する")
        return data

    @model_validator(mode="after")
    def validate_core(self) -> "Beat":
        if self.core is None:
            return self
        # str_strip_whitespace で前後の空白は落ちている。validate_assignment があるので self へは代入しない
        if any(not name for name in self.core):
            raise ValueError("core names must be non-empty")
        if len(self.core) != len(set(self.core)):
            raise ValueError("core names must be unique")
        return self


class GenerationSpec(StrictModel):
    granularity: Literal["scene", "beat", "auto"] = "auto"
    chars_floor: int = Field(default=DEFAULT_SCENE_CHARS_FLOOR, ge=1)


class LengthTolerance(StrictModel):
    lower: float = Field(default=0.97, gt=0, le=1)
    upper: float = Field(default=1.03, ge=1)


class LengthTarget(StrictModel):
    """規定量調整の許容帯（_how_to.example/length_ops.md）。床とは別に満たす。"""

    target_chars: int = Field(gt=0)
    tolerance: LengthTolerance = Field(default_factory=LengthTolerance)
    scope: Literal["beat", "scene", "chapter"] = "scene"
    beat_id: str | None = Field(default=None, pattern=_BEAT_ID_PATTERN)
    max_passes: int = Field(default=3, ge=1)
    # D19: ユーザーが言った字数（清書後の仕上がり目標）。target_chars はそれに余地を足した増量の目標。
    finish_chars: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_scope(self) -> "LengthTarget":
        if self.scope == "beat" and self.beat_id is None:
            raise ValueError("scope beat requires beat_id")
        if self.scope != "beat" and self.beat_id is not None:
            raise ValueError("beat_id is only allowed with scope beat")
        return self


class BeatPlan(StrictModel):
    generation: GenerationSpec = Field(default_factory=GenerationSpec)
    beats: list[Beat] = Field(min_length=1)
    length_target: LengthTarget | None = None

    @model_validator(mode="after")
    def validate_unique_ids(self) -> "BeatPlan":
        ids = [beat.id for beat in self.beats]
        if len(ids) != len(set(ids)):
            raise ValueError("Beat IDs must be unique")
        if self.length_target and self.length_target.beat_id not in (None, *ids):
            raise ValueError("length_target.beat_id is not in the BeatPlan")
        return self


class GeneratorInfo(StrictModel):
    model: str = Field(min_length=1)
    granularity: Literal["scene", "beat", "auto"]
    temperature: float | None = None


class SpanRecord(StrictModel):
    beat: str = Field(pattern=_BEAT_ID_PATTERN)
    start: int = Field(ge=0)
    end: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_interval(self) -> "SpanRecord":
        if self.end < self.start:
            raise ValueError("span end must be greater than or equal to start")
        return self


class SpansDocument(StrictModel):
    run: int = Field(ge=1)
    generator: GeneratorInfo | None = None
    spans: list[SpanRecord] = Field(default_factory=list)
    missing_markers: list[str] = Field(default_factory=list)
    parse_errors: list[str] = Field(default_factory=list)
    fact_annotations: dict[str, list[str]] = Field(default_factory=dict)


class BeatMetrics(StrictModel):
    id: str = Field(pattern=_BEAT_ID_PATTERN)
    chars: int = Field(ge=0)
    budget_ratio: float = Field(ge=0)
    paragraphs: int = Field(ge=0)
    dialogue_turns: int = Field(ge=0)
    sensory: int = Field(ge=0)
    interiority: int = Field(ge=0)
    new_facts: int | None = Field(default=None, ge=0)
    new_facts_source: Literal["annotation", "unmeasured"] = "unmeasured"
    measurement_methods: dict[str, str] = Field(default_factory=dict)
    summary_markers: list[str] = Field(default_factory=list)
    time_density: float | None = None


class SceneMetrics(StrictModel):
    chars: int = Field(ge=0)
    overall_budget_ratio: float | None = Field(default=None, ge=0)
    head_tail_ratio: float | None = Field(default=None, ge=0)
    coverage: bool


class MetricsPayload(StrictModel):
    run: int = Field(ge=1)
    finish_reason: str | None = None
    source_raw_sha256: str | None = None
    source_text_sha256: str | None = None
    beats: list[BeatMetrics] = Field(default_factory=list)
    scene: SceneMetrics


class MetricsDocument(StrictModel):
    metrics: MetricsPayload
