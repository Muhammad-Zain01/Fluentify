"""State of one tutor response, independent of WebSocket transport."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

from app.lib.timing import TurnTimings

INTERRUPTED_MARKER = "[The tutor's reply was interrupted by the learner.]"
CUT_OFF_MARKER = "[The tutor's reply was cut off before it finished.]"


@dataclass
class ResponseTurn:
    turn_id: str
    input_id: str | None = None
    task: asyncio.Task | None = None
    text_parts: list[str] = field(default_factory=list)
    cancelled: bool = False
    error_stage: str | None = None
    error_message: str | None = None
    finish_reason: str | None = None
    usage: dict | None = None
    delta_sequence: int = 0
    audio_sequence: int = 0
    audio_samples: int = 0
    audio_bytes: int = 0
    audio_started: bool = False
    history_committed: bool = False
    timings: TurnTimings = field(default_factory=TurnTimings)

    @property
    def text(self) -> str:
        return "".join(self.text_parts)
