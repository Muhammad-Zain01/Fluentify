"""Weekly progress: skills, the CEFR scale, exact metrics and score aggregation.

A weekly report is built from many segment analyses (one LLM call each). The
LLM judges each segment; the functions here turn those judgements into the
final numbers, so the numbers are deterministic, explainable and never
invented by the model that writes the report text.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.domain.evidence import quoted_from
from app.domain.mistakes import PATTERN_KEYS, PATTERNS

# ---------------------------------------------------------------------------
# Skills
# ---------------------------------------------------------------------------

SkillKey = Literal["grammar", "vocabulary", "naturalness", "coherence", "fluency"]


@dataclass(frozen=True)
class Skill:
    key: SkillKey
    label: str
    description: str


# The single list of scored skills. Prompts, schemas and the frontend follow it.
SKILLS: tuple[Skill, ...] = (
    Skill("grammar", "Grammar", "Accuracy and variety of sentence structures."),
    Skill("vocabulary", "Vocabulary", "Range and precision of the words chosen."),
    Skill("naturalness", "Naturalness", "Idiomatic, native-like phrasing and word combinations."),
    Skill("coherence", "Coherence", "Organisation of ideas and how they are linked."),
    Skill("fluency", "Fluency", "Complete thoughts, few restarts or fillers, and extended answers."),
)
SKILL_KEYS: tuple[str, ...] = tuple(skill.key for skill in SKILLS)

# ---------------------------------------------------------------------------
# CEFR scale: a decimal from 1.00 (start of A1) to 6.99 (top of C2)
# ---------------------------------------------------------------------------

CEFR_MIN = 1.0
CEFR_MAX = 6.99


@dataclass(frozen=True)
class CefrBand:
    code: str
    name: str


CEFR_BANDS: tuple[CefrBand, ...] = (
    CefrBand("A1", "Beginner"),
    CefrBand("A2", "Elementary"),
    CefrBand("B1", "Intermediate"),
    CefrBand("B2", "Upper intermediate"),
    CefrBand("C1", "Advanced"),
    CefrBand("C2", "Proficient"),
)


def clamp_cefr(value: float) -> float:
    return round(min(CEFR_MAX, max(CEFR_MIN, value)), 2)


def cefr_band(value: float) -> CefrBand:
    """The level a CEFR decimal falls in: 4.35 is B2."""
    return CEFR_BANDS[int(clamp_cefr(value)) - 1]


def cefr_progress(value: float) -> int:
    """Percent through the current level, 0–99: 4.35 is 35% through B2."""
    value = clamp_cefr(value)
    return min(99, int(round((value - math.floor(value)) * 100)))


# A displayed level changes only after two reports at least this far apart agree.
LEVEL_CONFIRMATION = timedelta(days=3)


@dataclass(frozen=True)
class PastReport:
    completed_at: datetime
    cefr: float
    display_cefr: float


def displayed_cefr(raw: float, now: datetime, previous: Sequence[PastReport]) -> float:
    """The value shown on the level card, without flipping between levels.

    The shown level moves to a new band only when this report and an earlier
    report at least LEVEL_CONFIRMATION old both measure that band. Until then
    the value stays at the edge of the previously shown level.
    """
    raw = clamp_cefr(raw)
    if not previous:
        return raw
    shown = math.floor(previous[0].display_cefr)
    measured = math.floor(raw)
    if measured == shown:
        return raw
    confirmed = any(
        math.floor(report.cefr) == measured and now - report.completed_at >= LEVEL_CONFIRMATION
        for report in previous
    )
    if confirmed:
        return raw
    return round(shown + 0.99, 2) if measured > shown else float(shown)


# ---------------------------------------------------------------------------
# Evidence needed for a report
# ---------------------------------------------------------------------------

REPORT_PERIOD = timedelta(days=7)
MIN_LEARNER_MESSAGES = 20
MIN_LEARNER_WORDS = 300
# Segments with fewer learner messages are merged with a neighbour or skipped.
MIN_SEGMENT_LEARNER_MESSAGES = 3
# Earlier messages repeated at the start of a split segment, as context only.
SEGMENT_CONTEXT_MESSAGES = 2
# A report fails rather than mislead when segments holding more than this share of
# the learner's words could not be analysed.
MAX_UNANALYSED_SHARE = 0.3


# ---------------------------------------------------------------------------
# Exact metrics from learner text (no LLM)
# ---------------------------------------------------------------------------

_WORD = re.compile(r"[a-z]+(?:'[a-z]+)?")
FILLERS = frozenset({"uh", "um", "er", "erm", "hmm", "uhm", "umm"})
TTR_WINDOW = 50


def words(text: str) -> list[str]:
    return _WORD.findall(text.lower().replace("’", "'"))


def filler_rate(tokens: Sequence[str]) -> float:
    """Fillers per 100 words."""
    if not tokens:
        return 0.0
    return round(100 * sum(token in FILLERS for token in tokens) / len(tokens), 1)


def vocabulary_variety(tokens: Sequence[str], window: int = TTR_WINDOW) -> float | None:
    """Moving-average type–token ratio (0–1), stable for any text length. Fillers are ignored."""
    content = [token for token in tokens if token not in FILLERS]
    if len(content) < window:
        return round(len(set(content)) / len(content), 3) if content else None
    ratios = [
        len(set(content[start : start + window])) / window for start in range(len(content) - window + 1)
    ]
    return round(sum(ratios) / len(ratios), 3)


def _inflected(word: str) -> str:
    """A pattern for a word and its regular endings: look → looks, looked, looking."""
    if word.endswith("e") and len(word) > 3:
        return re.escape(word[:-1]) + r"(?:e|es|ed|ing)"
    return re.escape(word) + r"(?:s|es|ed|ing)?"


def practice_words_used(learner_texts: Iterable[str], terms: Iterable[str]) -> list[str]:
    """Practice terms that appear in learner text as whole words, allowing regular endings."""
    corpus = " ".join(" ".join(words(text)) for text in learner_texts)
    used = []
    for term in terms:
        parts = words(term)
        if parts and re.search(r"\b" + r"\s+".join(_inflected(part) for part in parts) + r"\b", corpus):
            used.append(term)
    return used


@dataclass(frozen=True)
class TextMetrics:
    learner_messages: int
    learner_words: int
    words_per_message: float
    filler_rate: float
    vocabulary_variety: float | None


def text_metrics(learner_texts: Sequence[str]) -> TextMetrics:
    tokens = [token for text in learner_texts for token in words(text)]
    count = len(learner_texts)
    return TextMetrics(
        learner_messages=count,
        learner_words=len(tokens),
        words_per_message=round(len(tokens) / count, 1) if count else 0.0,
        filler_rate=filler_rate(tokens),
        vocabulary_variety=vocabulary_variety(tokens),
    )


# ---------------------------------------------------------------------------
# Segment analysis: the structured output of one LLM call per segment
# ---------------------------------------------------------------------------

Evidence = Literal["low", "medium", "high"]
EVIDENCE_WEIGHT: dict[str, float] = {"low": 0.5, "medium": 1.0, "high": 1.2}

MAX_STRENGTHS = 3
MAX_WEAKNESSES = 5
MAX_MISTAKES = 10
MAX_VOCABULARY_NOTES = 5
MAX_TOPICS = 5


def _text(max_length: int) -> Any:
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SkillJudgement(_Model):
    score: float | None
    cefr: float | None
    note: str = Field(max_length=400)

    @field_validator("score")
    @classmethod
    def _score_range(cls, value: float | None) -> float | None:
        return None if value is None else round(min(100.0, max(0.0, value)), 1)

    @field_validator("cefr")
    @classmethod
    def _cefr_range(cls, value: float | None) -> float | None:
        return None if value is None else clamp_cefr(value)


class Strength(_Model):
    skill: SkillKey
    quote: _text(500)
    note: _text(300)


class Weakness(_Model):
    skill: SkillKey
    quote: _text(500)
    better: _text(500)
    note: _text(300)


class SegmentMistake(_Model):
    pattern: str
    said: _text(500)
    better: _text(500)
    why: _text(300)


class VocabularyNote(_Model):
    word: _text(80)
    note: Literal["used well", "misused", "could use"]


class SegmentAnalysis(_Model):
    evidence: Evidence
    skills: dict[SkillKey, SkillJudgement]
    strengths: list[Strength]
    weaknesses: list[Weakness]
    mistakes: list[SegmentMistake]
    vocabulary_notes: list[VocabularyNote]
    topics: list[_text(60)]
    summary: str = Field(max_length=600)

    @field_validator("skills")
    @classmethod
    def _every_skill(cls, value: dict[str, SkillJudgement]) -> dict[str, SkillJudgement]:
        if set(value) != set(SKILL_KEYS):
            raise ValueError("Every skill must be judged.")
        return value

    def verified(self, learner_texts: Sequence[str]) -> SegmentAnalysis:
        """Keep only quotes the learner really said and known mistake patterns, within limits."""

        def said(quote: str) -> bool:
            return any(quoted_from(quote, text) for text in learner_texts)

        return self.model_copy(
            update={
                "strengths": [item for item in self.strengths if said(item.quote)][:MAX_STRENGTHS],
                "weaknesses": [item for item in self.weaknesses if said(item.quote)][:MAX_WEAKNESSES],
                "mistakes": [
                    item for item in self.mistakes if item.pattern in PATTERN_KEYS and said(item.said)
                ][:MAX_MISTAKES],
                "vocabulary_notes": self.vocabulary_notes[:MAX_VOCABULARY_NOTES],
                "topics": self.topics[:MAX_TOPICS],
            }
        )


def _nullable(kind: str) -> dict[str, Any]:
    return {"type": [kind, "null"]}


def _object(properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(properties),
        "properties": properties,
    }


def _array(item: dict[str, Any]) -> dict[str, Any]:
    return {"type": "array", "items": item}


def segment_json_schema() -> dict[str, Any]:
    """Strict structured-output schema for `SegmentAnalysis`; bounds are enforced in Pydantic."""
    skill = _object({"score": _nullable("number"), "cefr": _nullable("number"), "note": {"type": "string"}})
    skill_key = {"type": "string", "enum": list(SKILL_KEYS)}
    return _object(
        {
            "evidence": {"type": "string", "enum": list(EVIDENCE_WEIGHT)},
            "skills": _object({key: skill for key in SKILL_KEYS}),
            "strengths": _array(
                _object({"skill": skill_key, "quote": {"type": "string"}, "note": {"type": "string"}})
            ),
            "weaknesses": _array(
                _object(
                    {
                        "skill": skill_key,
                        "quote": {"type": "string"},
                        "better": {"type": "string"},
                        "note": {"type": "string"},
                    }
                )
            ),
            "mistakes": _array(
                _object(
                    {
                        "pattern": {"type": "string", "enum": list(PATTERN_KEYS)},
                        "said": {"type": "string"},
                        "better": {"type": "string"},
                        "why": {"type": "string"},
                    }
                )
            ),
            "vocabulary_notes": _array(
                _object(
                    {
                        "word": {"type": "string"},
                        "note": {"type": "string", "enum": ["used well", "misused", "could use"]},
                    }
                )
            ),
            "topics": _array({"type": "string"}),
            "summary": {"type": "string"},
        }
    )


# ---------------------------------------------------------------------------
# Aggregation: segment judgements → weekly numbers (code, not LLM)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AnalysedSegment:
    learner_words: int
    analysis: SegmentAnalysis

    @property
    def weight(self) -> float:
        return self.learner_words * EVIDENCE_WEIGHT[self.analysis.evidence]


@dataclass(frozen=True)
class SkillResult:
    key: str
    label: str
    score: float | None
    cefr: float | None


@dataclass(frozen=True)
class WeeklyScores:
    cefr: float | None
    skills: list[SkillResult]
    top_patterns: list[dict[str, Any]]


def _weighted(pairs: Iterable[tuple[float | None, float]]) -> float | None:
    usable = [(value, weight) for value, weight in pairs if value is not None and weight > 0]
    total = sum(weight for _, weight in usable)
    if not total:
        return None
    return sum(value * weight for value, weight in usable) / total


# The overall level needs most skills judged, so one skill cannot decide it alone.
MIN_SKILLS_FOR_LEVEL = 3


def overall_cefr(skills: Sequence[SkillResult]) -> float | None:
    """The overall level is the mean of the skill levels, so it always agrees with the breakdown."""
    levels = [skill.cefr for skill in skills if skill.cefr is not None]
    if len(levels) < MIN_SKILLS_FOR_LEVEL:
        return None
    return clamp_cefr(sum(levels) / len(levels))


def aggregate(segments: Sequence[AnalysedSegment], *, top_patterns: int = 5) -> WeeklyScores:
    """Weighted means by learner words × evidence; skills without evidence stay None.

    The overall CEFR is calculated from the skill levels, not judged separately.
    """
    skills = []
    for skill in SKILLS:
        score = _weighted((segment.analysis.skills[skill.key].score, segment.weight) for segment in segments)
        cefr = _weighted((segment.analysis.skills[skill.key].cefr, segment.weight) for segment in segments)
        skills.append(
            SkillResult(
                key=skill.key,
                label=skill.label,
                score=None if score is None else round(score),
                cefr=None if cefr is None else clamp_cefr(cefr),
            )
        )
    counts = Counter(mistake.pattern for segment in segments for mistake in segment.analysis.mistakes)
    return WeeklyScores(
        cefr=overall_cefr(skills),
        skills=skills,
        top_patterns=[
            {"pattern": key, "label": PATTERNS[key].label, "count": count}
            for key, count in counts.most_common(top_patterns)
        ],
    )


def skill_changes(
    current: Sequence[SkillResult], previous: Sequence[dict[str, Any]] | None
) -> dict[str, int | None]:
    """Score difference per skill from the previous report; None when either side is missing."""
    before = {item["key"]: item.get("score") for item in previous or []}
    return {
        skill.key: (
            None
            if skill.score is None or before.get(skill.key) is None
            else int(round(skill.score - before[skill.key]))
        )
        for skill in current
    }


# ---------------------------------------------------------------------------
# Report text: the final LLM call writes words around fixed numbers
# ---------------------------------------------------------------------------

MAX_REPORT_ITEMS = 3


class ReportExample(_Model):
    title: _text(120)
    example: str = Field(max_length=500)


class FocusArea(_Model):
    title: _text(120)
    example: str = Field(max_length=500)
    better: str = Field(max_length=500)


class ReportText(_Model):
    summary: _text(800)
    level_note: _text(600)
    skill_notes: dict[SkillKey, str]
    strengths: list[ReportExample]
    focus_areas: list[FocusArea]
    next_steps: list[_text(300)]

    def verified(self, learner_texts: Sequence[str]) -> ReportText:
        """Drop examples the learner did not say; keep notes only for known skills."""

        def keep(example: str) -> bool:
            return not example or any(quoted_from(example, text) for text in learner_texts)

        return self.model_copy(
            update={
                "skill_notes": {key: note.strip()[:400] for key, note in self.skill_notes.items()},
                "strengths": [item for item in self.strengths if keep(item.example)][:MAX_REPORT_ITEMS],
                "focus_areas": [item for item in self.focus_areas if keep(item.example)][:MAX_REPORT_ITEMS],
                "next_steps": self.next_steps[:MAX_REPORT_ITEMS],
            }
        )


def report_json_schema() -> dict[str, Any]:
    return _object(
        {
            "summary": {"type": "string"},
            "level_note": {"type": "string"},
            "skill_notes": _object({key: {"type": "string"} for key in SKILL_KEYS}),
            "strengths": _array(_object({"title": {"type": "string"}, "example": {"type": "string"}})),
            "focus_areas": _array(
                _object(
                    {"title": {"type": "string"}, "example": {"type": "string"}, "better": {"type": "string"}}
                )
            ),
            "next_steps": _array({"type": "string"}),
        }
    )
