"""Anthropic Messages API adapter over plain HTTP."""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app import settings
from app.contracts.llm import Completed, LlmEvent, LlmJsonError, StreamError, TextDelta
from app.lib.logger import app_logger

ANTHROPIC_URL = "https://api.anthropic.com/v1"
# This version rejects temperature, top_p and top_k, so none are ever sent.
ANTHROPIC_VERSION = "2026-10-21"
UNAVAILABLE = "The language model is unavailable. Please try again."

_REPLY_MAX_TOKENS = 8192
_JSON_MAX_TOKENS = 16000
# Thinking counts against max_tokens, so a bounded answer needs room for it.
_THINKING_HEADROOM = 4096
# Models that accept an effort level; older ones reject the field.
_EFFORT_MODELS = re.compile(r"^claude-(fable|opus|sonnet|haiku)-5")
_FINISH_REASONS = {"end_turn": "stop", "stop_sequence": "stop", "max_tokens": "length"}
# Structured outputs reject these JSON Schema keywords. The app validates every
# answer itself, so removing them only relaxes what the model is told.
_UNSUPPORTED_KEYWORDS = frozenset(
    {
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "multipleOf",
        "minLength",
        "maxLength",
        "pattern",
        "minItems",
        "maxItems",
        "uniqueItems",
    }
)


def anthropic_headers(api_key: str) -> dict[str, str]:
    return {"x-api-key": api_key, "anthropic-version": ANTHROPIC_VERSION}


def supported_schema(schema: Any, *, names: bool = False) -> Any:
    """A copy of `schema` without unsupported keywords. Property names are never removed."""
    if isinstance(schema, list):
        return [supported_schema(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    result = {}
    for key, value in schema.items():
        if not names and key in _UNSUPPORTED_KEYWORDS:
            continue
        target = "anyOf" if not names and key == "oneOf" else key
        result[target] = supported_schema(
            value, names=not names and key in ("properties", "$defs", "definitions")
        )
    return result


def split_messages(messages: list[dict[str, str]]) -> tuple[str, list[dict[str, str]]]:
    """One system prompt, then turns that start and end with the learner."""
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    turns = [{"role": m["role"], "content": m["content"]} for m in messages if m["role"] != "system"]
    if not turns or turns[0]["role"] == "assistant":
        turns.insert(0, {"role": "user", "content": "(The conversation starts here.)"})
    if turns[-1]["role"] == "assistant":
        turns.append({"role": "user", "content": "(Please continue.)"})
    return system, turns


class AnthropicLlm:
    """One key and default model. The shared HTTP client is owned by the caller."""

    def __init__(self, client: httpx.AsyncClient, *, api_key: str, model: str) -> None:
        self._client = client
        self._headers = anthropic_headers(api_key)
        self._model = model

    def _body(self, model: str, messages: list[dict[str, str]], max_tokens: int) -> dict[str, Any]:
        system, turns = split_messages(messages)
        body: dict[str, Any] = {"model": model, "messages": turns, "max_tokens": max_tokens}
        if system:
            body["system"] = system
        if _EFFORT_MODELS.match(model):
            body["output_config"] = {"effort": "low"}
        return body

    async def stream_chat(self, messages: list[dict[str, str]]) -> AsyncIterator[LlmEvent]:
        body = {**self._body(self._model, messages, _REPLY_MAX_TOKENS), "stream": True}
        stage = "connect"
        finish_reason: str | None = None
        usage: dict[str, Any] = {}
        try:
            async with self._client.stream(
                "POST",
                f"{ANTHROPIC_URL}/messages",
                json=body,
                headers=self._headers,
                timeout=settings.LLM_TIMEOUT_SECONDS,
            ) as response:
                if response.status_code != 200:
                    app_logger.event("llm.provider.failed", provider="anthropic", status=response.status_code)
                    yield StreamError(UNAVAILABLE, stage)
                    return
                stage = "stream"
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    event = json.loads(line[5:])
                    kind = event.get("type")
                    if kind == "content_block_delta" and event["delta"].get("type") == "text_delta":
                        yield TextDelta(event["delta"]["text"])
                    elif kind == "message_start":
                        usage.update(event["message"].get("usage") or {})
                    elif kind == "message_delta":
                        usage.update(event.get("usage") or {})
                        stop = event["delta"].get("stop_reason")
                        if stop == "refusal":
                            yield StreamError(
                                "The language model could not complete the reply. Please try again.", stage
                            )
                            return
                        if stop:
                            finish_reason = _FINISH_REASONS.get(stop, stop)
                    elif kind == "error":
                        yield StreamError(UNAVAILABLE, stage)
                        return
                    elif kind == "message_stop":
                        yield Completed(finish_reason=finish_reason, usage=usage or None)
                        return
            # The connection closed before the reply finished.
            yield StreamError(UNAVAILABLE, stage)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as error:
            app_logger.error("llm.provider.failed", exception=error)
            yield StreamError(UNAVAILABLE, stage)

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
        limit = _JSON_MAX_TOKENS if max_tokens is None else max_tokens + _THINKING_HEADROOM
        body = self._body(
            model or self._model, [{"role": "system", "content": system_prompt}, *messages], limit
        )
        body["output_config"] = {
            **body.get("output_config", {}),
            "format": {"type": "json_schema", "schema": supported_schema(schema)},
        }
        try:
            response = await asyncio.wait_for(
                self._client.post(
                    f"{ANTHROPIC_URL}/messages",
                    json=body,
                    headers=self._headers,
                    timeout=settings.LLM_TIMEOUT_SECONDS,
                ),
                timeout if timeout is not None else settings.LLM_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            payload = response.json()
            stop = payload.get("stop_reason")
            content = "".join(
                block["text"] for block in payload.get("content", []) if block.get("type") == "text"
            )
        except Exception as error:
            app_logger.error("llm.provider.failed", exception=error)
            raise LlmJsonError(UNAVAILABLE) from error
        if stop in ("max_tokens", "model_context_window_exceeded"):
            raise LlmJsonError("The language model answer was cut off before it finished.")
        if stop == "refusal" or not content:
            raise LlmJsonError("The language model returned no structured content.")
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as error:
            raise LlmJsonError(f"The language model returned invalid JSON: {error}") from error
        if not isinstance(parsed, dict):
            raise LlmJsonError("The language model returned JSON that is not an object.")
        return parsed
