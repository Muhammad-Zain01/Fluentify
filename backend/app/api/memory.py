"""Read, correct and delete what the tutor remembers about the learner."""

from __future__ import annotations

from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.api.dependencies import get_memory_repository
from app.contracts.memory import MemoryNotFound, MemoryStorageError, PersonalMemoryChanges
from app.repositories.memory import MemoryRepository
from app.schemas.memory import (
    MistakePatternListQuery,
    MistakePatternResponse,
    PersonalMemoryListQuery,
    PersonalMemoryResponse,
    PersonalMemoryUpdate,
)
from app.schemas.pagination import Page

router = APIRouter(prefix="/api/memories", tags=["memory"])

RepositoryDep = Annotated[MemoryRepository, Depends(get_memory_repository)]


def _http_error(error: MemoryStorageError) -> HTTPException:
    status = 404 if isinstance(error, MemoryNotFound) else 503
    return HTTPException(status_code=status, detail=str(error))


@router.get("/personal", response_model=Page[PersonalMemoryResponse])
async def list_personal_memories(
    repository: RepositoryDep,
    query: Annotated[PersonalMemoryListQuery, Query()],
    response: Response,
) -> Page[PersonalMemoryResponse]:
    try:
        items, total = await repository.list_personal(
            kind=query.kind,
            category=query.category,
            status=query.status,
            offset=query.offset,
            limit=query.page_size,
        )
    except MemoryStorageError as error:
        raise _http_error(error) from error
    response.headers["Cache-Control"] = "no-store"
    return Page[PersonalMemoryResponse].build(
        [PersonalMemoryResponse(**item) for item in items], total, query
    )


@router.patch("/personal/{memory_id}", response_model=PersonalMemoryResponse)
async def update_personal_memory(
    memory_id: UUID, payload: PersonalMemoryUpdate, repository: RepositoryDep
) -> PersonalMemoryResponse:
    """Correct a memory by hand; automatic extraction will not overwrite it afterwards."""
    changes = cast(PersonalMemoryChanges, payload.model_dump(exclude_unset=True))
    try:
        return PersonalMemoryResponse(**await repository.update_personal(memory_id, changes))
    except MemoryStorageError as error:
        raise _http_error(error) from error


@router.delete("/personal/{memory_id}", status_code=204)
async def delete_personal_memory(memory_id: UUID, repository: RepositoryDep) -> Response:
    try:
        await repository.delete_personal(memory_id)
    except MemoryStorageError as error:
        raise _http_error(error) from error
    return Response(status_code=204)


@router.get("/mistakes", response_model=Page[MistakePatternResponse])
async def list_mistake_patterns(
    repository: RepositoryDep,
    query: Annotated[MistakePatternListQuery, Query()],
    response: Response,
) -> Page[MistakePatternResponse]:
    try:
        items, total = await repository.list_mistakes(
            category=query.category, sort=query.sort, offset=query.offset, limit=query.page_size
        )
    except MemoryStorageError as error:
        raise _http_error(error) from error
    response.headers["Cache-Control"] = "no-store"
    return Page[MistakePatternResponse].build(
        [MistakePatternResponse(**item) for item in items], total, query
    )


@router.delete("/mistakes/{pattern_id}", status_code=204)
async def delete_mistake_pattern(pattern_id: UUID, repository: RepositoryDep) -> Response:
    try:
        await repository.delete_mistake(pattern_id)
    except MemoryStorageError as error:
        raise _http_error(error) from error
    return Response(status_code=204)
