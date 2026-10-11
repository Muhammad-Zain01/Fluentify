"""LLM contract and OpenRouter (OpenAI-compatible) streaming implementation.

``LlmClient.stream_chat`` yields text deltas and tool-call deltas as they
arrive, then finishes with exactly one ``Completed`` or ``StreamError``.
Tool call fragments are assembled separately so they are never spoken.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from openai import AsyncOpenAI

from app import settings

PROMPT_PATH = settings.BACKEND_DIR / "prompt.md"


def load_system_prompt() -> str:
    """Read the main prompt per request so edits apply to the next reply."""
    try:
        prompt = PROMPT_PATH.read_text(encoding="utf-8").strip()
    except OSError as error:
        raise RuntimeError("Could not read backend/prompt.md. Add the tutor instructions there.") from error
    if not prompt:
        raise RuntimeError("The main prompt.md file is empty. Add the tutor instructions.")
    return prompt


@dataclass(frozen=True)
class TextDelta:
    text: str


@dataclass(frozen=True)
class ToolCallDelta:
    index: int
    id: str | None = None
    name: str | None = None
    arguments: str | None = None


@dataclass(frozen=True)
class Completed:
    finish_reason: str | None
    usage: dict[str, Any] | None


@dataclass(frozen=True)
class StreamError:
    message: str
    stage: str  # "connect" before any chunk was read, "stream" afterwards


LlmEvent = TextDelta | ToolCallDelta | Completed | StreamError


class ToolArgumentsError(ValueError):
    pass


@dataclass
class AssembledToolCall:
    index: int
    id: str | None = None
    name: str | None = None
    arguments_raw: str = ""

    def arguments(self, max_chars: int = 100_000) -> dict[str, Any]:
        if len(self.arguments_raw) > max_chars:
            raise ToolArgumentsError("tool arguments exceed the configured size limit")
        if not self.arguments_raw.strip():
            return {}
        try:
            parsed = json.loads(self.arguments_raw)
        except json.JSONDecodeError as error:
            raise ToolArgumentsError(f"tool arguments are not valid JSON: {error}") from error
        if not isinstance(parsed, dict):
            raise ToolArgumentsError("tool arguments must be a JSON object")
        return parsed


class ToolCallAssembler:
    """Merges streamed tool-call fragments into complete calls."""

    def __init__(self) -> None:
        self._calls: dict[int, AssembledToolCall] = {}

    def add(self, delta: ToolCallDelta) -> None:
        call = self._calls.setdefault(delta.index, AssembledToolCall(index=delta.index))
        if delta.id:
            call.id = delta.id
        if delta.name:
            call.name = (call.name or "") + delta.name
        if delta.arguments:
            call.arguments_raw += delta.arguments

    def calls(self) -> list[AssembledToolCall]:
        return [self._calls[index] for index in sorted(self._calls)]


class LlmClient:
    """Contract: history -> streamed reply events."""

    async def stream_chat(self, messages: list[dict[str, str]]) -> AsyncIterator[LlmEvent]:
        raise NotImplementedError
        yield  # pragma: no cover - marks this as an async generator


class OpenRouterLlm(LlmClient):
    def __init__(self, client: AsyncOpenAI | None = None) -> None:
        self._client = client

    def _get_client(self) -> AsyncOpenAI:
        if self._client is None:
            api_key = settings.LLM_API_KEY
            if not api_key and "openrouter" in settings.LLM_BASE_URL:
                raise RuntimeError(
                    "LLM_API_KEY is not set. Add your OpenRouter key to backend/.env "
                    "or point LLM_BASE_URL at a local OpenAI-compatible server such as Ollama."
                )
            self._client = AsyncOpenAI(
                base_url=settings.LLM_BASE_URL,
                api_key=api_key or "local",
                timeout=settings.LLM_TIMEOUT_SECONDS,
            )
        return self._client

    async def aclose(self) -> None:
        client, self._client = self._client, None
        if client is not None:
            await client.close()

    async def stream_chat(self, messages: list[dict[str, str]]) -> AsyncIterator[LlmEvent]:
        try:
            client = self._get_client()
            system_prompt = load_system_prompt()
        except Exception as error:  # configuration problems surface as typed events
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
                    reason = getattr(choice, "finish_reason", None)
                    if reason:
                        finish_reason = reason
                chunk_usage = getattr(chunk, "usage", None)
                if chunk_usage is not None:
                    usage = _usage_to_dict(chunk_usage)
        except Exception as error:
            yield StreamError(_describe(error), "stream")
            return
        finally:
            await stream.close()
        yield Completed(finish_reason=finish_reason, usage=usage)


def _chunk_events(chunk: Any) -> list[LlmEvent]:
    """Extract user-facing text and tool-call fragments from one stream chunk.

    Reasoning fields are deliberately ignored: only content addressed to the
    learner may reach TTS or the transcript.
    """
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


def _describe(error: Exception, limit: int = 300) -> str:
    text = str(error).strip() or error.__class__.__name__
    return text[:limit]
