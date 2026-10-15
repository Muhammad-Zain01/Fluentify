"""Score the learner's recent English with the evaluator prompt.

Owns the evaluator request and output validation only. Scheduling, sockets and
storage belong to PerformanceTracker and SessionRepository.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime

from pydantic import ValidationError

from app import settings
from app.contracts.llm import LlmClient
from app.domain.performance import (
    EvaluatorOutput,
    Mistake,
    PerformanceSnapshot,
    WindowMessage,
    evaluator_json_schema,
)
from app.lib.prompts import PromptLoader

SCHEMA_NAME = "session_performance"
_SPEAKERS = {"user": "learner", "assistant": "tutor"}


class EvaluationError(RuntimeError):
    """The model output could not be turned into a valid snapshot."""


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

    async def evaluate(
        self, window: list[WindowMessage], previous: PerformanceSnapshot | None
    ) -> PerformanceSnapshot:
        learner_lines = [message.content for message in window if message.role == "user"]
        if not learner_lines:
            raise EvaluationError("The evaluation window has no learner messages.")
        raw = await self._llm.complete_json(
            self._prompt.load(),
            [{"role": "user", "content": build_request(window, previous)}],
            evaluator_json_schema(),
            schema_name=SCHEMA_NAME,
            timeout=self._timeout,
        )
        try:
            output = EvaluatorOutput.model_validate(raw)
        except ValidationError as error:
            raise EvaluationError(
                f"The evaluator output did not match the schema: {error.error_count()} errors"
            ) from error
        return PerformanceSnapshot(
            mistakes=verified_mistakes(output.mistakes, learner_lines),
            scores=output.scores,
            summary=output.summary.strip(),
            evaluated_through=max(message.sequence_number for message in window),
            created_at=datetime.now(UTC),
        )


def build_request(window: list[WindowMessage], previous: PerformanceSnapshot | None) -> str:
    if previous is None:
        previous_text = "none"
    else:
        previous_text = json.dumps(
            {"scores": previous.scores.model_dump(), "summary": previous.summary}, ensure_ascii=False
        )
    conversation = "\n".join(
        f"{_SPEAKERS.get(message.role, message.role)}: {' '.join(message.content.split())}"
        for message in window
    )
    return f"Previous assessment: {previous_text}\n\nRecent conversation:\n{conversation}"


def verified_mistakes(mistakes: list[Mistake], learner_lines: list[str]) -> list[Mistake]:
    """Keep only mistakes whose quote actually appears in a learner message."""
    sources = [_normalise(line) for line in learner_lines]
    return [
        mistake
        for mistake in mistakes
        if (quote := _normalise(mistake.said)) and any(quote in source for source in sources)
    ]


def _normalise(text: str) -> str:
    text = re.sub(r"[^\w\s']", " ", text.lower().replace("’", "'"))
    return " ".join(text.split())
