"""Structured stage logging for the voice pipeline.

Events are JSON objects on the ``english_tutor.voice`` logger. Transcript
content and audio never leave the process unless ``VOICE_LOG_CONTENT=true``.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from app import settings

logger = logging.getLogger("english_tutor.voice")


def log_event(event: str, *, level: int = logging.INFO, **fields: Any) -> None:
    payload: dict[str, Any] = {"event": event}
    for key, value in fields.items():
        if value is None:
            continue
        if isinstance(value, float):
            value = round(value, 2)
        payload[key] = value
    logger.log(level, json.dumps(payload, default=str))


def log_content(event: str, **fields: Any) -> None:
    """Content-inclusive log; only emitted when VOICE_LOG_CONTENT is enabled."""
    if settings.VOICE_LOG_CONTENT:
        log_event(event, **fields)


class TurnTimings:
    """Monotonic marks for one turn.

    Emits consecutive stage durations so overlapping stages are never summed
    into a fake "total latency" number.
    """

    def __init__(self) -> None:
        self._start = time.monotonic()
        self._marks: dict[str, float] = {}

    def mark(self, name: str) -> None:
        self._marks.setdefault(name, time.monotonic())

    def summary(self) -> dict[str, float]:
        ordered = sorted(self._marks.items(), key=lambda item: item[1])
        durations: dict[str, float] = {}
        previous = self._start
        for name, timestamp in ordered:
            durations[name] = round((timestamp - previous) * 1000, 2)
            previous = timestamp
        durations["total"] = round((time.monotonic() - self._start) * 1000, 2)
        return durations
