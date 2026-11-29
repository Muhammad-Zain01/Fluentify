"""Send each language-model request to the provider chosen in Settings.

Choices and keys are read per request, so a change in Settings applies to the
next reply without a restart. A request already running keeps its client.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
from openai import AsyncOpenAI

from app import settings
from app.contracts.ai_settings import SecretStoreError
from app.contracts.llm import (
    HELPER_MODEL,
    EmbeddingError,
    LlmClient,
    LlmEvent,
    LlmJsonError,
    StreamError,
)
from app.domain.ai_settings import PROVIDER_NAMES, AiPreferences
from app.lib.llm.anthropic import AnthropicLlm
from app.lib.llm.chat_completions import ChatCompletionsLlm
from app.lib.provider_urls import OPENAI_URL, OPENROUTER_URL

_BASE_URLS = {"openrouter": OPENROUTER_URL, "openai": OPENAI_URL}
# Vectors are stored under OpenRouter's model ID. OpenAI serves the same model
# under its own name, so switching between them keeps existing vectors valid.
_OPENAI_PREFIX = "openai/"


class _MissingKey(RuntimeError):
    pass


class LlmRouter:
    def __init__(self, preferences: Callable[[], AiPreferences], key: Callable[[str], str | None]) -> None:
        self._preferences, self._key = preferences, key
        self._sdk_clients: dict[tuple[str, str], AsyncOpenAI] = {}
        self._http: httpx.AsyncClient | None = None

    async def aclose(self) -> None:
        clients, self._sdk_clients = list(self._sdk_clients.values()), {}
        http, self._http = self._http, None
        for client in clients:
            await client.close()
        if http is not None:
            await http.aclose()

    def _require_key(self, provider: str) -> str:
        try:
            key = self._key(provider)
        except SecretStoreError as error:
            raise _MissingKey(str(error)) from None
        if not key:
            raise _MissingKey(f"Add your {PROVIDER_NAMES[provider]} API key in Settings.")
        return key

    def _sdk_client(self, provider: str, key: str) -> AsyncOpenAI:
        client = self._sdk_clients.get((provider, key))
        if client is None:
            client = AsyncOpenAI(
                base_url=_BASE_URLS[provider], api_key=key, timeout=settings.LLM_TIMEOUT_SECONDS
            )
            self._sdk_clients[(provider, key)] = client
        return client

    def _active(self) -> tuple[LlmClient, AiPreferences]:
        preferences = self._preferences()
        provider = preferences.llm_provider
        key = self._require_key(provider)
        if provider == "anthropic":
            if self._http is None:
                self._http = httpx.AsyncClient(timeout=settings.LLM_TIMEOUT_SECONDS)
            return AnthropicLlm(self._http, api_key=key, model=preferences.chat_model), preferences
        adapter = ChatCompletionsLlm(
            self._sdk_client(provider, key), provider=provider, model=preferences.chat_model
        )
        return adapter, preferences

    async def stream_chat(self, messages: list[dict[str, str]]) -> AsyncIterator[LlmEvent]:
        try:
            adapter, _ = self._active()
        except _MissingKey as error:
            yield StreamError(str(error), "connect")
            return
        async for event in adapter.stream_chat(messages):
            yield event

    async def complete_json(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
        schema: dict[str, Any],
        *,
        schema_name: str,
        timeout: float | None = None,
        model: str | None = None,
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        try:
            adapter, preferences = self._active()
        except _MissingKey as error:
            raise LlmJsonError(str(error)) from None
        return await adapter.complete_json(
            system_prompt,
            messages,
            schema,
            schema_name=schema_name,
            timeout=timeout,
            model=preferences.helper_model if model == HELPER_MODEL else model,
            max_tokens=max_tokens,
        )

    def embedding_provider(self) -> str | None:
        """Anthropic has no embeddings, so any saved OpenAI or OpenRouter key serves them."""
        chosen = self._preferences().llm_provider
        order = dict.fromkeys([chosen, "openrouter", "openai"])
        try:
            return next((p for p in order if p in _BASE_URLS and self._key(p)), None)
        except SecretStoreError:
            return None

    async def embed(
        self, texts: list[str], *, model: str, dimensions: int, timeout: float | None = None
    ) -> list[list[float]]:
        if not texts:
            return []
        provider = self.embedding_provider()
        if provider is None:
            raise EmbeddingError("Add an OpenAI or OpenRouter API key to search by meaning.")
        if provider == "openai":
            if not model.startswith(_OPENAI_PREFIX):
                raise EmbeddingError("This embedding model is only available through OpenRouter.")
            model = model.removeprefix(_OPENAI_PREFIX)
        key = self._require_key(provider)
        adapter = ChatCompletionsLlm(self._sdk_client(provider, key), provider=provider, model=model)
        return await adapter.embed(texts, model=model, dimensions=dimensions, timeout=timeout)
