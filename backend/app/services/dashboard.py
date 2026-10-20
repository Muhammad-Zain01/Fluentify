"""The dashboard in one read: practice, level, lessons, vocabulary, mistakes and credits.

Every number comes from stored practice. Sections without data yet come back
empty (None or zero) so the client can show what to do first. Credits come from
OpenRouter; when that call fails only the credits section is missing.
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from app.contracts.dashboard import SessionActivity
from app.contracts.lessons import AttemptRecord, ReviewRecord
from app.contracts.memory import MistakePatternRecord
from app.domain.dashboard import (
    PracticeEntry,
    clamp_weeks,
    daily_practice,
    month_start,
    practice_kind,
    previous_month_start,
    seconds_between,
    streak_days,
)
from app.domain.lessons import LessonSpec
from app.domain.study_plan import CatalogEntry, Need, lessons_for_needs
from app.lib.llm.openrouter_usage import OpenRouterUsageClient, OpenRouterUsageError
from app.repositories.dashboard import DashboardRepository
from app.repositories.lessons import LessonRepository
from app.repositories.memory import MemoryRepository
from app.services.lessons.catalog import LessonCatalog
from app.services.lessons.service import LessonService
from app.services.progress.pipeline import ProgressReportService
from app.services.settings import SettingsService

# The streak looks back this far; a longer streak shows as this many days.
STREAK_LOOKBACK_DAYS = 366
RECENT_SESSIONS = 5
FOCUS_AREAS = 5
CREDITS_TIMEOUT_SECONDS = 5


class DashboardService:
    def __init__(
        self,
        store: DashboardRepository,
        *,
        settings: SettingsService,
        progress: ProgressReportService,
        lessons: LessonService,
        lesson_repository: LessonRepository,
        catalog: LessonCatalog,
        memory: MemoryRepository,
        credits: OpenRouterUsageClient,
    ) -> None:
        self._store = store
        self._settings = settings
        self._progress = progress
        self._lessons = lessons
        self._lesson_repository = lesson_repository
        self._catalog = catalog
        self._memory = memory
        self._credits = credits

    async def overview(self, *, zone: ZoneInfo, weeks: int, now: datetime | None = None) -> dict[str, Any]:
        now = (now or datetime.now(zone)).astimezone(zone)
        today = now.date()
        weeks = clamp_weeks(weeks)

        def local_midnight(day: date) -> datetime:
            return datetime.combine(day, time.min, tzinfo=zone)

        (
            sessions,
            vocabulary,
            reports,
            plan,
            attempts,
            reviews,
            lessons,
            (mistakes, _),
            credits,
        ) = await asyncio.gather(
            self._store.sessions_since(local_midnight(today - timedelta(days=STREAK_LOOKBACK_DAYS))),
            self._store.vocabulary_counts(
                month_start=local_midnight(month_start(today)),
                previous_month_start=local_midnight(previous_month_start(today)),
            ),
            self._progress.history(2),
            self._lessons.plan(today),
            self._lesson_repository.list_attempts(),
            self._lesson_repository.list_reviews(),
            self._catalog.all(),
            self._memory.list_mistakes(limit=FOCUS_AREAS),
            self._read_credits(),
        )
        preferences = self._settings.snapshot()
        specs = {spec.id: spec for spec in lessons}
        entries = [
            PracticeEntry(
                session["started_at"].astimezone(zone).date(),
                practice_kind(session["attempt_kind"]),
                session["duration_seconds"],
            )
            for session in sessions
        ]
        activity_start = today - timedelta(days=weeks * 7 - 1)
        return {
            "as_of": now.isoformat(),
            "learner": {"name": preferences.full_name, "daily_goal_minutes": preferences.daily_goal_minutes},
            "today": {
                "date": today.isoformat(),
                "seconds": seconds_between(entries, today, today),
                "goal_minutes": preferences.daily_goal_minutes,
                "streak_days": streak_days(entries, today),
                "items": _today_items(plan, reviews, attempts, specs, today),
                "has_plan": plan is not None,
                "plan_day": plan["today"] if plan else None,
                "plan_days": plan["days"] if plan else None,
            },
            "practice": {
                "weeks": weeks,
                "last_7_days_seconds": seconds_between(entries, today - timedelta(days=6), today),
                "previous_7_days_seconds": seconds_between(
                    entries, today - timedelta(days=13), today - timedelta(days=7)
                ),
                "days": [
                    {"date": day.day.isoformat(), **day.seconds}
                    for day in daily_practice(entries, start=activity_start, end=today)
                ],
            },
            "reports": reports,
            "lessons": _lesson_stats(attempts, reviews, today),
            "vocabulary": vocabulary,
            "focus_areas": _focus_areas(mistakes, self._catalog.library),
            "recent_sessions": [_recent(session, specs) for session in _recent_sessions(sessions)],
            "credits": credits,
        }

    async def _read_credits(self) -> dict[str, Any]:
        try:
            async with asyncio.timeout(CREDITS_TIMEOUT_SECONDS):
                value = await self._credits.get_credits()
        except (OpenRouterUsageError, TimeoutError):
            return {"remaining": None, "used": None, "error": "OpenRouter credits are unavailable."}
        return {"remaining": value.credits_remaining, "used": value.credits_used, "error": None}


def _today_items(
    plan: dict[str, Any] | None,
    reviews: list[ReviewRecord],
    attempts: list[AttemptRecord],
    specs: dict[str, LessonSpec],
    today: date,
) -> list[dict[str, Any]]:
    """Today's plan slots; without a plan (or outside its days), the reviews that are due."""
    day = next((day for day in (plan or {}).get("schedule", []) if day["date"] == today.isoformat()), None)
    if day is not None:
        slots = [
            {
                "kind": slot["kind"],
                "lesson_id": slot["lesson_id"],
                "item_id": slot["item_id"],
                "status": slot["status"],
                "review_stage": slot["review_stage"],
                "overdue": slot["overdue"],
            }
            for slot in day["slots"]
        ]
    else:
        slots = [
            {
                "kind": "review",
                "lesson_id": review["lesson_id"],
                "item_id": None,
                "status": "pending",
                "review_stage": review["stage"],
                "overdue": review["next_review_on"] < today,
            }
            for review in reviews
            if review["next_review_on"] is not None and review["next_review_on"] <= today
        ]
    # A new lesson already under way resumes in its own conversation.
    open_lessons = {
        attempt["lesson_id"]: {"session_id": str(attempt["session_id"]), "percent": attempt["percent"]}
        for attempt in reversed(attempts)
        if attempt["status"] == "active" and attempt["kind"] == "lesson" and attempt["percent"] > 0
    }
    items = []
    for slot in slots:
        spec = specs.get(slot["lesson_id"])
        if spec is None:
            continue
        items.append(
            {
                **slot,
                "title": spec.title,
                "family": spec.family,
                "minutes": spec.minutes,
                "resume": open_lessons.get(spec.id) if slot["kind"] == "new" else None,
            }
        )
    return items


def _lesson_stats(attempts: list[AttemptRecord], reviews: list[ReviewRecord], today: date) -> dict[str, int]:
    lessons = [attempt for attempt in attempts if attempt["kind"] == "lesson"]
    return {
        "completed": len({attempt["lesson_id"] for attempt in lessons if attempt["status"] == "completed"}),
        "in_progress": len(
            {
                attempt["lesson_id"]
                for attempt in lessons
                if attempt["status"] == "active" and attempt["percent"] > 0
            }
        ),
        "mastered": sum(review["next_review_on"] is None for review in reviews),
        "reviews_due": sum(
            review["next_review_on"] is not None and review["next_review_on"] <= today for review in reviews
        ),
    }


def _focus_areas(mistakes: list[MistakePatternRecord], library: list[LessonSpec]) -> list[dict[str, Any]]:
    """The most frequent mistakes, each with its latest example and the library lesson that practises it."""
    catalog = [CatalogEntry(lesson.id, lesson.family, tuple(lesson.patterns)) for lesson in library]
    areas = []
    for mistake in mistakes:
        found = lessons_for_needs([Need(mistake["pattern_key"], mistake["occurrence_count"])], catalog)
        example = next(iter(mistake["recent_examples"]), None)
        areas.append(
            {
                "pattern_key": mistake["pattern_key"],
                "label": mistake["label"],
                "category": mistake["category"],
                "count": mistake["occurrence_count"],
                "last_seen_at": mistake["last_seen_at"].isoformat(),
                "example": {"said": example["said"], "better": example["better"]} if example else None,
                "lesson_id": found[0] if found else None,
            }
        )
    return areas


def _recent_sessions(sessions: list[SessionActivity]) -> list[SessionActivity]:
    return [session for session in sessions if session["message_count"] > 0][:RECENT_SESSIONS]


def _recent(session: SessionActivity, specs: dict[str, LessonSpec]) -> dict[str, Any]:
    spec = specs.get(session["lesson_id"] or "")
    return {
        "id": str(session["id"]),
        "title": session["title"] or (spec.title if spec else None),
        "kind": practice_kind(session["attempt_kind"]),
        "lesson_id": session["lesson_id"],
        "seconds": session["duration_seconds"],
        "started_at": session["started_at"].isoformat(),
    }
