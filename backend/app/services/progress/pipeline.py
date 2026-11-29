"""Generate weekly progress reports in the background.

refresh() → collect the last 7 days → measure → segment → analyse each segment
(LLM) → verify → aggregate (code) → write the study plan (LLM) → save.
Unchanged practice reuses a report only when its prompt and model match.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.contracts.progress import (
    ConversationMessage,
    ProgressReportRecord,
    ProgressStorageError,
    ReportAlreadyRunning,
    ReportResult,
)
from app.contracts.vocabulary import VocabularyError
from app.domain.progress import (
    MAX_UNANALYSED_SHARE,
    REPORT_PERIOD,
    PastReport,
    aggregate,
    displayed_cefr,
    skill_changes,
)
from app.domain.progress_coaching import REPORT_PROMPT_VERSION
from app.lib.logger import app_logger
from app.lib.tasks import TaskSupervisor
from app.repositories.progress import ProgressRepository
from app.repositories.vocabulary import VocabularyRepository
from app.services.progress.analyser import SegmentAnalyser
from app.services.progress.collector import Week, build_week
from app.services.progress.writer import ReportWriter, ReportWritingError

SEGMENT_CACHE_DAYS = 30
INTERRUPTED = "The report was interrupted. Refresh to try again."


class ReportFailed(RuntimeError):
    """The report could not be built; the message is safe to show."""


@dataclass(frozen=True)
class ReportStatusView:
    latest: ProgressReportRecord | None
    running: ProgressReportRecord | None
    failed: ProgressReportRecord | None


@dataclass(frozen=True)
class RefreshOutcome:
    report: ProgressReportRecord
    started: bool


class ProgressReportService:
    def __init__(
        self,
        store: ProgressRepository,
        vocabulary: VocabularyRepository,
        analyser: SegmentAnalyser,
        writer: ReportWriter,
        tasks: TaskSupervisor,
        *,
        model: Callable[[], str],
        segment_tokens: int,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._store = store
        self._vocabulary = vocabulary
        self._analyser = analyser
        self._writer = writer
        self._tasks = tasks
        self._model = model
        self._segment_tokens = segment_tokens
        self._clock = clock or (lambda: datetime.now(UTC))

    async def recover(self) -> None:
        """Reports left running by a stopped server can never finish; mark them failed."""
        if count := await self._store.fail_running(INTERRUPTED):
            app_logger.event("progress.report.recovered", count=count, level=logging.WARNING)

    async def status(self) -> ReportStatusView:
        """The report to show, the one running, and the last attempt if it failed."""
        attempt = await self._store.latest_attempt()
        return ReportStatusView(
            latest=await self._store.latest_finished(),
            running=attempt if attempt and attempt["status"] == "running" else None,
            failed=attempt if attempt and attempt["status"] == "failed" else None,
        )

    async def history(self, limit: int) -> list[ProgressReportRecord]:
        return await self._store.history(limit)

    async def refresh(self) -> RefreshOutcome:
        """Regenerate outdated coaching, or reuse an unchanged current report."""
        if running := await self._store.running():
            raise ReportAlreadyRunning(running["id"])
        now = self._clock()
        since = now - REPORT_PERIOD
        messages = await self._store.window_messages(since, now)
        latest = await self._store.latest_finished()
        newest = max((message.created_at for message in messages if message.role == "user"), default=None)
        if (
            latest is not None
            and latest["last_message_at"] == newest
            and latest["prompt_version"] == REPORT_PROMPT_VERSION
            and latest["model"] == self._model()
        ):
            return RefreshOutcome(latest, started=False)
        report_id = await self._store.start(
            period_start=since,
            period_end=now,
            model=self._model(),
            prompt_version=REPORT_PROMPT_VERSION,
        )
        self._tasks.start(self._run(report_id, since, now, messages))
        report = await self._store.get(report_id)
        if report is None:
            raise ProgressStorageError("Your progress report could not be started. Please try again.")
        return RefreshOutcome(report, started=True)

    async def _run(
        self, report_id: UUID, since: datetime, now: datetime, messages: list[ConversationMessage]
    ) -> None:
        started = asyncio.get_running_loop().time()
        try:
            result = await self.build(since, now, messages)
        except asyncio.CancelledError:
            raise
        except (ReportFailed, ReportWritingError, ProgressStorageError) as error:
            result = {"status": "failed", "error": str(error)}
        except Exception as error:
            app_logger.error("progress.report.failed", exception=error, report_id=str(report_id))
            result = {"status": "failed", "error": "The report could not be generated. Please try again."}
        try:
            await self._store.finish(report_id, result)
        except ProgressStorageError:
            return
        app_logger.event(
            "progress.report.finished",
            report_id=str(report_id),
            status=result["status"],
            seconds=round(asyncio.get_running_loop().time() - started, 1),
        )

    async def _practice_terms(self) -> list[str]:
        try:
            return [item["term"] for item in await self._vocabulary.active_items(500)]
        except VocabularyError:
            return []

    async def build(
        self, since: datetime, now: datetime, messages: list[ConversationMessage]
    ) -> ReportResult:
        week = build_week(
            messages,
            practice_terms=await self._practice_terms(),
            known_patterns=await self._store.known_patterns_before(since),
            max_segment_tokens=self._segment_tokens,
        )
        coverage: ReportResult = {
            "last_message_at": week.last_learner_message_at,
            "session_count": week.session_count,
            "learner_messages": week.metrics["learner_messages"],
            "learner_words": week.metrics["learner_words"],
            "metrics": week.metrics,
        }
        if not week.enough_evidence or not week.segments:
            return {**coverage, "status": "insufficient"}
        return {**coverage, **await self._assess(week, now)}

    async def _assess(self, week: Week, now: datetime) -> ReportResult:
        run = await self._analyser.analyse(week.segments)
        total = sum(segment.learner_words for segment in week.segments)
        if not run.analysed or (total and run.failed_words / total > MAX_UNANALYSED_SHARE):
            raise ReportFailed("Not enough of your week could be analysed. Please try again.")
        scores = aggregate(run.analysed)
        history = await self._store.history(10)
        previous = history[0] if history else None
        changes = skill_changes(scores.skills, previous["skills"] if previous else None)
        past = [
            PastReport(item["completed_at"], item["cefr"], item["display_cefr"])
            for item in history
            if item["cefr"] is not None and item["display_cefr"] is not None
        ]
        display_cefr = None if scores.cefr is None else displayed_cefr(scores.cefr, now, past)
        text = await self._writer.write(
            scores, changes, week.metrics, run.analysed, previous, display_cefr=display_cefr
        )
        await self._prune_cache(now)
        return {
            "status": "completed",
            "cefr": scores.cefr,
            "display_cefr": display_cefr,
            "skills": [
                {
                    "key": skill.key,
                    "label": skill.label,
                    "score": skill.score,
                    "cefr": skill.cefr,
                    "change": changes.get(skill.key),
                    "note": text.skill_notes.get(skill.key) or None,
                }
                for skill in scores.skills
            ],
            "top_patterns": scores.top_patterns,
            "summary": text.summary,
            "skill_plan": [item.model_dump(mode="json") for item in text.skill_plan],
            "strengths": [item.model_dump(mode="json") for item in text.strengths],
            "focus_areas": [item.model_dump(mode="json") for item in text.focus_areas],
        }

    async def _prune_cache(self, now: datetime) -> None:
        try:
            await self._store.prune_segments(now - timedelta(days=SEGMENT_CACHE_DAYS))
        except ProgressStorageError:
            app_logger.event("progress.cache.prune_failed", level=logging.WARNING)
