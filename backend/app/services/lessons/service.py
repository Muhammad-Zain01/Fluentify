"""Lesson use cases for the HTTP API: the library with progress, starting attempts,
personal lessons, and the 30-day study plan."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any
from uuid import UUID

from app.contracts.lessons import AttemptRecord, LessonNotFound, PlanRecord, ReviewRecord
from app.contracts.memory import MistakePatternRecord
from app.domain.lessons import (
    PHASES,
    AttemptKind,
    Intensity,
    LessonSpec,
    lesson_criteria,
    lesson_summary,
    start_progress,
)
from app.domain.study_plan import (
    PLAN_DAYS,
    CatalogEntry,
    DueReview,
    Need,
    PlanItemState,
    build_plan,
    lessons_for_needs,
    plan_days,
)
from app.repositories.lessons import LessonRepository
from app.repositories.memory import MemoryRepository
from app.services.lessons.catalog import LessonCatalog
from app.services.lessons.generator import GenerateRequest, LessonGenerator

MISTAKE_LIMIT = 25
RECENT_ATTEMPTS = 5
# Shown when there is no mistake memory yet: what most learners start with.
COMMON_NEEDS = ("subject-verb-agreement", "past-simple", "articles", "linking-ideas")


class LessonInputError(ValueError):
    """A request names a lesson or option that does not exist."""


def lesson_json(spec: LessonSpec) -> dict[str, Any]:
    """A lesson as the client shows it, with its steps and finish line."""
    preview = lesson_criteria(spec, start_progress(spec))
    value = spec.model_dump(mode="json", exclude_none=True)
    value["steps"] = [phase.label for phase in PHASES[spec.family]]
    value["criteria"] = [item.to_json() for item in preview]
    value["trigger_levels"] = [level.label for level in spec.triggers]
    value.pop("triggers", None)
    return value


def _attempt_json(attempt: AttemptRecord) -> dict[str, Any]:
    result = attempt["result"] or {}
    return {
        "attempt_id": str(attempt["id"]),
        "session_id": str(attempt["session_id"]),
        "kind": attempt["kind"],
        "status": attempt["status"],
        "percent": attempt["percent"],
        "phase": (result.get("phase") or {}).get("label"),
        "passed": result.get("passed"),
        "check_accuracy": result.get("check_accuracy"),
        "started_at": attempt["started_at"].isoformat(),
        "completed_at": attempt["completed_at"].isoformat() if attempt["completed_at"] else None,
    }


def _review_json(review: ReviewRecord | None, today: date) -> dict[str, Any] | None:
    if review is None:
        return None
    due = review["next_review_on"]
    return {
        "stage": review["stage"],
        "next_review_on": due.isoformat() if due else None,
        "due": due is not None and due <= today,
        "mastered": due is None,
        "last_result": review["last_result"],
    }


def lesson_status(attempts: list[AttemptRecord], review: ReviewRecord | None, today: date) -> dict[str, Any]:
    lessons = [attempt for attempt in attempts if attempt["kind"] == "lesson"]
    open_attempt = next((attempt for attempt in attempts if attempt["status"] == "active"), None)
    return {
        "attempts": len(lessons),
        "completed": sum(attempt["status"] == "completed" for attempt in lessons),
        "best": max((attempt["percent"] for attempt in lessons), default=0),
        "open": _attempt_json(open_attempt) if open_attempt else None,
        "recent": [_attempt_json(attempt) for attempt in attempts[:RECENT_ATTEMPTS]],
        "review": _review_json(review, today),
    }


def needs_from_mistakes(
    mistakes: list[MistakePatternRecord], library: list[LessonSpec]
) -> list[dict[str, Any]]:
    """The learner's needs, most frequent first: one per library lesson, with their own examples."""
    catalog = [
        CatalogEntry(
            lesson.id, lesson.family, tuple(lesson.patterns), lesson.sequence, tuple(lesson.prerequisites)
        )
        for lesson in library
    ]
    by_id = {lesson.id: lesson for lesson in library}
    needs: dict[str, dict[str, Any]] = {}
    for mistake in sorted(mistakes, key=lambda item: -item["occurrence_count"]):
        found = lessons_for_needs([Need(mistake["pattern_key"], mistake["occurrence_count"])], catalog)
        if not found:
            continue
        lesson_id = found[0]
        need = needs.setdefault(
            lesson_id,
            {
                "lesson_id": lesson_id,
                "label": mistake["label"],
                "family": by_id[lesson_id].family,
                "category": by_id[lesson_id].category,
                "count": 0,
                "patterns": [],
                "examples": [],
                "personal": True,
            },
        )
        need["count"] += mistake["occurrence_count"]
        need["patterns"].append(mistake["pattern_key"])
        need["examples"].extend(
            {key: example[key] for key in ("said", "better", "why") if example.get(key)}
            for example in mistake["recent_examples"]
        )
    if needs:
        return sorted(needs.values(), key=lambda need: -need["count"])
    return [
        {
            "lesson_id": lesson_id,
            "label": by_id[lesson_id].title,
            "family": by_id[lesson_id].family,
            "category": by_id[lesson_id].category,
            "count": 0,
            "patterns": list(by_id[lesson_id].patterns),
            "examples": [],
            "personal": False,
        }
        for lesson_id in COMMON_NEEDS
        if lesson_id in by_id
    ]


@dataclass(frozen=True)
class StartedAttempt:
    attempt: AttemptRecord
    lesson: LessonSpec


class LessonService:
    def __init__(
        self,
        catalog: LessonCatalog,
        repository: LessonRepository,
        memory: MemoryRepository,
        generator: LessonGenerator,
    ) -> None:
        self._catalog = catalog
        self._repository = repository
        self._memory = memory
        self._generator = generator

    async def _mistakes(self) -> list[MistakePatternRecord]:
        mistakes, _ = await self._memory.list_mistakes(limit=MISTAKE_LIMIT)
        return mistakes

    async def overview(self, today: date) -> dict[str, Any]:
        """Every lesson with the learner's progress, and their needs from mistake memory.

        Mistake memory is optional here: without it the needs fall back to common ones.
        """
        lessons = await self._catalog.all()
        attempts = await self._repository.list_attempts()
        totals = await self._repository.progress_totals()
        reviews = {review["lesson_id"]: review for review in await self._repository.list_reviews()}
        try:
            mistakes, mistakes_error = await self._mistakes(), None
        except Exception:
            mistakes, mistakes_error = [], "Your mistakes could not be loaded."
        by_lesson: dict[str, list[AttemptRecord]] = {}
        for attempt in attempts:
            by_lesson.setdefault(attempt["lesson_id"], []).append(attempt)
        return {
            "lessons": [
                {
                    **lesson_json(spec),
                    "status": {
                        **lesson_status(by_lesson.get(spec.id, []), reviews.get(spec.id), today),
                        **totals.get(spec.id, {}),
                    },
                }
                for spec in lessons
            ],
            "needs": needs_from_mistakes(mistakes, self._catalog.library),
            "mistakes_error": mistakes_error,
            "reviews_due": sum(
                1
                for review in reviews.values()
                if review["next_review_on"] is not None and review["next_review_on"] <= today
            ),
        }

    async def lesson(self, lesson_id: str) -> LessonSpec:
        spec = await self._catalog.get(lesson_id)
        if spec is None:
            raise LessonNotFound("This lesson no longer exists.")
        return spec

    async def start(self, lesson_id: str, kind: AttemptKind, plan_item_id: UUID | None) -> StartedAttempt:
        """Create the lesson's conversation and attempt; the lesson starts when the socket opens."""
        spec = await self.lesson(lesson_id)
        progress = start_progress(spec, kind)
        attempt = await self._repository.start_attempt(
            lesson_id=spec.id,
            title=f"{'Review: ' if kind == 'review' else 'Lesson: '}{spec.title}",
            kind=kind,
            plan_item_id=plan_item_id,
            phase=progress.phase_key,
            target_patterns=spec.patterns,
            state={"progress": progress.model_dump(mode="json")},
            result=lesson_summary(spec, progress),
        )
        return StartedAttempt(attempt, spec)

    async def attempt_for_session(self, session_id: UUID) -> tuple[AttemptRecord, LessonSpec]:
        attempt = await self._repository.attempt_for_session(session_id)
        if attempt is None:
            raise LessonNotFound("This conversation is not a lesson.")
        return attempt, await self.lesson(attempt["lesson_id"])

    async def leave(self, session_id: UUID) -> None:
        attempt = await self._repository.attempt_for_session(session_id)
        if attempt is None:
            raise LessonNotFound("This conversation is not a lesson.")
        await self._repository.leave_attempt(attempt["id"])

    async def generate(
        self, lesson_ids: list[str], *, minutes: int, situation: str, intensity: Intensity
    ) -> LessonSpec:
        sources = [lesson for lesson_id in lesson_ids if (lesson := await self._catalog.get(lesson_id))]
        if not sources or len(sources) != len(lesson_ids):
            raise LessonInputError("Choose one to three lessons from the library.")
        patterns = [key for lesson in sources for key in lesson.patterns]
        try:
            mistakes = await self._memory.mistake_examples(patterns, 6)
        except Exception:
            mistakes = []
        spec = await self._generator.generate(
            GenerateRequest(sources, minutes, situation, intensity, mistakes)
        )
        await self._repository.save_custom(spec.id, spec.model_dump(mode="json", exclude_none=True))
        return spec

    async def delete_custom(self, lesson_id: str) -> None:
        if (await self._catalog.get(lesson_id)) is None or lesson_id in {
            lesson.id for lesson in self._catalog.library
        }:
            raise LessonNotFound("Only your own lessons can be deleted.")
        await self._repository.delete_custom(lesson_id)

    # ------------------------------------------------------------------
    # Study plan
    # ------------------------------------------------------------------

    async def build_plan(self, *, start_date: date, per_day: int, days: int = PLAN_DAYS) -> dict[str, Any]:
        """Build a new 30-day plan from the learner's mistakes; the old plan's history is kept."""
        try:
            mistakes = await self._mistakes()
        except Exception:
            mistakes = []
        library = self._catalog.library
        catalog = [
            CatalogEntry(
                lesson.id, lesson.family, tuple(lesson.patterns), lesson.sequence, tuple(lesson.prerequisites)
            )
            for lesson in library
        ]
        needs = [Need(item["pattern_key"], item["occurrence_count"]) for item in mistakes]
        totals = await self._repository.progress_totals()
        completed = frozenset(lesson_id for lesson_id, total in totals.items() if total["completed"])
        planned = build_plan(needs=needs, catalog=catalog, days=days, per_day=per_day, completed=completed)
        await self._repository.replace_plan(
            start_date=start_date,
            days=days,
            per_day=per_day,
            needs=needs_from_mistakes(mistakes, library)[:5],
            items=[
                {"position": item.position, "lesson_id": item.lesson_id, "planned_day": item.day}
                for item in planned
            ],
        )
        return await self.plan(start_date)

    async def plan(self, today: date) -> dict[str, Any] | None:
        plan = await self._repository.active_plan()
        if plan is None:
            return None
        reviews = await self._repository.list_reviews()
        return plan_json(plan, reviews, today)

    async def set_plan_item(self, item_id: UUID, status: str) -> None:
        await self._repository.set_item_status(item_id, status)


def plan_json(plan: PlanRecord, reviews: list[ReviewRecord], today: date) -> dict[str, Any]:
    items = [
        PlanItemState(
            str(item["id"]),
            item["position"],
            item["lesson_id"],
            item["planned_day"],
            item["status"],
            item["completed_on"],
        )
        for item in plan["items"]
        if item["status"] != "skipped"
    ]
    due = [
        DueReview(review["lesson_id"], review["stage"], review["next_review_on"])
        for review in reviews
        if review["next_review_on"] is not None
    ]
    end = plan["start_date"] + timedelta(days=plan["days"])
    done: dict[date, list[str]] = {}
    for review in reviews:
        for entry in review["history"]:
            taken = date.fromisoformat(entry["on"])
            if entry.get("kind") == "review" and plan["start_date"] <= taken < end:
                done.setdefault(taken, []).append(review["lesson_id"])
    days = plan_days(
        start=plan["start_date"],
        days=plan["days"],
        per_day=plan["per_day"],
        items=items,
        reviews=due,
        reviews_done=done,
        today=max(today, plan["start_date"]),
    )
    total_new = len(items)
    return {
        "id": str(plan["id"]),
        "start_date": plan["start_date"].isoformat(),
        "days": plan["days"],
        "per_day": plan["per_day"],
        "needs": plan["needs"],
        "today": (today - plan["start_date"]).days + 1,
        "new_done": sum(item.status == "done" for item in items),
        "new_total": total_new,
        "reviews_done": sum(len(ids) for ids in done.values()),
        "schedule": [
            {
                "day": day.day,
                "date": day.date.isoformat(),
                "done": day.done,
                "slots": [
                    {
                        "kind": slot.kind,
                        "lesson_id": slot.lesson_id,
                        "item_id": slot.item_id,
                        "status": slot.status,
                        "review_stage": slot.review_stage,
                        "overdue": slot.overdue,
                    }
                    for slot in day.slots
                ],
            }
            for day in days
        ],
    }
