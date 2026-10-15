"""HTTP schemas for /api/vocabulary."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.domain.vocabulary import (
    Category,
    CefrLevel,
    Definition,
    Example,
    ItemType,
    PartOfSpeech,
    Synonym,
    Term,
    VocabularyCreateData,
    VocabularyDraft,
    synonym_problem,
)
from app.schemas.pagination import PageQuery, SortOrder

PracticeStatus = Literal["all", "active", "default"]
VocabularySortField = Literal["created_at", "updated_at", "term", "cefr_level", "category"]
BULK_LIMIT = 100


class VocabularyCreate(VocabularyCreateData):
    model_config = ConfigDict(extra="ignore")

    is_active: bool = False


class VocabularyUpdate(BaseModel):
    """Only the fields sent are changed. Optional text can be cleared with null."""

    term: Term | None = None
    item_type: ItemType | None = None
    part_of_speech: PartOfSpeech | None = None
    definition: Definition | None = None
    example_sentence: Example | None = None
    category: Category | None = None
    cefr_level: CefrLevel | None = None
    synonyms: list[Synonym] | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def required_fields_stay_set(self):
        # Required fields can only be replaced, never cleared.
        for field in ("term", "item_type", "definition", "synonyms", "is_active"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be empty.")
        if self.synonyms is not None and (problem := synonym_problem(self.term, self.synonyms)):
            raise ValueError(problem)
        return self


class VocabularyItemResponse(BaseModel):
    id: UUID
    term: str
    item_type: ItemType
    part_of_speech: str | None
    definition: str
    example_sentence: str | None
    category: Category | None
    cefr_level: CefrLevel | None
    synonyms: list[Synonym]
    is_active: bool
    created_at: datetime
    updated_at: datetime


class VocabularyListQuery(PageQuery):
    """Filters, sorting and paging for GET /api/vocabulary."""

    status: PracticeStatus = Field("all", description="all, active (practicing) or default (not practicing).")
    item_type: ItemType | None = None
    category: Category | None = None
    cefr_level: CefrLevel | None = None
    search: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None = Field(
        None,
        description="Matches the term, definition or a synonym.",
    )
    sort_by: VocabularySortField = "created_at"
    order: SortOrder = "desc"


class DefineRequest(BaseModel):
    term: Term


def _distinct(ids: list[UUID]) -> list[UUID]:
    if len(set(ids)) != len(ids):
        raise ValueError("ids must not repeat.")
    return ids


class VocabularyBulkAction(BaseModel):
    """Apply one action to several items selected in the table."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["activate", "deactivate", "archive"]
    ids: Annotated[list[UUID], Field(min_length=1, max_length=BULK_LIMIT), AfterValidator(_distinct)]


class VocabularyBulkResult(BaseModel):
    action: Literal["activate", "deactivate", "archive"]
    updated: int = Field(ge=0, description="Items changed; missing or archived ids are skipped.")


class CategoryCount(BaseModel):
    category: Category | None
    count: int = Field(ge=0)


class LevelCount(BaseModel):
    cefr_level: CefrLevel | None
    count: int = Field(ge=0)


class VocabularyStats(BaseModel):
    """Counts over the learner's live (not archived) vocabulary."""

    total: int = Field(ge=0)
    practicing: int = Field(ge=0)
    advanced: int = Field(ge=0, description="Items at C1 or C2.")
    added_this_week: int = Field(ge=0, description="Items added in the last 7 days.")
    by_category: list[CategoryCount] = Field(description="Largest first; null means uncategorised.")
    by_level: list[LevelCount] = Field(description="A1 to C2, then items without a level.")


class VocabularyDraftResponse(VocabularyDraft):
    """Public representation of a generated vocabulary suggestion."""
