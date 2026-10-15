"""Long-term personal memory: facts, goals, preferences and events about the learner.

Every memory has a stable key `<area>.<slug>`, for example `work.profession` or
`interest.travel`. The area decides the kind and category, so the evaluator
only names the key and the two can never disagree. Saying the same thing again
updates the row with that key instead of adding a copy.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

from app.domain.evidence import quoted_from

MemoryKind = Literal["fact", "goal", "preference", "event"]
MEMORY_KINDS: tuple[str, ...] = MemoryKind.__args__

MemoryCategory = Literal[
    "work",
    "education",
    "family_people",
    "location",
    "interests",
    "language_background",
    "life_events",
    "learning",
    "feedback",
]
MEMORY_CATEGORIES: tuple[str, ...] = MemoryCategory.__args__

MemoryStatus = Literal["active", "completed", "past"]
MEMORY_STATUSES: tuple[str, ...] = MemoryStatus.__args__


@dataclass(frozen=True)
class Area:
    kind: MemoryKind
    category: MemoryCategory
    description: str


AREAS: dict[str, Area] = {
    "work": Area("fact", "work", "job, employer, experience, current projects"),
    "education": Area("fact", "education", "studies, degree, field"),
    "people": Area("fact", "family_people", "family, partner, friends, colleagues the learner mentions"),
    "location": Area("fact", "location", "city, country, where they live or come from"),
    "language": Area("fact", "language_background", "native and other languages, English history"),
    "interest": Area("fact", "interests", "hobbies, sports, topics they enjoy"),
    "life": Area("fact", "life_events", "lasting life facts such as a recent move"),
    "event": Area("event", "life_events", "something planned or upcoming, usually with a date"),
    "goal": Area("goal", "learning", "what they want to learn or prepare for in English"),
    "preference": Area("preference", "feedback", "how they want to be taught or corrected"),
}

# Reuse these exact keys for single facts so a new statement updates the old one.
COMMON_KEYS: tuple[str, ...] = (
    "work.profession",
    "work.employer",
    "work.experience_years",
    "education.level",
    "education.field",
    "location.city",
    "location.country",
    "language.native",
)

MEMORY_KEY_PATTERN = re.compile(r"^([a-z]+)\.([a-z0-9_]{1,60})$")


class InvalidMemory(ValueError):
    pass


def area_of(memory_key: str) -> Area:
    match = MEMORY_KEY_PATTERN.fullmatch(memory_key)
    if match is None or match.group(1) not in AREAS:
        raise InvalidMemory(f"Unknown memory key: {memory_key!r}")
    return AREAS[match.group(1)]


def _text(max_length: int) -> Any:
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)]


class PersonalMemoryDraft(BaseModel):
    """One explicit statement about the learner, before it is saved."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    memory_key: _text(80)
    label: _text(80)
    value: _text(300)
    evidence: _text(500)
    event_date: date | None = None

    @field_validator("memory_key", mode="before")
    @classmethod
    def _normalize_key(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("memory_key")
    @classmethod
    def _known_area(cls, value: str) -> str:
        area_of(value)
        return value

    @property
    def area(self) -> Area:
        return area_of(self.memory_key)

    @property
    def kind(self) -> MemoryKind:
        return self.area.kind

    @property
    def category(self) -> MemoryCategory:
        return self.area.category

    def stated_in(self, learner_messages: list[str]) -> bool:
        """True when the evidence is the learner's own words from one of these messages."""
        return any(quoted_from(self.evidence, message) for message in learner_messages)
