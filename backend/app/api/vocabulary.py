from __future__ import annotations

from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.api.dependencies import get_vocabulary_definer, get_vocabulary_repository, get_vocabulary_service
from app.contracts.vocabulary import (
    DuplicateVocabulary,
    VocabularyChanges,
    VocabularyError,
    VocabularyNotFound,
)
from app.domain.vocabulary import VocabularyCreateData
from app.repositories.vocabulary import VocabularyRepository
from app.schemas.pagination import Page
from app.schemas.vocabulary import (
    DefineRequest,
    VocabularyBulkAction,
    VocabularyBulkResult,
    VocabularyCreate,
    VocabularyDraftResponse,
    VocabularyItemResponse,
    VocabularyListQuery,
    VocabularyStats,
    VocabularyUpdate,
)
from app.services.vocabulary.definer import DefinitionError, VocabularyDefiner
from app.services.vocabulary.service import VocabularyService

router = APIRouter(prefix="/api/vocabulary", tags=["vocabulary"])


RepositoryDep = Annotated[VocabularyRepository, Depends(get_vocabulary_repository)]
ServiceDep = Annotated[VocabularyService, Depends(get_vocabulary_service)]
DefinerDep = Annotated[VocabularyDefiner, Depends(get_vocabulary_definer)]


def _http_error(error: VocabularyError) -> HTTPException:
    if isinstance(error, VocabularyNotFound):
        return HTTPException(status_code=404, detail=str(error))
    if isinstance(error, DuplicateVocabulary):
        return HTTPException(status_code=409, detail=str(error))
    return HTTPException(status_code=503, detail=str(error))


@router.get("", response_model=Page[VocabularyItemResponse])
async def list_vocabulary(
    repository: RepositoryDep,
    query: Annotated[VocabularyListQuery, Query()],
) -> Page[VocabularyItemResponse]:
    try:
        items, total = await repository.list(
            status=query.status,
            item_type=query.item_type,
            category=query.category,
            cefr_level=query.cefr_level,
            search=query.search,
            sort_by=query.sort_by,
            order=query.order,
            limit=query.page_size,
            offset=query.offset,
        )
    except VocabularyError as error:
        raise _http_error(error) from error
    return Page[VocabularyItemResponse].build(
        [VocabularyItemResponse(**item) for item in items], total, query
    )


@router.get("/stats", response_model=VocabularyStats)
async def vocabulary_stats(repository: RepositoryDep) -> VocabularyStats:
    try:
        return VocabularyStats(**await repository.stats())
    except VocabularyError as error:
        raise _http_error(error) from error


@router.post("", response_model=VocabularyItemResponse, status_code=201)
async def create_vocabulary(payload: VocabularyCreate, service: ServiceDep) -> VocabularyItemResponse:
    try:
        item = await service.create(VocabularyCreateData.model_validate(payload.model_dump()))
    except VocabularyError as error:
        raise _http_error(error) from error
    return VocabularyItemResponse(**item)


@router.post("/bulk", response_model=VocabularyBulkResult)
async def bulk_vocabulary(payload: VocabularyBulkAction, repository: RepositoryDep) -> VocabularyBulkResult:
    """Practice, stop practicing or archive several items at once."""
    try:
        updated = await repository.bulk(payload.ids, payload.action)
    except VocabularyError as error:
        raise _http_error(error) from error
    return VocabularyBulkResult(action=payload.action, updated=updated)


@router.post("/define", response_model=VocabularyDraftResponse)
async def define_vocabulary(payload: DefineRequest, definer: DefinerDep) -> VocabularyDraftResponse:
    """Draft a definition for the add form; nothing is saved."""
    try:
        return VocabularyDraftResponse.model_validate((await definer.define(payload.term)).model_dump())
    except DefinitionError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


@router.get("/{item_id}", response_model=VocabularyItemResponse)
async def get_vocabulary(item_id: UUID, repository: RepositoryDep) -> VocabularyItemResponse:
    try:
        item = await repository.get(item_id)
    except VocabularyError as error:
        raise _http_error(error) from error
    return VocabularyItemResponse(**item)


@router.patch("/{item_id}", response_model=VocabularyItemResponse)
async def update_vocabulary(
    item_id: UUID, payload: VocabularyUpdate, service: ServiceDep
) -> VocabularyItemResponse:
    try:
        changes = payload.model_dump(exclude_unset=True)
        if payload.synonyms is not None:
            # exclude_unset also drops unset nested fields; stored synonyms always carry a note key.
            changes["synonyms"] = [synonym.model_dump() for synonym in payload.synonyms]
        item = await service.update(item_id, cast(VocabularyChanges, changes))
    except VocabularyError as error:
        raise _http_error(error) from error
    return VocabularyItemResponse(**item)


@router.delete("/{item_id}", status_code=204)
async def archive_vocabulary(item_id: UUID, repository: RepositoryDep) -> Response:
    try:
        await repository.archive(item_id)
    except VocabularyError as error:
        raise _http_error(error) from error
    return Response(status_code=204)
