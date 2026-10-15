"""Recorded-utterance capture owns its transcription task and emits transport-independent events."""

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

from support.providers import voice_providers
from support.speech import RecordingSink

from app.contracts.voice import TranscriptFinal
from app.services.voice.capture import CaptureService


def build_capture(text, *, commit=None, replied=None):
    sink = RecordingSink()
    commit = commit or AsyncMock(return_value=True)

    async def reply(capture_id):
        if replied is not None:
            replied.set()

    transcriber = SimpleNamespace(transcribe=lambda audio, content_type=None: SimpleNamespace(text=text))
    capture = CaptureService(
        session_id="capture-test",
        sink=sink,
        commit_user=commit,
        start_reply=reply,
        is_closed=lambda: False,
        providers=voice_providers(create_batch_stt=lambda: transcriber),
    )
    return capture, sink, commit


class CaptureTests(unittest.IsolatedAsyncioTestCase):
    async def test_recording_is_transcribed_committed_and_answered(self):
        replied = asyncio.Event()
        capture, sink, commit = build_capture("I enjoyed the lesson.", replied=replied)
        self.addAsyncCleanup(capture.close)
        capture_id = str(uuid4())
        await capture.start(capture_id=capture_id, mime_type="audio/wav")
        self.assertTrue(capture.busy)
        await capture.recording(capture_id=capture_id, data=b"wav")
        await asyncio.wait_for(replied.wait(), 1)
        commit.assert_awaited_once_with("I enjoyed the lesson.")
        final = next(event for event in sink.events if isinstance(event, TranscriptFinal))
        self.assertEqual((final.capture_id, final.text), (capture_id, "I enjoyed the lesson."))
        await capture.close()
        self.assertFalse(capture.busy)

    async def test_empty_transcript_asks_to_record_again_without_a_reply(self):
        capture, sink, commit = build_capture("  ")
        self.addAsyncCleanup(capture.close)
        capture_id = str(uuid4())
        await capture.start(capture_id=capture_id, mime_type="audio/wav")
        await capture.recording(capture_id=capture_id, data=b"wav")
        await asyncio.wait_for(capture.batch_task, 1)
        commit.assert_not_awaited()
        self.assertFalse(any(isinstance(event, TranscriptFinal) for event in sink.events))
        self.assertIn("didn't catch that", sink.events[-1].message)

    async def test_unmatched_recording_is_ignored(self):
        capture, sink, commit = build_capture("never used")
        self.addAsyncCleanup(capture.close)
        await capture.start(capture_id=str(uuid4()), mime_type="audio/wav")
        await capture.recording(capture_id=str(uuid4()), data=b"wav")
        self.assertIsNone(capture.batch_task)
        commit.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
