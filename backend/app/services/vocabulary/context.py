"""Give the tutor the vocabulary to encourage as one extra system message.

During a conversation that is the session's live suggestions, which the learner
also sees; before there are any, the learner's most recently changed active items.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable

from app import settings
from app.lib.logger import app_logger
from app.repositories.vocabulary import VocabularyRepository

_RULES = (
    "When it fits the conversation naturally, use one or two of these items in your reply, or ask a question "
    "that invites the learner to use one. Never force an item into an unrelated topic, never list the items, "
    "and never mention that you were given this list. If the learner uses one correctly, you can briefly "
    "acknowledge it."
)


def _line(item: dict) -> str:
    similar = ", ".join(synonym["term"] for synonym in item.get("synonyms") or [])
    return f"- {item['term']}{f' (similar: {similar})' if similar else ''}: {item['definition']}"


def tutor_instruction(items: list[dict]) -> str:
    lines = "\n".join(_line(item) for item in items)
    return f"The learner is actively practicing this vocabulary:\n{lines}\n\n{_RULES}"


def suggestions_instruction(items: list[dict]) -> str:
    lines = "\n".join(_line(item) for item in items)
    return (
        "The learner can see these words suggested for their next reply, chosen for the current topic:\n"
        f"{lines}\n\n{_RULES}"
    )


class ActiveVocabularyContext:
    def __init__(
        self,
        store: VocabularyRepository,
        *,
        suggested: Callable[[], list[dict]] | None = None,
        limit: int | None = None,
        timeout: float = 2.0,
    ) -> None:
        self._store = store
        self._suggested = suggested
        self._limit = limit or settings.VOCABULARY_TUTOR_LIMIT
        self._timeout = timeout

    async def messages(self) -> list[dict[str, str]]:
        """Never blocks or fails a reply: storage problems mean no vocabulary hint this turn."""
        if suggested := self._suggested() if self._suggested is not None else []:
            return [{"role": "system", "content": suggestions_instruction(suggested)}]
        try:
            items = await asyncio.wait_for(self._store.active_items(self._limit), self._timeout)
        except Exception as error:
            app_logger.event(
                "vocabulary.context.unavailable", error=error.__class__.__name__, level=logging.WARNING
            )
            return []
        return [{"role": "system", "content": tutor_instruction(items)}] if items else []
