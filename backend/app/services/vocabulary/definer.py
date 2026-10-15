"""Draft a simple learner-dictionary entry for a vocabulary term with the LLM."""

from __future__ import annotations

from pydantic import ValidationError

from app import settings
from app.contracts.llm import LlmClient, LlmJsonError
from app.domain.vocabulary import (
    CATEGORIES,
    CEFR_LEVELS,
    ITEM_TYPES,
    Synonym,
    VocabularyDraft,
    clean_synonyms,
)
from app.lib.prompts import PromptLoader

SCHEMA_NAME = "vocabulary_entry"
UNKNOWN_DEFINITION = "This is not a common English word or phrase"


class DefinitionError(RuntimeError):
    """The definition could not be generated; the learner can still type one."""


def draft_json_schema() -> dict:
    text = {"type": "string"}
    # Strict structured output has no optional fields, so "" stands for "none".
    return {
        "type": "object",
        "properties": {
            "term": text,
            "item_type": {"type": "string", "enum": list(ITEM_TYPES)},
            "part_of_speech": text,
            "definition": text,
            "example_sentence": text,
            "category": {"type": "string", "enum": [*CATEGORIES, ""]},
            "cefr_level": {"type": "string", "enum": [*CEFR_LEVELS, ""]},
            "synonyms": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"term": text, "note": text},
                    "required": ["term", "note"],
                    "additionalProperties": False,
                },
            },
        },
        "required": [
            "term",
            "item_type",
            "part_of_speech",
            "definition",
            "example_sentence",
            "category",
            "cefr_level",
            "synonyms",
        ],
        "additionalProperties": False,
    }


def _synonyms(term: str, raw: object) -> list[Synonym]:
    """Keep well-formed suggestions only; a bad synonym never fails the whole draft."""
    synonyms = []
    for value in raw if isinstance(raw, list) else []:
        try:
            synonyms.append(
                Synonym.model_validate(
                    {
                        "term": str(value.get("term") or ""),
                        "note": str(value.get("note") or "")[:120],
                    }
                )
            )
        except (AttributeError, ValidationError):
            continue
    return clean_synonyms(term, synonyms)


class VocabularyDefiner:
    def __init__(
        self,
        llm: LlmClient,
        *,
        prompt: PromptLoader | None = None,
        timeout: float = settings.VOCABULARY_TIMEOUT_SECONDS,
    ) -> None:
        self._timeout = timeout
        self._llm = llm
        self._prompt = prompt or PromptLoader("vocabulary")

    async def define(self, term: str) -> VocabularyDraft:
        try:
            raw = await self._llm.complete_json(
                self._prompt.load(),
                [{"role": "user", "content": " ".join(term.split())}],
                draft_json_schema(),
                schema_name=SCHEMA_NAME,
                timeout=self._timeout,
            )
        except (LlmJsonError, RuntimeError) as error:
            raise DefinitionError("A definition could not be generated. You can type one instead.") from error
        try:
            definition = str(raw.get("definition", "")).strip().rstrip(".")
            recognized = bool(definition) and definition != UNKNOWN_DEFINITION
            drafted_term = " ".join(str(raw.get("term") or term).split())
            category = raw.get("category")
            level = raw.get("cefr_level")
            return VocabularyDraft(
                term=drafted_term,
                item_type=raw.get("item_type"),
                part_of_speech=str(raw.get("part_of_speech") or "").strip().lower() or None,
                definition=definition,
                example_sentence=str(raw.get("example_sentence") or "").strip() or None,
                category=category if recognized and category in CATEGORIES else None,
                cefr_level=level if recognized and level in CEFR_LEVELS else None,
                synonyms=_synonyms(drafted_term, raw.get("synonyms")) if recognized else [],
                recognized=recognized,
            )
        except ValidationError as error:
            raise DefinitionError("A definition could not be generated. You can type one instead.") from error
