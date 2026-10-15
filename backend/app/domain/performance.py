"""Session performance snapshots produced by the evaluator.

The `sessions.performance` column stores `SessionPerformance`: the latest
snapshot and the one before it, both with the same schema. Score changes are
derived by clients and are never stored.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Category = Literal["grammar", "vocabulary", "fluency"]
CATEGORIES: tuple[str, ...] = ("grammar", "vocabulary", "fluency")
MAX_MISTAKES = 8

Score = int | None


@dataclass(frozen=True)
class WindowMessage:
    """A persisted conversation message inside one evaluation batch.

    `assessed` is False for earlier context lines: they help the evaluator
    understand the batch but never produce mistakes or memories.
    """

    role: str  # "user" | "assistant"
    content: str
    sequence_number: int
    assessed: bool = True


class Mistake(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: Category
    said: str = Field(min_length=1, max_length=500)
    better: str = Field(min_length=1, max_length=500)
    why: str = Field(min_length=1, max_length=400)


class Scores(BaseModel):
    model_config = ConfigDict(extra="forbid")

    grammar: Score = Field(default=None, ge=0, le=100)
    vocabulary: Score = Field(default=None, ge=0, le=100)
    fluency: Score = Field(default=None, ge=0, le=100)


class EvaluatorOutput(BaseModel):
    """What the model returns. Evidence (mistakes) comes before scores."""

    model_config = ConfigDict(extra="forbid")

    mistakes: list[Mistake]
    scores: Scores
    summary: str = Field(max_length=800)

    @field_validator("mistakes")
    @classmethod
    def _limit_mistakes(cls, value: list[Mistake]) -> list[Mistake]:
        return value[:MAX_MISTAKES]


class EvaluatorResponse(EvaluatorOutput):
    """The full model response: the stored assessment plus personal memory candidates.

    Memory candidates stay raw here and are validated one by one, so a single bad
    candidate is dropped without discarding the assessment.
    """

    memories: list[dict[str, Any]]


class PerformanceSnapshot(EvaluatorOutput):
    evaluated_through: int = Field(ge=1)
    created_at: datetime


class SessionPerformance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current: PerformanceSnapshot
    previous: PerformanceSnapshot | None = None

    def to_json(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


def evaluator_json_schema() -> dict[str, Any]:
    """Strict structured-output schema for `EvaluatorResponse`.

    Written explicitly rather than generated so it stays within the subset of
    JSON Schema that strict structured outputs accept (every property required,
    no additional properties, nullable scores). Bounds are enforced by Pydantic.
    """
    score = {"type": ["integer", "null"]}
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["mistakes", "scores", "summary", "memories"],
        "properties": {
            "mistakes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["category", "said", "better", "why"],
                    "properties": {
                        "category": {"type": "string", "enum": list(CATEGORIES)},
                        "said": {"type": "string"},
                        "better": {"type": "string"},
                        "why": {"type": "string"},
                    },
                },
            },
            "scores": {
                "type": "object",
                "additionalProperties": False,
                "required": list(CATEGORIES),
                "properties": {category: score for category in CATEGORIES},
            },
            "summary": {"type": "string"},
            "memories": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["memory_key", "label", "value", "evidence", "event_date"],
                    "properties": {
                        "memory_key": {"type": "string"},
                        "label": {"type": "string"},
                        "value": {"type": "string"},
                        "evidence": {"type": "string"},
                        "event_date": {"type": ["string", "null"]},
                    },
                },
            },
        },
    }
