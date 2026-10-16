"""Name conversations: once automatically during practice, and again on request.

`SessionTitleWriter` owns the model request and output cleaning. `AutoTitler`
names an untitled voice session once, in the background, after a few learner
messages; the conversation never waits for it and a learner's own title always
wins. `SessionTitleService` regenerates a title from the current transcript.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from uuid import UUID

from app import settings
from app.contracts.conversation import HistoryMessage, SessionRecord
from app.contracts.llm import LlmClient, LlmJsonError
from app.contracts.persistence import PersistenceError
from app.domain.sessions import SessionTitle, clean_summary, clean_title
from app.lib.logger import app_logger
from app.lib.prompts import PromptLoader
from app.lib.tasks import TaskSupervisor
from app.repositories.sessions import SessionRepository

SCHEMA_NAME = "session_title"
_SPEAKERS = {"user": "learner", "assistant": "tutor"}

SendTitle = Callable[[SessionRecord], Awaitable[None]]


class TitleError(RuntimeError):
    """A title could not be generated; the message is safe to show the learner."""


class NothingToTitle(TitleError):
    """The conversation has no learner messages to name it from."""


def title_json_schema() -> dict:
    text = {"type": "string"}
    return {
        "type": "object",
        "properties": {"title": text, "summary": text},
        "required": ["title", "summary"],
        "additionalProperties": False,
    }


def build_transcript(messages: list[HistoryMessage]) -> str:
    return "\n".join(
        f"{_SPEAKERS.get(message['role'], message['role'])}: {' '.join(message['content'].split())}"
        for message in messages
        if message["content"].strip()
    )


class SessionTitleWriter:
    def __init__(
        self,
        llm: LlmClient,
        *,
        prompt: PromptLoader | None = None,
        timeout: float = settings.SESSION_TITLE_TIMEOUT_SECONDS,
    ) -> None:
        self._llm = llm
        self._prompt = prompt or PromptLoader("session_title")
        self._timeout = timeout

    async def write(self, messages: list[HistoryMessage]) -> SessionTitle:
        if not any(message["role"] == "user" and message["content"].strip() for message in messages):
            raise NothingToTitle("Say something in this conversation first, then generate a title.")
        try:
            raw = await self._llm.complete_json(
                self._prompt.load(),
                [{"role": "user", "content": build_transcript(messages)}],
                title_json_schema(),
                schema_name=SCHEMA_NAME,
                timeout=self._timeout,
                max_tokens=200,
            )
        except (LlmJsonError, RuntimeError) as error:
            raise TitleError("A title could not be generated. Please try again.") from error
        title = clean_title(raw.get("title"))
        if title is None:
            raise TitleError("A title could not be generated. Please try again.")
        return SessionTitle(title=title, summary=clean_summary(raw.get("summary")))


class SessionTitleService:
    def __init__(
        self,
        repository: SessionRepository,
        writer: SessionTitleWriter,
        *,
        messages: int = settings.SESSION_TITLE_MESSAGES,
    ) -> None:
        self._repository = repository
        self._writer = writer
        self._messages = messages

    async def regenerate(self, session_id: UUID) -> SessionRecord:
        """Replace the title and summary with ones written from the latest messages."""
        transcript = await self._repository.title_transcript(session_id, limit=self._messages)
        generated = await self._writer.write(transcript)
        record = await self._repository.save_title(session_id, generated, replace=True)
        app_logger.event("session_title.regenerated", session_id=str(session_id))
        return record


class AutoTitler:
    def __init__(
        self,
        *,
        tasks: TaskSupervisor,
        persistence: SessionRepository,
        writer: SessionTitleWriter,
        send: SendTitle,
        after: int | None = None,
        messages: int | None = None,
    ) -> None:
        self._tasks = tasks
        self._persistence = persistence
        self._writer = writer
        self._send = send
        self._after = after or settings.SESSION_TITLE_AFTER_LEARNER_MESSAGES
        self._messages = messages or settings.SESSION_TITLE_MESSAGES
        self._session_id: UUID | None = None
        self._titled = True
        self._learner_messages = 0
        self._task: asyncio.Task | None = None

    @property
    def task(self) -> asyncio.Task | None:
        return self._task

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def restore(self, session_id: UUID, *, titled: bool, learner_messages: int) -> None:
        """Bind to the database session; a resumed untitled session is named right away."""
        self._session_id = session_id
        self._titled = titled
        self._learner_messages = max(0, learner_messages)
        self._maybe_start()

    def on_learner_message(self) -> None:
        if self._session_id is None:
            return
        self._learner_messages += 1
        self._maybe_start()

    def cancel(self) -> None:
        if self.running:
            self._task.cancel()
        self._task = None

    def _maybe_start(self) -> None:
        if self._titled or self.running or self._learner_messages < self._after:
            return
        self._task = self._tasks.start(self._run(self._session_id))

    async def _run(self, session_id: UUID) -> None:
        """One attempt; a failure is logged and retried on the next learner message."""
        try:
            transcript = await self._persistence.title_transcript(session_id, limit=self._messages)
            generated = await self._writer.write(transcript)
            record = await self._persistence.save_title(session_id, generated, replace=False)
        except asyncio.CancelledError:
            raise
        except (TitleError, PersistenceError) as error:
            app_logger.event(
                "session_title.failed",
                level=logging.WARNING,
                session_id=str(session_id),
                error=type(error).__name__,
            )
            return
        except Exception as error:
            app_logger.error("session_title.failed", exception=error, session_id=str(session_id))
            return
        # Saved now, or titled by the learner meanwhile: either way, never again.
        self._titled = True
        if record is None:
            return
        app_logger.event("session_title.generated", session_id=str(session_id))
        try:
            await self._send(record)
        except Exception as error:
            app_logger.error("session_title.notice_failed", exception=error, session_id=str(session_id))
