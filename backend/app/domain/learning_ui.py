"""The one authoritative schema for visual teaching cards inside tutor replies.

The model writes each card as `<json>{"type": ..., "data": {...}}</json>`. The
same models validate streamed cards, stored message parts, and generate the
JSON Schema injected into the system prompt.
"""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    model_validator,
)

from app.domain.mistakes import PatternKey

MAX_BLOCK_BYTES = 8 * 1024
MAX_CARDS_PER_REPLY = 2
# One correction card may list several fixes from the learner's last message.
MAX_CORRECTIONS = 4
# Text parts are a storage/transport part type, never a model card type.
MAX_TEXT_PART_CHARS = 20_000
# A clue card's last level gives the answer.
MAX_CLUE_LEVEL = 4


def _text(max_length: int) -> Any:
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)]


Sentence = _text(500)
Short = _text(100)
Field300 = _text(300)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


def _optional() -> Any:
    # Optional by omission: the default is not validated, but an explicit null is
    # rejected because the field type is a string.
    return Field(default=None, json_schema_extra=lambda schema: schema.pop("default", None))


class CorrectionItem(_Strict):
    original: Sentence
    corrected: Sentence
    reason: Field300 = _optional()
    # The recurring mistake group this fix belongs to. Optional so cards stored
    # before patterns existed stay valid; only items with one are remembered.
    pattern: PatternKey = _optional()


class CorrectionData(_Strict):
    items: Annotated[list[CorrectionItem], Field(min_length=1, max_length=MAX_CORRECTIONS)]


class AlternativeData(_Strict):
    original: Sentence
    alternative: Sentence
    explanation: Field300 = _optional()


class VocabularyData(_Strict):
    expression: Short
    meaning: Field300
    example: Field300 = _optional()


class GrammarData(_Strict):
    rule: Field300
    pattern: Field300
    example: Field300 = _optional()


class PronunciationData(_Strict):
    word: Short
    pronunciation: Short
    tip: Field300 = _optional()


class PracticeData(_Strict):
    instruction: Field300
    hint: Field300 = _optional()


class ClueData(_Strict):
    """A fix-it-yourself prompt in a lesson: the learner's own sentence and a hint, not the fix.

    Levels follow the clue ladder: 1 says there is a mistake, 2 points to where,
    3 offers a choice, 4 finally gives the answer. The answer is kept only at level 4.
    """

    sentence: Sentence
    level: Annotated[int, Field(ge=1, le=MAX_CLUE_LEVEL)]
    hint: Field300 = _optional()
    choices: Annotated[list[Short], Field(min_length=2, max_length=3)] = _optional()
    answer: Sentence = _optional()
    pattern: PatternKey = _optional()

    @model_validator(mode="before")
    @classmethod
    def _answer_last(cls, value: Any) -> Any:
        if isinstance(value, dict) and value.get("level") != MAX_CLUE_LEVEL and "answer" in value:
            value = {key: item for key, item in value.items() if key != "answer"}
        return value


class CorrectionCard(_Strict):
    type: Literal["correction"]
    data: CorrectionData


class AlternativeCard(_Strict):
    type: Literal["alternative"]
    data: AlternativeData


class VocabularyCard(_Strict):
    type: Literal["vocabulary"]
    data: VocabularyData


class GrammarCard(_Strict):
    type: Literal["grammar"]
    data: GrammarData


class PronunciationCard(_Strict):
    type: Literal["pronunciation"]
    data: PronunciationData


class PracticeCard(_Strict):
    type: Literal["practice"]
    data: PracticeData


class ClueCard(_Strict):
    type: Literal["clue"]
    data: ClueData


VisualCard = Annotated[
    CorrectionCard
    | AlternativeCard
    | VocabularyCard
    | GrammarCard
    | PronunciationCard
    | PracticeCard
    | ClueCard,
    Field(discriminator="type"),
]
_cards = TypeAdapter(VisualCard)


class CardError(ValueError):
    """A visual block that must be dropped; the message never includes card content."""


def validate_card(value: Any) -> dict[str, Any]:
    """Return the normalized `{type, data}` card, or raise CardError."""
    try:
        card = _cards.validate_python(value)
    except ValidationError as error:
        raise CardError(f"invalid card: {error.error_count()} schema error(s)") from None
    return card.model_dump(mode="json", exclude_none=True)


def parse_card(raw: str) -> dict[str, Any]:
    if len(raw.encode("utf-8")) > MAX_BLOCK_BYTES:
        raise CardError("card exceeds the size limit")
    try:
        value = json.loads(raw)
    except ValueError:
        raise CardError("card is not valid JSON") from None
    return validate_card(value)


def card_json_schema() -> dict[str, Any]:
    return _cards.json_schema()


def text_part(text: str) -> dict[str, Any]:
    return {"type": "text", "data": {"text": text}}


def validate_parts(value: Any) -> list[dict[str, Any]] | None:
    """Validate stored ordered parts. Incompatible data returns None (render text only)."""
    if not isinstance(value, list) or not value:
        return None
    parts: list[dict[str, Any]] = []
    cards = 0
    for item in value:
        if not isinstance(item, dict) or set(item) != {"type", "data"}:
            return None
        if item["type"] == "text":
            data = item["data"]
            if (
                not isinstance(data, dict)
                or set(data) != {"text"}
                or not isinstance(data["text"], str)
                or len(data["text"]) > MAX_TEXT_PART_CHARS
            ):
                return None
            parts.append(text_part(data["text"]))
            continue
        try:
            parts.append(validate_card(item))
        except CardError:
            return None
        cards += 1
    return parts if cards <= MAX_CARDS_PER_REPLY else None


_CONTEXT_FIELDS = {
    "alternative": ("original", "alternative", "explanation"),
    "vocabulary": ("expression", "meaning", "example"),
    "grammar": ("rule", "pattern", "example"),
    "pronunciation": ("word", "pronunciation", "tip"),
    "practice": ("instruction", "hint"),
}


def card_context(card: dict[str, Any]) -> str:
    """A bounded plain-text note so the tutor remembers what a card showed."""
    data = card["data"]
    if card["type"] == "correction":
        fields = "; ".join(
            f"{item['original']} -> {item['corrected']}"
            + (f" ({item['reason']})" if "reason" in item else "")
            for item in data["items"]
        )
        return f"[Shown correction card — {fields}]"
    if card["type"] == "clue":
        fields = f"{data['sentence']} (level {data['level']}"
        fields += f"; hint: {data['hint']}" if "hint" in data else ""
        fields += f"; choices: {' / '.join(data['choices'])}" if "choices" in data else ""
        fields += f"; answer: {data['answer']}" if "answer" in data else ""
        return f"[Shown clue card — {fields})]"
    fields = "; ".join(f"{name}: {data[name]}" for name in _CONTEXT_FIELDS[card["type"]] if name in data)
    return f"[Shown {card['type']} card — {fields}]"


_ORDINALS = ("First", "Second", "Third", "Fourth")
_END_PUNCTUATION = ".!?…"


def _sentence(text: str) -> str:
    text = text[:1].upper() + text[1:]
    return text if text.endswith(tuple(_END_PUNCTUATION)) else f"{text}."


def card_speech(card: dict[str, Any]) -> str:
    """What the tutor says aloud for a card, built from its fields without the LLM.

    Corrections are read like a teacher would: the learner's wording, the fix and
    why. Clues quote the learner's sentence and give that level's hint, never the
    fix until the last level. Other card types are only shown.
    """
    if card["type"] == "clue":
        return _clue_speech(card["data"])
    if card["type"] != "correction":
        return ""
    items = card["data"]["items"]
    lines = []
    for index, item in enumerate(items):
        original = item["original"].rstrip(".,;:")
        line = f'Instead of "{original}", say "{_sentence(item["corrected"])}"'
        if len(items) > 1:
            line = f"{_ORDINALS[index]}, {line[0].lower()}{line[1:]}"
        if "reason" in item:
            line += f" {_sentence(item['reason'])}"
        lines.append(line)
    return " ".join(lines)


def _clue_speech(data: dict[str, Any]) -> str:
    sentence = data["sentence"].rstrip(".,;:!?")
    hint = f" {_sentence(data['hint'])}" if "hint" in data else ""
    level = data["level"]
    if level == 1:
        return f'You said: "{sentence}." There\'s a mistake in this sentence.{hint} Can you fix it?'
    if level == 2:
        return f'Let\'s look at "{sentence}" again.{hint} Try once more.'
    if level == 3:
        if "choices" in data:
            options = data["choices"]
            quoted = [f'"{item}"' for item in options]
            listed = " or ".join(quoted) if len(quoted) == 2 else f"{', '.join(quoted[:-1])}, or {quoted[-1]}"
            return f'In "{sentence}", which is right: {listed}?{hint}'
        return f'One more try with "{sentence}".{hint}'
    answer = f' The right way is: "{_sentence(data["answer"])}"' if "answer" in data else ""
    return f"Here it is.{answer}{hint} Say it once, then make a new sentence of your own with it."


def context_content(parts: list[dict[str, Any]]) -> str:
    """Combine text and card notes in reply order for text-only LLM history."""
    pieces = []
    for part in parts:
        if part["type"] == "text":
            if part["data"]["text"].strip():
                pieces.append(part["data"]["text"].strip())
        else:
            pieces.append(card_context(part))
    return "\n\n".join(pieces)
