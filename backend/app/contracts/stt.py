"""Provider-independent transcription data, contracts, and live-STT events."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    text: str


@dataclass(frozen=True)
class Transcription:
    text: str
    segments: list[Segment]


class SttConfigError(RuntimeError):
    """The selected transcriber is misconfigured."""


class SttConnectionError(RuntimeError):
    """The live transcription provider failed or disconnected."""


class BatchStt(Protocol):
    """Interface: complete audio bytes to final transcript."""

    def transcribe(self, audio: bytes, *, content_type: str | None = None) -> Transcription: ...


@dataclass(frozen=True)
class SttSpeechStarted:
    timestamp: float


@dataclass(frozen=True)
class SttInterim:
    text: str


@dataclass(frozen=True)
class SttSegmentFinal:
    text: str
    speech_final: bool
    from_finalize: bool = False


@dataclass(frozen=True)
class SttUtteranceEnd:
    last_word_end: float | None


@dataclass(frozen=True)
class SttClosed:
    reason: str


@dataclass(frozen=True)
class SttErrorEvent:
    message: str


LiveSttEvent = SttSpeechStarted | SttInterim | SttSegmentFinal | SttUtteranceEnd | SttClosed | SttErrorEvent


class LiveStt(Protocol):
    """Interface: configured audio stream to transcript and boundary events."""

    sample_rate: int = 16000

    async def connect(self) -> None: ...
    async def send_audio(self, pcm: bytes) -> None: ...
    async def finalize(self) -> None: ...
    async def keepalive(self) -> None: ...
    def events(self) -> AsyncIterator[LiveSttEvent]: ...
    async def close(self) -> None: ...
