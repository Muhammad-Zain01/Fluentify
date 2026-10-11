"""Provider-independent transcription data, contracts, and live-STT events."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass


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


class BatchStt:
    """Interface: complete audio bytes to final transcript."""
    def transcribe(self, audio: bytes, *, content_type: str | None = None) -> Transcription:
        raise NotImplementedError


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


class LiveStt:
    """Interface: configured audio stream to transcript and boundary events."""
    sample_rate: int = 16000

    async def connect(self) -> None: raise NotImplementedError
    async def send_audio(self, pcm: bytes) -> None: raise NotImplementedError
    async def finalize(self) -> None: raise NotImplementedError
    async def keepalive(self) -> None: raise NotImplementedError
    def events(self) -> AsyncIterator[LiveSttEvent]: raise NotImplementedError
    async def close(self) -> None: raise NotImplementedError
