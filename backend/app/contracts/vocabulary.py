"""Vocabulary boundary errors and internal records."""

from datetime import datetime
from typing import TypedDict
from uuid import UUID

from app.domain.vocabulary import Category, CefrLevel, ItemType

# Stored vector size; the column type and every embedding request use it.
EMBEDDING_DIMENSIONS = 1536


class VocabularyError(RuntimeError):
    """Safe client-facing storage failure without SQL or connection details."""


class VocabularyNotFound(VocabularyError):
    pass


class DuplicateVocabulary(VocabularyError):
    pass


class VocabularyRecord(TypedDict):
    id: UUID
    term: str
    item_type: ItemType
    part_of_speech: str | None
    definition: str
    example_sentence: str | None
    category: Category | None
    cefr_level: CefrLevel | None
    synonyms: list[dict]
    is_active: bool
    created_at: datetime
    updated_at: datetime


class VocabularyChanges(TypedDict, total=False):
    term: str
    item_type: ItemType
    part_of_speech: str | None
    definition: str
    example_sentence: str | None
    category: Category | None
    cefr_level: CefrLevel | None
    synonyms: list[dict]
    is_active: bool


class VocabularyCandidate(TypedDict):
    """An active item close in meaning to the conversation, for live suggestions."""

    id: UUID
    term: str
    item_type: ItemType
    part_of_speech: str | None
    definition: str
    is_active: bool
    # Cosine similarity with the conversation, from -1 to 1.
    score: float
