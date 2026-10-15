"""Vocabulary boundary errors and internal records."""

from datetime import datetime
from typing import TypedDict
from uuid import UUID

from app.domain.vocabulary import Category, CefrLevel, ItemType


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
