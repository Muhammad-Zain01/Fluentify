"""Score the learner's new messages and collect personal memories in one call.

Owns the evaluator request and output validation only. Scheduling, sockets and
storage belong to PerformanceTracker and SessionRepository.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from pydantic import ValidationError

from app import settings
from app.contracts.llm import LlmClient
from app.domain.evidence import quoted_from
from app.domain.memory import AREAS, COMMON_KEYS, PersonalMemoryDraft
from app.domain.performance import (
    EvaluatorResponse,
    Mistake,
    PerformanceSnapshot,
    WindowMessage,
    evaluator_json_schema,
)
from app.lib.logger import app_logger
from app.lib.prompts import PromptLoader

SCHEMA_NAME = "session_performance"
MEMORY_AREAS_PLACEHOLDER = "{{MEMORY_AREAS}}"
_SPEAKERS = {"user": "learner", "assistant": "tutor"}


class EvaluationError(RuntimeError):
    """The model output could not be turned into a valid snapshot."""


@dataclass(frozen=True)
class Evaluation:
    """A validated assessment of one batch and the personal memories it supports."""

    snapshot: PerformanceSnapshot
    memories: list[PersonalMemoryDraft] = field(default_factory=list)


class PerformanceEvaluator:
    def __init__(
        self,
        llm: LlmClient,
        *,
        prompt: PromptLoader | None = None,
        timeout: float = settings.PERFORMANCE_TIMEOUT_SECONDS,
    ) -> None:
        self._timeout = timeout
        self._llm = llm
        self._prompt = prompt or PromptLoader("evaluator")

    async def evaluate(self, batch: list[WindowMessage], previous: PerformanceSnapshot | None) -> Evaluation:
        assessed = [message for message in batch if message.assessed]
        learner_lines = [message.content for message in assessed if message.role == "user"]
        if not learner_lines:
            raise EvaluationError("The evaluation batch has no new learner messages.")
        raw = await self._llm.complete_json(
            system_prompt(self._prompt.load()),
            [{"role": "user", "content": build_request(batch, previous)}],
            evaluator_json_schema(),
            schema_name=SCHEMA_NAME,
            timeout=self._timeout,
        )
        try:
            output = EvaluatorResponse.model_validate(raw)
        except ValidationError as error:
            raise EvaluationError(
                f"The evaluator output did not match the schema: {error.error_count()} errors"
            ) from error
        snapshot = PerformanceSnapshot(
            mistakes=verified_mistakes(output.mistakes, learner_lines),
            scores=output.scores,
            summary=output.summary.strip(),
            evaluated_through=max(message.sequence_number for message in assessed),
            created_at=datetime.now(UTC),
        )
        return Evaluation(snapshot, verified_memories(output.memories, learner_lines))


def system_prompt(template: str) -> str:
    """The evaluator prompt with the memory key areas filled in from the domain."""
    if MEMORY_AREAS_PLACEHOLDER not in template:
        raise RuntimeError(f"backend/prompts/evaluator.md must contain {MEMORY_AREAS_PLACEHOLDER}.")
    areas = "\n".join(f"- `{name}.<slug>`: {area.description}" for name, area in AREAS.items())
    common = ", ".join(f"`{key}`" for key in COMMON_KEYS)
    return template.replace(
        MEMORY_AREAS_PLACEHOLDER, f"{areas}\n\nFor these facts, always use exactly these keys: {common}."
    )


def _line(message: WindowMessage) -> str:
    return f"{_SPEAKERS.get(message.role, message.role)}: {' '.join(message.content.split())}"


def build_request(
    batch: list[WindowMessage], previous: PerformanceSnapshot | None, *, today: date | None = None
) -> str:
    if previous is None:
        previous_text = "none"
    else:
        previous_text = json.dumps(
            {"scores": previous.scores.model_dump(), "summary": previous.summary}, ensure_ascii=False
        )
    context = "\n".join(_line(message) for message in batch if not message.assessed) or "none"
    new = "\n".join(_line(message) for message in batch if message.assessed)
    # The date lets the model turn "next Tuesday" into an event date.
    return (
        f"Today's date: {(today or datetime.now(UTC).date()).isoformat()}\n\n"
        f"Previous assessment: {previous_text}\n\n"
        f"Earlier conversation (context only, already assessed):\n{context}\n\n"
        f"New conversation to assess:\n{new}"
    )


def verified_mistakes(mistakes: list[Mistake], learner_lines: list[str]) -> list[Mistake]:
    """Keep only mistakes whose quote actually appears in a learner message."""
    return [mistake for mistake in mistakes if any(quoted_from(mistake.said, line) for line in learner_lines)]


def verified_memories(candidates: list[dict], learner_lines: list[str]) -> list[PersonalMemoryDraft]:
    """Valid memories the learner actually stated, one per key (the last statement wins)."""
    memories: dict[str, PersonalMemoryDraft] = {}
    rejected = 0
    for candidate in candidates:
        try:
            memory = PersonalMemoryDraft.model_validate(candidate)
        except ValidationError:
            rejected += 1
            continue
        if not memory.stated_in(learner_lines):
            rejected += 1
            continue
        memories[memory.memory_key] = memory
    if rejected:
        app_logger.event("memory.candidates.rejected", count=rejected, level=logging.WARNING)
    return list(memories.values())
