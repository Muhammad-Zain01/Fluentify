"""Vocabulary storage, API, definitions, and tutor context."""

import asyncio
import json
import os
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker
from support.providers import voice_providers
from support.speech import FakeSpeech, RecordingSink

from app.contracts.llm import Completed, LlmJsonError, TextDelta
from app.contracts.vocabulary import DuplicateVocabulary, VocabularyError, VocabularyNotFound
from app.domain.vocabulary import CATEGORIES, normalize_term
from app.lib.database import engine
from app.lib.seed_files import SeedError, load_vocabulary_seed
from app.main import create_app
from app.repositories.vocabulary import VocabularyRepository
from app.services.vocabulary.context import ActiveVocabularyContext, tutor_instruction
from app.services.vocabulary.definer import DefinitionError, VocabularyDefiner, draft_json_schema
from app.services.vocabulary.embeddings import VocabularyEmbeddings
from app.services.vocabulary.service import VocabularyService
from app.services.voice.conversation import ConversationBuffer
from app.services.voice.turn import VoiceTurnService


def item_record(**overrides):
    now = datetime.now(UTC)
    return {
        "id": uuid4(),
        "term": "look forward to",
        "item_type": "phrasal_verb",
        "part_of_speech": None,
        "definition": "to feel happy about something that will happen",
        "example_sentence": None,
        "category": None,
        "cefr_level": None,
        "synonyms": [],
        "is_active": True,
        "created_at": now,
        "updated_at": now,
        **overrides,
    }


class NormalizeTests(unittest.TestCase):
    def test_trims_collapses_and_lowercases(self):
        self.assertEqual(normalize_term("  Look   Forward\tTo "), "look forward to")


class VocabularyApiTests(unittest.TestCase):
    def make_client(self):
        app = create_app()
        store = Mock(spec=VocabularyRepository)
        app.state.vocabulary_repository = store
        self.embeddings = Mock(spec=VocabularyEmbeddings)
        app.state.vocabulary_service = VocabularyService(store, self.embeddings)
        client = TestClient(app)
        self.addCleanup(client.close)
        return client, store

    def test_create_strips_text_and_stores_empty_optional_text_as_null(self):
        client, store = self.make_client()
        store.create.return_value = item_record()
        response = client.post(
            "/api/vocabulary",
            json={
                "term": "  look forward to ",
                "item_type": "phrasal_verb",
                "definition": " to feel happy ",
                "example_sentence": "",
                "part_of_speech": "",
                "is_active": True,
            },
        )
        self.assertEqual(response.status_code, 201)
        store.create.assert_awaited_once_with(
            {
                "term": "look forward to",
                "item_type": "phrasal_verb",
                "part_of_speech": None,
                "definition": "to feel happy",
                "example_sentence": None,
                "category": None,
                "cefr_level": None,
                "synonyms": [],
                "is_active": True,
            }
        )

    def test_create_and_return_category_level_and_synonyms(self):
        client, store = self.make_client()
        synonyms = [{"term": "major", "note": "common in speech"}, {"term": "substantial", "note": None}]
        store.create.return_value = item_record(
            term="significant", item_type="word", category="alternatives", cefr_level="B2", synonyms=synonyms
        )
        response = client.post(
            "/api/vocabulary",
            json={
                "term": "significant",
                "item_type": "word",
                "definition": "large or important",
                "category": "alternatives",
                "cefr_level": "B2",
                "synonyms": [
                    {"term": " major ", "note": "common in speech"},
                    {"term": "substantial", "note": ""},
                ],
            },
        )
        self.assertEqual(response.status_code, 201)
        saved = store.create.await_args.args[0]
        self.assertEqual(
            (saved["category"], saved["cefr_level"], saved["synonyms"]), ("alternatives", "B2", synonyms)
        )
        self.assertEqual(response.json()["synonyms"], synonyms)

    def test_invalid_synonyms_category_and_level_are_rejected(self):
        client, store = self.make_client()
        base = {"term": "big", "item_type": "word", "definition": "large"}
        four = [{"term": word} for word in ("huge", "large", "vast", "enormous")]
        for extra in (
            {"synonyms": four},
            {"synonyms": [{"term": "Huge"}, {"term": "huge "}]},
            {"synonyms": [{"term": "  BIG "}]},
            {"synonyms": [{"term": ""}]},
            {"synonyms": [{"term": "huge", "note": "x" * 121}]},
            {"category": "sports"},
            {"cefr_level": "D1"},
        ):
            self.assertEqual(client.post("/api/vocabulary", json={**base, **extra}).status_code, 422, extra)
        item = f"/api/vocabulary/{uuid4()}"
        self.assertEqual(client.patch(item, json={"synonyms": None}).status_code, 422)
        self.assertEqual(client.patch(item, json={"synonyms": four}).status_code, 422)
        self.assertEqual(
            client.patch(item, json={"term": "big", "synonyms": [{"term": "big"}]}).status_code, 422
        )
        store.create.assert_not_awaited()
        store.update.assert_not_awaited()

    def test_patch_can_clear_category_and_replace_synonyms(self):
        client, store = self.make_client()
        identity = uuid4()
        store.update.return_value = item_record(id=identity)
        response = client.patch(
            f"/api/vocabulary/{identity}", json={"category": None, "synonyms": [{"term": "huge"}]}
        )
        self.assertEqual(response.status_code, 200)
        store.update.assert_awaited_once_with(
            identity, {"category": None, "synonyms": [{"term": "huge", "note": None}]}
        )

    def test_invalid_payloads_are_rejected_before_storage(self):
        client, store = self.make_client()
        for payload in (
            {"term": "", "item_type": "word", "definition": "x"},
            {"term": "x", "item_type": "slang", "definition": "x"},
            {"term": "x" * 121, "item_type": "word", "definition": "x"},
            {"term": "x", "item_type": "word", "definition": " "},
        ):
            self.assertEqual(client.post("/api/vocabulary", json=payload).status_code, 422)
        self.assertEqual(
            client.patch(f"/api/vocabulary/{uuid4()}", json={"definition": None}).status_code, 422
        )
        store.create.assert_not_awaited()
        store.update.assert_not_awaited()

    def test_list_forwards_filters_and_returns_a_page(self):
        client, store = self.make_client()
        store.list.return_value = ([item_record()], 51)
        response = client.get(
            "/api/vocabulary?status=active&item_type=idiom&category=feelings&cefr_level=C1"
            "&search=%20cake%20&sort_by=term&order=asc&page=3&page_size=10"
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(
            {key: body[key] for key in ("total", "page", "page_size", "total_pages")},
            {"total": 51, "page": 3, "page_size": 10, "total_pages": 6},
        )
        self.assertEqual(len(body["items"]), 1)
        store.list.assert_awaited_once_with(
            status="active",
            item_type="idiom",
            category="feelings",
            cefr_level="C1",
            search="cake",
            sort_by="term",
            order="asc",
            limit=10,
            offset=20,
        )

    def test_list_defaults_and_rejects_bad_queries(self):
        client, store = self.make_client()
        store.list.return_value = ([], 0)
        body = client.get("/api/vocabulary").json()
        self.assertEqual(
            (body["page"], body["page_size"], body["total_pages"], body["items"]), (1, 25, 0, [])
        )
        store.list.assert_awaited_once_with(
            status="all",
            item_type=None,
            category=None,
            cefr_level=None,
            search=None,
            sort_by="created_at",
            order="desc",
            limit=25,
            offset=0,
        )
        for query in (
            "status=archived",
            "category=sports",
            "cefr_level=D1",
            "page=0",
            "page_size=101",
            "sort_by=definition",
            "order=up",
            "limit=10",
            f"search={'x' * 121}",
        ):
            self.assertEqual(client.get(f"/api/vocabulary?{query}").status_code, 422, query)

    def test_stats_are_returned_with_their_schema(self):
        client, store = self.make_client()
        store.stats.return_value = {
            "total": 3,
            "practicing": 1,
            "advanced": 1,
            "added_this_week": 2,
            "by_category": [{"category": "money", "count": 2}, {"category": None, "count": 1}],
            "by_level": [{"cefr_level": "B2", "count": 2}, {"cefr_level": None, "count": 1}],
        }
        response = client.get("/api/vocabulary/stats")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), store.stats.return_value)

    def test_bulk_validates_ids_and_reports_changes(self):
        client, store = self.make_client()
        store.bulk.return_value = 2
        ids = [str(uuid4()), str(uuid4())]
        response = client.post("/api/vocabulary/bulk", json={"action": "activate", "ids": ids})
        self.assertEqual(response.json(), {"action": "activate", "updated": 2})
        args = store.bulk.await_args.args
        self.assertEqual(([str(value) for value in args[0]], args[1]), (ids, "activate"))
        for payload in (
            {"action": "delete", "ids": ids},
            {"action": "archive", "ids": []},
            {"action": "archive", "ids": [ids[0], ids[0]]},
            {"action": "archive", "ids": ["nope"]},
            {"action": "archive", "ids": [str(uuid4()) for _ in range(101)]},
            {"action": "archive", "ids": ids, "force": True},
        ):
            self.assertEqual(client.post("/api/vocabulary/bulk", json=payload).status_code, 422, payload)
        store.bulk.assert_awaited_once()

    def test_patch_sends_only_changed_fields(self):
        client, store = self.make_client()
        identity = uuid4()
        store.update.return_value = item_record(id=identity, is_active=False)
        response = client.patch(f"/api/vocabulary/{identity}", json={"is_active": False})
        self.assertEqual(response.status_code, 200)
        store.update.assert_awaited_once_with(identity, {"is_active": False})
        # Practising a word does not change its meaning, so it is not embedded again.
        self.embeddings.refresh.assert_not_awaited()

    def test_new_and_reworded_items_are_embedded(self):
        client, store = self.make_client()
        created = item_record()
        store.create.return_value = created
        client.post(
            "/api/vocabulary",
            json={"term": "look forward to", "item_type": "phrasal_verb", "definition": "x"},
        )
        self.embeddings.refresh.assert_awaited_once_with(created)
        updated = item_record(id=created["id"], definition="to be excited about")
        store.update.return_value = updated
        client.patch(f"/api/vocabulary/{created['id']}", json={"definition": "to be excited about"})
        self.embeddings.refresh.assert_awaited_with(updated)

    def test_storage_errors_map_to_http_status(self):
        client, store = self.make_client()
        store.create.side_effect = DuplicateVocabulary("This item is already in your vocabulary.")
        duplicate = client.post("/api/vocabulary", json={"term": "x", "item_type": "word", "definition": "y"})
        self.assertEqual(
            (duplicate.status_code, duplicate.json()["detail"]),
            (409, "This item is already in your vocabulary."),
        )
        store.get.side_effect = VocabularyNotFound("This vocabulary item was not found.")
        self.assertEqual(client.get(f"/api/vocabulary/{uuid4()}").status_code, 404)
        store.archive.side_effect = VocabularyError(
            "Your vocabulary is unavailable right now. Please try again."
        )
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
        definer = VocabularyDefiner(
            self.llm(
                {
                    "term": "deadline",
                    "item_type": "word",
                    "part_of_speech": "Noun",
                    "definition": "the time by which you must finish something.",
                    "example_sentence": "The deadline is Friday.",
                    "category": "work",
                    "cefr_level": "B2",
                    "synonyms": [
                        {"term": "due date", "note": "for bills"},
                        {"term": "Deadline", "note": "itself"},
                        {"term": "due date", "note": "repeat"},
                        {"term": "", "note": "empty"},
                        {"term": "time limit", "note": ""},
                        {"term": "cut-off", "note": "x"},
                        {"term": "end", "note": "y"},
                    ],
                }
            )
        )
        draft = await definer.define("  deadline ")
        self.assertEqual(
            (draft.term, draft.part_of_speech, draft.definition, draft.recognized),
            ("deadline", "noun", "the time by which you must finish something", True),
        )
        self.assertEqual((draft.category, draft.cefr_level), ("work", "B2"))
        self.assertEqual(
            [(synonym.term, synonym.note) for synonym in draft.synonyms],
            [("due date", "for bills"), ("time limit", None), ("cut-off", "x")],
        )

    async def test_unknown_category_or_level_becomes_empty(self):
        definer = VocabularyDefiner(
            self.llm(
                {
                    "term": "deadline",
                    "item_type": "word",
                    "part_of_speech": "noun",
                    "definition": "the latest time",
                    "example_sentence": "",
                    "category": "",
                    "cefr_level": "Z9",
                    "synonyms": "none",
                }
            )
        )
        draft = await definer.define("deadline")
        self.assertEqual((draft.category, draft.cefr_level, draft.synonyms), (None, None, []))

    async def test_unknown_input_and_failures(self):
        definer = VocabularyDefiner(
            self.llm(
                {
                    "term": "asdfg",
                    "item_type": "word",
                    "part_of_speech": "",
                    "definition": "This is not a common English word or phrase",
                    "example_sentence": "",
                }
            )
        )
        draft = await definer.define("asdfg")
        self.assertFalse(draft.recognized)
        self.assertEqual((draft.category, draft.cefr_level, draft.synonyms), (None, None, []))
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
        synonym = schema["properties"]["synonyms"]["items"]
        self.assertFalse(synonym["additionalProperties"])
        self.assertEqual(set(synonym["required"]), set(synonym["properties"]))


class TutorContextTests(unittest.IsolatedAsyncioTestCase):
    async def test_active_items_become_one_system_message(self):
        store = Mock(spec=VocabularyRepository)
        store.active_items = AsyncMock(
            return_value=[item_record(term="overwhelmed", definition="having too much to deal with")]
        )
        messages = await ActiveVocabularyContext(store, limit=5).messages()
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["role"], "system")
        self.assertIn("- overwhelmed: having too much to deal with", messages[0]["content"])
        store.active_items.assert_awaited_once_with(5)

    async def test_no_items_or_storage_failure_adds_nothing(self):
        store = Mock(spec=VocabularyRepository)
        store.active_items = AsyncMock(return_value=[])
        self.assertEqual(await ActiveVocabularyContext(store).messages(), [])
        store.active_items = AsyncMock(side_effect=VocabularyError("down"))
        self.assertEqual(await ActiveVocabularyContext(store).messages(), [])

        async def slow(limit):
            await asyncio.sleep(1)

        store.active_items = slow
        self.assertEqual(await ActiveVocabularyContext(store, timeout=0.01).messages(), [])

    def test_instruction_lists_synonyms_when_present(self):
        text = tutor_instruction(
            [
                item_record(
                    term="significant",
                    definition="large or important",
                    synonyms=[{"term": "major", "note": None}, {"term": "substantial", "note": "x"}],
                )
            ]
        )
        self.assertIn("- significant (similar: major, substantial): large or important", text)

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

        history = ConversationBuffer()
        history.append("user", "Hello")
        speech = FakeSpeech()
        context = [{"role": "system", "content": "practice: overwhelmed"}]
        service = VoiceTurnService(
            session_id="s",
            deps=voice_providers(create_llm=Reply, create_streaming_tts=lambda: speech),
            sink=RecordingSink(),
            conversations=history,
            request_close=AsyncMock(),
            context=AsyncMock(return_value=context),
        )
        self.addAsyncCleanup(service.drop_tts)
        await service.start("input")
        await asyncio.wait_for(service.active_turn.task, 2)
        self.assertIn("Mira", seen[0][0]["content"])
        self.assertEqual(seen[0][1], context[0])
        self.assertEqual(seen[0][2], {"role": "user", "content": "Hello"})


class VocabularySeedTests(unittest.TestCase):
    def write(self, directory, name, content):
        Path(directory, name).write_text(
            content if isinstance(content, str) else json.dumps(content), encoding="utf-8"
        )

    def test_bundled_seed_files_are_valid_and_cover_every_category(self):
        entries = load_vocabulary_seed()
        self.assertGreaterEqual(len(entries), 600)
        self.assertEqual({entry["category"] for entry in entries}, set(CATEGORIES))
        for entry in entries:
            self.assertTrue(entry["cefr_level"] and entry["example_sentence"], entry["term"])
            self.assertFalse(entry["definition"].endswith("."), entry["term"])

    def test_items_inherit_the_file_category_unless_they_set_one(self):
        with tempfile.TemporaryDirectory() as directory:
            self.write(
                directory,
                "a.json",
                {
                    "category": "money",
                    "description": "d",
                    "items": [
                        {"term": "bargain", "item_type": "word", "definition": "cheap"},
                        {
                            "term": "afford",
                            "item_type": "word",
                            "definition": "have enough money",
                            "category": "daily_life",
                        },
                    ],
                },
            )
            entries = load_vocabulary_seed(Path(directory))
        self.assertEqual([entry["category"] for entry in entries], ["money", "daily_life"])
        self.assertEqual(entries[0]["synonyms"], [])

    def test_invalid_files_name_the_file_and_item(self):
        cases = {
            "duplicate across files": [
                {
                    "category": "money",
                    "description": "d",
                    "items": [{"term": "Bargain", "item_type": "word", "definition": "x"}],
                },
                {
                    "category": "travel",
                    "description": "d",
                    "items": [{"term": " bargain", "item_type": "word", "definition": "y"}],
                },
            ],
            "bad item": [
                {
                    "category": "money",
                    "description": "d",
                    "items": [{"term": "x", "item_type": "slang", "definition": "y"}],
                }
            ],
            "unknown field": [
                {
                    "category": "money",
                    "description": "d",
                    "items": [{"term": "x", "item_type": "word", "definition": "y", "level": "B2"}],
                }
            ],
            "bad category": [
                {
                    "category": "sports",
                    "description": "d",
                    "items": [{"term": "x", "item_type": "word", "definition": "y"}],
                }
            ],
            "broken json": ["{not json"],
        }
        for label, files in cases.items():
            with self.subTest(label), tempfile.TemporaryDirectory() as directory:
                for index, content in enumerate(files):
                    self.write(directory, f"{index}.json", content)
                with self.assertRaises(SeedError) as raised:
                    load_vocabulary_seed(Path(directory))
                self.assertIn(".json", str(raised.exception))
        with tempfile.TemporaryDirectory() as directory, self.assertRaises(SeedError):
            load_vocabulary_seed(Path(directory))


@unittest.skipUnless(os.getenv("RUN_POSTGRES_TESTS") == "1", "Opt-in local PostgreSQL checks")
class PostgresVocabularyTests(unittest.IsolatedAsyncioTestCase):
    async def _setup(self):
        self.connection = await engine.connect()
        self.transaction = await self.connection.begin()
        factory = async_sessionmaker(
            bind=self.connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        )
        self.store = VocabularyRepository(factory)

    async def asyncTearDown(self):
        try:
            await self.transaction.rollback()
        finally:
            await self.connection.close()
            await engine.dispose()

    async def add(self, term, item_type="word", **fields):
        # A per-test marker keeps these rows apart from the learner's real vocabulary.
        return await self.store.create(
            {
                "term": f"{self.marker} {term}",
                "item_type": item_type,
                "definition": f"meaning of {term}",
                **fields,
            }
        )

    async def asyncSetUp(self):
        await self._setup()
        self.marker = f"zz{uuid4().hex[:8]}"

    async def listed(self, **filters):
        items, total = await self.store.list(**filters)
        return {"items": items, "total": total}

    async def mine(self, **filters):
        return await self.listed(search=self.marker, **filters)

    async def test_crud_filters_and_archive(self):
        idiom = await self.add("Piece of Cake", "idiom", is_active=True)
        word = await self.add("deadline", part_of_speech="noun")
        self.assertFalse(word["is_active"])
        self.assertEqual((await self.listed(search=f"{self.marker} piece_of"))["total"], 0)  # "_" is literal
        active = await self.listed(status="active", search=f"  {self.marker.upper()}  PIECE  of ")
        self.assertEqual([item["id"] for item in active["items"]], [idiom["id"]])
        self.assertEqual([item["id"] for item in (await self.mine(status="default"))["items"]], [word["id"]])
        self.assertEqual((await self.mine(item_type="idiom"))["total"], 1)
        self.assertEqual(
            [item["id"] for item in (await self.mine(sort_by="term", order="asc"))["items"]],
            [word["id"], idiom["id"]],
        )

        updated = await self.store.update(word["id"], {"is_active": True, "example_sentence": "Friday."})
        self.assertTrue(updated["is_active"])
        self.assertGreaterEqual(updated["updated_at"], word["updated_at"])
        active_ids = {item["id"] for item in await self.store.active_items(200)}
        self.assertTrue({idiom["id"], word["id"]} <= active_ids)

        await self.store.archive(word["id"])
        with self.assertRaises(VocabularyNotFound):
            await self.store.get(word["id"])
        with self.assertRaises(VocabularyNotFound):
            await self.store.update(word["id"], {"is_active": True})
        self.assertNotIn(word["id"], {item["id"] for item in await self.store.active_items(200)})
        self.assertEqual((await self.mine())["total"], 1)

    async def test_duplicates_use_normalized_term_and_type(self):
        first = await self.add("Look forward to", "phrasal_verb")
        with self.assertRaises(DuplicateVocabulary):
            await self.store.create(
                {
                    "term": f"  {self.marker.upper()}   look   FORWARD to",
                    "item_type": "phrasal_verb",
                    "definition": "x",
                }
            )
        await self.add("look forward to", "phrase")  # a different type is a different item
        other = await self.add("give up", "phrasal_verb")
        with self.assertRaises(DuplicateVocabulary):
            await self.store.update(other["id"], {"term": f"{self.marker} look forward to"})
        await self.store.archive(first["id"])
        await self.add("look forward to", "phrasal_verb")  # archived terms can be added again

    async def test_details_filters_and_synonym_search(self):
        synonyms = [{"term": f"{self.marker}major", "note": "common"}]
        item = await self.add("significant", category="alternatives", cefr_level="B2", synonyms=synonyms)
        self.assertEqual(
            (item["category"], item["cefr_level"], item["synonyms"]), ("alternatives", "B2", synonyms)
        )
        await self.add("hectic", category="daily_life", cefr_level="B2")
        self.assertEqual((await self.mine(category="alternatives"))["total"], 1)
        self.assertEqual((await self.mine(cefr_level="C1"))["total"], 0)
        found = await self.listed(search=f"{self.marker}MAJOR")
        self.assertEqual([entry["id"] for entry in found["items"]], [item["id"]])
        renamed = await self.store.update(item["id"], {"term": f"{self.marker}major"})
        self.assertEqual(renamed["synonyms"], [])  # an item is not its own synonym

    async def test_import_skips_stored_and_archived_terms(self):
        kept = await self.add("bargain")
        archived = await self.add("rip-off")
        await self.store.archive(archived["id"])
        entries = [
            {
                "term": f"{self.marker} {term}",
                "item_type": "word",
                "definition": term,
                "category": "money",
                "synonyms": [],
            }
            for term in ("BARGAIN", "rip-off", "refund")
        ]
        self.assertEqual(await self.store.import_missing(entries), 1)
        self.assertEqual(await self.store.import_missing(entries), 0)
        terms = sorted(entry["term"] for entry in (await self.mine())["items"])
        self.assertEqual(terms, sorted([kept["term"], f"{self.marker} refund"]))

    async def test_sorting_stats_and_bulk(self):
        b2 = await self.add("beta", cefr_level="B2", category="money")
        c1 = await self.add("alpha", cefr_level="C1", category="money", is_active=True)
        none = await self.add("gamma")
        by_level = [item["id"] for item in (await self.mine(sort_by="cefr_level", order="desc"))["items"]]
        self.assertEqual(by_level, [c1["id"], b2["id"], none["id"]])  # empty levels sort last either way
        by_level = [item["id"] for item in (await self.mine(sort_by="cefr_level", order="asc"))["items"]]
        self.assertEqual(by_level, [b2["id"], c1["id"], none["id"]])

        before = await self.store.stats()
        self.assertGreaterEqual(before["total"], 3)
        self.assertGreaterEqual(before["advanced"], 1)
        self.assertGreaterEqual(before["added_this_week"], 3)
        self.assertGreaterEqual(
            dict((row["category"], row["count"]) for row in before["by_category"])["money"], 2
        )
        levels = [row["cefr_level"] for row in before["by_level"]]
        self.assertEqual(levels, sorted(levels, key=lambda level: (level is None, level or "")))

        ids = [b2["id"], c1["id"], none["id"]]
        self.assertEqual(await self.store.bulk(ids, "activate"), 2)  # c1 was already active
        self.assertEqual((await self.mine(status="active"))["total"], 3)
        self.assertEqual(await self.store.bulk(ids, "deactivate"), 3)
        self.assertEqual(await self.store.bulk([b2["id"], uuid4()], "archive"), 1)
        self.assertEqual(await self.store.bulk([b2["id"]], "archive"), 0)  # already archived
        after = await self.store.stats()
        self.assertEqual(after["total"], before["total"] - 1)
        self.assertEqual(after["practicing"], before["practicing"] - 1)
