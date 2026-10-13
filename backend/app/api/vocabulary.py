from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, model_validator

from app.domain.vocabulary import (
    Category, CefrLevel, Definition, Example, ItemType, PartOfSpeech, Synonym, Term, VocabularyEntry,
    synonym_problem,
)
from app.services.vocabulary import DuplicateVocabulary, VocabularyError, VocabularyNotFound, VocabularyStore
from app.services.vocabulary_definer import DefinitionError, VocabularyDefiner, VocabularyDraft

router = APIRouter(prefix="/api/vocabulary", tags=["vocabulary"])


class VocabularyCreate(VocabularyEntry):
    model_config = ConfigDict(extra="ignore")

    is_active: bool = False


class VocabularyUpdate(BaseModel):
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
        # Optional text can be cleared with null; required fields can only be replaced.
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


class VocabularyPage(BaseModel):
    items: list[VocabularyItemResponse]
    total: int


class DefineRequest(BaseModel):
    term: Term


def _store(request: Request) -> VocabularyStore:
    store = getattr(request.app.state, "vocabulary_store", None)
    if store is None:
        raise HTTPException(status_code=503, detail="Vocabulary storage is unavailable.")
    return store


def _http_error(error: VocabularyError) -> HTTPException:
    if isinstance(error, VocabularyNotFound):
        return HTTPException(status_code=404, detail=str(error))
    if isinstance(error, DuplicateVocabulary):
        return HTTPException(status_code=409, detail=str(error))
    return HTTPException(status_code=503, detail=str(error))


def _clean(fields: dict) -> dict:
    # Empty optional text is stored as null rather than "".
    return {key: (None if key in ("part_of_speech", "example_sentence") and value == "" else value)
            for key, value in fields.items()}


@router.get("", response_model=VocabularyPage)
async def list_vocabulary(
    request: Request,
    status: Literal["all", "active", "default"] = "all",
    item_type: ItemType | None = None,
    category: Category | None = None,
    cefr_level: CefrLevel | None = None,
    search: Annotated[str | None, Query(max_length=120)] = None,
    sort: Literal["newest", "oldest", "term"] = "newest",
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> VocabularyPage:
    try:
        page = await _store(request).list(status=status, item_type=item_type, category=category,
                                          cefr_level=cefr_level, search=search, sort=sort, limit=limit, offset=offset)
    except VocabularyError as error:
        raise _http_error(error) from error
    return VocabularyPage(**page)


@router.post("", response_model=VocabularyItemResponse, status_code=201)
async def create_vocabulary(payload: VocabularyCreate, request: Request) -> VocabularyItemResponse:
    try:
        item = await _store(request).create(_clean(payload.model_dump()))
    except VocabularyError as error:
        raise _http_error(error) from error
    return VocabularyItemResponse(**item)


@router.post("/define", response_model=VocabularyDraft)
async def define_vocabulary(payload: DefineRequest, request: Request) -> VocabularyDraft:
    """Draft a definition for the add form; nothing is saved."""
    definer = VocabularyDefiner(request.app.state.voice_deps.create_llm())
    try:
        return await definer.define(payload.term)
    except DefinitionError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


@router.get("/{item_id}", response_model=VocabularyItemResponse)
async def get_vocabulary(item_id: UUID, request: Request) -> VocabularyItemResponse:
    try:
        item = await _store(request).get(item_id)
    except VocabularyError as error:
        raise _http_error(error) from error
    return VocabularyItemResponse(**item)


@router.patch("/{item_id}", response_model=VocabularyItemResponse)
async def update_vocabulary(item_id: UUID, payload: VocabularyUpdate, request: Request) -> VocabularyItemResponse:
    try:
        changes = payload.model_dump(exclude_unset=True)
        if payload.synonyms is not None:
            # exclude_unset also drops unset nested fields; stored synonyms always carry a note key.
            changes["synonyms"] = [synonym.model_dump() for synonym in payload.synonyms]
        item = await _store(request).update(item_id, _clean(changes))
    except VocabularyError as error:
        raise _http_error(error) from error
    return VocabularyItemResponse(**item)


@router.delete("/{item_id}", status_code=204)
async def archive_vocabulary(item_id: UUID, request: Request) -> Response:
    try:
        await _store(request).archive(item_id)
    except VocabularyError as error:
        raise _http_error(error) from error
    return Response(status_code=204)
