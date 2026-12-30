"""Beat予算をWriter向けのプロンプトへ変換する。"""

from __future__ import annotations

from fixed_dialogue import writer_note
from novel_char_count import count_chars

from .models import Beat, BeatBudget, PromptBudget, instruction_target_chars


def to_prompt_budget(budget: BeatBudget) -> PromptBudget:
    """構造予算に、字数配分と指示目標を付けて渡す。"""

    floor = budget.chars_hint
    return PromptBudget(
        paragraphs=budget.paragraphs,
        dialogue_turns=budget.dialogue_turns,
        sensory=budget.sensory,
        interiority=budget.interiority,
        new_facts=budget.new_facts,
        chars_floor=floor,
        chars_instruction=instruction_target_chars(floor),
    )


def _range_text(value: tuple[int, int | None]) -> str:
    lower, upper = value
    return f"{lower}〜{upper if upper is not None else '上限なし'}"


def build_beat_prompt(
    beat: Beat,
    *,
    previous_context: str | None = None,
    include_new_facts: bool = True,
    intent_only: bool = False,
) -> str:
    """Beatの意図・構造予算・字数配分を含む Writer 向け指示を作る。

    Deepen は出来事を足さない操作なので ``include_new_facts=False`` で新規事実の指示を出さない。
    """

    budget = to_prompt_budget(beat.budget)
    lines = [
        f"Beat {beat.id} を執筆する。",
        f"種別: {beat.type}",
        f"意図: {beat.intent}",
        f"重要度: {beat.weight}",
        f"本文段落数: {_range_text(budget.paragraphs)}",
        f"会話の発話行数: {_range_text(budget.dialogue_turns)}",
        f"感覚描写: 少なくとも {budget.sensory} 箇所",
        f"内面描写: 少なくとも {budget.interiority} 箇所",
        f"配分の目安: {budget.chars_floor}字（未達は清書用に記録。極端に短い場合は欠落判定あり）",
        f"指示目標: {budget.chars_instruction}字（初稿の助言）",
        "水増し禁止。計画にない出来事・選択を足さず、既にある出来事の解像度（動作の分解・感覚・心理の迷いと判断・相手の反応・その人物らしい癖）と、感情の変化と身体の変化、会話を、すでに書いた内容の言い換えではなく固有の情報で深める。",
        "Beatの冒頭で状況を再説明せず、直前の文脈から続ける。",
        "指定した出来事と結末を変更しない。",
    ]
    if beat.fixed_dialogue:
        lines.append(writer_note(beat.fixed_dialogue))
    if intent_only:
        # 規定量調整の中の欠落の埋め（計画 §16.4）。新しい事実を足さない調整の中なので、新規事実の指示を出さない。
        lines.append("この Beat の意図にある出来事を書く。意図にない事実・出来事は足さない。"
                     "前後の Beat の出来事を先取りしたり、繰り返したりしない。")
    if include_new_facts and budget.new_facts > 0:
        lines.extend(
            [
                f"新規事実を {budget.new_facts} 件導入する。意図した新規事実ごとに、本文中へ <!--fact:<id>--> を1つ置く。",
                "factマーカーは検査用のゼロ幅コメントであり、読者向けの文字として書かない。",
            ]
        )
    if previous_context:
        lines.extend(
            [
                "直前Beatの末尾文脈（ここから直結して続ける）:",
                previous_context,
            ]
        )
    lines.extend(
        [
            "次の形式でBeatマーカーを含めて出力する:",
            f"<!--beat:{beat.id}-->",
            "（本文）",
            f"<!--/beat:{beat.id}-->",
        ]
    )
    return "\n".join(lines)


def current_beat_chars(text: str) -> int:
    return count_chars(text, strip_fm=False)
