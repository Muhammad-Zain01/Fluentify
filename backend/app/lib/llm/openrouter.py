"""OpenRouter adapter for streamed OpenAI-compatible chat completions."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from openai import AsyncOpenAI

from app import settings
from app.services.llm import (
    Completed, LlmClient, LlmEvent, StreamError, TextDelta, ToolCallDelta,
)
from app.services.prompt import PromptRepository


class OpenRouterLlm(LlmClient):
    def __init__(self, client: AsyncOpenAI | None = None, *, prompt: PromptRepository | None = None) -> None:
        self._client = client
        self._prompt = prompt or PromptRepository()

    def _get_client(self) -> AsyncOpenAI:
        if self._client is None:
            api_key = settings.LLM_API_KEY
            if not api_key and "openrouter" in settings.LLM_BASE_URL:
                raise RuntimeError(
                    "LLM_API_KEY is not set. Add your OpenRouter key to backend/.env "
                    "or point LLM_BASE_URL at a local OpenAI-compatible server."
                )
            self._client = AsyncOpenAI(base_url=settings.LLM_BASE_URL, api_key=api_key or "local",
                                       timeout=settings.LLM_TIMEOUT_SECONDS)
        return self._client

    async def aclose(self) -> None:
        client, self._client = self._client, None
        if client is not None:
            await client.close()

    async def stream_chat(self, messages: list[dict[str, str]]) -> AsyncIterator[LlmEvent]:
        try:
            client = self._get_client()
            system_prompt = self._prompt.load()
        except Exception as error:
            yield StreamError(_describe(error), "connect")
            return
        try:
            stream = await client.chat.completions.create(
                model=settings.LLM_MODEL,
                messages=[{"role": "system", "content": system_prompt}, *messages],
                stream=True,
            )
        except Exception as error:
            yield StreamError(_describe(error), "connect")
            return
        finish_reason: str | None = None
        usage: dict[str, Any] | None = None
        try:
            async for chunk in stream:
                if getattr(chunk, "error", None):
                    yield StreamError("The language model could not complete the reply. Please try again.", "stream")
                    return
                for event in _chunk_events(chunk):
                    yield event
                for choice in getattr(chunk, "choices", None) or []:
                    if getattr(choice, "finish_reason", None):
                        finish_reason = choice.finish_reason
                if getattr(chunk, "usage", None) is not None:
                    usage = _usage_to_dict(chunk.usage)
        except Exception as error:
            yield StreamError(_describe(error), "stream")
            return
        finally:
            await stream.close()
        yield Completed(finish_reason=finish_reason, usage=usage)


def _chunk_events(chunk: Any) -> list[LlmEvent]:
    events: list[LlmEvent] = []
    for choice in getattr(chunk, "choices", None) or []:
        delta = getattr(choice, "delta", None)
        if delta is None:
            continue
        content = getattr(delta, "content", None)
        if content:
            events.append(TextDelta(content))
        for call in getattr(delta, "tool_calls", None) or []:
            function = getattr(call, "function", None)
            events.append(ToolCallDelta(
                index=int(getattr(call, "index", 0) or 0), id=getattr(call, "id", None),
                name=getattr(function, "name", None) if function is not None else None,
                arguments=getattr(function, "arguments", None) if function is not None else None,
            ))
    return events


def _usage_to_dict(usage: Any) -> dict[str, Any]:
    for attribute in ("model_dump", "to_dict"):
        method = getattr(usage, attribute, None)
        if callable(method):
            return method()
    return {key: getattr(usage, key) for key in ("prompt_tokens", "completion_tokens", "total_tokens")
            if getattr(usage, key, None) is not None}


def _describe(error: Exception, limit: int = 300) -> str:
    text = str(error).strip() or error.__class__.__name__
    return text[:limit]
