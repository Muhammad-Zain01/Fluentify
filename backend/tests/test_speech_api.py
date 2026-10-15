"""HTTP speech failures are typed, safe, and consistent across provider implementations."""

import unittest
from unittest.mock import AsyncMock, Mock, patch

from fastapi.testclient import TestClient
from support.providers import voice_providers

from app.contracts.providers import ProviderConfigError
from app.contracts.stt import SttConfigError, SttConnectionError
from app.contracts.tts import TtsConfigError, TtsConnectionError
from app.main import create_app
from app.services.voice.speech import SpeechService


class SpeechApiTests(unittest.TestCase):
    def client(self, providers):
        app = create_app()
        app.state.speech_service = SpeechService(providers)
        client = TestClient(app)
        self.addCleanup(client.close)
        return client

    def test_transcription_provider_failures_have_safe_status_and_message(self):
        for failure, expected in [
            (SttConnectionError("private provider details"), 503),
            (SttConfigError("private provider details"), 503),
            (ProviderConfigError("private provider details"), 503),
            (TimeoutError("private provider details"), 504),
            (ValueError("private recording details"), 422),
        ]:
            with self.subTest(failure=type(failure).__name__):
                transcriber = Mock(transcribe=Mock(side_effect=failure))
                client = self.client(voice_providers(create_batch_stt=lambda: transcriber))
                response = client.post("/api/voice/transcribe", files={"audio": ("test.webm", b"audio")})
                self.assertEqual(response.status_code, expected)
                self.assertNotIn("private", response.text)
                self.assertIn("detail", response.json())

    def test_speech_provider_failures_close_the_adapter_and_have_safe_errors(self):
        for failure, expected in [
            (TtsConnectionError("private provider details"), 503),
            (TtsConfigError("private provider details"), 503),
            (TimeoutError("private provider details"), 504),
        ]:
            with self.subTest(failure=type(failure).__name__):
                adapter = Mock(synthesize=AsyncMock(side_effect=failure), close=AsyncMock())
                client = self.client(voice_providers(create_streaming_tts=lambda: adapter))
                response = client.post("/api/voice/speak", json={"text": "Hello"})
                self.assertEqual(response.status_code, expected)
                self.assertNotIn("private", response.text)
                adapter.close.assert_awaited_once()

    def test_invalid_provider_audio_is_reported_as_bad_gateway(self):
        for pcm, rate in [(b"", 24000), (b"\x00", 24000), (b"\x00\x00", 0)]:
            with self.subTest(pcm=pcm, rate=rate):
                adapter = Mock(synthesize=AsyncMock(return_value=(pcm, rate)), close=AsyncMock())
                response = self.client(voice_providers(create_streaming_tts=lambda: adapter)).post(
                    "/api/voice/speak", json={"text": "Hello"}
                )
                self.assertEqual(response.status_code, 502)
                adapter.close.assert_awaited_once()

    def test_oversized_recordings_are_rejected_before_transcription(self):
        factory = Mock()
        client = self.client(voice_providers(create_batch_stt=factory))
        with patch("app.api.voice.settings.VOICE_MAX_RECORDING_BYTES", 2):
            response = client.post("/api/voice/transcribe", files={"audio": ("large.webm", b"123")})
        self.assertEqual(response.status_code, 413)
        factory.assert_not_called()

    def test_missing_speech_wiring_is_explicitly_unavailable(self):
        client = TestClient(create_app())
        self.addCleanup(client.close)
        response = client.post("/api/voice/speak", json={"text": "Hello"})
        self.assertEqual(response.status_code, 503)
