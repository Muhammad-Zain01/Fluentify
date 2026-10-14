"""Provider-independent TTS contract and event types."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class TtsAudio:
    pcm: bytes


@dataclass(frozen=True)
class TtsFlushed:
    flush_id: int


@dataclass(frozen=True)
class TtsWarning:
    description: str


@dataclass(frozen=True)
class TtsClosed:
    reason: str


@dataclass(frozen=True)
class TtsError:
    message: str


TtsEvent = TtsAudio | TtsFlushed | TtsWarning | TtsClosed | TtsError


class TtsConfigError(RuntimeError):
    """The configured TTS provider is missing or misconfigured."""


class TtsConnectionError(RuntimeError):
    """The selected TTS provider is unavailable or failed."""


class TtsFlushRejected(RuntimeError):
    """A phrase could not be queued for synthesis."""


class TtsFlushTimeout(RuntimeError):
    """A phrase did not complete within the configured deadline."""


class TtsClearTimeout(RuntimeError):
    """A provider could not clear a cancelled turn in time."""


class StreamingTts(Protocol):
    sample_rate: int

    async def connect(self) -> None: ...
    async def send_text(self, text: str) -> None: ...
    async def flush(self, *, final: bool) -> int | None: ...
    async def clear(self, timeout: float | None = None) -> None: ...
    def events(self) -> AsyncIterator[TtsEvent]: ...
    async def close(self) -> None: ...
    async def synthesize(self, text: str) -> tuple[bytes, int]: ...
    def set_speed(self, speed: float) -> None: ...
