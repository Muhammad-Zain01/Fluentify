"""Structured stage logging for the voice pipeline.

Events are JSON objects on the ``english_tutor.voice`` logger. Transcript
content and audio never leave the process unless ``VOICE_LOG_CONTENT=true``.
"""

from __future__ import annotations

import logging
from typing import Any

from app import settings
from app.lib.logger import app_logger
from app.lib.timing import TurnTimings


def log_event(event: str, *, level: int = logging.INFO, **fields: Any) -> None:
    app_logger.event(event, level=level, **fields)


def log_content(event: str, **fields: Any) -> None:
    """Content-inclusive log; only emitted when VOICE_LOG_CONTENT is enabled."""
    if settings.VOICE_LOG_CONTENT:
        log_event(event, **fields)
