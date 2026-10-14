import asyncio
import contextlib
import io
import json
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from app.domain.voice_events import (
    AssistantTextDelta, AudioPcm, ReplyText, SpeechPhrase,
    TurnCompleted, TurnFailed, TurnCancelled,
)
from app.domain.voice_turn import INTERRUPTED_MARKER
from app.lib.logger import AppLogger
from app.lib.tts.kokoro_fastapi import KokoroFastApiTts
from app.services.conversation_store import ConversationResumeStore, ConversationStore
from app.services.dependencies import VoiceDeps, VoiceProviderRuntime
from app.main import create_app
from app.services.llm import Completed, TextDelta, ToolCallDelta
from app.services.reply_stream import ReplyStreamService
from app.services.tts import TtsAudio, TtsClearTimeout, TtsClosed, TtsConfigError, TtsConnectionError, TtsFlushed
from app.services.voice_turn import VoiceTurnService


class LoggerTests(unittest.TestCase):
    def test_info_events_are_visible_once_without_root_handlers(self):
        logger = AppLogger('voice-regression-test')
        output = io.StringIO()
        with contextlib.redirect_stderr(output):
            logger.configure()
            logger.configure()
            logger.event('tts.first_pcm', first_pcm_ms=12.5)
        lines = output.getvalue().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0])['first_pcm_ms'], 12.5)
        for handler in list(logger._logger.handlers):
            logger._logger.removeHandler(handler)
            handler.close()


class ReplyStreamTests(unittest.IsolatedAsyncioTestCase):
    async def test_continuously_ready_tokens_do_not_starve_flush_deadline(self):
        class FastLlm:
            async def stream_chat(self, messages):
                for _ in range(20):
                    yield TextDelta('another word ')
                yield Completed('stop', None)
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
        first = 'This is a sufficiently long unfinished phrase with several complete words par'
        last = 'tly finished.'
        class PausingLlm:
            async def stream_chat(self, messages):
                try:
                    yield TextDelta(first)
                    await release.wait()
                    yield TextDelta(last)
                    yield Completed('stop', None)
                finally:
                    finished.set()
        stream = ReplyStreamService(flush_wait_ms=10).stream_reply(PausingLlm(), [])
        self.addAsyncCleanup(stream.aclose)
        self.assertIsInstance(await anext(stream), ReplyText)
        phrase = await asyncio.wait_for(anext(stream), 0.3)
        self.assertIsInstance(phrase, SpeechPhrase)
        self.assertFalse(finished.is_set())
        self.assertTrue(phrase.text.endswith('words '))
        release.set()
        remaining = [event async for event in stream]
        speech = phrase.text + ''.join(event.text for event in remaining if isinstance(event, SpeechPhrase))
        self.assertEqual(speech, first + last)
        self.assertTrue(finished.is_set())

    async def test_cancelling_a_pending_read_closes_provider(self):
        waiting, finished = asyncio.Event(), asyncio.Event()
        class BlockedLlm:
            async def stream_chat(self, messages):
                try:
                    yield TextDelta('Short fragment')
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
        tts = KokoroFastApiTts(base_url='http://unused/v1', model='kokoro', voice='af_heart', speed=1)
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
            with self.assertRaisesRegex(TtsConnectionError, 'retired'):
                await tts.connect()
            await asyncio.wait_for(tts.close(), 0.3)
            self.assertFalse(cleaned.is_set())
        finally:
            release.set()
            with contextlib.suppress(asyncio.CancelledError):
                await worker
        self.assertTrue(cleaned.is_set())

    async def test_failed_connect_closes_owned_http_client(self):
        client = httpx.AsyncClient(transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={'voices': ['af_bella']})))
        with patch('app.lib.tts.kokoro_fastapi.httpx.AsyncClient', return_value=client):
            tts = KokoroFastApiTts(base_url='http://kokoro/v1', model='kokoro', voice='af_heart', speed=1)
            with self.assertRaises(TtsConfigError):
                await tts.synthesize('Hello.')
        self.assertTrue(client.is_closed)


class RecordingSink:
    def __init__(self):
        self.events = []
        self.cancelled = set()
        self.first_audio = asyncio.Event()

    async def dispatch(self, event):
        if isinstance(event, (AudioPcm, AssistantTextDelta)) and event.turn_id in self.cancelled:
            return
        self.events.append(event)
        if isinstance(event, AudioPcm):
            self.first_audio.set()

    def cancel_turn(self, turn_id):
        self.cancelled.add(turn_id)

    def forget_turn(self, turn_id):
        pass


class FakeSpeech:
    sample_rate = 24000

    def __init__(self, *, acknowledge=True):
        self.queue = asyncio.Queue()
        self.text = ''
        self.phrases = []
        self.flush_id = 0
        self.acknowledge = acknowledge
        self.closed = False

    async def connect(self):
        pass

    async def send_text(self, text):
        self.text += text

    async def flush(self, *, final):
        flush_id = self.flush_id
        self.flush_id += 1
        if self.text:
            self.phrases.append(self.text)
            self.text = ''
            await self.queue.put(TtsAudio(b'\x00\x00' * 120))
        if self.acknowledge:
            await self.queue.put(TtsFlushed(flush_id))
        return flush_id

    async def events(self):
        while True:
            event = await self.queue.get()
            yield event
            if isinstance(event, TtsClosed):
                return

    async def clear(self, timeout=None):
        self.text = ''
        while not self.queue.empty():
            self.queue.get_nowait()

    async def close(self):
        self.closed = True
        await self.queue.put(TtsClosed('closed'))


class TurnServiceTests(unittest.IsolatedAsyncioTestCase):
    def make_service(self, llm, *, speech=None):
        sink, history = RecordingSink(), ConversationStore()
        history.append('user', 'Tell me about your day.')
        speech = speech or FakeSpeech()
        async def close_socket():
            pass
        service = VoiceTurnService(
            session_id='test-session',
            deps=VoiceDeps(create_llm=lambda: llm, create_streaming_tts=lambda: speech),
            sink=sink, conversations=history, is_listening=lambda: False,
            request_close=close_socket,
        )
        self.addAsyncCleanup(service.drop_tts)
        return service, sink, history, speech

    async def test_service_streams_speech_before_llm_completion_and_commits_once(self):
        release = asyncio.Event()
        class Reply:
            async def stream_chat(self, messages):
                yield TextDelta('First complete sentence. ')
                await release.wait()
                yield TextDelta('The second sentence.')
                yield Completed('stop', None)
        service, sink, history, speech = self.make_service(Reply())
        await service.start('input-1')
        task = service.active_turn.task
        try:
            await asyncio.wait_for(sink.first_audio.wait(), 0.3)
            self.assertFalse(task.done())
            self.assertEqual(len(history.snapshot()), 1)
        finally:
            release.set()
        await asyncio.wait_for(task, 0.3)
        self.assertEqual(history.snapshot()[-1]['content'], 'First complete sentence. The second sentence.')
        self.assertEqual(sum(isinstance(e, TurnCompleted) for e in sink.events), 1)
        self.assertEqual(''.join(speech.phrases), history.snapshot()[-1]['content'])

    async def test_cancellation_closes_llm_and_keeps_only_interrupted_history(self):
        finished = asyncio.Event()
        class Reply:
            async def stream_chat(self, messages):
                try:
                    yield TextDelta('First complete sentence. ')
                    await asyncio.Event().wait()
                finally:
                    finished.set()
        service, sink, history, _ = self.make_service(Reply())
        await service.start()
        await asyncio.wait_for(sink.first_audio.wait(), 0.3)
        await asyncio.wait_for(service.cancel('learner_speaking'), 0.3)
        self.assertTrue(finished.is_set())
        self.assertEqual(history.snapshot()[-1]['content'], INTERRUPTED_MARKER)
        self.assertFalse(any(isinstance(e, TurnCompleted) for e in sink.events))
        self.assertTrue(any(isinstance(e, TurnCancelled) for e in sink.events))

    async def test_missing_flush_ack_reports_error_instead_of_committing_reply(self):
        class Reply:
            async def stream_chat(self, messages):
                yield TextDelta('A complete reply.')
                yield Completed('stop', None)
        service, sink, history, _ = self.make_service(Reply(), speech=FakeSpeech(acknowledge=False))
        with patch('app.services.voice_turn.settings.VOICE_TTS_FLUSH_TIMEOUT_SECONDS', 0.02):
            await service.start()
            await asyncio.wait_for(service.active_turn.task, 0.3)
        self.assertTrue(any(isinstance(e, TurnFailed) and e.stage == 'tts' for e in sink.events))
        self.assertFalse(any(isinstance(e, TurnCompleted) for e in sink.events))
        self.assertNotEqual(history.snapshot()[-1]['content'], 'A complete reply.')

    async def test_tool_arguments_are_not_spoken(self):
        class Reply:
            async def stream_chat(self, messages):
                yield TextDelta('I can help you.')
                yield ToolCallDelta(index=0, name='example', arguments='{"secret": "tool argument"}')
                yield Completed('tool_calls', None)
        service, _, _, speech = self.make_service(Reply())
        await service.start()
        await asyncio.wait_for(service.active_turn.task, 0.3)
        self.assertEqual(''.join(speech.phrases), 'I can help you.')


class ResumeStoreTests(unittest.TestCase):
    def test_cleanup_refresh_cannot_resurrect_consumed_token(self):
        store = ConversationResumeStore()
        store.store('one-time-token', [{'role': 'user', 'content': 'Hello'}])
        self.assertIsNotNone(store.claim('one-time-token'))
        store.refresh('one-time-token', [{'role': 'assistant', 'content': 'Goodbye'}])
        self.assertIsNone(store.claim('one-time-token'))


class ProviderLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_startup_readiness_failure_closes_shared_client(self):
        client = httpx.AsyncClient(transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={'voices': []})))
        runtime = VoiceProviderRuntime()
        with (patch('app.services.dependencies.settings.validate_voice_config'),
              patch('app.services.dependencies.settings.STT_PROVIDER', 'deepgram'),
              patch('app.services.dependencies.httpx.AsyncClient', return_value=client)):
            with self.assertRaises(TtsConfigError):
                await runtime.start()
        self.assertTrue(client.is_closed)
        self.assertIsNone(runtime._tts_http)

    async def test_lifespan_closes_runtime_when_application_raises(self):
        runtime = VoiceProviderRuntime()
        runtime.start = AsyncMock()
        runtime.close = AsyncMock()
        with (patch('app.main.dependencies.VoiceProviderRuntime', return_value=runtime),
              patch('app.main.SettingsService.load', new_callable=AsyncMock),
              patch('app.main.app_logger.configure')):
            app = create_app()
            with self.assertRaisesRegex(RuntimeError, 'application failure'):
                async with app.router.lifespan_context(app):
                    self.assertIs(app.state.voice_deps.create_llm(), runtime._llm)
                    raise RuntimeError('application failure')
        runtime.start.assert_awaited_once()
        runtime.close.assert_awaited_once()
