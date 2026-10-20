"""Dashboard: practice rules, the overview service, the single API and OpenRouter credits."""

import os
import unittest
from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock, Mock
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.contracts.dashboard import DashboardStorageError
from app.domain.dashboard import (
    PracticeEntry,
    daily_practice,
    practice_kind,
    previous_month_start,
    streak_days,
)
from app.domain.settings import LearnerPreferences
from app.lib.database import engine
from app.lib.llm.openrouter_usage import OpenRouterCredits, OpenRouterUsageClient, OpenRouterUsageError
from app.lib.seed_files import load_lesson_seed
from app.main import create_app
from app.repositories.dashboard import DashboardRepository
from app.services.dashboard import DashboardService

LIBRARY = load_lesson_seed()
KARACHI = ZoneInfo("Asia/Karachi")
TODAY = date(2026, 10, 20)


def entry(days_ago: int, seconds: int, kind="conversation") -> PracticeEntry:
    return PracticeEntry(TODAY - timedelta(days=days_ago), kind, seconds)


class PracticeRuleTests(unittest.TestCase):
    def test_session_kind_comes_from_its_lesson_attempt(self):
        self.assertEqual(practice_kind(None), "conversation")
        self.assertEqual(practice_kind("lesson"), "lesson")
        self.assertEqual(practice_kind("review"), "review")

    def test_daily_practice_fills_empty_days_and_splits_kinds(self):
        days = daily_practice(
            [entry(0, 120), entry(0, 60, "lesson"), entry(2, 30, "review"), entry(9, 999)],
            start=TODAY - timedelta(days=2),
            end=TODAY,
        )
        self.assertEqual([day.day for day in days], [TODAY - timedelta(days=n) for n in (2, 1, 0)])
        self.assertEqual(days[0].seconds, {"conversation": 0, "lesson": 0, "review": 30})
        self.assertEqual(days[1].total, 0)
        self.assertEqual(days[2].seconds, {"conversation": 120, "lesson": 60, "review": 0})

    def test_streak_counts_back_from_today_or_yesterday(self):
        self.assertEqual(streak_days([entry(0, 60), entry(1, 600), entry(2, 90), entry(4, 300)], TODAY), 3)
        # Today has nothing yet: the streak from yesterday still stands.
        self.assertEqual(streak_days([entry(1, 600), entry(2, 90)], TODAY), 2)
        # Less than a minute does not count; short sessions on one day add up.
        self.assertEqual(streak_days([entry(0, 59)], TODAY), 0)
        self.assertEqual(streak_days([entry(0, 30), entry(0, 30)], TODAY), 1)
        self.assertEqual(streak_days([], TODAY), 0)

    def test_previous_month_crosses_the_year(self):
        self.assertEqual(previous_month_start(date(2026, 1, 15)), date(2025, 12, 1))


def session(started_at: datetime, seconds: int, attempt_kind=None, lesson_id=None, messages=4):
    return {
        "id": uuid4(),
        "title": None if lesson_id else "Weekend plans",
        "started_at": started_at,
        "duration_seconds": seconds,
        "message_count": messages,
        "attempt_kind": attempt_kind,
        "lesson_id": lesson_id,
    }


def mistake(pattern_key: str, count: int, label: str):
    return {
        "id": uuid4(),
        "category": "grammar",
        "pattern_key": pattern_key,
        "label": label,
        "occurrence_count": count,
        "recent_examples": [{"said": "He go", "better": "He goes", "why": "", "seen_at": "2026-10-19"}],
        "first_seen_at": datetime(2026, 9, 1, tzinfo=UTC),
        "last_seen_at": datetime(2026, 10, 19, tzinfo=UTC),
    }


def report(cefr: float, skills=()):
    return {
        "id": uuid4(),
        "display_cefr": cefr,
        "completed_at": datetime(2026, 10, 18, tzinfo=UTC),
        "skills": list(skills),
    }


class FakeCatalog:
    library = LIBRARY

    async def all(self):
        return LIBRARY


def build_service(
    *,
    sessions=(),
    reports=(),
    plan=None,
    attempts=(),
    reviews=(),
    mistakes=(),
    credits=None,
    vocabulary=None,
):
    store = Mock()
    store.sessions_since = AsyncMock(return_value=list(sessions))
    store.vocabulary_counts = AsyncMock(
        return_value=vocabulary or {"total": 0, "practising": 0, "added_this_month": 0, "added_last_month": 0}
    )
    settings = Mock()
    settings.snapshot.return_value = LearnerPreferences(full_name="Zain", daily_goal_minutes=20)
    progress = Mock()
    progress.history = AsyncMock(return_value=list(reports))
    lessons = Mock()
    lessons.plan = AsyncMock(return_value=plan)
    repository = Mock()
    repository.list_attempts = AsyncMock(return_value=list(attempts))
    repository.list_reviews = AsyncMock(return_value=list(reviews))
    memory = Mock()
    memory.list_mistakes = AsyncMock(return_value=(list(mistakes), len(mistakes)))
    reader = Mock()
    reader.get_credits = AsyncMock(
        side_effect=credits if isinstance(credits, Exception) else None,
        return_value=credits or OpenRouterCredits(1.68, 0.32),
    )
    service = DashboardService(
        store,
        settings=settings,
        progress=progress,
        lessons=lessons,
        lesson_repository=repository,
        catalog=FakeCatalog(),
        memory=memory,
        credits=reader,
    )
    return service, store


NOW = datetime(2026, 10, 20, 21, 0, tzinfo=KARACHI)


class DashboardServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_empty_learner_gets_zeros_not_samples(self):
        service, _ = build_service()
        overview = await service.overview(zone=KARACHI, weeks=4, now=NOW)
        self.assertEqual(overview["learner"], {"name": "Zain", "daily_goal_minutes": 20})
        self.assertEqual(overview["today"]["seconds"], 0)
        self.assertEqual(overview["today"]["streak_days"], 0)
        self.assertEqual(overview["today"]["items"], [])
        self.assertFalse(overview["today"]["has_plan"])
        self.assertEqual(len(overview["practice"]["days"]), 28)
        self.assertEqual(overview["practice"]["days"][-1]["date"], "2026-10-20")
        self.assertEqual(overview["reports"], [])
        self.assertEqual(
            overview["lessons"], {"completed": 0, "in_progress": 0, "mastered": 0, "reviews_due": 0}
        )
        self.assertEqual(overview["focus_areas"], [])
        self.assertEqual(overview["recent_sessions"], [])
        self.assertEqual(overview["credits"], {"remaining": 1.68, "used": 0.32, "error": None})

    async def test_practice_is_bucketed_by_local_day_and_kind(self):
        # 19:30 UTC on the 19th is 00:30 on the 20th in Karachi.
        late = datetime(2026, 10, 19, 19, 30, tzinfo=UTC)
        service, store = build_service(
            sessions=[
                session(late, 600),
                session(datetime(2026, 10, 19, 10, tzinfo=UTC), 300, "lesson", "past-simple"),
                session(datetime(2026, 10, 12, 10, tzinfo=UTC), 120, "review", "articles"),
                session(datetime(2026, 10, 11, 10, tzinfo=UTC), 0, messages=0),
            ]
        )
        overview = await service.overview(zone=KARACHI, weeks=2, now=NOW)
        since = store.sessions_since.await_args.args[0]
        self.assertEqual(since.date(), date(2025, 10, 19))
        self.assertEqual(since.utcoffset(), timedelta(hours=5))
        days = {day["date"]: day for day in overview["practice"]["days"]}
        self.assertEqual(days["2026-10-20"]["conversation"], 600)
        self.assertEqual(days["2026-10-19"]["lesson"], 300)
        self.assertEqual(overview["today"]["seconds"], 600)
        self.assertEqual(overview["today"]["streak_days"], 2)
        self.assertEqual(overview["practice"]["last_7_days_seconds"], 900)
        self.assertEqual(overview["practice"]["previous_7_days_seconds"], 120)
        self.assertEqual(days["2026-10-12"]["review"], 120)
        recent = overview["recent_sessions"]
        self.assertEqual([item["kind"] for item in recent], ["conversation", "lesson", "review"])
        # A lesson session without a title shows its lesson's title.
        self.assertEqual(recent[1]["title"], next(spec.title for spec in LIBRARY if spec.id == "past-simple"))

    async def test_today_lists_plan_slots_and_resumes_open_lessons(self):
        session_id = uuid4()
        plan = {
            "today": 3,
            "days": 30,
            "schedule": [
                {
                    "day": 3,
                    "date": "2026-10-20",
                    "slots": [
                        {
                            "kind": "review",
                            "lesson_id": "articles",
                            "item_id": None,
                            "status": "pending",
                            "review_stage": 2,
                            "overdue": False,
                        },
                        {
                            "kind": "new",
                            "lesson_id": "past-simple",
                            "item_id": "item-1",
                            "status": "pending",
                            "review_stage": None,
                            "overdue": False,
                        },
                        {
                            "kind": "new",
                            "lesson_id": "missing-lesson",
                            "item_id": "item-2",
                            "status": "pending",
                            "review_stage": None,
                            "overdue": False,
                        },
                    ],
                }
            ],
        }
        attempts = [
            {
                "lesson_id": "past-simple",
                "session_id": session_id,
                "kind": "lesson",
                "status": "active",
                "percent": 40,
            },
            {
                "lesson_id": "articles",
                "session_id": uuid4(),
                "kind": "lesson",
                "status": "completed",
                "percent": 100,
            },
        ]
        reviews = [
            {
                "lesson_id": "articles",
                "stage": 2,
                "next_review_on": TODAY,
                "last_result": "passed",
                "history": [],
            },
            {
                "lesson_id": "question-formation",
                "stage": 5,
                "next_review_on": None,
                "last_result": "passed",
                "history": [],
            },
        ]
        service, _ = build_service(plan=plan, attempts=attempts, reviews=reviews)
        overview = await service.overview(zone=KARACHI, weeks=8, now=NOW)
        items = overview["today"]["items"]
        self.assertEqual([item["lesson_id"] for item in items], ["articles", "past-simple"])
        self.assertIsNone(items[0]["resume"])
        self.assertEqual(items[1]["resume"], {"session_id": str(session_id), "percent": 40})
        self.assertEqual((overview["today"]["plan_day"], overview["today"]["plan_days"]), (3, 30))
        self.assertEqual(
            overview["lessons"], {"completed": 1, "in_progress": 1, "mastered": 1, "reviews_due": 1}
        )

    async def test_without_a_plan_today_lists_due_reviews(self):
        reviews = [
            {
                "lesson_id": "articles",
                "stage": 1,
                "next_review_on": TODAY - timedelta(days=2),
                "last_result": None,
                "history": [],
            },
            {
                "lesson_id": "past-simple",
                "stage": 1,
                "next_review_on": TODAY + timedelta(days=1),
                "last_result": None,
                "history": [],
            },
        ]
        service, _ = build_service(reviews=reviews)
        items = (await service.overview(zone=KARACHI, weeks=8, now=NOW))["today"]["items"]
        self.assertEqual(
            [(item["lesson_id"], item["kind"], item["overdue"]) for item in items],
            [("articles", "review", True)],
        )

    async def test_focus_areas_link_to_a_lesson_when_one_practises_the_pattern(self):
        service, _ = build_service(
            mistakes=[mistake("verb_tense", 9, "Verb tense"), mistake("not_in_library", 2, "Rare")]
        )
        areas = (await service.overview(zone=KARACHI, weeks=8, now=NOW))["focus_areas"]
        self.assertEqual(areas[0]["lesson_id"], "past-simple")
        self.assertEqual(areas[0]["example"], {"said": "He go", "better": "He goes"})
        self.assertIsNone(areas[1]["lesson_id"])

    async def test_credit_failure_only_empties_credits(self):
        service, _ = build_service(credits=OpenRouterUsageError("OpenRouter credits are unavailable."))
        overview = await service.overview(zone=KARACHI, weeks=8, now=NOW)
        self.assertEqual(
            overview["credits"],
            {"remaining": None, "used": None, "error": "OpenRouter credits are unavailable."},
        )
        self.assertEqual(overview["learner"]["name"], "Zain")


class DashboardApiTests(unittest.TestCase):
    def client_with(self, service):
        app = create_app()
        app.state.dashboard_service = service
        client = TestClient(app)
        self.addCleanup(client.close)
        return client

    def test_returns_every_section(self):
        skill = {"key": "grammar", "label": "Grammar", "score": 70.0, "cefr": 3.4, "change": 1, "note": None}
        service, _ = build_service(
            reports=[report(3.45, [skill]), report(3.1)],
            sessions=[session(datetime(2026, 10, 20, 10, tzinfo=UTC), 300)],
        )
        client = self.client_with(service)
        response = client.get("/api/dashboard", params={"tz": "Asia/Karachi", "weeks": 4})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        body = response.json()
        self.assertEqual(
            set(body),
            {
                "as_of",
                "learner",
                "today",
                "practice",
                "level",
                "lessons",
                "vocabulary",
                "focus_areas",
                "recent_sessions",
                "credits",
            },
        )
        self.assertEqual(body["level"]["current"]["code"], "B1")
        self.assertEqual(body["level"]["previous"]["value"], 3.1)
        self.assertEqual(body["level"]["skills"][0]["level"]["code"], "B1")
        self.assertEqual(len(body["practice"]["days"]), 28)
        self.assertEqual(body["credits"]["remaining"], 1.68)

    def test_no_report_means_no_level(self):
        service, _ = build_service()
        body = self.client_with(service).get("/api/dashboard").json()
        self.assertIsNone(body["level"])

    def test_rejects_unknown_time_zone_and_weeks_out_of_range(self):
        service, _ = build_service()
        client = self.client_with(service)
        self.assertEqual(client.get("/api/dashboard", params={"tz": "Mars/Base"}).status_code, 422)
        self.assertEqual(client.get("/api/dashboard", params={"weeks": 13}).status_code, 422)

    def test_storage_failure_returns_503(self):
        service, store = build_service()
        store.sessions_since.side_effect = DashboardStorageError("Your dashboard is unavailable right now.")
        response = self.client_with(service).get("/api/dashboard")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"], "Your dashboard is unavailable right now.")

    def test_unavailable_service_returns_503(self):
        client = TestClient(create_app())
        self.addCleanup(client.close)
        self.assertEqual(client.get("/api/dashboard").status_code, 503)


class OpenRouterCreditsTests(unittest.IsolatedAsyncioTestCase):
    async def test_maps_and_rounds_current_key_usage(self):
        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.url.path, "/api/v1/key")
            self.assertEqual(request.headers["authorization"], "Bearer test-key")
            return httpx.Response(200, json={"data": {"limit_remaining": 74.567, "usage": 25.504}})

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            credits = await OpenRouterUsageClient(
                client, api_key="test-key", base_url="https://openrouter.ai/api/v1"
            ).get_credits()
        finally:
            await client.aclose()
        self.assertEqual(credits.credits_remaining, 74.57)
        self.assertEqual(credits.credits_used, 25.50)

    async def test_rejects_missing_or_malformed_credit_values(self):
        for payload in [
            {"data": {"limit_remaining": None, "usage": 1}},
            {"data": {"limit_remaining": "not-a-number", "usage": 1}},
            {"invalid": True},
        ]:
            client = httpx.AsyncClient(
                transport=httpx.MockTransport(
                    lambda request, payload=payload: httpx.Response(200, json=payload)
                )
            )
            try:
                with self.assertRaisesRegex(OpenRouterUsageError, "OpenRouter credits are unavailable"):
                    await OpenRouterUsageClient(client, api_key="test-key").get_credits()
            finally:
                await client.aclose()

    async def test_provider_failure_is_safe(self):
        client = httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(503, text="private provider details")
            )
        )
        try:
            with self.assertRaisesRegex(OpenRouterUsageError, "OpenRouter credits are unavailable"):
                await OpenRouterUsageClient(client, api_key="test-key").get_credits()
        finally:
            await client.aclose()

    async def test_missing_api_key_is_safe(self):
        with self.assertRaisesRegex(OpenRouterUsageError, "OpenRouter credits are unavailable"):
            await OpenRouterUsageClient(api_key="").get_credits()


@unittest.skipUnless(os.getenv("RUN_POSTGRES_TESTS") == "1", "Opt-in local PostgreSQL checks")
class PostgresDashboardTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.connection = await engine.connect()
        self.transaction = await self.connection.begin()
        self.factory = async_sessionmaker(
            bind=self.connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        )
        self.store = DashboardRepository(self.factory)

    async def asyncTearDown(self):
        try:
            await self.transaction.rollback()
        finally:
            await self.connection.close()
            await engine.dispose()

    async def test_queries_run_against_the_schema(self):
        since = datetime.now(UTC) - timedelta(days=366)
        sessions = await self.store.sessions_since(since)
        self.assertTrue(all(item["started_at"] >= since for item in sessions))
        start = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        counts = await self.store.vocabulary_counts(
            month_start=start, previous_month_start=(start - timedelta(days=1)).replace(day=1)
        )
        self.assertGreaterEqual(counts["total"], counts["practising"])
