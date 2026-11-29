"""Conversation text as it is written into prompts."""

from collections.abc import Iterable

_SPEAKERS = {"user": "learner", "assistant": "tutor"}


def transcript_line(role: str, content: str) -> str:
    """One message on one line, labelled with who said it."""
    return f"{_SPEAKERS.get(role, role)}: {' '.join(content.split())}"


def format_transcript(messages: Iterable[dict[str, str]]) -> str:
    return "\n".join(
        transcript_line(message["role"], message["content"])
        for message in messages
        if message["content"].strip()
    )
