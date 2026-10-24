"""Storage for weekly progress reports, their input messages and the segment cache."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from datetime import datetime
from uuid import UUID

from asyncpg import PostgresError
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.contracts.progress import (
    ConversationMessage,
    ProgressReportRecord,
    ProgressStorageError,
    ReportAlreadyRunning,
    ReportResult,
    SegmentKey,
)
from app.lib.logger import app_logger
from app.models import Message, MistakePattern, ProgressReport, ProgressSegmentAnalysis

FINISHED = ("completed", "insufficient")


def _float(value) -> float | None:
    return None if value is None else float(value)


def _record(row: ProgressReport) -> ProgressReportRecord:
    return {
        "id": row.id,
        "status": row.status,
        "period_start": row.period_start,
        "period_end": row.period_end,
        "last_message_at": row.last_message_at,
        "session_count": row.session_count,
        "learner_messages": row.learner_messages,
        "learner_words": row.learner_words,
        "cefr": _float(row.cefr),
        "display_cefr": _float(row.display_cefr),
        "skills": list(row.skills or []),
        "metrics": dict(row.metrics or {}),
        "top_patterns": list(row.top_patterns or []),
        "summary": row.summary,
        "format_version": row.format_version,
        "priorities": list(row.priorities),
        "level_note": row.level_note,
        "strengths": list(row.strengths or []),
        "focus_areas": list(row.focus_areas or []),
        "next_steps": list(row.next_steps or []),
        "model": row.model,
        "prompt_version": row.prompt_version,
        "error": row.error,
        "created_at": row.created_at,
        "completed_at": row.completed_at,
    }


class ProgressRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    @asynccontextmanager
    async def _transaction(self, operation: str) -> AsyncIterator[AsyncSession]:
        try:
            async with self._session_factory.begin() as session:
                yield session
        except ProgressStorageError:
            raise
        except (SQLAlchemyError, PostgresError, OSError, TimeoutError) as error:
            app_logger.error("database.progress.failed", exception=error, operation=operation)
            raise ProgressStorageError(
                "Your progress report is unavailable right now. Please try again."
            ) from None

    # -- Input -----------------------------------------------------------------

    async def window_messages(self, since: datetime, until: datetime) -> list[ConversationMessage]:
        """Messages created in [since, until], grouped by session and in conversation order."""
        async with self._transaction("window_messages") as session:
            rows = await session.scalars(
                select(Message)
                .where(Message.created_at >= since, Message.created_at <= until)
                .order_by(Message.session_id, Message.sequence_number)
            )
            return [
                ConversationMessage(
                    session_id=row.session_id,
                    sequence_number=row.sequence_number,
                    role=row.role,
                    content=row.content,
                    created_at=row.created_at,
                    parts=row.parts,
                )
                for row in rows
            ]

    async def known_patterns_before(self, moment: datetime) -> set[str]:
        """Mistake groups that already existed before `moment`, for counting repeat mistakes."""
        async with self._transaction("known_patterns") as session:
            keys = await session.scalars(
                select(MistakePattern.pattern_key).where(MistakePattern.first_seen_at < moment)
            )
            return set(keys)

    # -- Reports ---------------------------------------------------------------

    async def latest_finished(self) -> ProgressReportRecord | None:
        async with self._transaction("latest_finished") as session:
            row = await session.scalar(
                select(ProgressReport)
                .where(ProgressReport.status.in_(FINISHED))
                .order_by(ProgressReport.completed_at.desc())
                .limit(1)
            )
            return _record(row) if row else None

    async def latest_attempt(self) -> ProgressReportRecord | None:
        """The most recently started report, whatever its status."""
        async with self._transaction("latest_attempt") as session:
            row = await session.scalar(
                select(ProgressReport).order_by(ProgressReport.created_at.desc()).limit(1)
            )
            return _record(row) if row else None

    async def running(self) -> ProgressReportRecord | None:
        async with self._transaction("running") as session:
            row = await session.scalar(select(ProgressReport).where(ProgressReport.status == "running"))
            return _record(row) if row else None

    async def get(self, report_id: UUID) -> ProgressReportRecord | None:
        async with self._transaction("get") as session:
            row = await session.get(ProgressReport, report_id)
            return _record(row) if row else None

    async def history(self, limit: int) -> list[ProgressReportRecord]:
        """Completed reports, newest first."""
        async with self._transaction("history") as session:
            rows = await session.scalars(
                select(ProgressReport)
                .where(ProgressReport.status == "completed")
                .order_by(ProgressReport.completed_at.desc())
                .limit(limit)
            )
            return [_record(row) for row in rows]

    async def start(
        self,
        *,
        period_start: datetime,
        period_end: datetime,
        model: str,
        prompt_version: str,
        format_version: int,
    ) -> UUID:
        """Insert a running report, or raise ReportAlreadyRunning when one exists."""
        try:
            async with self._session_factory.begin() as session:
                report = ProgressReport(
                    status="running",
                    period_start=period_start,
                    period_end=period_end,
                    model=model,
                    prompt_version=prompt_version,
                    format_version=format_version,
                )
                session.add(report)
                await session.flush()
                return report.id
        except IntegrityError as error:
            if "uq_progress_reports_running" not in str(error.orig):
                app_logger.error("database.progress.failed", exception=error, operation="start")
                raise ProgressStorageError(
                    "Your progress report could not be started. Please try again."
                ) from None
        except (SQLAlchemyError, PostgresError, OSError, TimeoutError) as error:
            app_logger.error("database.progress.failed", exception=error, operation="start")
            raise ProgressStorageError(
                "Your progress report could not be started. Please try again."
            ) from None
        running = await self.running()
        if running is None:
            raise ProgressStorageError("Your progress report could not be started. Please try again.")
        raise ReportAlreadyRunning(running["id"])

    async def finish(self, report_id: UUID, result: ReportResult) -> None:
        async with self._transaction("finish") as session:
            await session.execute(
                update(ProgressReport)
                .where(ProgressReport.id == report_id)
                .values(**result, completed_at=func.now())
            )

    async def fail_running(self, error: str) -> int:
        """Mark reports left running (for example by a restart) as failed."""
        async with self._transaction("fail_running") as session:
            result = await session.execute(
                update(ProgressReport)
                .where(ProgressReport.status == "running")
                .values(status="failed", error=error[:300], completed_at=func.now())
            )
            return result.rowcount or 0

    # -- Segment cache ---------------------------------------------------------

    async def cached_segments(
        self, keys: Iterable[SegmentKey], *, prompt_version: str, model: str
    ) -> dict[SegmentKey, dict]:
        keys = list(keys)
        if not keys:
            return {}
        sessions = {key.session_id for key in keys}
        async with self._transaction("cached_segments") as session:
            rows = await session.scalars(
                select(ProgressSegmentAnalysis).where(
                    ProgressSegmentAnalysis.session_id.in_(sessions),
                    ProgressSegmentAnalysis.prompt_version == prompt_version,
                    ProgressSegmentAnalysis.model == model,
                )
            )
            found = {
                SegmentKey(row.session_id, row.first_sequence, row.last_sequence): row.analysis
                for row in rows
            }
        return {key: found[key] for key in keys if key in found}

    async def save_segment(
        self, key: SegmentKey, *, prompt_version: str, model: str, learner_words: int, analysis: dict
    ) -> None:
        async with self._transaction("save_segment") as session:
            await session.execute(
                insert(ProgressSegmentAnalysis)
                .values(
                    session_id=key.session_id,
                    first_sequence=key.first_sequence,
                    last_sequence=key.last_sequence,
                    prompt_version=prompt_version,
                    model=model,
                    learner_words=learner_words,
                    analysis=analysis,
                )
                .on_conflict_do_nothing()
            )

    async def prune_segments(self, before: datetime) -> None:
        async with self._transaction("prune_segments") as session:
            await session.execute(
                delete(ProgressSegmentAnalysis).where(ProgressSegmentAnalysis.created_at < before)
            )
