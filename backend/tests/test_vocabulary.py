"""Vocabulary storage, API, definitions, and tutor context."""

import asyncio
import os
import unittest
from datetime import datetime, timezone
from uuid import uuid4
from unittest.mock import AsyncMock, Mock

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.lib.database import engine
from app.main import create_app
from app.services.conversation_store import ConversationStore
from app.services.dependencies import VoiceDeps
from app.services.llm import Completed, LlmJsonError, TextDelta
from app.services.vocabulary import (
    DuplicateVocabulary, VocabularyError, VocabularyNotFound, VocabularyStore, normalize_term,
)
from app.services.vocabulary_context import ActiveVocabularyContext, tutor_instruction
from app.services.vocabulary_definer import DefinitionError, VocabularyDefiner, draft_json_schema
from app.services.voice_turn import VoiceTurnService
from test_voice_regressions import FakeSpeech, RecordingSink


def item_record(**overrides):
    now = datetime.now(timezone.utc)
    return {"id": uuid4(), "term": "look forward to", "item_type": "phrasal_verb", "part_of_speech": None,
            "definition": "to feel happy about something that will happen", "example_sentence": None,
            "is_active": True, "created_at": now, "updated_at": now, **overrides}


class NormalizeTests(unittest.TestCase):
    def test_trims_collapses_and_lowercases(self):
        self.assertEqual(normalize_term("  Look   Forward\tTo "), "look forward to")


class VocabularyApiTests(unittest.TestCase):
    def make_client(self):
        app = create_app()
        store = Mock(spec=VocabularyStore)
        app.state.vocabulary_store = store
        client = TestClient(app)
        self.addCleanup(client.close)
        return client, store

    def test_create_strips_text_and_stores_empty_optional_text_as_null(self):
        client, store = self.make_client()
        store.create.return_value = item_record()
        response = client.post("/api/vocabulary", json={
            "term": "  look forward to ", "item_type": "phrasal_verb", "definition": " to feel happy ",
            "example_sentence": "", "part_of_speech": "", "is_active": True,
        })
        self.assertEqual(response.status_code, 201)
        store.create.assert_awaited_once_with({
            "term": "look forward to", "item_type": "phrasal_verb", "part_of_speech": None,
            "definition": "to feel happy", "example_sentence": None, "is_active": True,
        })

    def test_invalid_payloads_are_rejected_before_storage(self):
        client, store = self.make_client()
        for payload in ({"term": "", "item_type": "word", "definition": "x"},
                        {"term": "x", "item_type": "slang", "definition": "x"},
                        {"term": "x" * 121, "item_type": "word", "definition": "x"},
                        {"term": "x", "item_type": "word", "definition": " "}):
            self.assertEqual(client.post("/api/vocabulary", json=payload).status_code, 422)
        self.assertEqual(client.patch(f"/api/vocabulary/{uuid4()}", json={"definition": None}).status_code, 422)
        store.create.assert_not_awaited()
        store.update.assert_not_awaited()

    def test_list_forwards_filters_and_returns_total(self):
        client, store = self.make_client()
        store.list.return_value = {"items": [item_record()], "total": 7}
        response = client.get("/api/vocabulary?status=active&item_type=idiom&search=cake&sort=term&limit=10&offset=20")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total"], 7)
        store.list.assert_awaited_once_with(status="active", item_type="idiom", search="cake",
                                            sort="term", limit=10, offset=20)
        self.assertEqual(client.get("/api/vocabulary?status=archived").status_code, 422)

    def test_patch_sends_only_changed_fields(self):
        client, store = self.make_client()
        identity = uuid4()
        store.update.return_value = item_record(id=identity, is_active=False)
        response = client.patch(f"/api/vocabulary/{identity}", json={"is_active": False})
        self.assertEqual(response.status_code, 200)
        store.update.assert_awaited_once_with(identity, {"is_active": False})

    def test_storage_errors_map_to_http_status(self):
        client, store = self.make_client()
        store.create.side_effect = DuplicateVocabulary("This item is already in your vocabulary.")
        duplicate = client.post("/api/vocabulary", json={"term": "x", "item_type": "word", "definition": "y"})
        self.assertEqual((duplicate.status_code, duplicate.json()["detail"]),
                         (409, "This item is already in your vocabulary."))
        store.get.side_effect = VocabularyNotFound("This vocabulary item was not found.")
        self.assertEqual(client.get(f"/api/vocabulary/{uuid4()}").status_code, 404)
        store.archive.side_effect = VocabularyError("Your vocabulary is unavailable right now. Please try again.")
        self.assertEqual(client.delete(f"/api/vocabulary/{uuid4()}").status_code, 503)

    def test_archive_returns_no_content(self):
        client, store = self.make_client()
        response = client.delete(f"/api/vocabulary/{uuid4()}")
        self.assertEqual(response.status_code, 204)
        store.archive.assert_awaited_once()


class DefinerTests(unittest.IsolatedAsyncioTestCase):
    def llm(self, result=None, error=None):
        llm = Mock()
        llm.complete_json = AsyncMock(return_value=result, side_effect=error)
        return llm

    async def test_draft_is_cleaned_and_marked_recognized(self):
        definer = VocabularyDefiner(self.llm({
            "term": "deadline", "item_type": "word", "part_of_speech": "Noun",
            "definition": "the time by which you must finish something.", "example_sentence": "The deadline is Friday.",
        }))
        draft = await definer.define("  deadline ")
        self.assertEqual((draft.term, draft.part_of_speech, draft.definition, draft.recognized),
                         ("deadline", "noun", "the time by which you must finish something", True))

    async def test_unknown_input_and_failures(self):
        definer = VocabularyDefiner(self.llm({
            "term": "asdfg", "item_type": "word", "part_of_speech": "",
            "definition": "This is not a common English word or phrase", "example_sentence": "",
        }))
        draft = await definer.define("asdfg")
        self.assertFalse(draft.recognized)
        self.assertIsNone(draft.part_of_speech)
        self.assertIsNone(draft.example_sentence)
        with self.assertRaises(DefinitionError):
            await VocabularyDefiner(self.llm(error=LlmJsonError("timeout"))).define("x")
        with self.assertRaises(DefinitionError):
            await VocabularyDefiner(self.llm({"item_type": "slang"})).define("x")

    def test_schema_is_strict(self):
        schema = draft_json_schema()
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(set(schema["required"]), set(schema["properties"]))


class TutorContextTests(unittest.IsolatedAsyncioTestCase):
    async def test_active_items_become_one_system_message(self):
        store = Mock(spec=VocabularyStore)
        store.active_items = AsyncMock(return_value=[item_record(term="overwhelmed", definition="having too much to deal with")])
        messages = await ActiveVocabularyContext(store, limit=5).messages()
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["role"], "system")
        self.assertIn("- overwhelmed: having too much to deal with", messages[0]["content"])
        store.active_items.assert_awaited_once_with(5)

    async def test_no_items_or_storage_failure_adds_nothing(self):
        store = Mock(spec=VocabularyStore)
        store.active_items = AsyncMock(return_value=[])
        self.assertEqual(await ActiveVocabularyContext(store).messages(), [])
        store.active_items = AsyncMock(side_effect=VocabularyError("down"))
        self.assertEqual(await ActiveVocabularyContext(store).messages(), [])

        async def slow(limit):
            await asyncio.sleep(1)
        store.active_items = slow
        self.assertEqual(await ActiveVocabularyContext(store, timeout=0.01).messages(), [])

    def test_instruction_forbids_forcing_or_listing(self):
        text = tutor_instruction([item_record()])
        self.assertIn("Never force", text)
        self.assertIn("never mention", text)

    async def test_turn_sends_context_before_conversation(self):
        seen = []

        class Reply:
            async def stream_chat(self, messages):
                seen.append(messages)
                yield TextDelta("Sounds great.")
                yield Completed("stop", None)

        history = ConversationStore()
        history.append("user", "Hello")
        speech = FakeSpeech()
        context = [{"role": "system", "content": "practice: overwhelmed"}]
        service = VoiceTurnService(
            session_id="s", deps=VoiceDeps(create_llm=Reply, create_streaming_tts=lambda: speech),
            sink=RecordingSink(), conversations=history, is_listening=lambda: False,
            request_close=AsyncMock(), context=AsyncMock(return_value=context),
        )
        self.addAsyncCleanup(service.drop_tts)
        await service.start("input")
        await asyncio.wait_for(service.active_turn.task, 2)
        self.assertEqual(seen[0][0], context[0])
        self.assertEqual(seen[0][1], {"role": "user", "content": "Hello"})


@unittest.skipUnless(os.getenv("RUN_POSTGRES_TESTS") == "1", "Opt-in local PostgreSQL checks")
class PostgresVocabularyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.connection = await engine.connect()
        self.transaction = await self.connection.begin()
        factory = async_sessionmaker(bind=self.connection, expire_on_commit=False,
                                     join_transaction_mode="create_savepoint")
        self.store = VocabularyStore(factory)

    async def asyncTearDown(self):
        try:
            await self.transaction.rollback()
        finally:
            await self.connection.close()
            await engine.dispose()

    async def add(self, term, item_type="word", **fields):
        return await self.store.create({"term": term, "item_type": item_type,
                                        "definition": f"meaning of {term}", **fields})

    async def test_crud_filters_and_archive(self):
        idiom = await self.add("Piece of Cake", "idiom", is_active=True)
        word = await self.add("deadline", part_of_speech="noun")
        self.assertFalse(word["is_active"])
        active = await self.store.list(status="active", search="piece_of")
        self.assertEqual(active["total"], 0)  # "_" is literal, not a wildcard
        active = await self.store.list(status="active", search="  PIECE  of ")
        self.assertEqual([item["id"] for item in active["items"]], [idiom["id"]])
        self.assertEqual((await self.store.list(status="default"))["items"][0]["id"], word["id"])
        self.assertEqual((await self.store.list(item_type="idiom"))["total"], 1)
        self.assertEqual([item["term"] for item in (await self.store.list(sort="term"))["items"]],
                         ["deadline", "Piece of Cake"])

        updated = await self.store.update(word["id"], {"is_active": True, "example_sentence": "Friday."})
        self.assertTrue(updated["is_active"])
        self.assertGreaterEqual(updated["updated_at"], word["updated_at"])
        self.assertEqual({item["id"] for item in await self.store.active_items(10)}, {idiom["id"], word["id"]})

        await self.store.archive(word["id"])
        with self.assertRaises(VocabularyNotFound):
            await self.store.get(word["id"])
        with self.assertRaises(VocabularyNotFound):
            await self.store.update(word["id"], {"is_active": True})
        self.assertEqual([item["id"] for item in await self.store.active_items(10)], [idiom["id"]])
        self.assertEqual((await self.store.list())["total"], 1)

    async def test_duplicates_use_normalized_term_and_type(self):
        first = await self.add("Look forward to", "phrasal_verb")
        with self.assertRaises(DuplicateVocabulary):
            await self.add("  look   FORWARD to", "phrasal_verb")
        await self.add("look forward to", "phrase")  # a different type is a different item
        other = await self.add("give up", "phrasal_verb")
        with self.assertRaises(DuplicateVocabulary):
            await self.store.update(other["id"], {"term": "look forward to"})
        await self.store.archive(first["id"])
        await self.add("look forward to", "phrasal_verb")  # archived terms can be added again
