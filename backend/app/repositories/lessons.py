"""Lesson storage: generated lessons, attempts and their evidence, reviews and study plans.

Starting an attempt creates its voice session in the same transaction, so a
lesson never points at a missing conversation. Completing one stores the next
review and ticks its plan item atomically.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID, uuid4

from asyncpg import PostgresError
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.contracts.lessons import (
    AttemptRecord,
    EvidenceRow,
    LessonNotFound,
    LessonStorageError,
    LessonTotals,
    NewPlanItem,
    PlanItemRecord,
    PlanRecord,
    ReviewRecord,
    ReviewUpdate,
)
from app.lib.logger import app_logger
from app.models import (
    CustomLesson,
    LessonAttempt,
    LessonEvidence,
    LessonReview,
    Session,
    StudyPlan,
    StudyPlanItem,
)

ATTEMPT_LIST_LIMIT = 500


def _attempt(row: LessonAttempt) -> AttemptRecord:
    return {
        "id": row.id,
        "lesson_id": row.lesson_id,
        "session_id": row.session_id,
        "kind": row.kind,
        "plan_item_id": row.plan_item_id,
        "status": row.status,
        "phase": row.phase,
        "target_patterns": list(row.target_patterns or []),
        "state": dict(row.state),
        "result": dict(row.result),
        "percent": row.percent,
        "started_at": row.started_at,
        "updated_at": row.updated_at,
        "completed_at": row.completed_at,
    }


def _review(row: LessonReview) -> ReviewRecord:
    return {
        "lesson_id": row.lesson_id,
        "stage": row.stage,
        "next_review_on": row.next_review_on,
        "last_result": row.last_result,
        "history": list(row.history or []),
    }


def _item(row: StudyPlanItem) -> PlanItemRecord:
    return {
        "id": row.id,
        "position": row.position,
        "lesson_id": row.lesson_id,
        "planned_day": row.planned_day,
        "status": row.status,
        "completed_on": row.completed_on,
    }


class LessonRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    @asynccontextmanager
    async def _transaction(self, operation: str) -> AsyncIterator[AsyncSession]:
        try:
            async with self._session_factory.begin() as session:
                yield session
        except LessonStorageError:
            raise
        except (SQLAlchemyError, PostgresError, OSError, TimeoutError) as error:
            app_logger.error("database.lessons.failed", exception=error, operation=operation)
            raise LessonStorageError("Lessons are unavailable right now. Please try again.") from None

    # ------------------------------------------------------------------
    # Generated lessons
    # ------------------------------------------------------------------

    async def list_custom(self) -> list[dict[str, Any]]:
        async with self._transaction("list_custom") as session:
            rows = await session.scalars(select(CustomLesson).order_by(CustomLesson.created_at.desc()))
            return [dict(row.spec) for row in rows]

    async def save_custom(self, lesson_id: str, spec: dict[str, Any]) -> None:
        async with self._transaction("save_custom") as session:
            await session.execute(
                insert(CustomLesson)
                .values(id=lesson_id, spec=spec)
                .on_conflict_do_update(index_elements=[CustomLesson.id], set_={"spec": spec})
            )

    async def delete_custom(self, lesson_id: str) -> None:
        async with self._transaction("delete_custom") as session:
            deleted = await session.scalar(
                delete(CustomLesson).where(CustomLesson.id == lesson_id).returning(CustomLesson.id)
            )
            if deleted is None:
                raise LessonNotFound("This lesson no longer exists.")
            await session.execute(delete(LessonReview).where(LessonReview.lesson_id == lesson_id))

    # ------------------------------------------------------------------
    # Attempts
    # ------------------------------------------------------------------

    async def start_attempt(
        self,
        *,
        lesson_id: str,
        title: str,
        kind: str,
        plan_item_id: UUID | None,
        phase: str,
        target_patterns: Sequence[str],
        state: dict[str, Any],
        result: dict[str, Any],
    ) -> AttemptRecord:
        """Create the lesson's voice session and its attempt together."""
        session_id = uuid4()
        async with self._transaction("start_attempt") as session:
            session.add(Session(id=session_id, title=title))
            await session.flush()
            if plan_item_id is not None and await session.get(StudyPlanItem, plan_item_id) is None:
                plan_item_id = None
            attempt = LessonAttempt(
                id=uuid4(),
                lesson_id=lesson_id,
                session_id=session_id,
                kind=kind,
                plan_item_id=plan_item_id,
                phase=phase,
                target_patterns=list(target_patterns),
                state=state,
                result=result,
            )
            session.add(attempt)
            await session.flush()
            await session.refresh(attempt)
            return _attempt(attempt)

    async def attempt_for_session(self, session_id: UUID) -> AttemptRecord | None:
        async with self._transaction("attempt_for_session") as session:
            row = await session.scalar(select(LessonAttempt).where(LessonAttempt.session_id == session_id))
            return _attempt(row) if row is not None else None

    async def list_attempts(self) -> list[AttemptRecord]:
        """Recent attempts, newest first, for lesson cards and plan progress."""
        async with self._transaction("list_attempts") as session:
            recent = (
                select(LessonAttempt.id).order_by(LessonAttempt.started_at.desc()).limit(ATTEMPT_LIST_LIMIT)
            )
            rows = await session.scalars(
                select(LessonAttempt)
                .where(or_(LessonAttempt.status == "active", LessonAttempt.id.in_(recent)))
                .order_by(LessonAttempt.started_at.desc())
            )
            return [_attempt(row) for row in rows]

    async def progress_totals(self) -> dict[str, LessonTotals]:
        """Lifetime totals stay correct after a large curriculum exceeds recent history."""
        is_lesson = LessonAttempt.kind == "lesson"
        async with self._transaction("progress_totals") as session:
            rows = await session.execute(
                select(
                    LessonAttempt.lesson_id,
                    func.count().filter(is_lesson).label("attempts"),
                    func.count()
                    .filter(
                        is_lesson,
                        LessonAttempt.status == "completed",
                        LessonAttempt.result["passed"].as_boolean().is_not(False),
                    )
                    .label("completed"),
                    func.max(LessonAttempt.percent).filter(is_lesson).label("best"),
                ).group_by(LessonAttempt.lesson_id)
            )
            return {
                row.lesson_id: {"attempts": row.attempts, "completed": row.completed, "best": row.best or 0}
                for row in rows
            }

    async def save_progress(
        self,
        attempt_id: UUID,
        *,
        phase: str,
        state: dict[str, Any],
        result: dict[str, Any],
        percent: int,
        evidence: EvidenceRow | None = None,
    ) -> None:
        async with self._transaction("save_progress") as session:
            await session.execute(
                update(LessonAttempt)
                .where(LessonAttempt.id == attempt_id, LessonAttempt.status == "active")
                .values(
                    phase=phase, state=state, result=result, percent=percent, updated_at=datetime.now(UTC)
                )
            )
            if evidence is not None:
                session.add(LessonEvidence(attempt_id=attempt_id, **evidence))

    async def complete_attempt(
        self,
        attempt_id: UUID,
        *,
        phase: str,
        state: dict[str, Any],
        result: dict[str, Any],
        percent: int,
        evidence: EvidenceRow | None,
        review: ReviewUpdate,
    ) -> None:
        """Finish the attempt, store the lesson's next review and tick its plan item, atomically."""
        now = datetime.now(UTC)
        async with self._transaction("complete_attempt") as session:
            attempt = await session.scalar(
                select(LessonAttempt).where(LessonAttempt.id == attempt_id).with_for_update()
            )
            if attempt is None or attempt.status != "active":
                return
            attempt.phase, attempt.state, attempt.result, attempt.percent = phase, state, result, percent
            attempt.status, attempt.completed_at, attempt.updated_at = "completed", now, now
            if evidence is not None:
                session.add(LessonEvidence(attempt_id=attempt_id, **evidence))
            entry = {
                "on": review["reviewed_on"].isoformat(),
                "kind": attempt.kind,
                "result": review["result"],
            }
            existing = await session.get(LessonReview, attempt.lesson_id, with_for_update=True)
            if existing is None:
                session.add(
                    LessonReview(
                        lesson_id=attempt.lesson_id,
                        stage=review["stage"],
                        next_review_on=review["next_review_on"],
                        last_result=review["result"],
                        history=[entry],
                    )
                )
            else:
                existing.stage, existing.next_review_on = review["stage"], review["next_review_on"]
                existing.last_result, existing.updated_at = review["result"], now
                existing.history = [*existing.history, entry]
            if attempt.plan_item_id is not None:
                await session.execute(
                    update(StudyPlanItem)
                    .where(StudyPlanItem.id == attempt.plan_item_id, StudyPlanItem.status != "done")
                    .values(status="done", completed_on=review["reviewed_on"])
                )

    async def leave_attempt(self, attempt_id: UUID) -> None:
        async with self._transaction("leave_attempt") as session:
            await session.execute(
                update(LessonAttempt)
                .where(LessonAttempt.id == attempt_id, LessonAttempt.status == "active")
                .values(status="left", updated_at=datetime.now(UTC))
            )

    # ------------------------------------------------------------------
    # Reviews
    # ------------------------------------------------------------------

    async def list_reviews(self) -> list[ReviewRecord]:
        async with self._transaction("list_reviews") as session:
            rows = await session.scalars(select(LessonReview).order_by(LessonReview.next_review_on))
            return [_review(row) for row in rows]

    async def review_for(self, lesson_id: str) -> ReviewRecord | None:
        async with self._transaction("review_for") as session:
            row = await session.get(LessonReview, lesson_id)
            return _review(row) if row is not None else None

    # ------------------------------------------------------------------
    # Study plans
    # ------------------------------------------------------------------

    async def active_plan(self) -> PlanRecord | None:
        async with self._transaction("active_plan") as session:
            plan = await session.scalar(select(StudyPlan).where(StudyPlan.status == "active"))
            if plan is None:
                return None
            items = await session.scalars(
                select(StudyPlanItem).where(StudyPlanItem.plan_id == plan.id).order_by(StudyPlanItem.position)
            )
            return {
                "id": plan.id,
                "start_date": plan.start_date,
                "days": plan.days,
                "per_day": plan.per_day,
                "needs": list(plan.needs or []),
                "created_at": plan.created_at,
                "items": [_item(item) for item in items],
            }

    async def replace_plan(
        self,
        *,
        start_date: date,
        days: int,
        per_day: int,
        needs: list[dict[str, Any]],
        items: Sequence[NewPlanItem],
    ) -> None:
        """Make this the active plan; the previous plan and its completed history are kept."""
        async with self._transaction("replace_plan") as session:
            await session.execute(
                update(StudyPlan).where(StudyPlan.status == "active").values(status="replaced")
            )
            await session.flush()
            plan = StudyPlan(id=uuid4(), start_date=start_date, days=days, per_day=per_day, needs=needs)
            session.add(plan)
            await session.flush()
            session.add_all(StudyPlanItem(id=uuid4(), plan_id=plan.id, **item) for item in items)

    async def set_item_status(self, item_id: UUID, status: str) -> None:
        async with self._transaction("set_item_status") as session:
            changed = await session.scalar(
                update(StudyPlanItem)
                .where(
                    StudyPlanItem.id == item_id,
                    StudyPlanItem.plan_id.in_(select(StudyPlan.id).where(StudyPlan.status == "active")),
                    StudyPlanItem.status != "done",
                )
                .values(status=status)
                .returning(StudyPlanItem.id)
            )
            if changed is None:
                raise LessonNotFound("This plan item no longer exists or is already done.")
