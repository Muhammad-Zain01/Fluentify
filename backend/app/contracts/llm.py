"""Provider-independent LLM streaming contracts and tool-call models."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Protocol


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


# Passed as `model` for cheap background checks; the adapter uses the model chosen in Settings.
HELPER_MODEL = "@helper"


class LlmJsonError(RuntimeError):
    """A structured completion failed: transport, timeout, refusal, or unparsable JSON."""


class EmbeddingError(RuntimeError):
    """Texts could not be embedded: transport, timeout, or an unexpected response."""


class ToolCall(Protocol):
    name: str | None

    def arguments(self, max_chars: int = 100_000) -> dict[str, Any]: ...


class LlmClient(Protocol):
    """Interface: streamed tutor replies and one-shot structured completions."""

    def stream_chat(self, messages: list[dict[str, str]]) -> AsyncIterator[LlmEvent]: ...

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
        """Return one JSON object conforming to `schema`, or raise LlmJsonError.

        `model` overrides the configured model; `max_tokens` bounds the answer, and
        an answer cut off at that bound raises LlmJsonError instead of returning.
        """
        ...


class TextEmbedder(Protocol):
    """Interface: one vector per text, in input order."""

    async def embed(
        self, texts: list[str], *, model: str, dimensions: int, timeout: float | None = None
    ) -> list[list[float]]:
        """Return `len(texts)` vectors of `dimensions` floats, or raise EmbeddingError."""
        ...
