import asyncio
import contextlib
import io
import json
import unittest
from unittest.mock import AsyncMock, Mock, patch

import httpx
from support.providers import voice_providers
from support.speech import FakeSpeech, RecordingSink

from app.bootstrap import VoiceProviderRuntime
from app.contracts.llm import Completed, TextDelta, ToolCallDelta
from app.contracts.tts import (
    TtsClearTimeout,
    TtsConfigError,
    TtsConnectionError,
)
from app.contracts.voice import (
    AssistantTextDone,
    ReplyText,
    SpeechPhrase,
    TurnCancelled,
    TurnCompleted,
    TurnFailed,
)
from app.domain.ai_settings import AiPreferences
from app.lib.logger import AppLogger
from app.lib.tts.kokoro_fastapi import KokoroFastApiTts
from app.main import create_app
from app.services.voice.conversation import ConversationBuffer, ConversationResumeStore
from app.services.voice.reply_stream import ReplyStreamService
from app.services.voice.state import INTERRUPTED_MARKER
from app.services.voice.turn import VoiceTurnService


class LoggerTests(unittest.TestCase):
    def test_info_events_are_visible_once_without_root_handlers(self):
        logger = AppLogger("voice-regression-test")
        output = io.StringIO()
        with contextlib.redirect_stderr(output):
            logger.configure()
            logger.configure()
            logger.event("tts.first_pcm", first_pcm_ms=12.5)
        lines = output.getvalue().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0])["first_pcm_ms"], 12.5)
        for handler in list(logger._logger.handlers):
            logger._logger.removeHandler(handler)
            handler.close()


class ReplyStreamTests(unittest.IsolatedAsyncioTestCase):
    async def test_continuously_ready_tokens_do_not_starve_flush_deadline(self):
        class FastLlm:
            async def stream_chat(self, messages):
                for _ in range(20):
                    yield TextDelta("another word ")
                yield Completed("stop", None)

        texts = 0
        first_phrase_at = None
        async for event in ReplyStreamService(flush_wait_ms=5).stream_reply(FastLlm(), []):
            if isinstance(event, ReplyText):
                texts += 1
                await asyncio.sleep(0.002)
            elif isinstance(event, SpeechPhrase) and first_phrase_at is None:
                first_phrase_at = texts
        self.assertLess(first_phrase_at, 20)

    async def test_deadline_flushes_during_provider_pause_without_cancelling_read(self):
        release, finished = asyncio.Event(), asyncio.Event()
        first = "This is a sufficiently long unfinished phrase with several complete words par"
        last = "tly finished."

        class PausingLlm:
            async def stream_chat(self, messages):
                try:
                    yield TextDelta(first)
                    await release.wait()
                    yield TextDelta(last)
                    yield Completed("stop", None)
                finally:
                    finished.set()

        stream = ReplyStreamService(flush_wait_ms=10).stream_reply(PausingLlm(), [])
        self.addAsyncCleanup(stream.aclose)
        self.assertIsInstance(await anext(stream), ReplyText)
        phrase = await asyncio.wait_for(anext(stream), 0.3)
        self.assertIsInstance(phrase, SpeechPhrase)
        self.assertFalse(finished.is_set())
        self.assertTrue(phrase.text.endswith("words "))
        release.set()
        remaining = [event async for event in stream]
        speech = phrase.text + "".join(event.text for event in remaining if isinstance(event, SpeechPhrase))
        self.assertEqual(speech, first + last)
        self.assertTrue(finished.is_set())

    async def test_only_the_first_phrase_is_flushed_before_its_sentence_ends(self):
        class PausingLlm:
            async def stream_chat(self, messages):
                yield TextDelta("Great job today. Next time, try saying it with the past tense because ")
                await asyncio.sleep(0.05)
                yield TextDelta("it happened yesterday.")
                yield Completed("stop", None)

        events = [event async for event in ReplyStreamService(flush_wait_ms=5).stream_reply(PausingLlm(), [])]
        speech = [event.text for event in events if isinstance(event, SpeechPhrase)]
        self.assertEqual(
            speech,
            [
                "Great job today. ",
                "Next time, try saying it with the past tense because it happened yesterday.",
            ],
        )

    async def test_cancelling_a_pending_read_closes_provider(self):
        waiting, finished = asyncio.Event(), asyncio.Event()

        class BlockedLlm:
            async def stream_chat(self, messages):
                try:
                    yield TextDelta("Short fragment")
                    waiting.set()
                    await asyncio.Event().wait()
                finally:
                    finished.set()

        stream = ReplyStreamService(flush_wait_ms=10).stream_reply(BlockedLlm(), [])
        await anext(stream)
        read = asyncio.create_task(anext(stream))
        await asyncio.wait_for(waiting.wait(), 0.3)
        read.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await read
        await stream.aclose()
        self.assertTrue(finished.is_set())


class CancellationTests(unittest.IsolatedAsyncioTestCase):
    async def test_clear_deadline_retires_slow_worker_without_reusing_it(self):
        tts = KokoroFastApiTts(base_url="http://unused/v1", model="kokoro", voice="af_heart", speed=1)
        started, release, cleaned = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def slow_cleanup():
            try:
                started.set()
                await asyncio.Event().wait()
            finally:
                await release.wait()
                cleaned.set()

        worker = asyncio.create_task(slow_cleanup())
        tts._worker = worker
        await started.wait()
        try:
            with self.assertRaises(TtsClearTimeout):
                await asyncio.wait_for(tts.clear(timeout=0.01), 0.3)
            self.assertTrue(tts._closed)
            self.assertIsNone(tts._worker)
            with self.assertRaisesRegex(TtsConnectionError, "retired"):
                await tts.connect()
            await asyncio.wait_for(tts.close(), 0.3)
            self.assertFalse(cleaned.is_set())
        finally:
            release.set()
            with contextlib.suppress(asyncio.CancelledError):
                await worker
        self.assertTrue(cleaned.is_set())

    async def test_failed_connect_closes_owned_http_client(self):
        client = httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"voices": ["af_bella"]}))
        )
        with patch("app.lib.tts.kokoro_fastapi.httpx.AsyncClient", return_value=client):
            tts = KokoroFastApiTts(base_url="http://kokoro/v1", model="kokoro", voice="af_heart", speed=1)
            with self.assertRaises(TtsConfigError):
                await tts.synthesize("Hello.")
        self.assertTrue(client.is_closed)


class TurnServiceTests(unittest.IsolatedAsyncioTestCase):
    def make_service(self, llm, *, speech=None, on_reply_saved=None):
        sink, history = RecordingSink(), ConversationBuffer()
        history.append("user", "Tell me about your day.")
        speech = speech or FakeSpeech()

        async def close_socket():
            pass

        service = VoiceTurnService(
            session_id="test-session",
            deps=voice_providers(create_llm=lambda: llm, create_streaming_tts=lambda: speech),
            sink=sink,
            conversations=history,
            request_close=close_socket,
            on_reply_saved=on_reply_saved,
        )
        self.addAsyncCleanup(service.drop_tts)
        return service, sink, history, speech

    async def test_service_streams_speech_before_llm_completion_and_commits_once(self):
        release = asyncio.Event()

        class Reply:
            async def stream_chat(self, messages):
                yield TextDelta("First complete sentence. ")
                await release.wait()
                yield TextDelta("The second sentence.")
                yield Completed("stop", None)

        service, sink, history, speech = self.make_service(Reply())
        await service.start("input-1")
        task = service.active_turn.task
        try:
            await asyncio.wait_for(sink.first_audio.wait(), 0.3)
            self.assertFalse(task.done())
            self.assertEqual(len(history.snapshot()), 1)
        finally:
            release.set()
        await asyncio.wait_for(task, 0.3)
        self.assertEqual(history.snapshot()[-1]["content"], "First complete sentence. The second sentence.")
        self.assertEqual(sum(isinstance(e, TurnCompleted) for e in sink.events), 1)
        self.assertEqual("".join(speech.phrases), history.snapshot()[-1]["content"])

    async def test_cancellation_closes_llm_and_keeps_only_interrupted_history(self):
        finished = asyncio.Event()

        class Reply:
            async def stream_chat(self, messages):
                try:
                    yield TextDelta("First complete sentence. ")
                    await asyncio.Event().wait()
                finally:
                    finished.set()

        service, sink, history, _ = self.make_service(Reply())
        await service.start()
        await asyncio.wait_for(sink.first_audio.wait(), 0.3)
        await asyncio.wait_for(service.cancel("learner_speaking"), 0.3)
        self.assertTrue(finished.is_set())
        self.assertEqual(history.snapshot()[-1]["content"], INTERRUPTED_MARKER)
        self.assertFalse(any(isinstance(e, TurnCompleted) for e in sink.events))
        self.assertTrue(any(isinstance(e, TurnCancelled) for e in sink.events))

    async def test_stopping_a_spoken_lesson_keeps_its_saved_vocabulary_cards(self):
        prepared = asyncio.Event()

        class Reply:
            async def stream_chat(self, messages):
                yield TextDelta(
                    'Let us learn a useful expression. <json>{"type":"vocabulary",'
                    '"data":{"expression":"look into","meaning":"investigate something"}}</json>'
                    " What would you investigate?"
                )
                prepared.set()
                await asyncio.Event().wait()

        saved = Mock()
        service, _, history, _ = self.make_service(Reply(), on_reply_saved=saved)
        service.ui_cards = True
        await service.start()
        await asyncio.wait_for(prepared.wait(), 0.3)
        saved.assert_not_called()
        turn = service.active_turn

        def check_saved_parts():
            self.assertEqual(history.snapshot()[-1]["parts"][1]["type"], "vocabulary")
            self.assertTrue(turn.history_committed)

        saved.side_effect = check_saved_parts
        await asyncio.wait_for(service.cancel("client_request"), 0.3)
        saved.assert_called_once()

    async def test_stopping_audio_keeps_finished_text_in_the_next_turn_context(self):
        class Reply:
            async def stream_chat(self, messages):
                yield TextDelta("A complete explanation. What would you try next?")
                yield Completed("stop", None)

        saved = Mock()
        service, sink, history, _ = self.make_service(
            Reply(), speech=FakeSpeech(acknowledge=False), on_reply_saved=saved
        )
        await service.start()

        async def wait_for_text():
            while not any(isinstance(event, AssistantTextDone) for event in sink.events):
                await asyncio.sleep(0)

        await asyncio.wait_for(wait_for_text(), 0.3)
        await asyncio.wait_for(service.cancel("client_request"), 0.3)
        self.assertEqual(
            history.snapshot()[-1]["content"], "A complete explanation. What would you try next?"
        )
        saved.assert_called_once()
        await service.cancel("client_request")
        saved.assert_called_once()

    async def test_missing_flush_ack_reports_error_instead_of_committing_reply(self):
        class Reply:
            async def stream_chat(self, messages):
                yield TextDelta("A complete reply.")
                yield Completed("stop", None)

        service, sink, history, _ = self.make_service(Reply(), speech=FakeSpeech(acknowledge=False))
        with patch("app.services.voice.turn.settings.VOICE_TTS_FLUSH_TIMEOUT_SECONDS", 0.02):
            await service.start()
            await asyncio.wait_for(service.active_turn.task, 0.3)
        self.assertTrue(any(isinstance(e, TurnFailed) and e.stage == "tts" for e in sink.events))
        self.assertFalse(any(isinstance(e, TurnCompleted) for e in sink.events))
        self.assertNotEqual(history.snapshot()[-1]["content"], "A complete reply.")

    async def test_tool_arguments_are_not_spoken(self):
        class Reply:
            async def stream_chat(self, messages):
                yield TextDelta("I can help you.")
                yield ToolCallDelta(index=0, name="example", arguments='{"secret": "tool argument"}')
                yield Completed("tool_calls", None)

        service, _, _, speech = self.make_service(Reply())
        await service.start()
        await asyncio.wait_for(service.active_turn.task, 0.3)
        self.assertEqual("".join(speech.phrases), "I can help you.")


class ResumeStoreTests(unittest.TestCase):
    def test_cleanup_refresh_cannot_resurrect_consumed_token(self):
        store = ConversationResumeStore()
        store.store("one-time-token", [{"role": "user", "content": "Hello"}])
        self.assertIsNotNone(store.claim("one-time-token"))
        store.refresh("one-time-token", [{"role": "assistant", "content": "Goodbye"}])
        self.assertIsNone(store.claim("one-time-token"))


class ProviderLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_unready_local_speech_does_not_stop_startup(self):
        client = httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"voices": []}))
        )
        runtime = VoiceProviderRuntime()
        with (
            patch("app.bootstrap.settings.validate_voice_config"),
            patch("app.bootstrap.stt_adapters.ParakeetMlxStt", return_value=object()),
            patch("app.bootstrap.httpx.AsyncClient", return_value=client),
        ):
            await runtime.start()
            with self.assertRaises(TtsConfigError):
                await runtime.create_streaming_tts().connect()
        await runtime.close()
        self.assertTrue(client.is_closed)
        self.assertIsNone(runtime._tts_http)

    async def test_lifespan_closes_runtime_when_application_raises(self):
        runtime = VoiceProviderRuntime()
        runtime.start = AsyncMock()
        runtime.close = AsyncMock()
        with (
            patch("app.bootstrap.VoiceProviderRuntime", return_value=runtime),
            patch(
                "app.bootstrap.AiSettingsRepository.load",
                new_callable=AsyncMock,
                return_value=AiPreferences(),
            ),
            patch("app.bootstrap.SettingsService.load", new_callable=AsyncMock),
            patch("app.bootstrap.ProgressReportService.recover", new_callable=AsyncMock),
            patch("app.bootstrap.app_logger.configure"),
        ):
            app = create_app()
            with self.assertRaisesRegex(RuntimeError, "application failure"):
                async with app.router.lifespan_context(app):
                    self.assertIs(app.state.voice_providers.create_llm(), runtime._llm)
                    raise RuntimeError("application failure")
        runtime.start.assert_awaited_once()
        runtime.close.assert_awaited_once()


class ProviderOwnershipTests(unittest.IsolatedAsyncioTestCase):
    async def test_provider_factories_require_explicit_started_resources(self):
        from app.contracts.providers import ProviderConfigError

        runtime = VoiceProviderRuntime()
        with self.assertRaises(ProviderConfigError):
            runtime.create_batch_stt()
        with self.assertRaises(TtsConnectionError):
            runtime.create_streaming_tts()
        await runtime.close()

    async def test_local_models_and_http_clients_are_owned_by_each_runtime(self):
        from app import settings

        models = [object(), object()]
        clients = [
            httpx.AsyncClient(
                transport=httpx.MockTransport(
                    lambda request: httpx.Response(200, json={"voices": [settings.KOKORO_VOICE]})
                )
            )
            for _ in range(2)
        ]
        runtimes = [VoiceProviderRuntime(), VoiceProviderRuntime()]
        try:
            with (
                patch("app.bootstrap.settings.validate_voice_config"),
                patch("app.bootstrap.stt_adapters.ParakeetMlxStt", side_effect=models),
                patch("app.bootstrap.httpx.AsyncClient", side_effect=clients),
            ):
                for runtime in runtimes:
                    await runtime.start()
                self.assertIs(runtimes[0].create_batch_stt(), models[0])
                self.assertIs(runtimes[1].create_batch_stt(), models[1])
                await runtimes[0].close()
                self.assertTrue(clients[0].is_closed)
                self.assertFalse(clients[1].is_closed)
                self.assertIs(runtimes[1].create_batch_stt(), models[1])
        finally:
            for runtime in runtimes:
                await runtime.close()
