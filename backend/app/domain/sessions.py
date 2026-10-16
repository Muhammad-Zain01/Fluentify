"""Conversation session rules: valid cumulative active practice time and titles."""

from dataclasses import dataclass

TITLE_MAX_CHARS = 80
SUMMARY_MAX_CHARS = 160


class InvalidDuration(ValueError):
    pass


def validate_duration(value: object) -> int:
    if type(value) is not int or not 0 <= value <= 2_147_483_647:
        raise InvalidDuration("duration_seconds must be an integer between 0 and 2147483647.")
    return value


@dataclass(frozen=True)
class SessionTitle:
    """A short name for a conversation and one line about what it covered."""

    title: str
    summary: str | None


def clean_title(value: object) -> str | None:
    """One line, no wrapping quotes or trailing full stop; None when nothing is left."""
    text = " ".join(str(value or "").split()).strip("\"'“”‘’ ").rstrip(".").strip()
    return _clip(text, TITLE_MAX_CHARS) or None


def clean_summary(value: object) -> str | None:
    text = " ".join(str(value or "").split()).strip()
    return _clip(text, SUMMARY_MAX_CHARS) or None


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0].rstrip(",;:-")
    return f"{cut}…"
