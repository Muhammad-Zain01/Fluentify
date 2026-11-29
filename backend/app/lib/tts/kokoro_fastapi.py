"""Adapter for a locally hosted Kokoro-FastAPI server."""

from __future__ import annotations

import asyncio

import httpx

from app import settings
from app.contracts.tts import TtsConfigError, TtsConnectionError
from app.lib.tts.http_pcm import HttpPcmTts


async def fetch_voice_ids(client: httpx.AsyncClient, base_url: str) -> list[str]:
    """Read both upstream catalogue formats, ignoring malformed individual entries."""
    try:
        async with asyncio.timeout(settings.VOICE_TTS_READY_TIMEOUT_SECONDS):
            response = await client.get(f"{base_url.rstrip('/')}/audio/voices")
            response.raise_for_status()
            payload = response.json()
            available = payload.get("voices") if isinstance(payload, dict) else None
            if not isinstance(available, list):
                raise ValueError("Invalid voice catalogue.")
            ids = [
                item if isinstance(item, str) else item.get("id")
                for item in available
                if isinstance(item, (str, dict))
            ]
            return [voice for voice in ids if isinstance(voice, str)]
    except (httpx.HTTPError, ValueError, TimeoutError) as error:
        raise TtsConnectionError("The speech voice catalogue is unavailable.") from error


class KokoroFastApiTts(HttpPcmTts):
    provider = "kokoro_fastapi"
    label = "Local Kokoro-FastAPI"
    failure = "Kokoro could not synthesize speech. Check that the speech service is running."

    async def _check_ready(self) -> None:
        try:
            voice_ids = await fetch_voice_ids(self._client, self._base_url)
        except Exception as error:
            raise TtsConnectionError(
                f"Local Kokoro-FastAPI is unavailable at {self._base_url}. "
                "From backend, run `./start_backend.sh`. If not installed, first run "
                "`.venv/bin/python scripts/kokoro_service.py setup`, or choose a cloud voice in Settings."
            ) from error
        if self._voice not in voice_ids:
            raise TtsConfigError(
                f"Kokoro voice {self._voice!r} is unavailable. Check the local Kokoro-FastAPI voices."
            )

    def _payload(self, text: str) -> dict:
        return {
            "model": self._model,
            "input": text,
            "voice": self._voice,
            "response_format": "pcm",
            "stream": True,
            "speed": self._speed,
        }

    def _http_error(self, status: int) -> str:
        return f"Local Kokoro-FastAPI returned HTTP {status}. Check its logs and model readiness."
