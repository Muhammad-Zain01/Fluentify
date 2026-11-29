"""The weekly study plan: what is strong, what to fix first, and how to split practice time.

Counts and quotes come from verified findings, and time shares are computed in
code. The writer only chooses among supplied evidence and words the advice:
broad focus areas that group related mistakes, never one area per tiny rule.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Literal
from uuid import UUID

from pydantic import Field

from app.domain.mistakes import PATTERNS
from app.domain.progress import SKILL_KEYS, SKILLS, AnalysedSegment, SkillKey, SkillResult
from app.domain.text import FrozenModel, bounded_text

REPORT_PROMPT_VERSION = "2026-10-24.4"
MAX_FOCUS_AREAS = 3
MAX_STRENGTHS = 2
MAX_EVIDENCE_PER_AREA = 4
MAX_STRENGTH_QUOTES = 2
# Relative practice time by role; shares are rounded to 5% and always sum to 100.
ROLE_WEIGHTS = {"first_focus": 4, "focus": 3, "steady": 2, "strength": 1}


class CoachingExample(FrozenModel):
    session_id: UUID
    quote: bounded_text(500)
    better: bounded_text(500)
    note: bounded_text(500)


class FocusEvidence(FrozenModel):
    """One verified finding a focus area is built on: a mistake pattern or a skill observation."""

    key: str
    label: str
    kind: Literal["mistake_pattern", "skill_observation"]
    skill: SkillKey
    detected_examples: int = Field(ge=1)
    session_count: int = Field(ge=1)
    seen_previously: bool
    examples: list[CoachingExample] = Field(min_length=1, max_length=3)


class StrengthQuote(FrozenModel):
    session_id: UUID
    quote: bounded_text(500)
    note: bounded_text(300)


class SkillPlan(FrozenModel):
    skill: SkillKey
    role: Literal["strength", "steady", "focus"]
    # Suggested share of practice time, in percent.
    time_share: int = Field(ge=0, le=100)
    action: bounded_text(120)


class Strength(FrozenModel):
    skill: SkillKey
    title: bounded_text(80)
    detail: bounded_text(200)
    quotes: list[StrengthQuote] = Field(min_length=1, max_length=MAX_STRENGTH_QUOTES)


class FocusArea(FrozenModel):
    skill: SkillKey
    title: bounded_text(80)
    why: bounded_text(200)
    practice: list[bounded_text(200)] = Field(min_length=2, max_length=3)
    evidence: list[FocusEvidence] = Field(min_length=1, max_length=MAX_EVIDENCE_PER_AREA)


class StudyPlan(FrozenModel):
    summary: str
    skill_notes: dict[SkillKey, str]
    skill_plan: list[SkillPlan]
    strengths: list[Strength] = Field(max_length=MAX_STRENGTHS)
    focus_areas: list[FocusArea] = Field(max_length=MAX_FOCUS_AREAS)


# ---------------------------------------------------------------------------
# What the writer returns; resolved against verified evidence before saving
# ---------------------------------------------------------------------------


class SkillDraft(FrozenModel):
    note: bounded_text(300)
    action: bounded_text(120)


class StrengthDraft(FrozenModel):
    skill: SkillKey
    title: bounded_text(80)
    detail: bounded_text(200)


class FocusDraft(FrozenModel):
    skill: SkillKey
    title: bounded_text(80)
    why: bounded_text(200)
    practice: list[bounded_text(200)] = Field(min_length=2, max_length=3)
    evidence_keys: list[str] = Field(min_length=1, max_length=MAX_EVIDENCE_PER_AREA)


class StudyPlanDraft(FrozenModel):
    summary: bounded_text(240)
    skills: dict[SkillKey, SkillDraft]
    strengths: list[StrengthDraft] = Field(max_length=MAX_STRENGTHS)
    focus_areas: list[FocusDraft] = Field(max_length=MAX_FOCUS_AREAS)

    def resolve(
        self,
        skills: Sequence[SkillResult],
        evidence: Mapping[str, FocusEvidence],
        strength_quotes: Mapping[str, list[StrengthQuote]],
    ) -> StudyPlan:
        """Reject invented evidence or contradictory roles instead of silently repairing advice."""
        if set(self.skills) != set(SKILL_KEYS):
            raise ValueError("Every skill needs a note and an action.")
        keys = [key for area in self.focus_areas for key in area.evidence_keys]
        if len(set(keys)) != len(keys) or any(key not in evidence for key in keys):
            raise ValueError("Each focus area must group distinct supplied evidence.")
        if evidence and not self.focus_areas:
            raise ValueError("Choose at least one focus area when evidence is available.")
        focus = [area.skill for area in self.focus_areas]
        strong = [item.skill for item in self.strengths]
        if len(set(strong)) != len(strong) or set(strong) & set(focus):
            raise ValueError("A skill is either a strength or a focus, once.")
        if any(skill not in strength_quotes for skill in strong):
            raise ValueError("Each strength needs verified quotes for its skill.")
        return StudyPlan(
            summary=self.summary,
            skill_notes={key: draft.note for key, draft in self.skills.items()},
            skill_plan=skill_plan(
                skills, {key: draft.action for key, draft in self.skills.items()}, focus, strong
            ),
            strengths=[
                Strength(**item.model_dump(), quotes=strength_quotes[item.skill][:MAX_STRENGTH_QUOTES])
                for item in self.strengths
            ],
            focus_areas=[
                FocusArea(
                    **area.model_dump(exclude={"evidence_keys"}),
                    evidence=[evidence[key] for key in area.evidence_keys],
                )
                for area in self.focus_areas
            ],
        )


def report_json_schema() -> dict:
    schema = StudyPlanDraft.model_json_schema()
    # Structured output needs named skill properties, rather than an open-ended map.
    schema["properties"]["skills"] = {
        "type": "object",
        "properties": {key: {"$ref": "#/$defs/SkillDraft"} for key in SKILL_KEYS},
        "required": list(SKILL_KEYS),
        "additionalProperties": False,
    }
    return schema


def skill_plan(
    skills: Sequence[SkillResult],
    actions: Mapping[str, str],
    focus: Sequence[str],
    strengths: Sequence[str],
) -> list[SkillPlan]:
    """Each skill's role and share of practice time, biggest share first.

    Focus skills get the most time (the first focus area most of all), strengths the least.
    """
    roles: dict[str, str] = {}
    weights: dict[str, int] = {}
    for skill in skills:
        if skill.key in focus:
            roles[skill.key] = "focus"
            weights[skill.key] = ROLE_WEIGHTS["first_focus" if skill.key == focus[0] else "focus"]
        elif skill.key in strengths:
            roles[skill.key] = "strength"
            weights[skill.key] = ROLE_WEIGHTS["strength"]
        else:
            roles[skill.key] = "steady"
            weights[skill.key] = ROLE_WEIGHTS["steady"]
    shares = _shares(weights)
    # Equal shares keep the focus areas' order, then the usual skill order.
    order = {key: index for index, key in enumerate(dict.fromkeys([*focus, *SKILL_KEYS]))}
    return sorted(
        (
            SkillPlan(skill=key, role=roles[key], time_share=shares[key], action=actions[key])
            for key in weights
        ),
        key=lambda item: (-item.time_share, order[item.skill]),
    )


def _shares(weights: Mapping[str, int]) -> dict[str, int]:
    """Percent per key in steps of 5, summing to exactly 100."""
    total = sum(weights.values())
    if not total:
        return {key: 0 for key in weights}
    exact = {key: weight * 100 / total for key, weight in weights.items()}
    shares = {key: int(value // 5) * 5 for key, value in exact.items()}
    # Hand out the remaining steps to the largest remainders.
    for key in sorted(exact, key=lambda item: -(exact[item] - shares[item]))[
        : (100 - sum(shares.values())) // 5
    ]:
        shares[key] += 5
    return shares


def coaching_evidence(
    segments: Sequence[AnalysedSegment], *, previous_keys: set[str]
) -> dict[str, FocusEvidence]:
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
        result[key] = FocusEvidence(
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


def strength_evidence(segments: Sequence[AnalysedSegment]) -> dict[str, list[StrengthQuote]]:
    """Verified quotes showing what went well, per skill, most-quoted skills first."""
    quotes: dict[str, dict[tuple[UUID, str], StrengthQuote]] = {}
    for segment in segments:
        for strength in segment.analysis.strengths:
            quotes.setdefault(strength.skill, {})[(segment.session_id, strength.quote)] = StrengthQuote(
                session_id=segment.session_id, quote=strength.quote, note=strength.note
            )
    return {
        skill: list(items.values()) for skill, items in sorted(quotes.items(), key=lambda pair: -len(pair[1]))
    }
