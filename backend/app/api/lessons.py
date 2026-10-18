"""Lessons, lesson attempts, personal lessons and the 30-day study plan."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.api.dependencies import get_lesson_service
from app.contracts.lessons import LessonNotFound, LessonStorageError
from app.contracts.memory import MemoryStorageError
from app.schemas.lessons import (
    BuildPlanRequest,
    GenerateLessonRequest,
    LessonId,
    PlanItemUpdate,
    StartAttemptRequest,
    StartAttemptResponse,
    TodayQuery,
)
from app.services.lessons.runner import client_state, stored_progress
from app.services.lessons.service import LessonInputError, LessonService, lesson_json

router = APIRouter(prefix="/api", tags=["lessons"])

ServiceDep = Annotated[LessonService, Depends(get_lesson_service)]


def _http_error(error: Exception) -> HTTPException:
    if isinstance(error, LessonNotFound):
        return HTTPException(status_code=404, detail=str(error))
    if isinstance(error, LessonInputError):
        return HTTPException(status_code=422, detail=str(error))
    return HTTPException(status_code=503, detail=str(error))


_ERRORS = (LessonStorageError, MemoryStorageError, LessonInputError)


def _today(query: TodayQuery) -> date:
    return query.today or date.today()


@router.get("/lessons")
async def list_lessons(
    service: ServiceDep, query: Annotated[TodayQuery, Query()], response: Response
) -> dict[str, Any]:
    try:
        overview = await service.overview(_today(query))
    except _ERRORS as error:
        raise _http_error(error) from error
    response.headers["Cache-Control"] = "no-store"
    return overview


@router.get("/lessons/{lesson_id}")
async def get_lesson(lesson_id: LessonId, service: ServiceDep) -> dict[str, Any]:
    try:
        return lesson_json(await service.lesson(lesson_id))
    except _ERRORS as error:
        raise _http_error(error) from error


@router.delete("/lessons/{lesson_id}", status_code=204)
async def delete_lesson(lesson_id: LessonId, service: ServiceDep) -> Response:
    try:
        await service.delete_custom(lesson_id)
    except _ERRORS as error:
        raise _http_error(error) from error
    return Response(status_code=204)


@router.post("/lessons/generate", status_code=201)
async def generate_lesson(payload: GenerateLessonRequest, service: ServiceDep) -> dict[str, Any]:
    """Write a personal lesson from library lessons and the learner's own mistakes, and save it."""
    try:
        spec = await service.generate(
            payload.lesson_ids,
            minutes=payload.minutes,
            situation=payload.situation,
            intensity=payload.intensity,
        )
    except _ERRORS as error:
        raise _http_error(error) from error
    return lesson_json(spec)


@router.post("/lessons/{lesson_id}/attempts", response_model=StartAttemptResponse, status_code=201)
async def start_attempt(
    lesson_id: LessonId, payload: StartAttemptRequest, service: ServiceDep
) -> StartAttemptResponse:
    """Create the lesson's conversation; open it over the voice socket to begin."""
    try:
        started = await service.start(lesson_id, payload.kind, payload.plan_item_id)
    except _ERRORS as error:
        raise _http_error(error) from error
    attempt = started.attempt
    return StartAttemptResponse(
        attempt_id=attempt["id"],
        session_id=attempt["session_id"],
        lesson_id=attempt["lesson_id"],
        kind=attempt["kind"],
    )


@router.get("/lesson-attempts/by-session/{session_id}")
async def attempt_for_session(session_id: UUID, service: ServiceDep, response: Response) -> dict[str, Any]:
    """The lesson and its latest state for a lesson conversation."""
    try:
        attempt, spec = await service.attempt_for_session(session_id)
    except _ERRORS as error:
        raise _http_error(error) from error
    response.headers["Cache-Control"] = "no-store"
    return {
        "lesson": lesson_json(spec),
        "attempt": {
            "attempt_id": str(attempt["id"]),
            "session_id": str(attempt["session_id"]),
            "kind": attempt["kind"],
            "status": attempt["status"],
        },
        "state": client_state(spec, stored_progress(spec, attempt), attempt),
    }


@router.post("/lesson-attempts/by-session/{session_id}/leave", status_code=204)
async def leave_attempt(session_id: UUID, service: ServiceDep) -> Response:
    try:
        await service.leave(session_id)
    except _ERRORS as error:
        raise _http_error(error) from error
    return Response(status_code=204)


@router.get("/study-plans/current")
async def current_plan(
    service: ServiceDep, query: Annotated[TodayQuery, Query()], response: Response
) -> dict[str, Any]:
    try:
        plan = await service.plan(_today(query))
    except _ERRORS as error:
        raise _http_error(error) from error
    response.headers["Cache-Control"] = "no-store"
    return {"plan": plan}


@router.post("/study-plans", status_code=201)
async def build_plan(payload: BuildPlanRequest, service: ServiceDep) -> dict[str, Any]:
    """Build a new 30-day plan from the learner's mistakes, replacing the current one."""
    try:
        plan = await service.build_plan(
            start_date=payload.start_date or date.today(), per_day=payload.per_day
        )
    except _ERRORS as error:
        raise _http_error(error) from error
    return {"plan": plan}


@router.patch("/study-plans/current/items/{item_id}", status_code=204)
async def update_plan_item(item_id: UUID, payload: PlanItemUpdate, service: ServiceDep) -> Response:
    try:
        await service.set_plan_item(item_id, payload.status)
    except _ERRORS as error:
        raise _http_error(error) from error
    return Response(status_code=204)
