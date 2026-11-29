"""Check API keys and list the models each provider offers."""

from __future__ import annotations

import re
from typing import Any

import httpx

from app.contracts.ai_settings import AiSettingsError, KeyCheck, ModelKind, ModelOption
from app.domain.ai_settings import OPENAI_TTS_VOICES, openrouter_tts_rate
from app.lib.llm.anthropic import ANTHROPIC_URL, anthropic_headers
from app.lib.logger import app_logger
from app.lib.provider_urls import OPENAI_URL, OPENROUTER_URL

_OPENAI_TEXT = re.compile(r"^(gpt-\d|o\d)")
# Names of OpenAI models that do other jobs than text chat.
_OPENAI_NOT_TEXT = ("audio", "realtime", "transcribe", "tts", "image", "search", "live")
_OPENAI_TRANSCRIBERS = ("gpt-transcribe",)


def _bearer(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}


class HttpProviderDirectory:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def check_key(self, provider: str, key: str) -> KeyCheck:
        # OpenRouter's model list is public, so its key endpoint is what proves a key.
        url, headers = {
            "openrouter": (f"{OPENROUTER_URL}/key", _bearer(key)),
            "openai": (f"{OPENAI_URL}/models", _bearer(key)),
            "anthropic": (f"{ANTHROPIC_URL}/models?limit=1", anthropic_headers(key)),
        }[provider]
        try:
            response = await self._client.get(url, headers=headers)
        except httpx.HTTPError as error:
            app_logger.error("providers.key_check.failed", exception=error, provider=provider)
            return "unverified"
        if response.status_code == 401:
            return "rejected"
        return "verified" if response.is_success else "unverified"

    async def models(self, provider: str, kind: ModelKind, key: str | None) -> list[ModelOption]:
        if provider == "openrouter":
            return await self._openrouter(kind)
        if provider == "anthropic":
            if kind != "llm":
                return []
            data = await self._list(f"{ANTHROPIC_URL}/models?limit=100", anthropic_headers(self._need(key)))
            return [ModelOption(item["id"]) for item in data]
        if kind == "tts":
            return [ModelOption(model, voices) for model, voices in OPENAI_TTS_VOICES.items()]
        if kind == "stt":
            return [ModelOption(model) for model in _OPENAI_TRANSCRIBERS]
        data = await self._list(f"{OPENAI_URL}/models", _bearer(self._need(key)))
        return [
            ModelOption(model)
            for model in sorted(item["id"] for item in data)
            if _OPENAI_TEXT.match(model) and not any(word in model for word in _OPENAI_NOT_TEXT)
        ]

    async def _openrouter(self, kind: ModelKind) -> list[ModelOption]:
        modality = {"llm": "text", "stt": "transcription", "tts": "speech"}[kind]
        data = await self._list(f"{OPENROUTER_URL}/models?output_modalities={modality}", {})
        options = []
        for item in sorted(data, key=lambda entry: entry["id"]):
            if kind == "tts":
                voices = tuple(v for v in item.get("supported_voices") or () if isinstance(v, str))
                if voices and openrouter_tts_rate(item["id"]) is not None:
                    options.append(ModelOption(item["id"], voices))
            else:
                options.append(ModelOption(item["id"]))
        return options

    @staticmethod
    def _need(key: str | None) -> str:
        if not key:
            raise AiSettingsError("Add this provider's API key to see its models.")
        return key

    async def _list(self, url: str, headers: dict[str, str]) -> list[dict[str, Any]]:
        try:
            response = await self._client.get(url, headers=headers)
            response.raise_for_status()
            data = response.json()["data"]
            return [item for item in data if isinstance(item, dict) and isinstance(item.get("id"), str)]
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            app_logger.error("providers.models.failed", exception=error)
            raise AiSettingsError(
                "The model list could not be loaded. You can still type a model ID."
            ) from None
