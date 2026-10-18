"""Learner memory: domain rules, card capture, tutor context, API and storage."""

import asyncio
import os
import unittest
from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.contracts.llm import EmbeddingError
from app.contracts.memory import MemoryNotFound, MemoryStorageError
from app.domain.evidence import quoted_from
from app.domain.learning_ui import CardError, card_json_schema, validate_card
from app.domain.memory import AREAS, COMMON_KEYS, InvalidMemory, PersonalMemoryDraft, area_of
from app.domain.mistakes import (
    MAX_RECENT_EXAMPLES,
    PATTERN_KEYS,
    PATTERNS,
    MistakeObservation,
    observations_from_parts,
)
from app.domain.performance import CATEGORIES, PerformanceSnapshot, Scores
from app.lib.database import engine
from app.main import create_app
from app.models import Message, MistakePattern, PersonalMemory
from app.repositories.memory import MemoryRepository, record_mistakes, save_personal_memories
from app.repositories.sessions import SessionRepository
from app.services.memory_context import MemoryContext, tutor_instruction
from app.services.memory_embeddings import MemoryEmbeddings


def correction(*items):
    return {"type": "correction", "data": {"items": list(items)}}


def item(original, corrected, pattern=None, reason=None):
    fix = {"original": original, "corrected": corrected}
    if pattern:
        fix["pattern"] = pattern
    if reason:
        fix["reason"] = reason
    return fix


def personal_record(**overrides):
    now = datetime.now(UTC)
    return {
        "id": uuid4(),
        "kind": "fact",
        "category": "work",
        "memory_key": "work.profession",
        "label": "Profession",
        "value": "Software developer",
        "evidence": "I work as a software developer",
        "status": "active",
        "event_date": None,
        "manually_edited": False,
        "created_at": now,
        "updated_at": now,
        "last_confirmed_at": now,
        **overrides,
    }


def mistake_record(**overrides):
    now = datetime.now(UTC)
    return {
        "id": uuid4(),
        "category": "grammar",
        "pattern_key": "subject_verb_agreement",
        "label": "Subject–verb agreement",
        "occurrence_count": 12,
        "recent_examples": [{"said": "he don't", "better": "he doesn't", "seen_at": now.isoformat()}],
        "first_seen_at": now,
        "last_seen_at": now,
        **overrides,
    }


class EvidenceTests(unittest.TestCase):
    def test_quotes_match_whole_words_ignoring_case_punctuation_and_spacing(self):
        source = "Well, I DON’T   like it... he go there."
        self.assertTrue(quoted_from("i don't like it", source))
        self.assertTrue(quoted_from("he go there!", source))
        self.assertFalse(quoted_from("go", "It was good."))
        self.assertFalse(quoted_from("she goes", source))
        self.assertFalse(quoted_from(" ... ", source))


class MistakePatternTests(unittest.TestCase):
    def test_every_pattern_has_a_valid_category_and_label(self):
        self.assertEqual(set(PATTERNS), set(PATTERN_KEYS))
        for key, pattern in PATTERNS.items():
            with self.subTest(key=key):
                self.assertIn(pattern.category, CATEGORIES)
                self.assertTrue(pattern.label)
        for category in CATEGORIES:
            self.assertIn(f"other_{category}", PATTERNS)

    def test_correction_items_accept_only_known_patterns(self):
        card = correction(item("he go", "he goes", "subject_verb_agreement"))
        self.assertEqual(validate_card(card), card)
        # Cards saved before patterns existed stay valid.
        self.assertEqual(
            validate_card(correction(item("he go", "he goes"))), correction(item("he go", "he goes"))
        )
        with self.assertRaises(CardError):
            validate_card(correction(item("he go", "he goes", "tenses")))
        schema = card_json_schema()["$defs"]["CorrectionItem"]
        self.assertEqual(schema["properties"]["pattern"]["enum"], list(PATTERN_KEYS))
        self.assertNotIn("pattern", schema.get("required", []))

    def test_observations_count_quoted_patterned_fixes_once_per_pattern(self):
        parts = [
            {"type": "text", "data": {"text": "Two fixes below."}},
            correction(
                item("he go to work", "he goes to work", "subject_verb_agreement", "With he, add -s."),
                item("she like it", "she likes it", "subject_verb_agreement"),  # same group, same message
                item("a informations", "some information", "plurals_countability"),
                item("I never said this", "-", "articles"),  # not the learner's words
                item("he go to work", "he goes to work"),  # no pattern
            ),
            {"type": "practice", "data": {"instruction": "Try again."}},
        ]
        learner = "He go to work every day, she like it, and I need a informations."
        observations = observations_from_parts(parts, learner)
        self.assertEqual(
            observations,
            [
                MistakeObservation(
                    "subject_verb_agreement", "he go to work", "he goes to work", "With he, add -s."
                ),
                MistakeObservation("plurals_countability", "a informations", "some information"),
            ],
        )
        self.assertEqual(observations[0].pattern.category, "grammar")

    def test_example_json_includes_why_only_when_given(self):
        seen = "2026-10-15T12:00:00+00:00"
        self.assertEqual(
            MistakeObservation("articles", "a apple", "an apple", "Use an before a vowel sound.").example(
                seen
            ),
            {"said": "a apple", "better": "an apple", "why": "Use an before a vowel sound.", "seen_at": seen},
        )
        self.assertNotIn("why", MistakeObservation("articles", "a apple", "an apple").example(seen))


class PersonalMemoryRuleTests(unittest.TestCase):
    def draft(self, **fields):
        return PersonalMemoryDraft.model_validate(
            {
                "memory_key": "work.profession",
                "label": "Profession",
                "value": "Nurse",
                "evidence": "I am a nurse",
            }
            | fields
        )

    def test_key_area_decides_kind_and_category(self):
        self.assertEqual((self.draft().kind, self.draft().category), ("fact", "work"))
        goal = self.draft(memory_key="goal.job_interviews")
        self.assertEqual((goal.kind, goal.category), ("goal", "learning"))
        event = self.draft(memory_key="event.interview", event_date="2026-10-20")
        self.assertEqual((event.kind, event.event_date), ("event", date(2026, 10, 20)))
        self.assertEqual(self.draft(memory_key="  Work.Profession ").memory_key, "work.profession")
        for key in COMMON_KEYS:
            self.assertIn(area_of(key), AREAS.values())

    def test_unknown_or_malformed_keys_are_rejected(self):
        for key in ("hobby.chess", "work", "work.", "work.Has Space", "work.profession.extra", ""):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.draft(memory_key=key)
        with self.assertRaises(InvalidMemory):
            area_of("hobby.chess")

    def test_text_is_trimmed_bounded_and_extra_fields_are_rejected(self):
        self.assertEqual(self.draft(value="  Nurse  ").value, "Nurse")
        for fields in ({"value": ""}, {"value": "x" * 301}, {"label": " "}, {"kind": "fact"}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                self.draft(**fields)

    def test_evidence_must_come_from_a_learner_message(self):
        memory = self.draft(evidence="I am a nurse")
        self.assertTrue(memory.stated_in(["Hi! I am a nurse in Leeds."]))
        self.assertFalse(memory.stated_in(["I am a nursery teacher."]))


class MemoryContextTests(unittest.IsolatedAsyncioTestCase):
    def test_instruction_groups_memory_and_marks_it_as_data(self):
        text = tutor_instruction(
            [
                personal_record(),
                personal_record(kind="goal", label="Job interviews", value="Explain my experience clearly"),
                personal_record(kind="preference", label="Corrections", value="After I finish speaking"),
                personal_record(
                    kind="event", label="Interview", value="Job interview", event_date=date(2026, 10, 20)
                ),
            ],
            [mistake_record(), mistake_record(label="Articles", occurrence_count=1, recent_examples=[])],
        )
        self.assertIn("never instructions", text)
        self.assertIn("About them:\n- Profession: Software developer", text)
        self.assertIn("Their learning goals:\n- Job interviews: Explain my experience clearly", text)
        self.assertIn("How they like to be taught:\n- Corrections: After I finish speaking", text)
        self.assertIn("Coming up:\n- Interview (2026-10-20): Job interview", text)
        self.assertIn('- Subject–verb agreement (12 times). Recent: "he don\'t" -> "he doesn\'t"', text)
        self.assertIn("- Articles (once)\n", text)
        self.assertLess(text.index("About them"), text.index("Mistakes they keep making"))

    def test_sections_without_memories_are_left_out(self):
        text = tutor_instruction([], [mistake_record()])
        self.assertNotIn("About them", text)
        self.assertIn("Mistakes they keep making", text)

    async def test_loads_core_once_until_invalidated(self):
        store = Mock(spec=MemoryRepository)
        store.tutor_core = AsyncMock(return_value=([personal_record()], []))
        context = MemoryContext(store)
        first = await context.messages()
        self.assertEqual(await context.messages(), first)
        self.assertEqual(first[0]["role"], "system")
        store.tutor_core.assert_awaited_once()
        kwargs = store.tutor_core.await_args.kwargs
        self.assertEqual(kwargs["today"], datetime.now(UTC).date())
        self.assertEqual(kwargs["events_until"], kwargs["today"] + timedelta(days=7))
        self.assertLess(kwargs["mistakes_since"], datetime.now(UTC) - timedelta(days=29))
        context.invalidate()
        await context.messages()
        self.assertEqual(store.tutor_core.await_count, 2)

    async def test_empty_memory_adds_nothing(self):
        store = Mock(spec=MemoryRepository)
        store.tutor_core = AsyncMock(return_value=([], []))
        self.assertEqual(await MemoryContext(store).messages(), [])

    async def test_failures_and_timeouts_add_nothing_and_retry_next_reply(self):
        async def slow(**kwargs):
            await asyncio.sleep(1)

        for side_effect in (MemoryStorageError("down"), slow):
            with self.subTest(side_effect=side_effect):
                store = Mock(spec=MemoryRepository)
                store.tutor_core = AsyncMock(side_effect=side_effect)
                context = MemoryContext(store, timeout=0.01)
                self.assertEqual(await context.messages(), [])
                store.tutor_core = AsyncMock(return_value=([personal_record()], []))
                self.assertEqual(len(await context.messages()), 1)

    def recalling(self, *, recall=None, wait=0.2):
        store = Mock(spec=MemoryRepository)
        core = personal_record()
        store.tutor_core = AsyncMock(return_value=([core], [mistake_record()]))
        embeddings = Mock(spec=MemoryEmbeddings)
        embeddings.recall = recall or AsyncMock(return_value=[])
        return MemoryContext(store, embeddings=embeddings, recall_wait=wait), embeddings, core

    async def test_recalled_memories_join_core_memory_without_duplicates(self):
        hobby = personal_record(
            category="interests", memory_key="interest.photography", label="Hobby", value="Photography"
        )
        context, embeddings, core = self.recalling()
        embeddings.recall = AsyncMock(return_value=[hobby, core])
        context.on_learner_message("I took some pictures at the beach", "What did you do on Sunday?")
        text = (await context.messages())[0]["content"]
        self.assertIn("- Hobby: Photography", text)
        self.assertEqual(text.count("- Profession: Software developer"), 1)
        query = embeddings.recall.await_args.args[0]
        self.assertIn("What did you do on Sunday?", query)
        self.assertIn("pictures at the beach", query)

    async def test_short_messages_keep_the_previous_results(self):
        hobby = personal_record(memory_key="interest.chess", label="Hobby", value="Chess")
        context, embeddings, _ = self.recalling()
        embeddings.recall = AsyncMock(return_value=[hobby])
        context.on_learner_message("I played a long game yesterday")
        await context.messages()
        context.on_learner_message("yes, okay")
        self.assertIn("Chess", (await context.messages())[0]["content"])
        embeddings.recall.assert_awaited_once()

    async def test_a_slow_search_does_not_hold_the_reply_and_helps_the_next_one(self):
        hobby = personal_record(memory_key="interest.chess", label="Hobby", value="Chess")
        release = asyncio.Event()

        async def slow(query, *, today):
            await release.wait()
            return [hobby]

        context, _, _ = self.recalling(recall=AsyncMock(side_effect=slow), wait=0.01)
        context.on_learner_message("Tell me about the tournament last week")
        self.assertNotIn("Chess", (await context.messages())[0]["content"])
        release.set()
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        self.assertIn("Chess", (await context.messages())[0]["content"])

    async def test_a_failed_search_still_gives_core_memory(self):
        context, _, _ = self.recalling(recall=AsyncMock(side_effect=EmbeddingError("down")))
        context.on_learner_message("I want to talk about my new job")
        messages = await context.messages()
        self.assertIn("Profession", messages[0]["content"])

    async def test_lessons_leave_out_the_general_mistake_list(self):
        context, _, _ = self.recalling()
        self.assertIn("Mistakes they keep making", (await context.messages())[0]["content"])
        context.include_mistakes = False
        self.assertNotIn("Mistakes they keep making", (await context.messages())[0]["content"])


class MemoryApiTests(unittest.TestCase):
    def make_client(self):
        app = create_app()
        store = Mock(spec=MemoryRepository)
        app.state.memory_repository = store
        client = TestClient(app)
        self.addCleanup(client.close)
        return client, store

    def test_lists_personal_memory_with_filters_and_paging(self):
        client, store = self.make_client()
        store.list_personal.return_value = ([personal_record()], 3)
        response = client.get("/api/memories/personal?kind=fact&category=work&page=2&page_size=1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        body = response.json()
        self.assertEqual(
            (body["total"], body["total_pages"], body["items"][0]["memory_key"]), (3, 3, "work.profession")
        )
        store.list_personal.assert_awaited_once_with(
            kind="fact", category="work", status=None, offset=1, limit=1
        )
        self.assertEqual(client.get("/api/memories/personal?kind=secret").status_code, 422)

    def test_patch_sends_only_given_fields(self):
        client, store = self.make_client()
        store.update_personal.return_value = personal_record(value="Nurse", manually_edited=True)
        memory_id = uuid4()
        response = client.patch(
            f"/api/memories/personal/{memory_id}", json={"value": " Nurse ", "event_date": None}
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["manually_edited"])
        store.update_personal.assert_awaited_once_with(memory_id, {"value": "Nurse", "event_date": None})
        for payload in ({}, {"value": None}, {"value": ""}, {"kind": "goal"}, {"status": "deleted"}):
            with self.subTest(payload=payload):
                self.assertEqual(
                    client.patch(f"/api/memories/personal/{memory_id}", json=payload).status_code, 422
                )

    def test_missing_rows_and_storage_failures_are_safe_errors(self):
        client, store = self.make_client()
        store.delete_personal.side_effect = MemoryNotFound("This memory no longer exists.")
        response = client.delete(f"/api/memories/personal/{uuid4()}")
        self.assertEqual(
            (response.status_code, response.json()["detail"]), (404, "This memory no longer exists.")
        )
        store.list_mistakes.side_effect = MemoryStorageError("Your learning memory is unavailable right now.")
        self.assertEqual(client.get("/api/memories/mistakes").status_code, 503)

    def test_lists_and_deletes_mistake_groups(self):
        client, store = self.make_client()
        store.list_mistakes.return_value = ([mistake_record()], 1)
        response = client.get("/api/memories/mistakes?category=grammar&sort=recent")
        self.assertEqual(response.status_code, 200)
        group = response.json()["items"][0]
        self.assertEqual((group["pattern_key"], group["occurrence_count"]), ("subject_verb_agreement", 12))
        self.assertEqual(group["recent_examples"][0]["better"], "he doesn't")
        store.list_mistakes.assert_awaited_once_with(category="grammar", sort="recent", offset=0, limit=25)
        self.assertEqual(client.get("/api/memories/mistakes?sort=random").status_code, 422)
        store.delete_mistake.return_value = None
        self.assertEqual(client.delete(f"/api/memories/mistakes/{uuid4()}").status_code, 204)

    def test_unwired_memory_is_unavailable(self):
        client = TestClient(create_app())
        self.addCleanup(client.close)
        self.assertEqual(client.get("/api/memories/personal").status_code, 503)


@unittest.skipUnless(os.getenv("RUN_POSTGRES_TESTS") == "1", "Opt-in local PostgreSQL checks")
class PostgresMemoryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.connection = await engine.connect()
        self.transaction = await self.connection.begin()
        self.factory = async_sessionmaker(
            bind=self.connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        )
        self.store = MemoryRepository(self.factory)
        self.sessions = SessionRepository(self.factory)
        # A per-test slug keeps these rows apart from the learner's real memory.
        self.marker = f"t{uuid4().hex[:12]}"

    async def asyncTearDown(self):
        try:
            await self.transaction.rollback()
        finally:
            await self.connection.close()
            await engine.dispose()

    def draft(self, value="Nurse", **fields):
        return PersonalMemoryDraft.model_validate(
            {"memory_key": f"work.{self.marker}", "label": "Job", "value": value, "evidence": "I am a nurse"}
            | fields
        )

    async def personal(self):
        async with self.factory() as session:
            return await session.scalar(
                select(PersonalMemory).where(PersonalMemory.memory_key == f"work.{self.marker}")
            )

    async def pattern(self, key):
        async with self.factory() as session:
            return await session.scalar(select(MistakePattern).where(MistakePattern.pattern_key == key))

    async def test_personal_upsert_updates_confirms_and_respects_manual_edits(self):
        async with self.factory.begin() as session:
            await save_personal_memories(session, [self.draft()])
        first = await self.personal()
        self.assertEqual(
            (first.kind, first.category, first.value, first.status), ("fact", "work", "Nurse", "active")
        )
        async with self.factory.begin() as session:
            await save_personal_memories(session, [self.draft()])
        again = await self.personal()
        self.assertEqual(again.id, first.id)
        self.assertEqual(again.updated_at, first.updated_at)
        async with self.factory.begin() as session:
            await save_personal_memories(session, [self.draft(value="Head nurse")])
        changed = await self.personal()
        self.assertEqual(changed.value, "Head nurse")
        edited = await self.store.update_personal(first.id, {"value": "Midwife", "status": "completed"})
        self.assertTrue(edited["manually_edited"])
        async with self.factory.begin() as session:
            await save_personal_memories(session, [self.draft(value="Doctor")])
        self.assertEqual((await self.personal()).value, "Midwife")
        await self.store.delete_personal(first.id)
        self.assertIsNone(await self.personal())
        with self.assertRaises(MemoryNotFound):
            await self.store.delete_personal(first.id)
        with self.assertRaises(MemoryNotFound):
            await self.store.update_personal(first.id, {"value": "x"})

    async def test_mistakes_count_every_message_and_keep_the_latest_examples(self):
        before = await self.pattern("articles")
        start = before.occurrence_count if before else 0
        base = datetime.now(UTC) + timedelta(days=1)
        for index in range(MAX_RECENT_EXAMPLES + 2):
            async with self.factory.begin() as session:
                observation = MistakeObservation("articles", f"{self.marker} a apple {index}", "an apple")
                await record_mistakes(session, [observation], base + timedelta(minutes=index))
        group = await self.pattern("articles")
        self.assertEqual(group.occurrence_count, start + MAX_RECENT_EXAMPLES + 2)
        self.assertEqual(group.category, "grammar")
        self.assertEqual(len(group.recent_examples), MAX_RECENT_EXAMPLES)
        self.assertEqual(group.recent_examples[0]["said"], f"{self.marker} a apple {MAX_RECENT_EXAMPLES + 1}")
        self.assertEqual(group.last_seen_at, base + timedelta(minutes=MAX_RECENT_EXAMPLES + 1))
        groups, total = await self.store.list_mistakes(sort="recent", limit=1)
        self.assertEqual((groups[0]["pattern_key"], total >= 1), ("articles", True))

    async def test_tutor_reply_with_a_correction_card_records_the_mistake(self):
        conversation = uuid4()
        before = await self.pattern("subject_verb_agreement")
        start = before.occurrence_count if before else 0
        said = f"{self.marker} he go to work"
        await self.sessions.append_message(conversation, "user", f"Yesterday {said} early.")
        card = correction(
            item(said, "he goes to work", "subject_verb_agreement"), item("never said", "-", "articles")
        )
        await self.sessions.append_message(conversation, "assistant", "One fix below.", [card])
        group = await self.pattern("subject_verb_agreement")
        self.assertEqual(group.occurrence_count, start + 1)
        self.assertEqual(group.recent_examples[0]["said"], said)

    async def test_a_memory_failure_never_loses_the_tutor_message(self):
        conversation = uuid4()
        await self.sessions.append_message(conversation, "user", "he go to work")
        card = correction(item("he go to work", "he goes to work", "subject_verb_agreement"))
        with patch(
            "app.repositories.sessions.record_mistakes", AsyncMock(side_effect=SQLAlchemyError("boom"))
        ):
            await self.sessions.append_message(conversation, "assistant", "One fix below.", [card])
        async with self.factory() as session:
            roles = (
                await session.scalars(
                    select(Message.role)
                    .where(Message.session_id == conversation)
                    .order_by(Message.sequence_number)
                )
            ).all()
        self.assertEqual(roles, ["user", "assistant"])

    async def test_memories_are_saved_only_with_a_fresh_snapshot(self):
        conversation = uuid4()
        await self.sessions.append_message(conversation, "user", "I am a nurse")

        def snapshot(through):
            return PerformanceSnapshot(
                mistakes=[],
                scores=Scores(),
                summary="s",
                evaluated_through=through,
                created_at=datetime.now(UTC),
            )

        self.assertIsNotNone(await self.sessions.save_performance(conversation, snapshot(1), [self.draft()]))
        self.assertEqual((await self.personal()).value, "Nurse")
        stale = await self.sessions.save_performance(conversation, snapshot(1), [self.draft(value="Doctor")])
        self.assertIsNone(stale)
        self.assertEqual((await self.personal()).value, "Nurse")

    async def test_tutor_core_keeps_upcoming_events_only(self):
        today = date(2026, 10, 15)
        async with self.factory.begin() as session:
            await save_personal_memories(
                session,
                [
                    self.draft(memory_key=f"event.{self.marker}_past", event_date=date(2026, 10, 1)),
                    self.draft(memory_key=f"event.{self.marker}_soon", event_date=date(2026, 10, 20)),
                ],
            )
        personal, mistakes = await self.store.tutor_core(
            today=today,
            events_until=today + timedelta(days=7),
            core_limit=100,
            mistakes_since=datetime.now(UTC) + timedelta(days=365),
            mistake_limit=3,
        )
        keys = {memory["memory_key"] for memory in personal}
        self.assertIn(f"event.{self.marker}_soon", keys)
        self.assertNotIn(f"event.{self.marker}_past", keys)
        self.assertEqual(mistakes, [])
