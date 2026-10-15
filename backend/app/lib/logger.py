"""Single structured logger for application-owned voice pipeline events."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from app import settings

LOG_DIR = Path(__file__).resolve().parents[2] / "logs"
LOG_FILE = LOG_DIR / "voice.log"


class AppLogger:
    def __init__(self, name: str = "english_tutor.voice") -> None:
        self._logger = logging.getLogger(name)

    def configure(self) -> None:
        """Configure the one application logger without adding duplicate handlers."""
        self._logger.setLevel(logging.INFO)
        if not any(getattr(handler, "_voice_stream_handler", False) for handler in self._logger.handlers):
            handler = logging.StreamHandler()
            handler.setFormatter(logging.Formatter("%(message)s"))
            handler._voice_stream_handler = True
            self._logger.addHandler(handler)
        if not any(getattr(handler, "_voice_file_handler", False) for handler in self._logger.handlers):
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            handler = RotatingFileHandler(
                LOG_FILE,
                maxBytes=10 * 1024 * 1024,
                backupCount=5,
                encoding="utf-8",
            )
            handler.setFormatter(logging.Formatter("%(message)s"))
            handler._voice_file_handler = True
            self._logger.addHandler(handler)
        self._logger.propagate = False

    def event(self, event: str, *, level: int = logging.INFO, **fields: Any) -> None:
        self._logger.log(level, json.dumps(self._payload(event, fields), default=str))

    def content(self, event: str, **fields: Any) -> None:
        """Log transcript content only when explicitly enabled."""
        if settings.VOICE_LOG_CONTENT:
            self.event(event, **fields)

    def _payload(self, event: str, fields: dict[str, Any]) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "event": event,
            "logger": self._logger.name,
        }
        for key, value in fields.items():
            if value is not None:
                payload[key] = round(value, 2) if isinstance(value, float) else value
        return payload

    def warning(self, event: str, **fields: Any) -> None:
        exc_info = fields.pop("exc_info", False)
        payload = json.dumps(self._payload(event, fields), default=str)
        self._logger.warning(payload, exc_info=exc_info)

    def debug(self, event: str, **fields: Any) -> None:
        exc_info = fields.pop("exc_info", False)
        payload = json.dumps(self._payload(event, fields), default=str)
        self._logger.debug(payload, exc_info=exc_info)

    def exception(self, event: str, **fields: Any) -> None:
        self._logger.exception(json.dumps(self._payload(event, fields), default=str))

    def error(self, event: str, *, exception: Exception | None = None, **fields: Any) -> None:
        if exception is not None:
            fields["error"] = exception.__class__.__name__
        self.event(event, level=logging.ERROR, **fields)


app_logger = AppLogger()
