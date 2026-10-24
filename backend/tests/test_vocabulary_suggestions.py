"""Live vocabulary suggestions: word usage, embeddings, the suggester and storage."""

import asyncio
import os
import unittest
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker
from support.providers import voice_providers
from support.speech import FakeSpeech, RecordingSink

from app.contracts.llm import Completed, EmbeddingError, LlmClient, LlmJsonError, TextDelta
from app.contracts.persistence import PersistenceError
from app.contracts.vocabulary import EMBEDDING_DIMENSIONS, VocabularyError
from app.domain.vocabulary_suggestions import SuggestionState, embedding_text, uses_term
from app.lib.database import engine
from app.lib.llm.openrouter import OpenRouterLlm
from app.lib.tasks import TaskSupervisor
from app.repositories.sessions import SessionRepository
from app.repositories.vocabulary import VocabularyRepository
from app.services.vocabulary.context import ActiveVocabularyContext
from app.services.vocabulary.embeddings import VocabularyEmbeddings
from app.services.vocabulary.suggestions import VocabularySuggester, candidate_lines
from app.services.voice.conversation import ConversationBuffer
from app.services.voice.turn import VoiceTurnService

MODEL = "test/embedding"
CONVERSATION = [
    {"role": "assistant", "content": "How was your trip?"},
    {"role": "user", "content": "The flight was delayed and I was so tired."},
    {"role": "assistant", "content": "Oh no! What did you do while you waited?"},
]


def candidate(term, **overrides):
    return {
        "id": uuid4(),
        "term": term,
        "item_type": "word",
        "part_of_speech": "noun",
        "definition": f"meaning of {term}",
        "is_active": False,
        "score": 0.8,
        **overrides,
    }


def record(term="delay", **overrides):
    now = datetime.now(UTC)
    return {
        "id": uuid4(),
        "term": term,
        "item_type": "word",
        "part_of_speech": "noun",
        "definition": "when something happens later than planned",
        "example_sentence": "There was a long delay.",
        "category": "travel",
        "cefr_level": "B1",
        "synonyms": [{"term": "hold-up", "note": None}],
        "is_active": False,
        "created_at": now,
        "updated_at": now,
        **overrides,
    }


class WordUsageTests(unittest.TestCase):
    def test_inflected_and_irregular_forms_count(self):
        self.assertTrue(uses_term("Our flight was DELAYED again.", "delay", "word"))
        self.assertTrue(uses_term("She studied hard", "study", "word"))
        self.assertTrue(uses_term("We stopped for lunch", "stop", "word"))
        self.assertTrue(uses_term("I finally gave up smoking", "give up", "phrasal_verb"))
        self.assertTrue(uses_term("We made a decision", "make a decision", "collocation"))
        self.assertTrue(uses_term("I’m looking forward to it", "look forward to", "phrasal_verb"))

    def test_phrasal_verbs_may_be_split_and_placeholders_match_any_word(self):
        self.assertTrue(uses_term("Can you pick it up later?", "pick up", "phrasal_verb"))
        self.assertTrue(uses_term("Turn the music down", "turn down", "phrasal_verb"))
        self.assertFalse(uses_term("Turn the loud old music down", "turn down", "phrasal_verb"))
        self.assertTrue(uses_term("Keep an eye on the kids", "keep an eye on someone", "idiom"))

    def test_other_words_do_not_count(self):
        self.assertFalse(uses_term("The delivery was late", "delay", "word"))
        self.assertFalse(uses_term("I gave it to him", "give up", "phrasal_verb"))
        self.assertFalse(uses_term("", "delay", "word"))
        # Splitting is only for phrasal verbs.
        self.assertFalse(uses_term("Make a quick decision", "make a decision", "phrase"))


class SuggestionStateTests(unittest.TestCase):
    def state(self):
        return SuggestionState.model_validate(
            {
                "scenario": "A delayed flight",
                "items": [
                    {"id": str(uuid4()), "term": "delay", "item_type": "word", "definition": "later"},
                    {"id": str(uuid4()), "term": "exhausted", "item_type": "word", "definition": "tired"},
                ],
            }
        )

    def test_used_words_are_ticked_once_and_remembered(self):
        state = self.state()
        self.assertTrue(state.mark_used("It was delayed for hours"))
        self.assertFalse(state.mark_used("Another delay"))
        self.assertEqual([item.used for item in state.items], [True, False])
        self.assertEqual(state.used_ids, [state.items[0].id])
        self.assertNotIn("used_ids", state.client())
        self.assertTrue(state.client()["items"][0]["used"])

    def test_stored_state_round_trips_and_bad_data_counts_as_none(self):
        state = self.state()
        state.mark_used("delay")
        self.assertEqual(SuggestionState.stored(state.to_json()), state)
        self.assertIsNone(SuggestionState.stored(None))
        self.assertIsNone(SuggestionState.stored({"items": [{"term": "x"}]}))
        self.assertIsNone(SuggestionState.stored(["not", "a", "dict"]))

    def test_embedding_text_describes_the_meaning(self):
        self.assertEqual(
            embedding_text(record()),
            "delay (noun): when something happens later than planned\n"
            "Example: There was a long delay.\nSimilar: hold-up\nTopic: travel",
        )
        minimal = record(term="give up", item_type="phrasal_verb", part_of_speech=None)
        minimal.update(example_sentence=None, synonyms=[], category=None)
        self.assertEqual(
            embedding_text(minimal), "give up (phrasal verb): when something happens later than planned"
        )


class EmbeddingAdapterTests(unittest.IsolatedAsyncioTestCase):
    def llm(self, create):
        client = SimpleNamespace(embeddings=SimpleNamespace(create=create))
        return OpenRouterLlm(client)

    async def test_vectors_come_back_in_input_order(self):
        data = [
            SimpleNamespace(index=1, embedding=[0.0, 1.0]),
            SimpleNamespace(index=0, embedding=[1.0, 0.0]),
        ]
        create = AsyncMock(return_value=SimpleNamespace(data=data))
        vectors = await self.llm(create).embed(["a", "b"], model=MODEL, dimensions=2)
        self.assertEqual(vectors, [[1.0, 0.0], [0.0, 1.0]])
        create.assert_awaited_once_with(model=MODEL, input=["a", "b"], dimensions=2, encoding_format="float")
        self.assertEqual(await self.llm(create).embed([], model=MODEL, dimensions=2), [])

    async def test_failures_and_mismatched_answers_raise_embedding_error(self):
        with self.assertRaises(EmbeddingError):
            await self.llm(AsyncMock(side_effect=RuntimeError("down"))).embed(
                ["a"], model=MODEL, dimensions=2
            )
        wrong_size = AsyncMock(return_value=SimpleNamespace(data=[SimpleNamespace(index=0, embedding=[1.0])]))
        with self.assertRaises(EmbeddingError):
            await self.llm(wrong_size).embed(["a"], model=MODEL, dimensions=2)
        missing = AsyncMock(return_value=SimpleNamespace(data=[]))
        with self.assertRaises(EmbeddingError):
            await self.llm(missing).embed(["a"], model=MODEL, dimensions=2)


class EmbeddingServiceTests(unittest.IsolatedAsyncioTestCase):
    def service(self, vectors=None):
        embedder = Mock()
        embedder.embed = AsyncMock(side_effect=vectors or (lambda texts, **_: [[0.1] * 3 for _ in texts]))
        repository = Mock(spec=VocabularyRepository)
        return VocabularyEmbeddings(embedder, repository, model=MODEL, timeout=5), embedder, repository

    async def test_refresh_saves_the_vector_and_never_raises(self):
        service, embedder, repository = self.service()
        item = record()
        await service.refresh(item)
        embedder.embed.assert_awaited_once_with(
            [embedding_text(item)], model=MODEL, dimensions=EMBEDDING_DIMENSIONS, timeout=5
        )
        repository.save_embeddings.assert_awaited_once_with({item["id"]: [0.1] * 3}, MODEL)
        embedder.embed.side_effect = EmbeddingError("down")
        await service.refresh(item)
        embedder.embed.side_effect = None
        embedder.embed.return_value = [[0.2]]
        repository.save_embeddings.side_effect = VocabularyError("down")
        await service.refresh(item)

    async def test_backfill_embeds_until_nothing_is_missing(self):
        service, embedder, repository = self.service()
        first, second = [record("a"), record("b")], [record("c")]
        repository.needing_embeddings = AsyncMock(side_effect=[first, second, []])
        self.assertEqual(await service.backfill(), 3)
        self.assertEqual(embedder.embed.await_count, 2)
        repository.needing_embeddings.assert_awaited_with(MODEL, 256)

    async def test_backfill_stops_when_saved_vectors_do_not_stick(self):
        service, _, repository = self.service()
        same = [record()]
        repository.needing_embeddings = AsyncMock(return_value=same)
        self.assertEqual(await service.backfill(), 1)


class SuggesterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tasks = TaskSupervisor()
        self.addAsyncCleanup(self.tasks.close)
        self.llm = Mock(spec=LlmClient)
        self.answers = []
        self.llm.complete_json = AsyncMock(side_effect=lambda *args, **kwargs: self.answers.pop(0))
        self.embeddings = Mock(spec=VocabularyEmbeddings)
        self.embeddings.model = MODEL
        self.embeddings.query = AsyncMock(return_value=[0.5] * 3)
        self.vocabulary = Mock(spec=VocabularyRepository)
        self.found = [candidate("delay"), candidate("exhausted", is_active=True), candidate("layover")]
        self.vocabulary.closest = AsyncMock(return_value=self.found)
        self.persistence = Mock(spec=SessionRepository)
        self.sent = []
        self.regeneration = AsyncMock()
        self.suggester = VocabularySuggester(
            tasks=self.tasks,
            llm=self.llm,
            embeddings=self.embeddings,
            vocabulary=self.vocabulary,
            persistence=self.persistence,
            send=self.record_send,
            send_regeneration=self.regeneration,
            model="test/cheap",
            messages=6,
            shortlist=3,
            max_picks=2,
            timeout=5,
        )
        self.session_id = uuid4()
        self.assertIsNone(self.suggester.restore(self.session_id, None))

    async def record_send(self, suggestions):
        self.sent.append(suggestions)

    def scenario(self, changed=True):
        return {
            "scenario": " A delayed flight. ",
            "likely_reply": "I waited for hours.",
            "topic_changed": changed,
        }

    async def update(self, messages=CONVERSATION):
        self.suggester.on_reply(messages)
        await asyncio.wait_for(self.suggester.task, 2)

    async def test_picks_known_distinct_ids_in_order_up_to_the_limit(self):
        self.answers = [
            self.scenario(),
            {
                "picks": [
                    {"id": "w2", "example": " I was exhausted. "},
                    {"id": "w9", "example": "Invented."},
                    {"id": "w2", "example": "Again."},
                    {"id": "w1", "example": "There was a delay."},
                    {"id": "w3", "example": "Over the limit."},
                ]
            },
        ]
        await self.update()
        self.assertEqual([item.term for item in self.suggester.state.items], ["exhausted", "delay"])
        self.assertEqual(self.suggester.state.items[0].example, "I was exhausted.")
        self.assertEqual(self.suggester.state.scenario, "A delayed flight")
        self.embeddings.query.assert_awaited_once_with("A delayed flight\nI waited for hours.")
        self.vocabulary.closest.assert_awaited_once_with([0.5] * 3, model=MODEL, limit=3, exclude=[])
        scenario_call, picks_call = self.llm.complete_json.await_args_list
        self.assertEqual(scenario_call.kwargs["model"], "test/cheap")
        self.assertIn("Previous scenario: none", scenario_call.args[1][0]["content"])
        self.assertIn("learner: The flight was delayed", scenario_call.args[1][0]["content"])
        self.assertIn("up to 2 candidates", picks_call.args[0])
        self.assertIn(
            "w2 | exhausted | noun | meaning of exhausted (practising)", picks_call.args[1][0]["content"]
        )
        saved = self.persistence.save_vocabulary_state.await_args.args
        self.assertEqual(saved[0], self.session_id)
        self.assertEqual(SuggestionState.stored(saved[1]), self.suggester.state)
        self.assertEqual([item["term"] for item in self.sent[0]["items"]], ["exhausted", "delay"])
        self.assertEqual(self.suggester.current()[0]["term"], "exhausted")

    async def test_same_topic_keeps_the_words_without_searching(self):
        self.answers = [self.scenario(), {"picks": [{"id": "w1", "example": "A delay."}]}]
        await self.update()
        self.answers = [self.scenario(changed=False)]
        await self.update()
        self.embeddings.query.assert_awaited_once()
        self.assertEqual(len(self.sent), 1)
        self.assertIn(
            "Previous scenario: A delayed flight", self.llm.complete_json.await_args.args[1][0]["content"]
        )

    async def regenerate(self, messages=CONVERSATION):
        self.suggester.regenerate(messages)
        await asyncio.wait_for(self.suggester.task, 2)

    async def test_regenerate_uses_current_messages_and_excludes_current_and_used_words(self):
        self.answers = [self.scenario(), {"picks": [{"id": "w1", "example": "A delay."}]}]
        await self.update()
        used_id = uuid4()
        self.suggester.state.used_ids.append(used_id)
        self.vocabulary.closest.return_value = self.found[1:]
        self.answers = [self.scenario(changed=False), {"picks": [{"id": "w1", "example": "Exhausted."}]}]
        latest = [*CONVERSATION, {"role": "user", "content": "I waited in the airport lounge."}]
        await self.regenerate(latest)
        self.assertEqual([item.term for item in self.suggester.state.items], ["exhausted"])
        self.assertEqual(self.suggester.state.used_ids, [used_id])
        self.assertEqual(self.vocabulary.closest.await_args.kwargs["exclude"], [used_id, self.found[0]["id"]])
        self.assertIn(
            "learner: I waited in the airport lounge.",
            self.llm.complete_json.await_args.args[1][0]["content"],
        )
        self.assertEqual(
            [call.args[0] for call in self.regeneration.await_args_list], ["running", "completed"]
        )
        self.assertEqual(
            SuggestionState.stored(self.persistence.save_vocabulary_state.await_args.args[1]),
            self.suggester.state,
        )

    async def test_regenerate_with_no_alternatives_keeps_current_words_and_reports_empty(self):
        self.answers = [self.scenario(), {"picks": [{"id": "w1", "example": "A delay."}]}]
        await self.update()
        before = self.suggester.state
        self.vocabulary.closest.return_value = []
        self.answers = [self.scenario(changed=False)]
        await self.regenerate()
        self.assertIs(self.suggester.state, before)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.regeneration.await_args.args[0], "empty")

    async def test_manual_provider_and_save_failures_preserve_words_and_report_safe_error(self):
        self.answers = [self.scenario(), {"picks": [{"id": "w1", "example": "A delay."}]}]
        await self.update()
        before = self.suggester.state
        self.llm.complete_json.side_effect = LlmJsonError("private provider error")
        await self.regenerate()
        self.assertEqual(self.regeneration.await_args.args[0], "error")
        self.assertNotIn("private", self.regeneration.await_args.args[1])
        self.assertIs(self.suggester.state, before)
        self.llm.complete_json.side_effect = lambda *args, **kwargs: self.answers.pop(0)
        self.answers = [self.scenario(changed=False), {"picks": [{"id": "w2", "example": "Exhausted."}]}]
        self.persistence.save_vocabulary_state.side_effect = PersistenceError("private database error")
        await self.regenerate()
        self.assertEqual(self.regeneration.await_args.args[0], "error")
        self.assertIs(self.suggester.state, before)
        self.assertEqual(len(self.sent), 1)

    async def test_manual_refresh_is_not_cancelled_by_a_reply_or_duplicate_request(self):
        started, release = asyncio.Event(), asyncio.Event()

        async def slow(*args, **kwargs):
            started.set()
            await release.wait()
            return self.answers.pop(0)

        self.answers = [self.scenario(), {"picks": [{"id": "w1", "example": "A delay."}]}]
        self.llm.complete_json.side_effect = slow
        self.suggester.regenerate(CONVERSATION)
        task = self.suggester.task
        await started.wait()
        self.suggester.on_reply(CONVERSATION)
        self.suggester.regenerate(CONVERSATION)
        self.assertIs(self.suggester.task, task)
        release.set()
        await asyncio.wait_for(task, 2)
        self.assertEqual(self.regeneration.await_args.args[0], "completed")

    async def test_regenerate_without_learner_messages_does_not_call_provider(self):
        await self.regenerate([])
        self.llm.complete_json.assert_not_awaited()
        self.assertEqual(self.regeneration.await_args.args[0], "empty")

    async def test_nothing_to_suggest_from_and_empty_answers_keep_the_words(self):
        await self.update([{"role": "assistant", "content": "Hello! How are you?"}])
        self.llm.complete_json.assert_not_awaited()
        self.answers = [self.scenario(), {"picks": [{"id": "w7", "example": "x"}]}]
        await self.update()
        self.vocabulary.closest.return_value = []
        self.answers = [self.scenario()]
        await self.update()
        self.answers = [{"scenario": "  ", "likely_reply": "", "topic_changed": True}]
        await self.update()
        self.assertEqual(self.suggester.state.items, [])
        self.assertEqual(self.sent, [])
        self.persistence.save_vocabulary_state.assert_not_awaited()

    async def test_failures_keep_the_current_words(self):
        self.answers = [self.scenario(), {"picks": [{"id": "w1", "example": "A delay."}]}]
        await self.update()
        before = self.suggester.state
        for failure in (
            ("llm", LlmJsonError("down")),
            ("embed", EmbeddingError("down")),
            ("search", VocabularyError("down")),
            ("llm", RuntimeError("bug")),
        ):
            self.answers = [self.scenario()]
            if failure[0] == "llm":
                self.llm.complete_json.side_effect = failure[1]
            elif failure[0] == "embed":
                self.embeddings.query.side_effect = failure[1]
            else:
                self.vocabulary.closest.side_effect = failure[1]
            await self.update()
            self.llm.complete_json.side_effect = lambda *args, **kwargs: self.answers.pop(0)
            self.embeddings.query.side_effect = None
            self.vocabulary.closest.side_effect = None
            self.assertIs(self.suggester.state, before)
        self.assertEqual(len(self.sent), 1)

    async def test_a_new_reply_cancels_an_update_still_running(self):
        started = asyncio.Event()

        async def slow(*args, **kwargs):
            started.set()
            await asyncio.sleep(10)

        self.llm.complete_json.side_effect = slow
        self.suggester.on_reply(CONVERSATION)
        first = self.suggester.task
        await started.wait()
        self.llm.complete_json.side_effect = lambda *args, **kwargs: self.answers.pop(0)
        self.answers = [self.scenario(), {"picks": [{"id": "w3", "example": "A layover."}]}]
        await self.update()
        self.assertTrue(first.cancelled())
        self.assertEqual([item.term for item in self.suggester.state.items], ["layover"])

    async def test_used_words_are_saved_sent_and_left_out_of_later_searches(self):
        self.answers = [self.scenario(), {"picks": [{"id": "w1", "example": "A delay."}]}]
        await self.update()
        self.suggester.on_learner_message("It was delayed twice")
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        self.assertTrue(self.sent[-1]["items"][0]["used"])
        self.assertEqual(self.suggester.current(), [])
        self.suggester.on_learner_message("Nothing new here")
        self.assertEqual(len(self.sent), 2)
        self.answers = [self.scenario(), {"picks": [{"id": "w2", "example": "Exhausted."}]}]
        await self.update()
        self.assertEqual(self.vocabulary.closest.await_args.kwargs["exclude"], [self.found[0]["id"]])

    async def test_a_failed_save_still_updates_the_panel(self):
        self.persistence.save_vocabulary_state.side_effect = PersistenceError("down")
        self.answers = [self.scenario(), {"picks": [{"id": "w1", "example": "A delay."}]}]
        await self.update()
        self.assertEqual(len(self.sent), 1)

    async def test_restore_returns_saved_suggestions_for_the_client(self):
        stored = {
            "scenario": "Work stress",
            "items": [
                {"id": str(uuid4()), "term": "deadline", "item_type": "word", "definition": "last day"}
            ],
            "used_ids": [],
        }
        restored = self.suggester.restore(uuid4(), stored)
        self.assertEqual(restored["scenario"], "Work stress")
        self.assertEqual(restored["items"][0]["term"], "deadline")
        self.assertIsNone(self.suggester.restore(uuid4(), {"broken": True}))

    def test_candidate_lines_name_the_kind_of_item(self):
        lines = candidate_lines({"w1": candidate("give up", item_type="phrasal_verb", part_of_speech=None)})
        self.assertEqual(lines, "w1 | give up | phrasal verb | meaning of give up")


class SuggestedTutorContextTests(unittest.IsolatedAsyncioTestCase):
    async def test_suggested_words_replace_the_recent_active_items(self):
        store = Mock(spec=VocabularyRepository)
        store.active_items = AsyncMock(return_value=[record("deadline")])
        suggested = [{"term": "layover", "definition": "a short stop between flights"}]
        messages = await ActiveVocabularyContext(store, suggested=lambda: suggested).messages()
        self.assertIn("suggested for their next reply", messages[0]["content"])
        self.assertIn("- layover: a short stop between flights", messages[0]["content"])
        store.active_items.assert_not_awaited()
        messages = await ActiveVocabularyContext(store, suggested=lambda: []).messages()
        self.assertIn("- deadline (similar: hold-up):", messages[0]["content"])

    async def test_a_completed_reply_reports_that_it_was_saved(self):
        class Reply:
            async def stream_chat(self, messages):
                yield TextDelta("Sounds great.")
                yield Completed("stop", None)

        history = ConversationBuffer()
        history.append("user", "Hello")
        saved = Mock(side_effect=lambda: self.assertEqual(history.snapshot()[-1]["role"], "assistant"))
        speech = FakeSpeech()
        service = VoiceTurnService(
            session_id="s",
            deps=voice_providers(create_llm=Reply, create_streaming_tts=lambda: speech),
            sink=RecordingSink(),
            conversations=history,
            request_close=AsyncMock(),
            on_reply_saved=saved,
        )
        self.addAsyncCleanup(service.drop_tts)
        await service.start("input")
        await asyncio.wait_for(service.active_turn.task, 2)
        saved.assert_called_once_with()


@unittest.skipUnless(os.getenv("RUN_POSTGRES_TESTS") == "1", "Opt-in local PostgreSQL checks")
class PostgresSuggestionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.connection = await engine.connect()
        self.transaction = await self.connection.begin()
        factory = async_sessionmaker(
            bind=self.connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        )
        self.store = VocabularyRepository(factory)
        self.sessions = SessionRepository(factory)
        self.marker = f"zz{uuid4().hex[:8]}"
        self.model = f"test/{self.marker}"

    async def asyncTearDown(self):
        try:
            await self.transaction.rollback()
        finally:
            await self.connection.close()
            await engine.dispose()

    @staticmethod
    def vector(*values):
        return [*values, *([0.0] * (EMBEDDING_DIMENSIONS - len(values)))]

    async def add(self, term, vector, **fields):
        item = await self.store.create(
            {"term": f"{self.marker} {term}", "item_type": "word", "definition": term, **fields}
        )
        await self.store.save_embeddings({item["id"]: vector}, self.model)
        return item

    async def test_closest_orders_by_meaning_and_respects_filters(self):
        near = await self.add("near", self.vector(1.0, 0.1))
        practising = await self.add("practising", self.vector(1.0, 0.3), is_active=True)
        far = await self.add("far", self.vector(0.0, 1.0))
        archived = await self.add("archived", self.vector(1.0, 0.0))
        await self.store.archive(archived["id"])
        found = await self.store.closest(self.vector(1.0, 0.0), model=self.model, limit=10)
        terms = [item["term"].removeprefix(f"{self.marker} ") for item in found]
        # The practising item ranks just above a slightly closer one.
        self.assertEqual(terms, ["practising", "near", "far"])
        self.assertAlmostEqual(found[1]["score"], 0.995, places=2)
        self.assertTrue(found[0]["is_active"])
        excluded = await self.store.closest(
            self.vector(1.0, 0.0), model=self.model, limit=10, exclude=[near["id"], practising["id"]]
        )
        self.assertEqual([item["id"] for item in excluded], [far["id"]])
        self.assertEqual(await self.store.closest(self.vector(1.0), model="other/model", limit=10), [])

    async def test_saving_vectors_is_not_an_edit_and_marks_items_done(self):
        item = await self.store.create(
            {"term": f"{self.marker} plain", "item_type": "word", "definition": "x"}
        )
        missing = await self.store.needing_embeddings(self.model, 10_000)
        self.assertIn(item["id"], {entry["id"] for entry in missing})
        await self.store.save_embeddings({item["id"]: self.vector(0.5)}, self.model)
        self.assertEqual((await self.store.get(item["id"]))["updated_at"], item["updated_at"])
        missing = await self.store.needing_embeddings(self.model, 10_000)
        self.assertNotIn(item["id"], {entry["id"] for entry in missing})
        # A different model means the vector is out of date.
        missing = await self.store.needing_embeddings("other/model", 10_000)
        self.assertIn(item["id"], {entry["id"] for entry in missing})

    async def test_session_suggestions_round_trip(self):
        session = await self.sessions.create_session()
        self.assertIsNone(await self.sessions.vocabulary_state(session["id"]))
        state = {"scenario": "Trip", "items": [], "used_ids": []}
        await self.sessions.save_vocabulary_state(session["id"], state)
        self.assertEqual(await self.sessions.vocabulary_state(session["id"]), state)
        version = await self.connection.scalar(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        )
        self.assertIsNotNone(version)
