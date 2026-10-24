"""Live vocabulary suggestions for one voice session.

After each tutor reply a background task runs, and the conversation never waits for it:

1. A cheap model describes the situation being discussed and the learner's likely
   next reply. When the topic has not changed, the current words stay.
2. That description is embedded, and the saved items closest in meaning are found.
3. The cheap model picks the few that fit the learner's next reply, with an example.

Suggestions are saved on the session and sent to the client. Any failure keeps the
current words and is logged. Words the learner uses are ticked and left out of
later searches in the same session.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from uuid import UUID

from app import settings
from app.contracts.conversation import HistoryMessage
from app.contracts.llm import EmbeddingError, LlmClient, LlmJsonError
from app.contracts.persistence import PersistenceError
from app.contracts.vocabulary import VocabularyCandidate, VocabularyError
from app.domain.vocabulary_suggestions import (
    SuggestedWord,
    SuggestionState,
    clean_example,
    clean_scenario,
)
from app.lib.logger import app_logger
from app.lib.prompts import PromptLoader
from app.lib.tasks import TaskSupervisor
from app.repositories.sessions import SessionRepository
from app.repositories.vocabulary import VocabularyRepository
from app.services.vocabulary.embeddings import VocabularyEmbeddings

SendSuggestions = Callable[[dict], Awaitable[None]]
SendRegeneration = Callable[[str, str | None], Awaitable[None]]
_SPEAKERS = {"user": "learner", "assistant": "tutor"}
# Caps include the model's reasoning, not just the short JSON answer.
SCENARIO_MAX_TOKENS = 1500
PICKS_MAX_TOKENS = 2500


def scenario_json_schema() -> dict:
    text = {"type": "string"}
    return {
        "type": "object",
        "properties": {"scenario": text, "likely_reply": text, "topic_changed": {"type": "boolean"}},
        "required": ["scenario", "likely_reply", "topic_changed"],
        "additionalProperties": False,
    }


def picks_json_schema() -> dict:
    text = {"type": "string"}
    return {
        "type": "object",
        "properties": {
            "picks": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"id": text, "example": text},
                    "required": ["id", "example"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["picks"],
        "additionalProperties": False,
    }


def build_transcript(messages: list[HistoryMessage]) -> str:
    return "\n".join(
        f"{_SPEAKERS.get(message['role'], message['role'])}: {' '.join(message['content'].split())}"
        for message in messages
        if message["content"].strip()
    )


def candidate_lines(candidates: dict[str, VocabularyCandidate]) -> str:
    return "\n".join(
        f"{key} | {item['term']} | {item['part_of_speech'] or item['item_type'].replace('_', ' ')} | "
        f"{item['definition']}{' (practising)' if item['is_active'] else ''}"
        for key, item in candidates.items()
    )


class SuggestionError(RuntimeError):
    """The model's answer could not be used."""


class VocabularySuggester:
    def __init__(
        self,
        *,
        tasks: TaskSupervisor,
        llm: LlmClient,
        embeddings: VocabularyEmbeddings,
        vocabulary: VocabularyRepository,
        persistence: SessionRepository,
        send: SendSuggestions,
        send_regeneration: SendRegeneration,
        model: str | None = None,
        messages: int | None = None,
        shortlist: int | None = None,
        max_picks: int | None = None,
        timeout: float | None = None,
    ) -> None:
        self._tasks = tasks
        self._llm = llm
        self._embeddings = embeddings
        self._vocabulary = vocabulary
        self._persistence = persistence
        self._send = send
        self._send_regeneration = send_regeneration
        self._regenerating = False
        self._model = model or settings.VOCABULARY_SUGGEST_MODEL
        self._messages = messages or settings.VOCABULARY_SUGGEST_MESSAGES
        self._shortlist = shortlist or settings.VOCABULARY_SHORTLIST
        self._max_picks = max_picks or settings.VOCABULARY_SUGGESTIONS_MAX
        self._timeout = timeout or settings.VOCABULARY_SUGGEST_TIMEOUT_SECONDS
        self._scenario_prompt = PromptLoader("vocabulary_scenario")
        self._picks_prompt = PromptLoader("vocabulary_suggestions")
        self._session_id: UUID | None = None
        self.state = SuggestionState()
        self._task: asyncio.Task | None = None
        # Last step reached by the running update, for failure logs.
        self._stage = "scenario"

    @property
    def task(self) -> asyncio.Task | None:
        return self._task

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def current(self) -> list[dict]:
        """Suggested words the learner has not used yet, for the tutor's context."""
        return [item.model_dump(mode="json") for item in self.state.items if not item.used]

    def restore(self, session_id: UUID, stored: object) -> dict | None:
        """Bind to the database session; returns its saved suggestions for the client, if any."""
        self.cancel()
        self._session_id = session_id
        self.state = SuggestionState.stored(stored) or SuggestionState()
        return self.state.client() if self.state.items else None

    def on_reply(self, messages: list[HistoryMessage]) -> None:
        """A tutor reply was saved: update the suggestions from the latest messages."""
        if self._session_id is None or self._regenerating:
            return
        # Only the newest conversation matters; an update still running is out of date.
        self.cancel()
        self._task = self._tasks.start(self._run(self._session_id, messages[-self._messages :]))

    def regenerate(self, messages: list[HistoryMessage]) -> None:
        """Find different words for the current conversation, even on the same topic."""
        if self._session_id is None or self._regenerating:
            return
        self.cancel()
        self._regenerating = True
        self._task = self._tasks.start(
            self._run(self._session_id, messages[-self._messages :], regenerate=True)
        )

    def on_learner_message(self, text: str) -> None:
        """Tick suggested words the learner just used, then save and send in the background."""
        if self._session_id is None or not self.state.mark_used(text):
            return
        state = self.state.model_copy(deep=True)
        self._tasks.start(self._publish(self._session_id, state))

    def cancel(self) -> None:
        if self.running:
            self._task.cancel()
        self._task = None
        self._regenerating = False

    async def _run(
        self, session_id: UUID, messages: list[HistoryMessage], *, regenerate: bool = False
    ) -> None:
        self._stage = "scenario"
        try:
            if regenerate:
                await self._send_regeneration("running", None)
            updated = await self._suggest(messages, regenerate=regenerate)
            if regenerate:
                if updated is None:
                    await self._send_regeneration(
                        "empty", "No new matching words were found. Your current words are kept."
                    )
                    return
                self._stage = "save"
                # A manual refresh succeeds only after its new words are durably saved.
                await self._persistence.save_vocabulary_state(session_id, updated.to_json())
            if updated is not None:
                self.state = updated
                app_logger.event(
                    "vocabulary.suggestions.updated", session_id=str(session_id), items=len(updated.items)
                )
                if regenerate:
                    await self._send(updated.client())
                    await self._send_regeneration("completed", None)
                else:
                    await self._publish(session_id, updated.model_copy(deep=True))
        except asyncio.CancelledError:
            raise
        except (LlmJsonError, EmbeddingError, VocabularyError, PersistenceError, SuggestionError) as error:
            app_logger.event(
                "vocabulary.suggestions.failed",
                level=logging.WARNING,
                session_id=str(session_id),
                stage=self._stage,
                error=type(error).__name__,
            )
            if regenerate:
                await self._send_regeneration("error", "Could not regenerate vocabulary. Please try again.")
            return
        except Exception as error:
            app_logger.error(
                "vocabulary.suggestions.failed",
                exception=error,
                session_id=str(session_id),
                stage=self._stage,
            )
            if regenerate:
                await self._send_regeneration("error", "Could not regenerate vocabulary. Please try again.")
            return
        finally:
            if regenerate and self._task is asyncio.current_task():
                self._regenerating = False

    async def _suggest(
        self, messages: list[HistoryMessage], *, regenerate: bool = False
    ) -> SuggestionState | None:
        """New suggestions, or None to keep the current ones."""
        if not any(message["role"] == "user" and message["content"].strip() for message in messages):
            return None
        transcript = build_transcript(messages)
        previous = self.state
        raw = await self._llm.complete_json(
            self._scenario_prompt.load(),
            [
                {
                    "role": "user",
                    "content": f"Previous scenario: {previous.scenario or 'none'}\n\n{transcript}",
                }
            ],
            scenario_json_schema(),
            schema_name="vocabulary_scenario",
            timeout=self._timeout,
            model=self._model,
            max_tokens=SCENARIO_MAX_TOKENS,
        )
        scenario = clean_scenario(raw.get("scenario"))
        if scenario is None:
            raise SuggestionError("The scenario was empty.")
        if not regenerate and previous.items and raw.get("topic_changed") is False:
            return None
        likely_reply = clean_example(raw.get("likely_reply")) or ""

        self._stage = "embed"
        vector = await self._embeddings.query(f"{scenario}\n{likely_reply}".strip())
        self._stage = "search"
        excluded = list(previous.used_ids)
        if regenerate:
            excluded = list(dict.fromkeys([*excluded, *(item.id for item in previous.items)]))
        found = await self._vocabulary.closest(
            vector, model=self._embeddings.model, limit=self._shortlist, exclude=excluded
        )
        if not found:
            return None
        # Short keys keep the request small and make invented ids easy to reject.
        candidates = {f"w{index}": item for index, item in enumerate(found, start=1)}

        self._stage = "pick"
        raw = await self._llm.complete_json(
            self._picks_prompt.load().replace("{max_picks}", str(self._max_picks)),
            [
                {
                    "role": "user",
                    "content": f"Scenario: {scenario}\nLikely reply: {likely_reply}\n\n"
                    f"Conversation:\n{transcript}\n\nCandidates:\n{candidate_lines(candidates)}",
                }
            ],
            picks_json_schema(),
            schema_name="vocabulary_suggestions",
            timeout=self._timeout,
            model=self._model,
            max_tokens=PICKS_MAX_TOKENS,
        )
        items = self._picked(raw.get("picks"), candidates)
        if not items:
            return None
        # Words ticked while this update ran stay ticked and excluded.
        items = [item for item in items if item.id not in self.state.used_ids]
        if not items:
            return None
        return SuggestionState(scenario=scenario, items=items, used_ids=list(self.state.used_ids))

    def _picked(self, picks: object, candidates: dict[str, VocabularyCandidate]) -> list[SuggestedWord]:
        """Known, distinct picks in the model's order, at most the configured number."""
        items: list[SuggestedWord] = []
        chosen: set[str] = set()
        for pick in picks if isinstance(picks, list) else []:
            key = str(pick.get("id") or "").strip() if isinstance(pick, dict) else ""
            candidate = candidates.get(key)
            if candidate is None or key in chosen:
                continue
            chosen.add(key)
            items.append(
                SuggestedWord(
                    id=candidate["id"],
                    term=candidate["term"],
                    item_type=candidate["item_type"],
                    part_of_speech=candidate["part_of_speech"],
                    definition=candidate["definition"],
                    example=clean_example(pick.get("example")),
                )
            )
            if len(items) == self._max_picks:
                break
        return items

    async def _publish(self, session_id: UUID, state: SuggestionState) -> None:
        """Save, then send; a failure is logged and the next update tries again."""
        try:
            await self._persistence.save_vocabulary_state(session_id, state.to_json())
        except PersistenceError as error:
            app_logger.event(
                "vocabulary.suggestions.save_failed",
                level=logging.WARNING,
                session_id=str(session_id),
                error=type(error).__name__,
            )
        try:
            await self._send(state.client())
        except Exception as error:
            app_logger.error(
                "vocabulary.suggestions.notice_failed", exception=error, session_id=str(session_id)
            )
