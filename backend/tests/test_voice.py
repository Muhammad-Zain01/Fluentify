import asyncio
import threading
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
from fastapi.testclient import TestClient
from support.providers import voice_providers
from support.voice import FakeBatch, make_deps, receive_until, sender, start

from app.api.dependencies import (
    get_lesson_catalog,
    get_lesson_repository,
    get_memory_embeddings,
    get_memory_repository,
    get_session_repository,
    get_vocabulary_embeddings,
    get_vocabulary_repository,
)
from app.api.voice import _origin_allowed
from app.contracts.stt import Transcription
from app.contracts.tts import TtsAudio, TtsConfigError, TtsConnectionError, TtsFlushed
from app.controllers.voice_session import VoiceSession
from app.lib import protocol
from app.lib.socket_writer import SocketWriter
from app.lib.tts.kokoro_fastapi import KokoroFastApiTts
from app.main import create_app
from app.schemas.voice_commands import speech_speed
from app.services.vocabulary.suggestions import VocabularySuggester
from app.services.voice.registry import SessionRegistry
from app.services.voice.speech import SpeechService
from app.services.voice.text_segmenter import TextSegmenter


class WriterTests(unittest.IsolatedAsyncioTestCase):
    async def test_idle_writer_survives_then_sends(self):
        sent = []
        socket = SimpleNamespace(send_json=sender(sent), send_bytes=sender(sent))
        writer = SocketWriter(socket)
        await asyncio.sleep(0.01)
        self.assertFalse(writer.closed)
        await writer.send_control({"type": "session.ready"})
        await writer.drain()
        self.assertEqual(sent, [{"type": "session.ready"}])
        await writer.close()
        self.assertTrue(writer._task.done())

    async def test_terminal_events_follow_all_audio(self):
        sent = []
        socket = SimpleNamespace(send_json=sender(sent), send_bytes=sender(sent))
        writer = SocketWriter(socket)
        await writer.send_control({"type": "audio.start", "turn_id": "a"})
        await writer.send_audio("a", b"first")
        await writer.send_audio("a", b"last")
        await writer.send_control({"type": "audio.end", "turn_id": "a"})
        await writer.drain()
        self.assertEqual(sent[1:3], [b"first", b"last"])
        self.assertEqual(sent[3]["type"], "audio.end")
        await writer.close()

    async def test_cancellation_drops_queued_audio_and_text(self):
        sent = []
        socket = SimpleNamespace(send_json=sender(sent), send_bytes=sender(sent))
        writer = SocketWriter(socket)
        await writer.send_audio("a", b"old")
        await writer.send_control({"type": "assistant.text.delta", "turn_id": "a"})
        writer.cancel_turn("a")
        await writer.send_control({"type": "turn.cancelled", "turn_id": "a"})
        await writer.drain()
        self.assertEqual(sent, [{"type": "turn.cancelled", "turn_id": "a"}])
        await writer.close()


class VadInputTests(unittest.IsolatedAsyncioTestCase):
    async def make_session(self, transcribe):
        sent, calls = [], []
        writer = SocketWriter(SimpleNamespace(send_json=sender(sent), send_bytes=sender(sent)))
        deps, client = make_deps(calls)
        deps = replace(deps, create_batch_stt=lambda: SimpleNamespace(transcribe=transcribe))

        async def close_socket():
            pass

        session = VoiceSession(
            session_id=protocol.new_id(),
            writer=writer,
            deps=deps,
            close_socket=close_socket,
            registry=SessionRegistry(),
            persistence=None,
            vocabulary=None,
            memory=None,
        )
        self.addAsyncCleanup(client.aclose)
        self.addAsyncCleanup(writer.close)
        self.addAsyncCleanup(session.on_disconnect)
        await session.handle_event({"type": "session.start", "protocol_version": 1})
        return session, writer, sent, calls

    async def submit(self, session, data):
        capture = protocol.new_id()
        await session.handle_event(
            {"type": "capture.start", "capture_id": capture, "mode": "batch", "mime_type": "audio/wav"}
        )
        await asyncio.wait_for(
            session.handle_binary(
                protocol.encode_audio_frame(
                    kind=2, stream_id=capture, sequence=0, sample_offset=0, payload=data
                )
            ),
            0.2,
        )
        return capture

    async def test_vocabulary_regenerate_command_uses_bound_conversation_without_starting_a_turn(self):
        session, writer, sent, calls = await self.make_session(lambda *args, **kwargs: None)
        initial_calls = list(calls)
        await session.handle_event({"type": "vocabulary.regenerate"})
        await writer.drain()
        notice = next(item for item in sent if item.get("type") == "vocabulary.regeneration")
        self.assertEqual(notice["status"], "error")
        session.conversations.append("user", "I am planning a trip.")
        suggestions = Mock(spec=VocabularySuggester)
        session._suggestions = suggestions
        await session.handle_event({"type": "vocabulary.regenerate"})
        suggestions.regenerate.assert_called_once_with(session.conversations.snapshot())
        self.assertFalse(any(item.get("type") == "turn.started" for item in sent))
        self.assertEqual(calls, initial_calls)

    async def test_cancel_during_stt_keeps_socket_responsive_and_only_transcribes_newest_pending(self):
        started, release = threading.Event(), threading.Event()
        recordings = []

        def transcribe(data, *, content_type):
            self.assertEqual(content_type, "audio/wav")
            recordings.append(data)
            if data == b"first":
                started.set()
                release.wait(2)
            return Transcription(text=data.decode(), segments=[])

        session, writer, sent, calls = await self.make_session(transcribe)
        try:
            await self.submit(session, b"first")
            self.assertTrue(await asyncio.to_thread(started.wait, 1))
            await asyncio.wait_for(session.handle_event({"type": "input.cancel"}), 0.2)
            await self.submit(session, b"second")
            await session.handle_event({"type": "input.cancel"})
            capture = await self.submit(session, b"third")
            task = session._capture_service.batch_task
            release.set()
            await asyncio.wait_for(task, 1)
            await asyncio.wait_for(session._turns.active_turn.task, 1)
            await writer.drain()
            self.assertEqual(recordings, [b"first", b"third"])
            transcripts = [e for e in sent if isinstance(e, dict) and e["type"] == "transcript.final"]
            self.assertEqual([e["text"] for e in transcripts], ["third"])
            self.assertEqual(transcripts[0]["capture_id"], capture)
            turn = next(e for e in sent if isinstance(e, dict) and e["type"] == "turn.started")
            self.assertEqual(turn["input_id"], capture)
            self.assertEqual(
                [m["content"] for m in session.conversations.snapshot() if m["role"] == "user"], ["third"]
            )
        finally:
            release.set()

    async def test_reset_invalidates_transcription_and_ping_refreshes_idle_timer(self):
        started, release = threading.Event(), threading.Event()

        def transcribe(data, *, content_type):
            started.set()
            release.wait(2)
            return Transcription(text="stale", segments=[])

        session, writer, sent, calls = await self.make_session(transcribe)
        try:
            await self.submit(session, b"audio")
            self.assertTrue(await asyncio.to_thread(started.wait, 1))
            task = session._capture_service.batch_task
            session._last_activity = 0
            await session.handle_event({"type": "session.ping"})
            self.assertGreater(session._last_activity, 0)
            await asyncio.wait_for(session.handle_event({"type": "session.reset"}), 0.2)
            release.set()
            await asyncio.wait_for(task, 1)
            await writer.drain()
            self.assertEqual(session.conversations.snapshot(), [])
            self.assertFalse(any(name == "tts_request" for name, _ in calls))
            self.assertFalse(any(isinstance(e, dict) and e["type"] == "transcript.final" for e in sent))
        finally:
            release.set()


class TtsTests(unittest.IsolatedAsyncioTestCase):
    async def test_early_segment_keeps_partial_word_for_next_request(self):
        calls = []
        deps, client = make_deps(calls)
        tts = deps.create_streaming_tts()
        await tts.connect()
        await tts.send_text("Hello there par")
        await tts.flush(final=False)
        await tts.send_text("t.")
        final = await tts.flush(final=True)
        async with asyncio.timeout(2):
            async for event in tts.events():
                if isinstance(event, TtsFlushed) and event.flush_id == final:
                    break
        self.assertEqual(
            [body["input"] for name, body in calls if name == "tts_request"], ["Hello there ", "part."]
        )
        await tts.close()
        await client.aclose()

    async def test_pcm_is_streamed_from_local_kokoro(self):
        calls = []
        deps, client = make_deps(calls)
        tts = deps.create_streaming_tts()
        pcm, rate = await tts.synthesize("Hello there.")
        self.assertEqual(rate, 24000)
        self.assertEqual(len(pcm), 2400)
        speech_request = next(body for name, body in calls if name == "tts_request")
        self.assertEqual(speech_request["voice"], "af_heart")
        self.assertEqual(speech_request["response_format"], "pcm")
        self.assertTrue(speech_request["stream"])
        await client.aclose()

    async def test_local_service_error_is_actionable_not_pcm(self):
        deps, client = make_deps([], status=402)
        with self.assertRaisesRegex(TtsConnectionError, "HTTP 402"):
            await deps.create_streaming_tts().synthesize("Hello.")
        await client.aclose()

    async def test_empty_terminal_flush_is_ordered_barrier(self):
        deps, client = make_deps([])
        tts = deps.create_streaming_tts()
        await tts.connect()
        await tts.send_text("Hello.")
        early = await tts.flush(final=False)
        final = await tts.flush(final=True)
        seen = []
        async with asyncio.timeout(2):
            async for event in tts.events():
                seen.append(event)
                if isinstance(event, TtsFlushed) and event.flush_id == final:
                    break
        self.assertIsInstance(seen[0], TtsAudio)
        self.assertEqual([e.flush_id for e in seen if isinstance(e, TtsFlushed)], [early, final])
        await tts.close()
        await client.aclose()

    async def test_clear_cancels_http_and_discards_old_audio(self):
        started = asyncio.Event()
        stopped = asyncio.Event()

        class SlowStream(httpx.AsyncByteStream):
            async def __aiter__(self):
                started.set()
                try:
                    await asyncio.sleep(10)
                    yield b"\x00\x00"
                finally:
                    stopped.set()

        def slow_handler(request):
            if request.method == "GET":
                return httpx.Response(200, json={"voices": ["af_heart"]})
            return httpx.Response(200, headers={"content-type": "audio/pcm"}, stream=SlowStream())

        client = httpx.AsyncClient(transport=httpx.MockTransport(slow_handler))
        tts = KokoroFastApiTts(
            base_url="http://kokoro/v1", model="kokoro", voice="af_heart", speed=1.0, client=client
        )
        await tts.connect()
        await tts.send_text("Old response.")
        await tts.flush(final=True)
        await asyncio.wait_for(started.wait(), 1)
        await tts.clear()
        self.assertTrue(stopped.is_set())
        self.assertTrue(tts._events.empty())
        await tts.close()
        await client.aclose()

    async def test_configured_voice_must_be_available_from_local_server(self):
        client = httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"voices": ["af_bella"]}))
        )
        tts = KokoroFastApiTts(
            base_url="http://kokoro/v1", model="kokoro", voice="af_heart", speed=1.0, client=client
        )
        with self.assertRaisesRegex(TtsConfigError, "af_heart.*unavailable"):
            await tts.connect()
        await client.aclose()


class TextSegmenterTests(unittest.TestCase):
    def test_sentence_streaming_preserves_partial_words_and_order(self):
        segmenter = TextSegmenter()
        self.assertEqual(
            segmenter.feed("A useful first phrase. The second is par"), ["A useful first phrase. "]
        )
        self.assertEqual(segmenter.feed("tly here."), [])
        self.assertEqual(segmenter.finish(), "The second is partly here.")

    def test_periods_in_abbreviations_and_decimals_do_not_split_phrases(self):
        segmenter = TextSegmenter()
        self.assertEqual(
            segmenter.feed("Dr. Lee measured 3.5 liters. Then we stopped. "),
            ["Dr. Lee measured 3.5 liters. ", "Then we stopped. "],
        )

    def test_early_flush_prefers_the_latest_clause_break_over_any_word(self):
        segmenter = TextSegmenter()
        segmenter.feed("When you talk about yesterday, use the past tense so it sounds nat")
        self.assertEqual(segmenter.flush_safe_prefix(minimum_chars=48), "When you talk about yesterday, ")
        self.assertEqual(segmenter.finish(), "use the past tense so it sounds nat")

    def test_overlong_sentence_splits_at_a_clause_break(self):
        segmenter = TextSegmenter(max_chars=60)
        phrases = segmenter.feed(
            "You can say it this way, which is common, and people use it every single day "
        )
        self.assertEqual(phrases, ["You can say it this way, which is common, "])


class SocketTests(unittest.TestCase):
    def make_client(self, calls, status=200):
        app = create_app()
        deps, http_client = make_deps(calls, status)
        app.state.voice_providers = deps
        app.dependency_overrides[get_session_repository] = lambda: None
        app.dependency_overrides[get_vocabulary_repository] = lambda: None
        app.dependency_overrides[get_memory_repository] = lambda: None
        app.dependency_overrides[get_vocabulary_embeddings] = lambda: None
        app.dependency_overrides[get_memory_embeddings] = lambda: None
        app.dependency_overrides[get_lesson_catalog] = lambda: None
        app.dependency_overrides[get_lesson_repository] = lambda: None
        app.state.session_registry = SessionRegistry()
        self.addCleanup(lambda: asyncio.run(http_client.aclose()))
        # No lifespan context: selected local speech models are not loaded.
        return TestClient(app)

    def test_speak_endpoint_returns_a_complete_wav_from_injected_tts(self):
        class FakeSpeech:
            async def close(self):
                pass

            async def synthesize(self, text):
                self.text = text
                return b"\x00\x00" * 8, 24000

        app = create_app()
        speech = FakeSpeech()
        app.state.speech_service = SpeechService(voice_providers(create_streaming_tts=lambda: speech))
        client = TestClient(app)
        response = client.post("/api/voice/speak", json={"text": "A test reply."})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "audio/wav")
        self.assertEqual(response.content[:4], b"RIFF")
        self.assertEqual(speech.text, "A test reply.")

    def test_transcribe_endpoint_uses_injected_batch_transcriber(self):
        app = create_app()
        app.state.speech_service = SpeechService(voice_providers(create_batch_stt=FakeBatch))
        client = TestClient(app)
        response = client.post(
            "/api/voice/transcribe",
            files={"audio": ("learner.webm", b"fake recorded audio", "audio/webm;codecs=opus")},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["text"], "I enjoyed my day.")

    def test_text_reply_streams_before_llm_finishes(self):
        calls = []
        client = self.make_client(calls)
        with client.websocket_connect("/api/voice/ws", headers={"origin": "http://127.0.0.1:5173"}) as ws:
            ready = start(ws)
            self.assertEqual(ready["type"], "session.ready")
            ws.send_json({"type": "user.text", "text": "Hello"})
            events = receive_until(ws, "turn.completed")
            audio_frames = [e for e in events if isinstance(e, protocol.AudioFrame)]
            self.assertTrue(audio_frames)
            self.assertEqual(audio_frames[0].payload[:2], b"\x01\x00")
            end_index = next(
                i for i, e in enumerate(events) if isinstance(e, dict) and e["type"] == "audio.end"
            )
            self.assertTrue(
                all(i < end_index for i, e in enumerate(events) if isinstance(e, protocol.AudioFrame))
            )
            names = [c[0] for c in calls]
            self.assertLess(names.index("tts_request"), names.index("llm_done"))

    def test_learner_speech_speed_applies_from_the_next_reply(self):
        calls = []
        client = self.make_client(calls)
        with client.websocket_connect("/api/voice/ws") as ws:
            ws.send_json(
                {"type": "session.start", "protocol_version": 1, "preferences": {"speech_speed": 0.75}}
            )
            ws.receive_json()
            ws.send_json({"type": "user.text", "text": "Hello"})
            receive_until(ws, "turn.completed")
            ws.send_json({"type": "preferences.update", "speech_speed": 1.25})
            ws.send_json({"type": "user.text", "text": "Again"})
            receive_until(ws, "turn.completed")
            ws.send_json({"type": "preferences.update", "speech_speed": 3})
            error = receive_until(ws, "session.error")[-1]
        speeds = [body["speed"] for name, body in calls if name == "tts_request"]
        self.assertEqual(speeds[0], 0.75)
        self.assertEqual(speeds[-1], 1.25)
        self.assertEqual(error["code"], "preferences")

    def test_speech_speed_accepts_only_the_learner_range(self):
        self.assertEqual(speech_speed(1), 1.0)
        self.assertEqual(speech_speed(1.5), 1.5)
        for value in (None, True, "1", 0.25, 2, float("nan")):
            self.assertIsNone(speech_speed(value), value)

    def test_batch_recording_protocol(self):
        client = self.make_client([])
        with client.websocket_connect("/api/voice/ws") as ws:
            start(ws)
            capture = protocol.new_id()
            ws.send_json(
                {
                    "type": "capture.start",
                    "capture_id": capture,
                    "mode": "batch",
                    "mime_type": "audio/webm;codecs=opus",
                }
            )
            ws.send_bytes(
                protocol.encode_audio_frame(
                    kind=2, stream_id=capture, sequence=0, sample_offset=0, payload=b"fake recorded audio"
                )
            )
            events = receive_until(ws, "turn.completed")
            transcript = next(e for e in events if isinstance(e, dict) and e["type"] == "transcript.final")
            self.assertEqual(transcript["text"], "I enjoyed my day.")

    def test_provider_failure_reaches_frontend(self):
        client = self.make_client([], status=402)
        with client.websocket_connect("/api/voice/ws") as ws:
            start(ws)
            ws.send_json({"type": "user.text", "text": "Hello"})
            events = receive_until(ws, "turn.error")
            self.assertEqual(events[-1]["stage"], "tts")
            self.assertIn("HTTP 402", events[-1]["message"])

    def test_history_resumes_from_the_app_registry(self):
        client = self.make_client([])
        with client.websocket_connect("/api/voice/ws") as ws:
            ready = start(ws)
            ws.send_json({"type": "user.text", "text": "Hello"})
            receive_until(ws, "turn.completed")
        with client.websocket_connect("/api/voice/ws") as ws:
            resumed = start(ws, ready["resume_token"])
            self.assertTrue(resumed["restored"])
            self.assertEqual(resumed["history"][0]["text"], "Hello")

    def test_handshake_error_is_sent_before_close(self):
        client = self.make_client([])
        with client.websocket_connect("/api/voice/ws") as ws:
            ws.send_json({"type": "session.start", "protocol_version": 999})
            self.assertEqual(ws.receive_json()["type"], "session.error")


class FormatTests(unittest.TestCase):
    def test_loopback_origin_and_remote_rejection(self):
        self.assertTrue(_origin_allowed("http://127.0.0.1:5173"))
        self.assertTrue(_origin_allowed("http://localhost:5173"))
        self.assertFalse(_origin_allowed("https://evil.example"))
        self.assertFalse(_origin_allowed("http://127.0.0.1:5174"))


if __name__ == "__main__":
    unittest.main()
