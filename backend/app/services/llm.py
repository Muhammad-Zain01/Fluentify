"""Provider-independent LLM streaming contracts and tool-call models."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any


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
    stage: str


LlmEvent = TextDelta | ToolCallDelta | Completed | StreamError


class ToolArgumentsError(ValueError):
    pass


class LlmJsonError(RuntimeError):
    """A structured completion failed: transport, timeout, refusal, or unparsable JSON."""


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
    """Merges tool call deltas without sending argument fragments to speech."""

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
    """Interface: streamed tutor replies and one-shot structured completions."""

    async def stream_chat(self, messages: list[dict[str, str]]) -> AsyncIterator[LlmEvent]:
        raise NotImplementedError
        yield  # pragma: no cover

    async def complete_json(self, system_prompt: str, messages: list[dict[str, str]],
                            schema: dict[str, Any], *, schema_name: str) -> dict[str, Any]:
        """Return one JSON object conforming to `schema`, or raise LlmJsonError."""
        raise NotImplementedError
