from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response

from app.schemas.pagination import Page
from app.schemas.vocabulary import (
    DefineRequest, VocabularyBulkAction, VocabularyBulkResult, VocabularyCreate, VocabularyItemResponse,
    VocabularyListQuery, VocabularyStats, VocabularyUpdate,
)
from app.services.vocabulary import DuplicateVocabulary, VocabularyError, VocabularyNotFound, VocabularyStore
from app.services.vocabulary_definer import DefinitionError, VocabularyDefiner, VocabularyDraft

router = APIRouter(prefix="/api/vocabulary", tags=["vocabulary"])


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


@router.get("", response_model=Page[VocabularyItemResponse])
async def list_vocabulary(
    request: Request, query: Annotated[VocabularyListQuery, Query()],
) -> Page[VocabularyItemResponse]:
    try:
        items, total = await _store(request).list(
            status=query.status, item_type=query.item_type, category=query.category, cefr_level=query.cefr_level,
            search=query.search, sort_by=query.sort_by, order=query.order,
            limit=query.page_size, offset=query.offset,
        )
    except VocabularyError as error:
        raise _http_error(error) from error
    return Page[VocabularyItemResponse].build([VocabularyItemResponse(**item) for item in items], total, query)


@router.get("/stats", response_model=VocabularyStats)
async def vocabulary_stats(request: Request) -> VocabularyStats:
    try:
        return VocabularyStats(**await _store(request).stats())
    except VocabularyError as error:
        raise _http_error(error) from error


@router.post("", response_model=VocabularyItemResponse, status_code=201)
async def create_vocabulary(payload: VocabularyCreate, request: Request) -> VocabularyItemResponse:
    try:
        item = await _store(request).create(_clean(payload.model_dump()))
    except VocabularyError as error:
        raise _http_error(error) from error
    return VocabularyItemResponse(**item)


@router.post("/bulk", response_model=VocabularyBulkResult)
async def bulk_vocabulary(payload: VocabularyBulkAction, request: Request) -> VocabularyBulkResult:
    """Practice, stop practicing or archive several items at once."""
    try:
        updated = await _store(request).bulk(payload.ids, payload.action)
    except VocabularyError as error:
        raise _http_error(error) from error
    return VocabularyBulkResult(action=payload.action, updated=updated)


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
