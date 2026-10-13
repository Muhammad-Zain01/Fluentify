"""Draft a simple learner-dictionary entry for a vocabulary term with the LLM."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ValidationError

from app.models.vocabulary import ITEM_TYPES
from app.services.llm import LlmClient, LlmJsonError
from app.services.prompt import PromptRepository

SCHEMA_NAME = "vocabulary_entry"
UNKNOWN_DEFINITION = "This is not a common English word or phrase"


class DefinitionError(RuntimeError):
    """The definition could not be generated; the learner can still type one."""


class VocabularyDraft(BaseModel):
    term: str
    item_type: Literal["word", "phrasal_verb", "phrase", "idiom"]
    part_of_speech: str | None
    definition: str
    example_sentence: str | None
    recognized: bool


def draft_json_schema() -> dict:
    text = {"type": "string"}
    return {
        "type": "object",
        "properties": {
            "term": text,
            "item_type": {"type": "string", "enum": list(ITEM_TYPES)},
            "part_of_speech": text,
            "definition": text,
            "example_sentence": text,
        },
        "required": ["term", "item_type", "part_of_speech", "definition", "example_sentence"],
        "additionalProperties": False,
    }


class VocabularyDefiner:
    def __init__(self, llm: LlmClient, *, prompt: PromptRepository | None = None) -> None:
        self._llm = llm
        self._prompt = prompt or PromptRepository("vocabulary")

    async def define(self, term: str) -> VocabularyDraft:
        try:
            raw = await self._llm.complete_json(
                self._prompt.load(), [{"role": "user", "content": " ".join(term.split())}],
                draft_json_schema(), schema_name=SCHEMA_NAME,
            )
        except (LlmJsonError, RuntimeError) as error:
            raise DefinitionError("A definition could not be generated. You can type one instead.") from error
        try:
            definition = str(raw.get("definition", "")).strip().rstrip(".")
            return VocabularyDraft(
                term=" ".join(str(raw.get("term") or term).split()),
                item_type=raw.get("item_type"),
                part_of_speech=str(raw.get("part_of_speech") or "").strip().lower() or None,
                definition=definition,
                example_sentence=str(raw.get("example_sentence") or "").strip() or None,
                recognized=bool(definition) and definition != UNKNOWN_DEFINITION,
            )
        except ValidationError as error:
            raise DefinitionError("A definition could not be generated. You can type one instead.") from error
