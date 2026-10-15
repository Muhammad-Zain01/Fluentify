"""Settings contracts, commit/cache consistency, TTS integration, and real migrations."""

import asyncio
import io
import json
import os
import unittest
import wave
from dataclasses import replace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import httpx
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker
from support.providers import voice_providers
from support.speech import FakeSpeech, RecordingSink

from app.bootstrap import VoiceProviderRuntime
from app.contracts.llm import Completed, TextDelta
from app.contracts.settings import InvalidVoice, SettingsError
from app.contracts.tts import TtsConnectionError
from app.domain.settings import LearnerPreferences
from app.lib.database import engine
from app.main import create_app
from app.repositories.settings import SettingsRepository
from app.schemas.settings import SettingsUpdate, VoicePreviewRequest
from app.services.settings import SettingsService
from app.services.voice.conversation import ConversationBuffer
from app.services.voice.turn import VoiceTurnService


class MemoryStore:
    def __init__(self):
        self.saved = LearnerPreferences()
        self.writes = []

    async def load(self):
        return self.saved

    async def patch(self, fields):
        self.writes.append(fields)
        self.saved = replace(self.saved, **fields)
        return self.saved


def fake_provider():
    provider = Mock()
    provider.available_voice_ids = AsyncMock(
        return_value=[
            "af_heart",
            "af_bella",
            "bf_emma",
            "am_adam",
            "af_v0bella",
            "zf_xiaoxiao",
            "af_heart",
        ]
    )
    provider.create_tts_for_voice.return_value = Mock(
        synthesize=AsyncMock(return_value=(b"\x00\x00" * 100, 24000)),
        close=AsyncMock(),
    )
    return provider


class SettingsSchemaTests(unittest.TestCase):
    def test_trim_name_clear_and_partial_aliases(self):
        self.assertEqual(
            SettingsUpdate(fullName="  Zain  ").model_dump(exclude_unset=True), {"full_name": "Zain"}
        )
        self.assertEqual(SettingsUpdate(fullName="").full_name, "")
        self.assertEqual(
            SettingsUpdate(dailyGoal=20).model_dump(exclude_unset=True), {"daily_goal_minutes": 20}
        )

    def test_invalid_settings_rejected(self):
        for payload in [
            {},
            {"fullName": None},
            {"fullName": "a" * 61},
            {"fullName": 123},
            {"dailyGoal": None},
            {"dailyGoal": True},
            {"dailyGoal": "20"},
            {"dailyGoal": 20.0},
            {"dailyGoal": 25},
            {"difficulty": "expert"},
            {"difficulty": None},
            {"voice": "am_adam"},
            {"voice": "af_v0bella"},
            {"voice": None},
            {"voice": "af_heart+bf_emma"},
            {"voice_id": "af_heart"},
            {"mute": True},
            {"speechSpeed": 1.25},
            {"fullName": "Zain", "extra": True},
        ]:
            with self.subTest(payload=payload), self.assertRaises(ValidationError):
                SettingsUpdate(**payload)

    def test_preview_trim_and_limits(self):
        self.assertEqual(VoicePreviewRequest(voice="af_heart", text=" Hi! ").text, "Hi!")
        for text_value in ["", "   ", "x" * 201, None, 123]:
            with self.subTest(text=text_value), self.assertRaises(ValidationError):
                VoicePreviewRequest(voice="af_heart", text=text_value)


class SettingsServiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.store, self.provider = MemoryStore(), fake_provider()
        self.service = SettingsService(self.store, self.provider, default_voice="af_heart")
        await self.service.load()

    async def test_defaults_and_immutable_cached_reads(self):
        self.assertEqual(self.service.snapshot(), LearnerPreferences(voice_id="af_heart"))
        self.store.load = AsyncMock(side_effect=AssertionError("No query per read"))
        for _ in range(10):
            self.service.snapshot()
        self.store.load.assert_not_awaited()
        with self.assertRaises(AttributeError):
            self.service.snapshot().voice_id = "bf_emma"

    async def test_partial_save_and_restart_preserve_all_values(self):
        await self.service.update({"full_name": "Zain", "daily_goal_minutes": 20, "difficulty": "advanced"})
        await self.service.update({"voice_id": "bf_emma"})
        self.assertEqual(self.service.snapshot(), LearnerPreferences("Zain", 20, "advanced", "bf_emma"))
        restarted = SettingsService(self.store, self.provider, default_voice="af_heart")
        await restarted.load()
        self.assertEqual(restarted.snapshot(), self.service.snapshot())

    async def test_voice_filters_and_unsupported_selection(self):
        voices = await self.service.voices()
        self.assertEqual([voice["id"] for voice in voices], ["af_bella", "af_heart", "bf_emma"])
        self.assertEqual(voices[-1], {"id": "bf_emma", "name": "Emma", "accent": "british"})
        with self.assertRaises(InvalidVoice):
            await self.service.update({"voice_id": "af_missing"})
        self.assertEqual(self.store.writes, [])

    async def test_settings_publish_only_after_save_finishes_and_saves_serialize(self):
        entered, finish = asyncio.Event(), asyncio.Event()
        original_patch = self.store.patch

        async def paused(fields):
            entered.set()
            await finish.wait()
            return await original_patch(fields)

        self.store.patch = paused
        first = asyncio.create_task(self.service.update({"full_name": "Zain"}))
        await entered.wait()
        second = asyncio.create_task(self.service.update({"daily_goal_minutes": 20}))
        await asyncio.sleep(0)
        self.assertEqual(self.service.snapshot().full_name, "")
        self.assertEqual(self.store.writes, [])
        finish.set()
        await asyncio.gather(first, second)
        self.assertEqual(self.service.snapshot(), LearnerPreferences("Zain", 20, "intermediate", "af_heart"))
        self.assertEqual(self.store.writes, [{"full_name": "Zain"}, {"daily_goal_minutes": 20}])

    async def test_failed_save_keeps_previous_cache(self):
        previous = self.service.snapshot()
        self.store.patch = AsyncMock(side_effect=SettingsError("Save failed"))
        with self.assertRaises(SettingsError):
            await self.service.update({"voice_id": "bf_emma"})
        self.assertIs(self.service.snapshot(), previous)

    async def test_cancelled_request_finishes_commit_and_cache_publication(self):
        entered, finish = asyncio.Event(), asyncio.Event()
        original_patch = self.store.patch

        async def paused(fields):
            entered.set()
            await finish.wait()
            return await original_patch(fields)

        self.store.patch = paused
        saving = asyncio.create_task(self.service.update({"difficulty": "advanced"}))
        await entered.wait()
        saving.cancel()
        finish.set()
        with self.assertRaises(asyncio.CancelledError):
            await saving
        self.assertEqual(self.service.snapshot().difficulty, "advanced")
        self.assertEqual(self.store.saved.difficulty, "advanced")

    async def test_preview_wav_uses_selected_voice_and_never_saves(self):
        before = self.service.snapshot()
        audio = await self.service.preview(voice="bf_emma", text="Custom sentence.")
        self.provider.create_tts_for_voice.assert_called_once_with("bf_emma")
        adapter = self.provider.create_tts_for_voice.return_value
        adapter.synthesize.assert_awaited_once_with("Custom sentence.")
        adapter.close.assert_awaited_once()
        with wave.open(io.BytesIO(audio)) as wav:
            self.assertEqual(
                (wav.getframerate(), wav.getnchannels(), wav.getsampwidth(), wav.getnframes()),
                (24000, 1, 2, 100),
            )
        self.assertIs(self.service.snapshot(), before)
        self.assertEqual(self.store.writes, [])

    async def test_preview_failures_close_adapter_and_do_not_change_preference(self):
        adapter = self.provider.create_tts_for_voice.return_value
        for failure in [TtsConnectionError("private provider details"), TimeoutError()]:
            adapter.synthesize.side_effect = failure
            with self.assertRaisesRegex(SettingsError, "could not be created"):
                await self.service.preview(voice="af_heart", text="Hi!")
        self.assertEqual(adapter.close.await_count, 2)
        self.assertEqual(self.service.snapshot().voice_id, "af_heart")

    async def test_cancelled_preview_closes_only_its_adapter(self):
        entered = asyncio.Event()
        adapter = self.provider.create_tts_for_voice.return_value

        async def synthesize(text):
            entered.set()
            await asyncio.Event().wait()

        adapter.synthesize.side_effect = synthesize
        preview = asyncio.create_task(self.service.preview(voice="af_heart", text="Hi!"))
        await entered.wait()
        preview.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await preview
        adapter.close.assert_awaited_once()

    async def test_provider_outage_does_not_block_profile_updates(self):
        self.provider.available_voice_ids.side_effect = TtsConnectionError("private details")
        with self.assertRaisesRegex(SettingsError, "voices are unavailable"):
            await self.service.voices()
        await self.service.update({"full_name": "Zain"})
        self.assertEqual(self.service.snapshot().full_name, "Zain")

    async def test_invalid_saved_voice_fails_load_instead_of_silently_replacing_it(self):
        self.store.saved = LearnerPreferences(voice_id="af_missing")
        restarted = SettingsService(self.store, self.provider, default_voice="af_heart")
        with self.assertRaises(InvalidVoice):
            await restarted.load()
        with self.assertRaises(SettingsError):
            restarted.snapshot()


class SettingsApiTests(unittest.TestCase):
    def make_client(self):
        service = Mock(spec=SettingsService)
        service.snapshot.return_value = LearnerPreferences("Zain", 20, "advanced", "af_heart")
        service.update.return_value = LearnerPreferences("Zain", 20, "advanced", "bf_emma")
        service.voices.return_value = [{"id": "bf_emma", "name": "Emma", "accent": "british"}]
        service.preview.return_value = b"RIFFpreview"
        app = create_app()
        app.state.settings_service = service
        return TestClient(app), service

    def test_get_patch_match_existing_frontend_contract(self):
        client, service = self.make_client()
        response = client.get("/api/settings")
        self.assertEqual(
            response.json(),
            {"fullName": "Zain", "dailyGoal": 20, "difficulty": "advanced", "voice": "af_heart"},
        )
        self.assertEqual(response.headers["cache-control"], "no-store")
        response = client.patch("/api/settings", json={"voice": "bf_emma"})
        self.assertEqual(response.json()["voice"], "bf_emma")
        self.assertEqual(service.update.await_args.args[0], {"voice_id": "bf_emma"})

    def test_voices_and_custom_preview_match_frontend(self):
        client, service = self.make_client()
        self.assertEqual(client.get("/api/settings/voices").json(), {"voices": service.voices.return_value})
        response = client.post("/api/settings/voice-preview", json={"voice": "bf_emma", "text": "Hello!"})
        self.assertEqual(
            (response.status_code, response.headers["content-type"], response.content),
            (200, "audio/wav", b"RIFFpreview"),
        )
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_validation_and_safe_errors(self):
        client, service = self.make_client()
        for payload in [{}, {"dailyGoal": 25}, {"difficulty": None}, {"voice": "af_v0bella"}]:
            self.assertEqual(client.patch("/api/settings", json=payload).status_code, 422)
        service.update.assert_not_awaited()
        service.update.side_effect = InvalidVoice("Voice unavailable")
        self.assertEqual(client.patch("/api/settings", json={"voice": "af_missing"}).status_code, 422)
        service.update.side_effect = SettingsError("Settings could not be saved.")
        response = client.patch("/api/settings", json={"fullName": "Zain"})
        self.assertEqual(
            (response.status_code, response.json()), (503, {"detail": "Settings could not be saved."})
        )
        service.preview.side_effect = SettingsError("Preview unavailable")
        self.assertEqual(
            client.post("/api/settings/voice-preview", json={"voice": "bf_emma", "text": "Hi"}).status_code,
            503,
        )

    def test_uninitialized_service_returns_503(self):
        client = TestClient(create_app())
        self.assertEqual(client.get("/api/settings").status_code, 503)
        self.assertEqual(client.get("/api/settings/voices").status_code, 503)


class SettingsRepositoryFailureTests(unittest.IsolatedAsyncioTestCase):
    async def test_commit_failure_cannot_publish_success(self):
        row = Mock(full_name="Zain", daily_goal_minutes=20, difficulty="advanced", voice_id="bf_emma")
        session = Mock(scalars=AsyncMock(return_value=Mock(one=Mock(return_value=row))))
        transaction = AsyncMock()
        transaction.__aenter__.return_value = session
        transaction.__aexit__.side_effect = SQLAlchemyError("private SQL and credentials")
        factory = Mock()
        factory.begin.return_value = transaction
        store = SettingsRepository(factory)
        with self.assertRaisesRegex(SettingsError, "could not be saved") as caught:
            await store.patch({"voice_id": "bf_emma"})
        self.assertNotIn("private", str(caught.exception))

    async def test_settings_load_failure_closes_runtime_and_engine(self):
        runtime = Mock(start=AsyncMock(), close=AsyncMock())
        database_engine = Mock(dispose=AsyncMock())
        with (
            patch("app.bootstrap.VoiceProviderRuntime", return_value=runtime),
            patch(
                "app.bootstrap.SettingsRepository.load",
                new_callable=AsyncMock,
                side_effect=SettingsError("Database unavailable"),
            ),
            patch("app.bootstrap.engine", database_engine),
            patch("app.bootstrap.app_logger.configure"),
        ):
            app = create_app()
            with self.assertRaisesRegex(RuntimeError, "Learner settings could not load"):
                async with app.router.lifespan_context(app):
                    self.fail("Must not start with missing settings")
        runtime.close.assert_awaited_once()
        database_engine.dispose.assert_awaited_once()


class SettingsProviderTests(unittest.IsolatedAsyncioTestCase):
    async def test_runtime_catalogue_and_preview_send_selected_voice_to_kokoro(self):
        requests = []

        def handle(request):
            if request.method == "GET":
                return httpx.Response(200, json={"voices": ["af_heart", {"id": "bf_emma"}, None, 123]})
            requests.append(json.loads(request.content))
            return httpx.Response(200, content=b"\x00\x00" * 200)

        runtime = VoiceProviderRuntime()
        runtime._tts_http = httpx.AsyncClient(transport=httpx.MockTransport(handle))
        self.addAsyncCleanup(runtime.close)
        service = SettingsService(MemoryStore(), runtime, default_voice="af_heart")
        await service.load()
        await service.preview(voice="bf_emma", text="Custom sentence.")
        self.assertEqual((requests[0]["voice"], requests[0]["input"]), ("bf_emma", "Custom sentence."))
        self.assertFalse(runtime._tts_http.is_closed)
        self.assertEqual(service.snapshot().voice_id, "af_heart")

    async def test_bad_catalogue_is_safe(self):
        for payload in [{"voices": None}, [], "invalid JSON"]:
            runtime = VoiceProviderRuntime()
            runtime._tts_http = httpx.AsyncClient(
                transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
            )
            try:
                with self.assertRaisesRegex(TtsConnectionError, "catalogue is unavailable"):
                    await runtime.available_voice_ids()
            finally:
                await runtime.close()


class SettingsTurnTests(unittest.IsolatedAsyncioTestCase):
    async def test_reply_snapshot_voice_reuse_changes_between_turns_and_speed_preserved(self):
        store, provider = MemoryStore(), fake_provider()
        settings = SettingsService(store, provider, default_voice="af_heart")
        await settings.load()
        await settings.update({"full_name": "Zain", "difficulty": "beginner"})
        ready, release = asyncio.Event(), asyncio.Event()
        seen, adapters = [], []

        class Reply:
            async def stream_chat(self, messages):
                seen.append(messages)
                yield TextDelta("First sentence. ")
                ready.set()
                await release.wait()
                yield TextDelta("Second sentence.")
                yield Completed("stop", None)

        def create(voice):
            adapter = FakeSpeech()
            adapter.set_speed = Mock()
            adapters.append((voice, adapter))
            return adapter

        read = Mock(side_effect=settings.snapshot)
        service = VoiceTurnService(
            session_id="settings-test",
            deps=voice_providers(
                create_llm=Reply,
                settings_snapshot=read,
                create_tts_for_voice=create,
            ),
            sink=RecordingSink(),
            conversations=ConversationBuffer(),
            is_listening=lambda: False,
            request_close=AsyncMock(),
            context=AsyncMock(return_value=[{"role": "system", "content": "Vocabulary context"}]),
        )
        self.addAsyncCleanup(service.drop_tts)
        service.speech_speed = 1.25
        await service.start()
        turn = service.active_turn
        await ready.wait()
        await settings.update({"voice_id": "bf_emma", "difficulty": "advanced"})
        self.assertFalse(adapters[0][1].closed)
        release.set()
        await asyncio.wait_for(turn.task, 2)
        self.assertEqual(read.call_count, 1)
        self.assertEqual(len(adapters), 1)
        self.assertEqual(adapters[0][0], "af_heart")
        self.assertIn("Zain", seen[0][1]["content"])
        self.assertIn("short sentences", seen[0][1]["content"])
        self.assertEqual(seen[0][2]["content"], "Vocabulary context")
        for _ in range(2):
            await service.start()
            await asyncio.wait_for(service.active_turn.task, 2)
        self.assertTrue(adapters[0][1].closed)
        self.assertEqual([voice for voice, _ in adapters], ["af_heart", "bf_emma"])
        self.assertIn("nuanced topics", seen[1][1]["content"])
        adapters[-1][1].set_speed.assert_called_with(1.25)


@unittest.skipUnless(os.getenv("RUN_POSTGRES_TESTS") == "1", "Opt-in isolated PostgreSQL checks")
class PostgresSettingsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.connection = await engine.connect()
        self.transaction = await self.connection.begin()
        self.schema = "settings_test_" + uuid4().hex
        await self.connection.execute(text(f'CREATE SCHEMA "{self.schema}"'))
        await self.connection.execute(text(f'SET LOCAL search_path TO "{self.schema}"'))
        scripts = ScriptDirectory.from_config(Config("alembic.ini"))
        self.revision = scripts.get_revision("e8a4c7b2d910")
        await self.migrate()
        self.factory = async_sessionmaker(
            bind=self.connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        )
        self.store = SettingsRepository(self.factory)

    async def migrate(self, downgrade=False):
        def run(connection):
            with Operations.context(MigrationContext.configure(connection)):
                (self.revision.module.downgrade if downgrade else self.revision.module.upgrade)()

        await self.connection.run_sync(run)

    async def asyncTearDown(self):
        try:
            await self.transaction.rollback()
        finally:
            await self.connection.close()
            await engine.dispose()

    async def test_defaults_upserts_restart_and_timestamps(self):
        self.assertEqual(await self.store.load(), LearnerPreferences())
        await self.store.patch({"full_name": "Zain", "daily_goal_minutes": 20})
        before = (
            await self.connection.execute(text("SELECT created_at, updated_at FROM learner_settings"))
        ).one()
        await self.store.patch({"voice_id": "bf_emma", "difficulty": "advanced"})
        after = (
            await self.connection.execute(text("SELECT created_at, updated_at FROM learner_settings"))
        ).one()
        self.assertEqual(before.created_at, after.created_at)
        self.assertGreater(after.updated_at, before.updated_at)
        restarted = SettingsService(
            SettingsRepository(self.factory), fake_provider(), default_voice="af_heart"
        )
        await restarted.load()
        self.assertEqual(restarted.snapshot(), LearnerPreferences("Zain", 20, "advanced", "bf_emma"))
        self.assertEqual(await self.connection.scalar(text("SELECT count(*) FROM learner_settings")), 1)

    async def test_database_constraints_and_migration_downgrade(self):
        await self.store.patch({"full_name": ""})
        for field, value in [
            ("id", 2),
            ("daily_goal_minutes", 25),
            ("difficulty", "expert"),
            ("voice_id", "af_v0bella"),
            ("full_name", " spaced "),
            ("full_name", "x" * 61),
            ("daily_goal_minutes", None),
        ]:
            with self.subTest(field=field, value=value), self.assertRaises(SQLAlchemyError):
                async with self.factory.begin() as session:
                    await session.execute(
                        text(f"UPDATE learner_settings SET {field} = :value"), {"value": value}
                    )
        self.assertEqual(await self.store.load(), LearnerPreferences())
        await self.migrate(downgrade=True)
        self.assertIsNone(await self.connection.scalar(text("SELECT to_regclass('learner_settings')")))
        await self.migrate()
        # SQL defaults must agree with the application's defaults.
        await self.connection.execute(text("INSERT INTO learner_settings DEFAULT VALUES"))
        self.assertEqual(await self.store.load(), LearnerPreferences())

    async def test_fifteen_minute_goal_round_trips_without_changing_other_settings(self):
        service = SettingsService(self.store, fake_provider(), default_voice="af_heart")
        await service.load()
        await service.update({"full_name": "Zain", "difficulty": "advanced", "voice_id": "bf_emma"})
        saved = await service.update({"daily_goal_minutes": 15})
        self.assertEqual(saved, LearnerPreferences("Zain", 15, "advanced", "bf_emma"))
        self.assertEqual(
            await self.connection.scalar(
                text("SELECT daily_goal_minutes FROM learner_settings WHERE id = 1")
            ),
            15,
        )
        restarted = SettingsService(
            SettingsRepository(self.factory), fake_provider(), default_voice="af_heart"
        )
        await restarted.load()
        self.assertEqual(restarted.snapshot(), saved)
