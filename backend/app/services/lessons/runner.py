"""Run one lesson attempt inside its voice session.

The runner gives the tutor the lesson instructions for every reply, remembers
the clue the tutor just gave, and assesses each learner message in the
background, one at a time and in order. The conversation never waits for an
assessment: a reply uses the latest finished state. Each result is saved with
its evidence and sent to the client as `lesson.state`; completing the lesson
also books its next spaced review.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable
from datetime import date
from typing import Any

from app import settings
from app.contracts.lessons import AttemptRecord, EvidenceRow, LessonStorageError, ReviewUpdate
from app.contracts.llm import LlmJsonError
from app.contracts.memory import MistakeExample
from app.domain.lessons import (
    AssessedTurn,
    LessonAssessment,
    LessonProgress,
    LessonSpec,
    apply_assessment,
    lesson_percent,
    lesson_summary,
    record_clue,
    review_lesson_card,
    skip_for_time,
    start_progress,
)
from app.domain.study_plan import first_review, next_review
from app.domain.vocabulary import normalize_term
from app.lib.logger import app_logger
from app.lib.tasks import TaskSupervisor
from app.repositories.lessons import LessonRepository
from app.services.lessons.assessor import AssessmentError, LessonAssessor
from app.services.lessons.context import lesson_brief, lesson_state

SendState = Callable[[dict[str, Any]], Awaitable[None]]
# The tutor's latest questions, listed so the next ones are new.
RECENT_QUESTIONS = 5


def last_question(parts: list[dict[str, Any]]) -> str | None:
    """The last question in the reply's text, if it asked one."""
    text = " ".join(part["data"].get("text", "") for part in parts if part.get("type") == "text")
    questions = re.findall(r"[^.!?]*\?", text)
    return " ".join(questions[-1].split()) if questions else None


def stored_progress(spec: LessonSpec, attempt: AttemptRecord) -> LessonProgress:
    raw = attempt["state"].get("progress")
    if isinstance(raw, dict):
        try:
            return LessonProgress.model_validate(raw)
        except ValueError:
            app_logger.event("lessons.progress.invalid", level=logging.WARNING, attempt_id=str(attempt["id"]))
    return start_progress(spec, "review" if attempt["kind"] == "review" else "lesson")


def client_state(spec: LessonSpec, progress: LessonProgress, attempt: AttemptRecord) -> dict[str, Any]:
    return {
        **lesson_summary(spec, progress),
        "attempt_id": str(attempt["id"]),
        "title": spec.title,
        "family": spec.family,
        "minutes": spec.minutes,
    }


class LessonRunner:
    def __init__(
        self,
        *,
        spec: LessonSpec,
        attempt: AttemptRecord,
        tasks: TaskSupervisor,
        assessor: LessonAssessor,
        repository: LessonRepository,
        send: SendState,
        elapsed_seconds: Callable[[], int],
        mistakes: list[MistakeExample] | None = None,
    ) -> None:
        self.spec = spec
        self.attempt = attempt
        self.progress = stored_progress(spec, attempt)
        self._tasks = tasks
        self._assessor = assessor
        self._repository = repository
        self._send = send
        self._elapsed = elapsed_seconds
        self._brief = lesson_brief(spec, mistakes or [])
        # Assessments run one at a time so each sees the progress the previous one left.
        self._queue = asyncio.Lock()
        self._save_lock = asyncio.Lock()
        self._pending: set[asyncio.Task] = set()
        self._assessment_status = "idle"
        self._assessment_error: str | None = None

    @property
    def target_patterns(self) -> list[str]:
        return list(self.spec.patterns)

    def state(self) -> dict[str, Any]:
        return {
            **client_state(self.spec, self.progress, self.attempt),
            "assessment_status": self._assessment_status,
            "assessment_error": self._assessment_error,
        }

    async def messages(self) -> list[dict[str, str]]:
        """The lesson's system messages for the next reply.

        Waits briefly for the assessment of the message being answered, so the reply
        follows its result: a clue for a new mistake, a solved clue, the next step.
        """
        if self._pending:
            await asyncio.wait(set(self._pending), timeout=settings.LESSON_ASSESS_WAIT_SECONDS)
        self.progress = skip_for_time(self.spec, self.progress, self._elapsed())
        return [
            {"role": "system", "content": self._brief},
            {
                "role": "system",
                "content": lesson_state(self.spec, self.progress, elapsed_seconds=self._elapsed()),
            },
        ]

    def on_learner_message(self, text: str, tutor_text: str) -> None:
        if self.progress.complete:
            return
        task = self._tasks.start(self._assess(text, tutor_text))
        self._pending.add(task)
        task.add_done_callback(self._pending.discard)

    def review_card(self, card: dict[str, Any]) -> dict[str, Any] | str:
        """The card the tutor may show now, or why it is dropped."""
        if self.progress.complete:
            return card
        return review_lesson_card(self.spec, self.progress, card)

    def on_reply_saved(self, parts: list[dict[str, Any]]) -> None:
        """Remember the tutor's question and any clue it gave, so the next steps build on them."""
        if self.progress.complete:
            return
        question = last_question(parts)
        introduced = set(self.progress.introduced)
        for part in parts:
            if part.get("type") == "vocabulary":
                term = normalize_term(part["data"].get("expression", ""))
                introduced.update(
                    item.term for item in self.spec.vocabulary if normalize_term(item.term) == term
                )
        newly_introduced = introduced != set(self.progress.introduced)
        if newly_introduced:
            self.progress = self.progress.model_copy(update={"introduced": sorted(introduced)})
        if question:
            self.progress = self.progress.model_copy(
                update={"asked": [*self.progress.asked, question][-RECENT_QUESTIONS:]}
            )
        clue = next((part for part in reversed(parts) if part.get("type") == "clue"), None)
        if clue is not None:
            self.progress = record_clue(self.progress, clue)
        if question or clue is not None or newly_introduced:
            self._tasks.start(self._save(None, completed=False))

    async def drain(self) -> None:
        """Wait for assessments already started (tests and shutdown)."""
        if self._pending:
            await asyncio.gather(*self._pending, return_exceptions=True)

    async def _assess(self, learner_text: str, tutor_text: str) -> None:
        async with self._queue:
            if self.progress.complete:
                return
            # The message is judged against the progress it answered. A clue the tutor gives for
            # this very message while it is being assessed stays open for the next one.
            base = self.progress
            self._assessment_status, self._assessment_error = "running", None
            await self._notify()
            try:
                assessment = await self._assessor.assess(
                    self.spec, base, tutor_text=tutor_text, learner_text=learner_text
                )
            except asyncio.CancelledError:
                raise
            except (LlmJsonError, AssessmentError) as error:
                app_logger.event(
                    "lessons.assessment.failed",
                    level=logging.WARNING,
                    attempt_id=str(self.attempt["id"]),
                    error=type(error).__name__,
                )
                self._assessment_status = "error"
                self._assessment_error = (
                    "This answer could not be assessed. Please send it again; your saved progress is safe."
                )
                await self._notify()
                return
            was_complete = base.complete
            latest_clue = self.progress.clue
            progress, turn = apply_assessment(self.spec, base, assessment, learner_text)
            if latest_clue is not base.clue and not progress.complete:
                progress = progress.model_copy(update={"clue": latest_clue, "mistake": None})
            # Questions are recorded from replies, never by the assessment.
            progress = progress.model_copy(
                update={"asked": self.progress.asked, "introduced": self.progress.introduced}
            )
            evidence = _evidence(assessment, turn)
            app_logger.event(
                "lessons.assessed",
                attempt_id=str(self.attempt["id"]),
                phase=turn.phase,
                next_phase=progress.phase_key,
                complete=progress.complete,
            )
            self._assessment_status, self._assessment_error = "idle", None
            if not await self._save(
                evidence, completed=progress.complete and not was_complete, progress=progress
            ):
                # A failed commit must never acknowledge completion or schedule a review.
                self._assessment_status = "error"
                self._assessment_error = (
                    "This answer could not be saved. Please send it again; your previous progress is safe."
                )
                await self._notify()

    async def _save(
        self, evidence: EvidenceRow | None, *, completed: bool, progress: LessonProgress | None = None
    ) -> bool:
        # Reply cards and assessment both save progress. Serialize snapshots so an
        # older question/card save cannot overwrite a newer assessed result.
        async with self._save_lock:
            candidate = progress
            current = self.progress
            progress = candidate if candidate is not None else current
            if progress.complete and not completed:
                return True
            state = {"progress": progress.model_dump(mode="json")}
            result = lesson_summary(self.spec, progress)
            percent = lesson_percent(self.spec, progress)
            try:
                if completed:
                    await self._repository.complete_attempt(
                        self.attempt["id"],
                        phase=progress.phase_key,
                        state=state,
                        result=result,
                        percent=percent,
                        evidence=evidence,
                        review=await self._review_update(progress),
                    )
                else:
                    await self._repository.save_progress(
                        self.attempt["id"],
                        phase=progress.phase_key,
                        state=state,
                        result=result,
                        percent=percent,
                        evidence=evidence,
                    )
            except LessonStorageError as error:
                app_logger.event(
                    "lessons.progress.save_failed",
                    level=logging.WARNING,
                    attempt_id=str(self.attempt["id"]),
                    error=type(error).__name__,
                )
                return False
            if candidate is not None:
                updates: dict[str, Any] = {
                    "asked": self.progress.asked,
                    "introduced": self.progress.introduced,
                }
                if self.progress.clue is not current.clue and not progress.complete:
                    updates.update(clue=self.progress.clue, mistake=None)
                self.progress = progress.model_copy(update=updates)
                await self._notify()
                return True
            # Do not send a newer, not-yet-committed state from an older save.
            if progress is self.progress:
                await self._notify()
            return True

    async def _notify(self) -> None:
        try:
            await self._send(self.state())
        except Exception as error:
            app_logger.error(
                "lessons.state.notice_failed", exception=error, attempt_id=str(self.attempt["id"])
            )

    async def _review_update(self, progress: LessonProgress) -> ReviewUpdate:
        # Reviews are planned in the learner's days, so the local date is used.
        today = date.today()
        if progress.kind == "lesson":
            step = first_review(today)
            return {
                "stage": step.stage,
                "next_review_on": step.due,
                "result": "learned",
                "reviewed_on": today,
            }
        current = await self._repository.review_for(self.spec.id)
        passed = progress.first_pass is not False
        step = next_review(current["stage"] if current else 1, passed, today)
        return {
            "stage": step.stage,
            "next_review_on": step.due,
            "result": "passed" if passed else "failed",
            "reviewed_on": today,
        }


def _evidence(assessment: LessonAssessment, turn: AssessedTurn) -> EvidenceRow:
    return {
        "phase": turn.phase,
        "required_uses": assessment.required_uses or turn.expression_uses,
        "correct": assessment.correct if assessment.required_uses else turn.expression_uses,
        "hint_level": turn.hint_level,
        "trigger_level": turn.trigger_level,
        "self_repaired": turn.self_repaired,
        "new_sentence": assessment.new_sentence,
        "payload": assessment.model_dump(mode="json"),
    }
