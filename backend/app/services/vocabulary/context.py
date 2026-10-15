"""Give the tutor the learner's active vocabulary as one extra system message."""

from __future__ import annotations

import asyncio
import logging

from app import settings
from app.lib.logger import app_logger
from app.repositories.vocabulary import VocabularyRepository


def _line(item: dict) -> str:
    similar = ", ".join(synonym["term"] for synonym in item.get("synonyms") or [])
    return f"- {item['term']}{f' (similar: {similar})' if similar else ''}: {item['definition']}"


def tutor_instruction(items: list[dict]) -> str:
    lines = "\n".join(_line(item) for item in items)
    return (
        "The learner is actively practicing this vocabulary:\n"
        f"{lines}\n\n"
        "When it fits the conversation naturally, use one or two of these items in your reply, or ask a question "
        "that invites the learner to use one. Never force an item into an unrelated topic, never list the items, "
        "and never mention that you were given this list. If the learner uses one correctly, you can briefly "
        "acknowledge it."
    )


class ActiveVocabularyContext:
    def __init__(
        self, store: VocabularyRepository, *, limit: int | None = None, timeout: float = 2.0
    ) -> None:
        self._store = store
        self._limit = limit or settings.VOCABULARY_TUTOR_LIMIT
        self._timeout = timeout

    async def messages(self) -> list[dict[str, str]]:
        """Never blocks or fails a reply: storage problems mean no vocabulary hint this turn."""
        try:
            items = await asyncio.wait_for(self._store.active_items(self._limit), self._timeout)
        except Exception as error:
            app_logger.event(
                "vocabulary.context.unavailable", error=error.__class__.__name__, level=logging.WARNING
            )
            return []
        return [{"role": "system", "content": tutor_instruction(items)}] if items else []
