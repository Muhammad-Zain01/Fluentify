"""Learner capture and transcript assembly state."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class CaptureState:
    capture_id: str
    mode: str  # "live" | "batch"
    mime_type: str | None = None
    sample_rate: int = 16000
    streaming: bool = False
    last_sequence: int = -1
    last_sample_offset: int = 0
    last_frame_at: float = 0.0


@dataclass
class LearnerTurn:
    turn_id: str
    capture_id: str | None
    finalized: list[str] = field(default_factory=list)
    interim: str = ""
    started_at: float = 0.0
    commit_requested: bool = False
    finalizing: bool = False

    @property
    def draft(self) -> str:
        parts = [*self.finalized]
        if self.interim:
            parts.append(self.interim)
        return " ".join(part for part in parts if part).strip()


