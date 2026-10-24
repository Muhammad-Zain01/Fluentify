"""Evidence-backed practice priorities for a weekly English assessment.

Counts and examples come from verified findings. The writer chooses priorities
and proposes practice goals; goals never represent measured learner accuracy.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.domain.mistakes import PATTERNS
from app.domain.progress import SKILL_KEYS, SKILLS, AnalysedSegment, SkillKey

REPORT_FORMAT_VERSION = 2
REPORT_PROMPT_VERSION = "2026-10-24.3"
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class CoachingExample(_Model):
    session_id: UUID
    quote: Text
    better: Text
    note: Text


class PriorityEvidence(_Model):
    key: str
    label: str
    kind: Literal["mistake_pattern", "skill_observation"]
    skill: SkillKey
    detected_examples: int = Field(ge=1)
    session_count: int = Field(ge=1)
    seen_previously: bool
    examples: list[CoachingExample] = Field(min_length=1, max_length=3)


class PracticeTarget(_Model):
    attempts: int = Field(ge=3, le=20, strict=True)
    successes: int = Field(ge=1, le=20, strict=True)
    criterion: Text

    @model_validator(mode="after")
    def achievable(self) -> PracticeTarget:
        if self.successes > self.attempts:
            raise ValueError("Successful attempts cannot exceed total attempts.")
        return self


class PracticePlan(_Model):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    rationale: Text
    practice_steps: list[Text] = Field(min_length=2, max_length=4)
    minutes: int = Field(ge=3, le=15, strict=True)
    target: PracticeTarget
    next_check: Text


class PriorityDraft(PracticePlan):
    # New coaching is concise; stored historical plans retain their original limits.
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    rationale: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    evidence_key: Text


class PracticePriority(PracticePlan):
    evidence: PriorityEvidence


class CoachingReport(_Model):
    summary: str
    skill_notes: dict[SkillKey, str]
    priorities: list[PracticePriority] = Field(max_length=2)


class ReportDraft(_Model):
    summary: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
    skill_notes: dict[SkillKey, Text]
    priorities: list[PriorityDraft] = Field(max_length=2)

    def resolve(self, evidence: Mapping[str, PriorityEvidence]) -> CoachingReport:
        """Reject invented or repeated evidence instead of silently repairing advice."""
        if set(self.skill_notes) != set(SKILL_KEYS):
            raise ValueError("Every skill needs an assessment note.")
        keys = [priority.evidence_key for priority in self.priorities]
        if len(set(keys)) != len(keys) or any(key not in evidence for key in keys):
            raise ValueError("Each priority must reference distinct supplied evidence.")
        if evidence and not keys:
            raise ValueError("Select at least one supported priority when evidence is available.")
        return CoachingReport(
            summary=self.summary,
            skill_notes=dict(self.skill_notes),
            priorities=[
                PracticePriority(
                    **priority.model_dump(exclude={"evidence_key"}), evidence=evidence[priority.evidence_key]
                )
                for priority in self.priorities
            ],
        )


def report_json_schema() -> dict:
    schema = ReportDraft.model_json_schema()
    # Structured output needs named skill properties, rather than an open-ended map.
    schema["properties"]["skill_notes"] = {
        "type": "object",
        "properties": {key: {"type": "string"} for key in SKILL_KEYS},
        "required": list(SKILL_KEYS),
        "additionalProperties": False,
    }
    return schema


def coaching_evidence(
    segments: Sequence[AnalysedSegment], *, previous_keys: set[str]
) -> dict[str, PriorityEvidence]:
    """Distinct quoted findings per session, never an exhaustive count of errors.

    A mistake and a weakness quoting the same words in the same session are one
    finding. Broader observations remain available for skills such as coherence.
    """
    findings: dict[str, dict[tuple[UUID, str], CoachingExample]] = {}
    labels: dict[str, tuple[str, SkillKey]] = {}
    known_quotes = {
        (segment.session_id, mistake.said) for segment in segments for mistake in segment.analysis.mistakes
    }
    skill_labels = {skill.key: skill.label for skill in SKILLS}
    for segment in segments:
        for mistake in segment.analysis.mistakes:
            pattern = PATTERNS[mistake.pattern]
            key = f"pattern:{mistake.pattern}"
            labels[key] = (pattern.label, pattern.category)
            findings.setdefault(key, {})[(segment.session_id, mistake.said)] = CoachingExample(
                session_id=segment.session_id, quote=mistake.said, better=mistake.better, note=mistake.why
            )
        for weakness in segment.analysis.weaknesses:
            if (segment.session_id, weakness.quote) in known_quotes:
                continue
            key = f"skill:{weakness.skill}"
            labels[key] = (skill_labels[weakness.skill], weakness.skill)
            findings.setdefault(key, {})[(segment.session_id, weakness.quote)] = CoachingExample(
                session_id=segment.session_id,
                quote=weakness.quote,
                better=weakness.better,
                note=weakness.note,
            )
    result = {}
    for key, examples in findings.items():
        label, skill = labels[key]
        result[key] = PriorityEvidence(
            key=key,
            label=label,
            kind="mistake_pattern" if key.startswith("pattern:") else "skill_observation",
            skill=skill,
            detected_examples=len(examples),
            session_count=len({session_id for session_id, _ in examples}),
            seen_previously=key in previous_keys,
            examples=list(examples.values())[:3],
        )
    return dict(
        sorted(result.items(), key=lambda pair: (-pair[1].session_count, -pair[1].detected_examples, pair[0]))
    )
