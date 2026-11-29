"""OpenAI and OpenRouter transcription of one complete recording."""

from __future__ import annotations

import base64

import httpx

from app.contracts.stt import SttConfigError, SttProviderError, Transcription
from app.domain.ai_settings import PROVIDER_NAMES
from app.lib.logger import app_logger
from app.lib.provider_urls import OPENAI_URL, OPENROUTER_URL

_TIMEOUT_SECONDS = 60


class CloudStt:
    """Blocking, like the local transcriber; callers run it in a worker thread."""

    def __init__(
        self, *, provider: str, api_key: str | None, model: str, client: httpx.Client | None = None
    ) -> None:
        self._provider, self._api_key, self._model = provider, api_key, model
        self._client = client

    def transcribe(self, audio: bytes, *, content_type: str | None = None) -> Transcription:
        name = PROVIDER_NAMES[self._provider]
        if not self._api_key:
            raise SttConfigError(f"Add your {name} API key in Settings to transcribe with {name}.")
        client = self._client or httpx.Client(timeout=httpx.Timeout(_TIMEOUT_SECONDS, connect=5))
        try:
            response = self._send(client, audio)
            response.raise_for_status()
            text = response.json()["text"]
            if not isinstance(text, str):
                raise TypeError("Transcript is not text.")
        except httpx.TimeoutException as error:
            raise TimeoutError("Transcription timed out.") from error
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            app_logger.error("stt.cloud.failed", exception=error, provider=self._provider)
            raise SttProviderError(f"{name} could not transcribe the recording.") from error
        finally:
            if self._client is None:
                client.close()
        return Transcription(text=text.strip(), segments=[])

    def _send(self, client: httpx.Client, audio: bytes) -> httpx.Response:
        """Recordings are WAV. The learner practises English, so the language is stated."""
        headers = {"Authorization": f"Bearer {self._api_key}"}
        if self._provider == "openrouter":
            return client.post(
                f"{OPENROUTER_URL}/audio/transcriptions",
                headers=headers,
                json={
                    "model": self._model,
                    "input_audio": {"data": base64.b64encode(audio).decode("ascii"), "format": "wav"},
                    "language": "en",
                },
            )
        # gpt-transcribe takes a list of languages; older models take one.
        language = "languages[]" if self._model.startswith("gpt-transcribe") else "language"
        return client.post(
            f"{OPENAI_URL}/audio/transcriptions",
            headers=headers,
            data={"model": self._model, language: "en"},
            files={"file": ("recording.wav", audio, "audio/wav")},
        )
