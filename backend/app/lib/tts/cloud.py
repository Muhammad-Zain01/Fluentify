"""OpenAI and OpenRouter speech, streamed as raw PCM."""

from __future__ import annotations

import httpx

from app.contracts.tts import TtsConfigError
from app.domain.ai_settings import PROVIDER_NAMES
from app.lib.provider_urls import OPENAI_URL, OPENROUTER_URL
from app.lib.tts.http_pcm import HttpPcmTts

_BASE_URLS = {"openai": OPENAI_URL, "openrouter": OPENROUTER_URL}
# Other speech models ignore a speed setting or reject the request.
_SPEED_MODELS = ("tts-1", "hexgrad/kokoro-")


class CloudSpeechTts(HttpPcmTts):
    def __init__(
        self,
        *,
        provider: str,
        api_key: str | None,
        model: str,
        voice: str,
        sample_rate: int,
        client: httpx.AsyncClient,
    ) -> None:
        super().__init__(base_url=_BASE_URLS[provider], model=model, voice=voice, speed=1.0, client=client)
        self.provider = provider
        self.label = PROVIDER_NAMES[provider]
        self.failure = f"{self.label} could not create speech. Please try again."
        self.sample_rate = sample_rate
        self._api_key = api_key

    async def _check_ready(self) -> None:
        # No request here: a bad key or model is reported by the first phrase.
        if not self._api_key:
            raise TtsConfigError(f"Add your {self.label} API key in Settings to use its voices.")

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._api_key}"}

    def _payload(self, text: str) -> dict:
        payload = {
            "model": self._model,
            "input": text,
            "voice": self._voice,
            "response_format": "pcm",
        }
        if self._speed != 1.0 and self._model.startswith(_SPEED_MODELS):
            payload["speed"] = self._speed
        return payload

    def _http_error(self, status: int) -> str:
        if status in (401, 403):
            return f"{self.label} rejected the API key. Check it in Settings."
        return f"{self.label} could not create speech (HTTP {status}). Check the voice model in Settings."
