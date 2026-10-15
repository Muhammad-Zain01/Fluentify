"""Recorded-utterance capture state."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class CaptureState:
    capture_id: str
    mime_type: str | None = None
