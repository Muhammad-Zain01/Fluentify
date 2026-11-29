"""Provider-independent transcription data and the batch transcriber contract."""

from __future__ import annotations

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


class SttProviderError(RuntimeError):
    """A cloud transcriber is unavailable or rejected the request."""


class BatchStt(Protocol):
    """Interface: complete audio bytes to final transcript."""

    def transcribe(self, audio: bytes, *, content_type: str | None = None) -> Transcription: ...
