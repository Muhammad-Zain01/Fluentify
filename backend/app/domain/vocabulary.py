"""Vocabulary entry fields shared by the API, the definer and the seed loader."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

ItemType = Literal["word", "phrasal_verb", "phrase", "idiom"]
ITEM_TYPES: tuple[str, ...] = ("word", "phrasal_verb", "phrase", "idiom")

CefrLevel = Literal["A1", "A2", "B1", "B2", "C1", "C2"]
CEFR_LEVELS: tuple[str, ...] = ("A1", "A2", "B1", "B2", "C1", "C2")

# Topic or purpose of an item. The frontend keeps the matching labels in
# src/features/vocabulary/presentation.js.
Category = Literal[
    "daily_life",
    "people",
    "feelings",
    "opinions",
    "connectors",
    "alternatives",
    "collocations",
    "ideas",
    "descriptive",
    "phrasal_verbs",
    "work",
    "money",
    "health",
    "technology",
    "society",
    "travel",
    "education",
    "reading",
]
CATEGORIES: tuple[str, ...] = Category.__args__

MAX_SYNONYMS = 3

Term = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Definition = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Example = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
PartOfSpeech = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=32)]
SynonymTerm = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
SynonymNote = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]


def normalize_term(term: str) -> str:
    """Comparison form used for duplicate detection; the original casing is kept in `term`."""
    return " ".join(term.split()).lower()


class Synonym(BaseModel):
    """A similar word to recognise, with a short note on how it differs."""

    model_config = ConfigDict(extra="forbid")

    term: SynonymTerm
    note: SynonymNote | None = None

    @model_validator(mode="after")
    def empty_note_is_none(self):
        if self.note == "":
            self.note = None
        return self


def synonym_problem(term: str | None, synonyms: list[Synonym]) -> str | None:
    """Why a synonym list is invalid for `term`, or None when it is fine."""
    if len(synonyms) > MAX_SYNONYMS:
        return f"Add at most {MAX_SYNONYMS} synonyms."
    seen = {normalize_term(term)} if term else set()
    for synonym in synonyms:
        key = normalize_term(synonym.term)
        if key in seen:
            return f"“{synonym.term}” is repeated or is the item itself."
        seen.add(key)
    return None


def clean_synonyms(term: str, synonyms: list[Synonym]) -> list[Synonym]:
    """Drop repeats and the term itself, then keep the first allowed few (for generated drafts)."""
    kept: list[Synonym] = []
    seen = {normalize_term(term)}
    for synonym in synonyms:
        key = normalize_term(synonym.term)
        if key not in seen:
            seen.add(key)
            kept.append(synonym)
    return kept[:MAX_SYNONYMS]


class VocabularyEntry(BaseModel):
    """One vocabulary item as typed by the learner or listed in a seed file."""

    model_config = ConfigDict(extra="forbid")

    term: Term
    item_type: ItemType
    part_of_speech: PartOfSpeech | None = None
    definition: Definition
    example_sentence: Example | None = None
    category: Category | None = None
    cefr_level: CefrLevel | None = None
    synonyms: list[Synonym] = []

    @model_validator(mode="after")
    def synonyms_are_distinct(self):
        if problem := synonym_problem(self.term, self.synonyms):
            raise ValueError(problem)
        return self


class VocabularyDraft(BaseModel):
    term: str
    item_type: ItemType
    part_of_speech: str | None
    definition: str
    example_sentence: str | None
    category: Category | None
    cefr_level: CefrLevel | None
    synonyms: list[Synonym]
    recognized: bool


def renamed_synonyms(term: str, synonyms: list[dict]) -> list[dict]:
    """Renaming must not leave the new term as its own synonym."""
    key = normalize_term(term)
    return [synonym for synonym in synonyms if normalize_term(synonym["term"]) != key]


class VocabularyCreateData(VocabularyEntry):
    is_active: bool = False
