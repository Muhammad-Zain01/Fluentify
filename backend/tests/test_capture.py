"""Capture finalization keeps ownership of its tasks and emits transport-independent events."""

import asyncio
import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from support.providers import voice_providers
from support.speech import RecordingSink

from app.contracts.stt import SttInterim
from app.contracts.voice import TranscriptFinal, TranscriptPartial
from app.services.voice.capture import CaptureService


class CaptureTests(unittest.IsolatedAsyncioTestCase):
    async def test_finalize_timeout_commits_without_cancelling_itself(self):
        partial, replied = asyncio.Event(), asyncio.Event()
        events = asyncio.Queue()
        sink = RecordingSink()
        dispatch = sink.dispatch

        async def record(event):
            await dispatch(event)
            if isinstance(event, TranscriptPartial):
                partial.set()

        sink.dispatch = record

        class LiveTranscriber:
            connect = AsyncMock()
            close = AsyncMock()
            finalize = AsyncMock()

            async def events(self):
                while True:
                    yield await events.get()

        live = LiveTranscriber()
        commit = AsyncMock(return_value=True)

        async def reply(input_id):
            replied.set()

        capture = CaptureService(
            session_id="capture-test",
            sink=sink,
            commit_user=commit,
            start_reply=reply,
            is_closed=lambda: False,
            providers=voice_providers(create_live_stt=lambda rate: live, live_stt_available=lambda: True),
        )
        self.addAsyncCleanup(capture.close)
        await capture.start(capture_id=str(uuid4()), mode="live", mime_type=None)
        await events.put(SttInterim("I enjoyed the lesson."))
        await asyncio.wait_for(partial.wait(), 1)
        with patch("app.services.voice.capture.settings.VOICE_STT_FINALIZE_TIMEOUT_SECONDS", 0.001):
            await capture.commit()
            await asyncio.wait_for(replied.wait(), 1)
        commit.assert_awaited_once_with("I enjoyed the lesson.")
        final = next(event for event in sink.events if isinstance(event, TranscriptFinal))
        self.assertEqual(final.reason, "commit_timeout")
        await capture.close()
        self.assertFalse(capture.busy)
