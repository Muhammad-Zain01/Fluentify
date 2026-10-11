"""Single structured logger for application-owned voice pipeline events."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any


class AppLogger:
    def __init__(self, name: str = "english_tutor.voice") -> None:
        self._logger = logging.getLogger(name)

    def configure(self) -> None:
        """Configure the one application logger without adding duplicate handlers."""
        self._logger.setLevel(logging.INFO)
        if not any(getattr(handler, "_voice_handler", False) for handler in self._logger.handlers):
            handler = logging.StreamHandler()
            handler.setFormatter(logging.Formatter("%(message)s"))
            handler._voice_handler = True
            self._logger.addHandler(handler)
        self._logger.propagate = False

    def event(self, event: str, *, level: int = logging.INFO, **fields: Any) -> None:
        self._logger.log(level, json.dumps(self._payload(event, fields), default=str))

    @staticmethod
    def _payload(event: str, fields: dict[str, Any]) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": event,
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
