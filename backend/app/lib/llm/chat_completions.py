"""Chat Completions adapter for OpenRouter and OpenAI."""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import AsyncIterator
from typing import Any

from openai import AsyncOpenAI

from app import settings
from app.contracts.llm import (
    Completed,
    EmbeddingError,
    LlmEvent,
    LlmJsonError,
    StreamError,
    TextDelta,
    ToolCallDelta,
)
from app.lib.logger import app_logger

# OpenAI's reasoning models reject sampling settings, and their hidden reasoning
# counts against the answer limit, so the limit needs room for it.
_OPENAI_REASONING = re.compile(r"^(gpt-[5-9]|o\d)")
_REASONING_HEADROOM = 4000


class ChatCompletionsLlm:
    """One provider, key and default model. The shared SDK client is owned by the caller."""

    def __init__(self, client: AsyncOpenAI, *, provider: str = "openrouter", model: str) -> None:
        self._client = client
        self._provider = provider
        self._model = model

    def _reasoning(self, model: str) -> bool:
        return self._provider == "openai" and _OPENAI_REASONING.match(model) is not None

    async def stream_chat(self, messages: list[dict[str, str]]) -> AsyncIterator[LlmEvent]:
        # Low effort keeps spoken replies quick.
        options = {"reasoning_effort": "low"} if self._reasoning(self._model) else {}
        try:
            stream = await self._client.chat.completions.create(
                model=self._model,
                messages=messages,
                stream=True,
                **options,
            )
        except Exception as error:
            app_logger.error("llm.provider.failed", exception=error)
            yield StreamError("The language model is unavailable. Please try again.", "connect")
            return
        finish_reason: str | None = None
        usage: dict[str, Any] | None = None
        try:
            async for chunk in stream:
                if getattr(chunk, "error", None):
                    yield StreamError(
                        "The language model could not complete the reply. Please try again.", "stream"
                    )
                    return
                for event in _chunk_events(chunk):
                    yield event
                for choice in getattr(chunk, "choices", None) or []:
                    if getattr(choice, "finish_reason", None):
                        finish_reason = choice.finish_reason
                if getattr(chunk, "usage", None) is not None:
                    usage = _usage_to_dict(chunk.usage)
        except Exception as error:
            app_logger.error("llm.provider.failed", exception=error)
            yield StreamError("The language model is unavailable. Please try again.", "stream")
            return
        finally:
            await stream.close()
        yield Completed(finish_reason=finish_reason, usage=usage)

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
        selected = model or self._model
        options: dict[str, Any] = {}
        if self._provider != "openai":
            options["temperature"] = 0
            if max_tokens is not None:
                options["max_tokens"] = max_tokens
        else:
            if self._reasoning(selected):
                options["reasoning_effort"] = "low"
            if max_tokens is not None:
                options["max_completion_tokens"] = max_tokens + _REASONING_HEADROOM
        try:
            response = await asyncio.wait_for(
                self._client.chat.completions.create(
                    model=selected,
                    messages=[{"role": "system", "content": system_prompt}, *messages],
                    **options,
                    response_format={
                        "type": "json_schema",
                        "json_schema": {
                            "name": schema_name,
                            "strict": True,
                            "schema": schema,
                        },
                    },
                ),
                timeout if timeout is not None else settings.LLM_TIMEOUT_SECONDS,
            )
        except Exception as error:
            app_logger.error("llm.provider.failed", exception=error)
            raise LlmJsonError("The language model is unavailable. Please try again.") from error
        choices = getattr(response, "choices", None) or []
        message = getattr(choices[0], "message", None) if choices else None
        content = getattr(message, "content", None)
        if choices and getattr(choices[0], "finish_reason", None) == "length":
            # A cut-off answer may still parse; never treat it as complete.
            raise LlmJsonError("The language model answer was cut off before it finished.")
        if getattr(message, "refusal", None) or not content:
            raise LlmJsonError("The language model returned no structured content.")
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as error:
            raise LlmJsonError(f"The language model returned invalid JSON: {error}") from error
        if not isinstance(parsed, dict):
            raise LlmJsonError("The language model returned JSON that is not an object.")
        return parsed

    async def embed(
        self, texts: list[str], *, model: str, dimensions: int, timeout: float | None = None
    ) -> list[list[float]]:
        if not texts:
            return []
        try:
            response = await asyncio.wait_for(
                self._client.embeddings.create(
                    model=model, input=texts, dimensions=dimensions, encoding_format="float"
                ),
                timeout if timeout is not None else settings.LLM_TIMEOUT_SECONDS,
            )
        except Exception as error:
            app_logger.error("llm.embedding.failed", exception=error, texts=len(texts))
            raise EmbeddingError("Embeddings are unavailable right now.") from error
        data = sorted(getattr(response, "data", None) or [], key=lambda item: item.index)
        vectors = [list(item.embedding) for item in data]
        if len(vectors) != len(texts) or any(len(vector) != dimensions for vector in vectors):
            raise EmbeddingError("The embedding response did not match the request.")
        return vectors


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
            events.append(
                ToolCallDelta(
                    index=int(getattr(call, "index", 0) or 0),
                    id=getattr(call, "id", None),
                    name=getattr(function, "name", None) if function is not None else None,
                    arguments=getattr(function, "arguments", None) if function is not None else None,
                )
            )
    return events


def _usage_to_dict(usage: Any) -> dict[str, Any]:
    for attribute in ("model_dump", "to_dict"):
        method = getattr(usage, attribute, None)
        if callable(method):
            return method()
    return {
        key: getattr(usage, key)
        for key in ("prompt_tokens", "completion_tokens", "total_tokens")
        if getattr(usage, key, None) is not None
    }
