"""Lessons: what a lesson is, how it moves through its phases and when it is complete.

Every lesson follows the same deliberate-practice loop: try, notice, fix, say it
right, use it in a new sentence, come back later. A lesson's own data (goal,
rule, examples, trigger questions, scenario, target phrases) is described by
`LessonSpec`; the family decides its phases and how success is measured.

Progress is pure: `apply_assessment` turns one assessed learner message into the
next `LessonProgress`, and `lesson_criteria` describes it for the learner. The
backend, never the tutor model, decides when a phase changes.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.domain.evidence import normalize_quote, quoted_from
from app.domain.learning_ui import MAX_CLUE_LEVEL
from app.domain.mistakes import PatternKey
from app.domain.vocabulary import VocabularyEntry, normalize_term
from app.domain.vocabulary_suggestions import uses_term

Family = Literal["fix", "grow", "style", "roleplay"]
FAMILIES: tuple[str, ...] = ("fix", "grow", "style", "roleplay")
LessonCategory = Literal["grammar", "vocabulary", "fluency", "conversation"]
LessonLevel = Literal["A2", "B1", "B2", "C1"]
AttemptKind = Literal["lesson", "review"]
ClueResult = Literal["fixed", "still_wrong", "none"]
# Options for a personal lesson: how hard it is and which situation its questions use.
Intensity = Literal["gentle", "standard", "challenging"]
INTENSITY_SCALE: dict[str, float] = {"gentle": 0.75, "standard": 1.0, "challenging": 1.35}
Situation = Literal["everyday", "work", "travel", "interview"]
SITUATIONS: dict[str, str] = {
    "everyday": "everyday life: home, friends, family and hobbies",
    "work": "work: meetings, colleagues, managers and projects",
    "travel": "travel: airports, hotels, directions and meeting people abroad",
    "interview": "job interviews: questions about experience, strengths and goals",
}

LESSON_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+){0,8}$")
CUSTOM_PREFIX = "for-you-"
# Unhelped check accuracy needed to finish a fix lesson; also the "acquired" bar in research.
MASTERY_ACCURACY = 0.9
# Target success rate while practising: harder above it, easier below it.
TRIGGER_WINDOW = 3


def _text(max_length: int) -> Any:
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)]


Line = _text(300)
Title = _text(80)
Phrase = _text(60)
Marker = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^[a-z']{1,20}$")]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class LessonExample(_Strict):
    said: Line
    better: Line
    why: Line | None = None


class TriggerLevel(_Strict):
    """Questions at one difficulty level that make the target necessary, not just possible."""

    label: Line
    prompts: list[Line] = Field(min_length=1, max_length=6)


class Scenario(_Strict):
    setting: Line
    mira_role: Line
    learner_role: Line
    goals: list[Line] = Field(min_length=1, max_length=5)


class StylePair(_Strict):
    source: Title
    target: Title


class Success(_Strict):
    """Base finish line for a 15-minute lesson; shorter or harder lessons scale it."""

    # Fix: required uses in the check; grow: correct expression uses; style: replies in the right style.
    uses: int = Field(default=6, ge=1, le=20)
    # Different target expressions or phrases used across the lesson (grow, style, roleplay).
    distinct: int = Field(default=0, ge=0, le=10)
    # New curricula require this many different targets in the unhelped check/scene.
    independent_distinct: int = Field(default=0, ge=0, le=10)
    accuracy: float = Field(default=MASTERY_ACCURACY, ge=0.5, le=1)


class LessonSpec(_Strict):
    id: str = Field(pattern=LESSON_ID.pattern, max_length=80)
    family: Family
    category: LessonCategory
    level: LessonLevel
    minutes: int = Field(ge=5, le=30)
    title: Title
    goal: Line
    rule: Line
    patterns: list[PatternKey] = Field(default_factory=list, max_length=4)
    # Fix lessons about word choice: every target use has one of these words in what the learner
    # said or in its correction ("made", "do"). Keeps the check and past mistakes on the target.
    markers: list[Marker] = Field(default_factory=list, max_length=20)
    expressions: list[Phrase] = Field(default_factory=list, max_length=12)
    vocabulary: list[VocabularyEntry] = Field(default_factory=list, max_length=12)
    track: (
        Literal[
            "vocabulary",
            "phrasal_verbs",
            "expressions",
            "precise_verbs",
            "collocations",
            "conversations",
            "tone",
            "grammar",
            "challenges",
        ]
        | None
    ) = None
    unit: Title | None = None
    sequence: int = Field(default=0, ge=0)
    prerequisites: list[str] = Field(default_factory=list, max_length=12)
    contrasts: list[Line] = Field(default_factory=list, max_length=4)
    examples: list[LessonExample] = Field(default_factory=list, max_length=4)
    model_sentences: list[Line] = Field(default_factory=list, max_length=4)
    triggers: list[TriggerLevel] = Field(default_factory=list, max_length=6)
    styles: StylePair | None = None
    scenario: Scenario | None = None
    success: Success = Success()
    custom: bool = False

    @model_validator(mode="after")
    def _family_fields(self) -> LessonSpec:
        normalized = [normalize_term(item) for item in self.expressions]
        if len(normalized) != len(set(normalized)):
            raise ValueError("target expressions must be unique")
        if self.success.independent_distinct > self.success.distinct:
            raise ValueError("independent targets cannot exceed the distinct target")
        if self.success.independent_distinct and self.family == "fix":
            raise ValueError("fix lessons assess grammar, not independent expressions")
        if any(normalize_term(item.term) not in normalized for item in self.vocabulary):
            raise ValueError("vocabulary items must be lesson target expressions")
        keys = [(normalize_term(item.term), item.item_type) for item in self.vocabulary]
        if len(keys) != len(set(keys)):
            raise ValueError("lesson vocabulary must be unique")
        if self.family in ("fix", "grow") and len(self.triggers) < 2:
            raise ValueError(f"{self.family} lessons need at least two trigger levels")
        if self.family == "fix" and not self.patterns:
            raise ValueError("fix lessons need at least one mistake pattern")
        if self.family in ("grow", "style", "roleplay") and len(self.expressions) < max(
            self.success.distinct, 1
        ):
            raise ValueError(f"{self.family} lessons need at least `success.distinct` target expressions")
        if self.family == "style" and self.styles is None:
            raise ValueError("style lessons need `styles`")
        if self.family == "roleplay" and self.scenario is None:
            raise ValueError("roleplay lessons need a `scenario`")
        if self.custom != self.id.startswith(CUSTOM_PREFIX):
            raise ValueError(f"only generated lessons use the {CUSTOM_PREFIX!r} id prefix")
        return self


# ---------------------------------------------------------------------------
# Phases
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Phase:
    key: str
    label: str
    # What leaves the phase: a counter in `PhaseCounters` and its base target for 15 minutes.
    counter: str
    target: int
    # The phase's share of the lesson time, used to move on when time runs short.
    share: float
    # Mira gives clues for the target only in these phases.
    clues: bool = True
    scaled: bool = False


PHASES: dict[str, tuple[Phase, ...]] = {
    "fix": (
        Phase("warmup", "Warm-up", "answers", 2, 0.1, clues=False),
        Phase("notice", "Notice", "answers", 2, 0.15),
        Phase("guided", "Guided practice", "unhelped_correct", 4, 0.25, scaled=True),
        Phase("task", "Real task", "required_uses", 4, 0.2, scaled=True),
        Phase("speed", "Speed round", "answers", 2, 0.15),
        Phase("check", "Final check", "required_uses", 6, 0.15, clues=False),
    ),
    "grow": (
        Phase("meet", "Meet the expressions", "answers", 1, 0.1),
        Phase("contrast", "Spot the difference", "answers", 2, 0.15),
        Phase("guided", "Guided use", "correct", 3, 0.25, scaled=True),
        Phase("task", "Real task", "correct", 3, 0.2, scaled=True),
        Phase("upgrade", "Upgrade a sentence", "correct", 1, 0.15),
        Phase("check", "Final check", "correct", 4, 0.15, clues=False),
    ),
    "style": (
        Phase("meet", "Two styles", "answers", 1, 0.1),
        Phase("contrast", "Spot the difference", "answers", 1, 0.15),
        Phase("transform", "Change the style", "style_ok", 3, 0.25, scaled=True),
        Phase("roleplay", "Mini role-play", "answers", 3, 0.3, scaled=True),
        Phase("check", "Final check", "style_ok", 4, 0.2, clues=False),
    ),
    "roleplay": (
        Phase("brief", "Brief", "answers", 1, 0.1, clues=False),
        Phase("roleplay", "Role-play", "goals", 0, 0.55, clues=False),
        Phase("debrief", "Debrief", "answers", 1, 0.2),
        Phase("replay", "Replay", "answers", 1, 0.15),
    ),
}
# Reviews are a cold check of what was learned; role-plays are replayed briefly instead.
REVIEW_PHASES: dict[str, tuple[str, ...]] = {
    "fix": ("check",),
    "grow": ("check",),
    "style": ("check",),
    "roleplay": ("roleplay", "debrief"),
}
# After a failed check, practise again before the next check.
RETRY_PHASE = {"fix": "guided", "grow": "guided", "style": "transform"}
# A role-play phase ends at the latest after this many answers, even if goals remain.
ROLEPLAY_MAX_ANSWERS = 12
# Meeting linked vocabulary waits for every word to be taught, but never forever: a tutor
# card that misses a term (another spelling, two words in one card) must not trap the lesson.
MEET_MAX_ANSWERS_PER_WORD = 2


def scale(spec: LessonSpec) -> float:
    return min(1.6, max(0.6, spec.minutes / 15))


def phase_by_key(family: str, key: str) -> Phase:
    return next(phase for phase in PHASES[family] if phase.key == key)


def phase_target(spec: LessonSpec, phase: Phase, kind: AttemptKind = "lesson") -> int:
    if spec.family == "grow" and phase.key == "meet" and spec.vocabulary:
        return (len(spec.vocabulary) + 1) // 2
    if phase.key == "check":
        uses = max(spec.success.uses, spec.success.independent_distinct)
        return max(3, spec.success.independent_distinct, round(uses * 0.6)) if kind == "review" else uses
    if phase.counter == "goals":
        return len(spec.scenario.goals) if spec.scenario else 1
    return max(1, round(phase.target * scale(spec))) if phase.scaled else phase.target


def distinct_target(spec: LessonSpec) -> int:
    return min(spec.success.distinct, len(spec.expressions))


# ---------------------------------------------------------------------------
# Assessment and progress
# ---------------------------------------------------------------------------


class AssessedError(_Strict):
    said: Line
    better: Line


class AssessedUse(BaseModel):
    """One place in the learner's message that needed the target, quoted from it."""

    model_config = ConfigDict(extra="ignore")

    said: Line
    correct: bool
    better: str = ""


class LessonAssessment(BaseModel):
    """One learner message, judged against the lesson by the assessor model."""

    model_config = ConfigDict(extra="ignore")

    # False for messages that do not attempt the task, such as "can you repeat?".
    answered: bool = True
    # Fix lessons: the assessor lists each use; `verify_assessment` derives the counts from them.
    uses: list[AssessedUse] = Field(default_factory=list, max_length=8)
    required_uses: int = Field(default=0, ge=0, le=20)
    correct: int = Field(default=0, ge=0, le=20)
    errors: list[AssessedError] = Field(default_factory=list, max_length=4)
    clue_result: ClueResult = "none"
    new_sentence: bool = False
    independent: bool = False
    expressions_used: list[str] = Field(default_factory=list, max_length=12)
    expressions_misused: list[str] = Field(default_factory=list, max_length=12)
    style_ok: bool | None = None
    goals_achieved: list[int] = Field(default_factory=list, max_length=5)
    # Topics the learner said do not fit their life ("best friend", "job"), so questions skip them.
    not_applicable: list[Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)]] = Field(
        default_factory=list, max_length=4
    )

    @model_validator(mode="after")
    def _bounded(self) -> LessonAssessment:
        if self.correct > self.required_uses:
            self.correct = self.required_uses
        return self


def assessment_json_schema() -> dict[str, Any]:
    text = {"type": "string"}
    words = {"type": "array", "items": text}
    return {
        "type": "object",
        "properties": {
            "answered": {"type": "boolean"},
            "uses": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"said": text, "correct": {"type": "boolean"}, "better": text},
                    "required": ["said", "correct", "better"],
                    "additionalProperties": False,
                },
            },
            "clue_result": {"type": "string", "enum": ["fixed", "still_wrong", "none"]},
            "new_sentence": {"type": "boolean"},
            "independent": {"type": "boolean"},
            "expressions_used": words,
            "expressions_misused": words,
            "style_ok": {"type": ["boolean", "null"]},
            "goals_achieved": {"type": "array", "items": {"type": "integer", "minimum": 0, "maximum": 4}},
            "not_applicable": words,
        },
        "required": [
            "answered",
            "uses",
            "clue_result",
            "new_sentence",
            "independent",
            "expressions_used",
            "expressions_misused",
            "style_ok",
            "goals_achieved",
            "not_applicable",
        ],
        "additionalProperties": False,
    }


def has_marker(spec: LessonSpec, text: str) -> bool:
    words = set(normalize_quote(text).split())
    return any(marker in words for marker in spec.markers)


def _on_target(spec: LessonSpec, use: AssessedUse) -> bool:
    """With markers, a use says one of them; a mistake without one may only add marker words.

    "I took a decision" -> "I made a decision" swaps in the target word and counts;
    "I started working" -> "I did work" rewrites a natural sentence and does not.
    """
    if not spec.markers or has_marker(spec, use.said):
        return True
    if use.correct:
        return False
    added = Counter(normalize_quote(use.better).split()) - Counter(normalize_quote(use.said).split())
    return bool(added) and all(word in spec.markers for word in added)


def verify_assessment(spec: LessonSpec, assessment: LessonAssessment, learner_text: str) -> LessonAssessment:
    """Keep only target uses that are really in the learner's message, and count them.

    A use must quote the learner's own words, and a mistake needs a correction
    that changes them. Markers keep both on the lesson's target.
    """
    if spec.family != "fix":
        return assessment.model_copy(update={"uses": [], "required_uses": 0, "correct": 0, "errors": []})
    kept: list[AssessedUse] = []
    for use in assessment.uses:
        if not quoted_from(use.said, learner_text):
            continue
        changed = bool(use.better.strip()) and normalize_quote(use.better) != normalize_quote(use.said)
        if not use.correct and not changed:
            continue
        if _on_target(spec, use):
            kept.append(use)
    errors = [AssessedError(said=use.said, better=use.better) for use in kept if not use.correct]
    return assessment.model_copy(
        update={
            "uses": kept,
            "required_uses": len(kept),
            "correct": sum(use.correct for use in kept),
            "errors": errors[:4],
            "new_sentence": assessment.new_sentence and bool(kept),
        }
    )


def relevant_mistakes(spec: LessonSpec, examples: list[Any], limit: int) -> list[Any]:
    """The learner's past mistakes that are about this lesson's target."""
    if spec.markers:
        examples = [
            item
            for item in examples
            if has_marker(spec, item.get("said", "")) or has_marker(spec, item.get("better", ""))
        ]
    return examples[:limit]


class PhaseCounters(BaseModel):
    model_config = ConfigDict(extra="ignore")

    answers: int = 0
    required_uses: int = 0
    correct: int = 0
    unhelped_correct: int = 0
    unhelped_uses: int = 0
    misused: int = 0
    style_ok: int = 0

    def add(self, assessment: LessonAssessment, *, helped: bool, expression_uses: int, misused: int) -> None:
        if assessment.answered:
            self.answers += 1
        uses = assessment.required_uses if assessment.required_uses else expression_uses
        correct = assessment.correct if assessment.required_uses else expression_uses
        self.required_uses += uses
        self.correct += correct
        self.misused += misused
        if not helped:
            self.unhelped_uses += uses
            self.unhelped_correct += correct
        if assessment.style_ok:
            self.style_ok += 1


class OpenClue(BaseModel):
    model_config = ConfigDict(extra="ignore")

    sentence: str
    level: int = Field(ge=1, le=MAX_CLUE_LEVEL)
    pattern: str | None = None
    tries: int = 0
    # The checker's correction, given as the answer at the last level.
    better: str | None = None


class PendingMistake(BaseModel):
    """A target mistake the checker found that has no clue yet."""

    model_config = ConfigDict(extra="ignore")

    said: str
    better: str
    # The learner's words around the mistake, short enough to read and hear.
    quote: str = ""
    # Learner messages since it was found; it is dropped when it gets old.
    age: int = 0


class LessonProgress(BaseModel):
    """Everything the runner remembers about one attempt; stored as JSON on the attempt."""

    model_config = ConfigDict(extra="ignore")

    kind: AttemptKind = "lesson"
    phases: list[str]
    phase_index: int = 0
    phase: PhaseCounters = Field(default_factory=PhaseCounters)
    totals: PhaseCounters = Field(default_factory=PhaseCounters)
    expressions: list[str] = Field(default_factory=list)
    independent_expressions: list[str] = Field(default_factory=list)
    # Kept across reconnects to prevent repeating one answer from earning mastery.
    expression_answers: list[str] = Field(default_factory=list)
    introduced: list[str] = Field(default_factory=list)
    goals: list[int] = Field(default_factory=list)
    check_rounds: int = 0
    trigger_level: int = 0
    recent: list[bool] = Field(default_factory=list)
    prompt_index: int = 0
    clue: OpenClue | None = None
    # A target mistake from the last messages that still needs a clue.
    mistake: PendingMistake | None = None
    # Topics that do not fit the learner's life, and the tutor's latest questions.
    skipped_topics: list[str] = Field(default_factory=list)
    asked: list[str] = Field(default_factory=list)
    self_repairs: int = 0
    baseline: float | None = None
    # Accuracy of the latest finished check, and whether it met the bar.
    check_accuracy: float | None = None
    replayed: bool = False
    complete: bool = False
    passed: bool | None = None
    # The first check's result: a review that needed re-teaching still counts as failed.
    first_pass: bool | None = None

    @property
    def phase_key(self) -> str:
        return self.phases[min(self.phase_index, len(self.phases) - 1)]


def start_progress(spec: LessonSpec, kind: AttemptKind = "lesson") -> LessonProgress:
    phases = REVIEW_PHASES[spec.family] if kind == "review" else tuple(p.key for p in PHASES[spec.family])
    # Reviews start at the hardest practised level: that is where slips come back.
    level = max(0, len(spec.triggers) - 2) if kind == "review" else 0
    return LessonProgress(kind=kind, phases=list(phases), trigger_level=level)


def matched_expressions(spec: LessonSpec, names: list[str]) -> list[str]:
    """The lesson's own expressions among `names`, in lesson order; anything else is ignored."""
    given = {normalize_quote(name) for name in names}
    return [expression for expression in spec.expressions if normalize_quote(expression) in given]


def expressions_in(spec: LessonSpec, text: str) -> list[str]:
    """Target expressions said in `text` (inflected or split like "picked it up"), checking the assessor."""
    types = {normalize_term(item.term): item.item_type for item in spec.vocabulary}
    return [
        expression
        for expression in spec.expressions
        if uses_term(text, expression, types.get(normalize_term(expression), "phrasal_verb"))
    ]


def _phase_exit(spec: LessonSpec, progress: LessonProgress) -> bool:
    phase = phase_by_key(spec.family, progress.phase_key)
    counters = progress.phase
    if phase.key == "meet" and spec.family == "grow" and spec.vocabulary:
        taught = all(item.term in progress.introduced for item in spec.vocabulary)
        if not taught and counters.answers < MEET_MAX_ANSWERS_PER_WORD * len(spec.vocabulary):
            return False
    if phase.counter == "goals":
        goals = len(spec.scenario.goals) if spec.scenario else 0
        language_ready = (
            len(progress.expressions) >= distinct_target(spec)
            and len(progress.independent_expressions) >= spec.success.independent_distinct
        )
        return (len(progress.goals) >= goals and language_ready) or counters.answers >= ROLEPLAY_MAX_ANSWERS
    target = phase_target(spec, phase, progress.kind)
    if phase.key == "check":
        # The check counts only unhelped work.
        counter = (
            counters.unhelped_uses if phase.counter == "required_uses" else getattr(counters, phase.counter)
        )
        return counter >= target
    return getattr(counters, phase.counter) >= target


def _check_accuracy(spec: LessonSpec, counters: PhaseCounters) -> float:
    if spec.family == "fix":
        return counters.unhelped_correct / counters.unhelped_uses if counters.unhelped_uses else 0.0
    if spec.family == "grow":
        attempts = counters.unhelped_correct + counters.misused
        return counters.unhelped_correct / attempts if attempts else 0.0
    return counters.style_ok / counters.answers if counters.answers else 0.0


def _finish(spec: LessonSpec, progress: LessonProgress) -> None:
    distinct_ok = len(progress.expressions) >= distinct_target(spec)
    independent_ok = len(progress.independent_expressions) >= spec.success.independent_distinct
    if spec.family == "roleplay":
        goals = len(spec.scenario.goals) if spec.scenario else 0
        progress.passed = len(progress.goals) >= goals and distinct_ok and independent_ok
        if progress.first_pass is None:
            progress.first_pass = progress.passed
        progress.complete = progress.kind == "review" or progress.passed
        if not progress.complete:
            # Goals or phrases are still missing: play the scene once more.
            progress.phase_index = progress.phases.index("roleplay")
            progress.phase = PhaseCounters()
            progress.goals = []
            progress.independent_expressions = []
        return
    accuracy = _check_accuracy(spec, progress.phase)
    progress.check_accuracy = round(accuracy, 3)
    progress.check_rounds += 1
    progress.passed = accuracy >= spec.success.accuracy and distinct_ok and independent_ok
    if progress.first_pass is None:
        progress.first_pass = progress.passed
    if progress.passed or progress.kind == "review" and progress.check_rounds > 1:
        progress.complete = True
        return
    # Not there yet: practise again, then check again. A failed review re-teaches the same way.
    retry = RETRY_PHASE[spec.family]
    if retry not in progress.phases:
        progress.phases = [*progress.phases, retry, "check"]
        progress.phase_index = len(progress.phases) - 2
    else:
        progress.phase_index = progress.phases.index(retry)
    progress.phase = PhaseCounters()


def _advance(spec: LessonSpec, progress: LessonProgress) -> None:
    key = progress.phase_key
    if key == "warmup" and progress.phase.required_uses:
        progress.baseline = round(progress.phase.correct / progress.phase.required_uses, 3)
    if key == "replay":
        progress.replayed = True
    last = progress.phase_index >= len(progress.phases) - 1
    if key == "check" or (last and spec.family == "roleplay"):
        _finish(spec, progress)
        return
    progress.phase_index += 1
    progress.phase = PhaseCounters()
    progress.clue = None
    if progress.phase_key == "check":
        progress.independent_expressions = []


def _adapt_trigger(spec: LessonSpec, progress: LessonProgress, success: bool | None) -> None:
    """Keep practice hard but doable: about 70–85% success."""
    if success is None or not spec.triggers:
        return
    progress.recent = [*progress.recent, success][-TRIGGER_WINDOW:]
    if len(progress.recent) == TRIGGER_WINDOW and all(progress.recent):
        if progress.trigger_level < len(spec.triggers) - 1:
            progress.trigger_level += 1
            progress.recent = []
    elif progress.recent.count(False) >= 2 and progress.trigger_level > 0:
        progress.trigger_level -= 1
        progress.recent = []


@dataclass(frozen=True)
class AssessedTurn:
    """What one assessment changed, for the evidence row."""

    phase: str
    helped: bool
    hint_level: int | None
    self_repaired: bool
    trigger_level: int
    expression_uses: int


def apply_assessment(
    spec: LessonSpec, progress: LessonProgress, assessment: LessonAssessment, learner_text: str
) -> tuple[LessonProgress, AssessedTurn]:
    """The next progress after one learner message. Never mutates `progress`."""
    progress = progress.model_copy(deep=True)
    if progress.complete:
        return progress, AssessedTurn(progress.phase_key, False, None, False, progress.trigger_level, 0)
    phase_key = progress.phase_key
    clue = progress.clue
    helped = clue is not None
    hint_level = clue.level if clue else None
    self_repaired = False
    if clue is not None:
        if assessment.clue_result == "fixed" or clue.level >= MAX_CLUE_LEVEL and assessment.answered:
            self_repaired = assessment.clue_result == "fixed" and clue.level < MAX_CLUE_LEVEL
            progress.self_repairs += int(self_repaired)
            progress.clue = None
        elif assessment.clue_result == "still_wrong":
            clue.tries += 1

    # Only the lesson's own expressions count, and only when they were really said.
    said = set(expressions_in(spec, learner_text))
    used = [item for item in matched_expressions(spec, assessment.expressions_used) if item in said]
    misused = [item for item in matched_expressions(spec, assessment.expressions_misused) if item in said]
    used = [item for item in used if item not in misused]
    if not assessment.answered:
        used, misused = [], []
    if spec.success.independent_distinct:
        answer = normalize_quote(learner_text)
        just_targets = normalize_quote(" ".join(used))
        if not assessment.new_sentence or answer in progress.expression_answers or answer == just_targets:
            used = []
        if used:
            progress.expression_answers = [*progress.expression_answers, answer][-100:]
        independent_phase = phase_key == ("roleplay" if spec.family == "roleplay" else "check")
        if independent_phase and not helped and assessment.independent:
            for item in used:
                if item not in progress.independent_expressions:
                    progress.independent_expressions.append(item)
        # Prompted answers remain useful practice, but cannot fill a cold check.
        if independent_phase and (not assessment.independent or helped):
            used = []
    for item in used:
        if item not in progress.expressions:
            progress.expressions.append(item)
    if spec.scenario is not None and phase_key == "roleplay" and assessment.answered:
        for goal in assessment.goals_achieved:
            if 0 <= goal < len(spec.scenario.goals) and goal not in progress.goals:
                progress.goals.append(goal)

    for counters in (progress.phase, progress.totals):
        counters.add(assessment, helped=helped, expression_uses=len(used), misused=len(misused))

    if spec.family == "fix" and assessment.required_uses:
        success: bool | None = assessment.correct == assessment.required_uses
    elif spec.family == "grow" and (used or misused):
        success = bool(used) and not misused
    elif spec.family == "style" and assessment.style_ok is not None:
        success = assessment.style_ok
    else:
        success = None
    _adapt_trigger(spec, progress, success)
    if assessment.answered:
        progress.prompt_index += 1

    turn = AssessedTurn(phase_key, helped, hint_level, self_repaired, progress.trigger_level, len(used))
    # A phase with an open clue waits until the clue is resolved.
    if progress.clue is None and _phase_exit(spec, progress):
        _advance(spec, progress)
    for topic in assessment.not_applicable:
        if topic.lower() not in (item.lower() for item in progress.skipped_topics):
            progress.skipped_topics = [*progress.skipped_topics, topic][-MAX_SKIPPED_TOPICS:]
    _track_mistake(spec, progress, assessment, learner_text)
    return progress, turn


MAX_SKIPPED_TOPICS = 8
# A found mistake waits one more learner message for its clue: the check may finish after the reply.
MISTAKE_MAX_AGE = 1
QUOTE_CONTEXT_WORDS = 3
QUOTE_MAX_WORDS = 15
FILLERS = frozenset({"uh", "um", "er", "ah", "erm", "hmm"})
# Words a cut-off quote should not end on.
DANGLING = frozenset({"", "and", "but", "so", "or", "because"})


def mistake_quote(text: str, said: str) -> str:
    """The learner's words around `said`: its sentence when short, else a few words either side.

    The quote is a run of the learner's own words, so it is still a verbatim
    quote; leading and trailing fillers like "uh" are left out.
    """
    words = text.split()
    target = normalize_quote(said).split()
    keys = [normalize_quote(word) for word in words]
    start = next((i for i in range(len(keys) - len(target) + 1) if keys[i : i + len(target)] == target), None)
    if start is None or not target:
        return said
    end = start + len(target)
    # Grow to the sentence around it; trim to a window when that sentence is long.
    left = start
    while left > 0 and not re.search(r"[.!?]$", words[left - 1]):
        left -= 1
    right = end
    while right < len(words) and not re.search(r"[.!?]$", words[right - 1]):
        right += 1
    if right - left > QUOTE_MAX_WORDS:
        left = max(left, start - QUOTE_CONTEXT_WORDS)
        right = min(right, end + QUOTE_CONTEXT_WORDS)
    while left < start and keys[left] in FILLERS | {""}:
        left += 1
    while right > end and keys[right - 1] in FILLERS | DANGLING:
        right -= 1
    return " ".join(words[left:right]).strip(" ,;:.!?")


def _track_mistake(
    spec: LessonSpec, progress: LessonProgress, assessment: LessonAssessment, learner_text: str
) -> None:
    clues_now = not progress.complete and phase_by_key(spec.family, progress.phase_key).clues
    if progress.clue is not None or not clues_now:
        progress.mistake = None
    elif assessment.errors:
        error = assessment.errors[0]
        progress.mistake = PendingMistake(
            said=error.said, better=error.better, quote=mistake_quote(learner_text, error.said)
        )
    elif progress.mistake is not None:
        age = progress.mistake.age + 1
        progress.mistake = (
            progress.mistake.model_copy(update={"age": age}) if age <= MISTAKE_MAX_AGE else None
        )


def record_clue(progress: LessonProgress, card: dict[str, Any]) -> LessonProgress:
    """Remember the clue the tutor just gave; a later level replaces the earlier one."""
    progress = progress.model_copy(deep=True)
    data = card["data"]
    previous = progress.clue
    tries = (
        previous.tries
        if previous and normalize_quote(previous.sentence) == normalize_quote(data["sentence"])
        else 0
    )
    same = previous is not None and normalize_quote(previous.sentence) == normalize_quote(data["sentence"])
    better = previous.better if same else None
    if progress.mistake is not None and normalize_quote(progress.mistake.quote) == normalize_quote(
        data["sentence"]
    ):
        better = progress.mistake.better
    progress.clue = OpenClue(
        sentence=data["sentence"],
        level=data["level"],
        pattern=data.get("pattern"),
        tries=tries,
        better=better,
    )
    progress.mistake = None
    return progress


def lesson_vocabulary_item(
    spec: LessonSpec, expression: str, introduced: Sequence[str] = ()
) -> VocabularyEntry | None:
    """The linked word a vocabulary card teaches: an exact match, else a target it mentions, untaught first."""
    term = normalize_term(expression)
    exact = next((item for item in spec.vocabulary if normalize_term(item.term) == term), None)
    if exact is not None:
        return exact
    mentioned = [item for item in spec.vocabulary if uses_term(expression, item.term, item.item_type)]
    return next(
        (item for item in mentioned if item.term not in introduced), mentioned[0] if mentioned else None
    )


def review_lesson_card(
    spec: LessonSpec, progress: LessonProgress, card: dict[str, Any]
) -> dict[str, Any] | str:
    """The card to show in a lesson, or why it is dropped.

    Clues climb one level at a time on the open clue. In fix lessons the app, not
    the tutor, decides what a clue is about: a new clue needs a mistake the
    checker found, and its quote and final answer come from the checker.
    Corrections in fix lessons stay on the lesson's target.
    """
    checked = spec.family == "fix"
    phase = phase_by_key(spec.family, progress.phase_key)
    if (
        phase.key in ("check", "roleplay", "brief")
        and not phase.clues
        and card["type"]
        in (
            "clue",
            "correction",
            "vocabulary",
            "grammar",
            "alternative",
            "pronunciation",
        )
    ):
        return "no teaching or clues during the unhelped task"
    if card["type"] == "vocabulary" and spec.vocabulary:
        item = lesson_vocabulary_item(spec, card["data"]["expression"], progress.introduced)
        if item is not None:
            data = {"expression": item.term, "meaning": item.definition}
            if item.example_sentence:
                data["example"] = item.example_sentence
            return {"type": "vocabulary", "data": data}
    if card["type"] == "clue":
        data = dict(card["data"])
        clue = progress.clue
        better = None
        if clue is not None and (
            checked or normalize_quote(clue.sentence) == normalize_quote(data["sentence"])
        ):
            data["sentence"] = clue.sentence
            data["level"] = min(max(data["level"], clue.level), clue.level + 1)
            better = clue.better
        elif checked and progress.mistake is not None:
            data["sentence"] = progress.mistake.quote or progress.mistake.said
            data["level"] = 1
            better = progress.mistake.better
        elif checked:
            return "no target mistake to clue"
        else:
            data["level"] = 1
        if data["level"] < 3:
            data.pop("choices", None)
        if data["level"] < MAX_CLUE_LEVEL:
            data.pop("answer", None)
        elif checked:
            if not better:
                return "no checked answer for the last clue level"
            data["answer"] = better
        elif "answer" not in data:
            return "the last clue level needs an answer"
        return {"type": "clue", "data": data}
    if card["type"] == "correction" and checked:
        items = [item for item in card["data"]["items"] if item.get("pattern") in spec.patterns]
        if not items:
            return "correction outside the lesson target"
        return {"type": "correction", "data": {**card["data"], "items": items}}
    return card


def skip_for_time(spec: LessonSpec, progress: LessonProgress, elapsed_seconds: int) -> LessonProgress:
    """Move past practice phases whose share of the lesson time is used up; never skips the check.

    The current phase is left only after the learner has answered in it, so a slow
    start still gets some practice; later phases whose time has also passed are skipped.
    """
    if (
        progress.complete
        or progress.kind == "review"
        or progress.clue is not None
        or progress.phase.answers == 0
        or spec.family == "grow"
        and progress.phase_key == "meet"
        and spec.vocabulary
    ):
        return progress
    phases = PHASES[spec.family]
    budget = spec.minutes * 60
    progress = progress.model_copy(deep=True)
    while progress.phase_index < len(progress.phases) - 1:
        key = progress.phase_key
        index = next((i for i, phase in enumerate(phases) if phase.key == key), None)
        if key in ("check", "replay") or index is None:
            break
        end = sum(phase.share for phase in phases[: index + 1]) * budget
        if elapsed_seconds < end * 1.25:
            break
        progress.phase_index += 1
        progress.phase = PhaseCounters()
        if progress.phase_key == "check":
            progress.independent_expressions = []
    return progress


# ---------------------------------------------------------------------------
# What the learner sees
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Criterion:
    id: str
    label: str
    count: int
    target: int
    items: tuple[str, ...] = ()
    done_items: tuple[str, ...] = ()

    @property
    def done(self) -> bool:
        return self.count >= self.target

    def to_json(self) -> dict[str, Any]:
        value: dict[str, Any] = {
            "id": self.id,
            "label": self.label,
            "count": min(self.count, self.target),
            "target": self.target,
            "done": self.done,
        }
        if self.items:
            value["items"] = list(self.items)
            value["done_items"] = list(self.done_items)
        return value


def lesson_criteria(spec: LessonSpec, progress: LessonProgress) -> list[Criterion]:
    steps = len(dict.fromkeys(key for key in progress.phases if key != "check"))
    # After a failed check the learner practises again, but the steps already reached stay reached.
    reached = steps if progress.complete or progress.check_rounds else min(progress.phase_index, steps)
    criteria: list[Criterion] = []
    if progress.kind == "lesson" and steps:
        criteria.append(Criterion("steps", "Work through the lesson steps", reached, steps))
    check_done = progress.complete or progress.check_rounds > 0
    if spec.family in ("fix", "grow", "style"):
        check = phase_by_key(spec.family, "check")
        target = phase_target(spec, check, progress.kind)
        in_check = progress.phase_key == "check"
        if spec.family == "fix":
            count = progress.phase.unhelped_correct if in_check else (target if progress.passed else 0)
            label = f"Use it correctly without help {target} times"
        elif spec.family == "grow":
            count = progress.phase.correct if in_check else (target if progress.passed else 0)
            label = f"Use the expressions correctly {target} times without help"
        else:
            count = progress.phase.style_ok if in_check else (target if progress.passed else 0)
            label = f"Reply in the right style {target} times without help"
        criteria.append(Criterion("check", label, count, target))
        accuracy = round((progress.check_accuracy or 0) * 100) if check_done else 0
        bar = round(spec.success.accuracy * 100)
        criteria.append(Criterion("accuracy", f"Reach {bar}% accuracy in the final check", accuracy, bar))
    if spec.family == "roleplay" and spec.scenario is not None:
        goals = tuple(spec.scenario.goals)
        done = tuple(goals[index] for index in sorted(progress.goals))
        criteria.append(
            Criterion("goals", "Reach every goal in the role-play", len(done), len(goals), goals, done)
        )
    distinct = distinct_target(spec)
    if distinct:
        criteria.append(
            Criterion(
                "expressions",
                f"Use {distinct} different target {'phrases' if spec.family != 'grow' else 'expressions'}",
                len(progress.expressions),
                distinct,
                tuple(spec.expressions),
                tuple(progress.expressions),
            )
        )
    if spec.success.independent_distinct:
        criteria.append(
            Criterion(
                "independent",
                f"Use {spec.success.independent_distinct} different targets independently in the final task",
                len(progress.independent_expressions),
                spec.success.independent_distinct,
                tuple(spec.expressions),
                tuple(progress.independent_expressions),
            )
        )
    if spec.family == "roleplay" and progress.kind == "lesson":
        criteria.append(Criterion("replay", "Replay your weakest moment", int(progress.replayed), 1))
    return criteria


# Share of the percent earned by working through the practice steps; the rest is the final check.
PRACTICE_WEIGHT = 0.4


def _check_count(spec: LessonSpec, counters: PhaseCounters) -> int:
    if spec.family == "fix":
        return counters.unhelped_correct
    return counters.correct if spec.family == "grow" else counters.style_ok


def lesson_percent(spec: LessonSpec, progress: LessonProgress) -> int:
    """How far the learner is, counting only real work: practice steps, then correct unhelped check answers."""
    if progress.complete and progress.passed is not False:
        return 100
    if spec.family != "roleplay":
        practice = [key for key in progress.phases if key != "check"]
        in_check = progress.phase_key == "check"
        if not practice or in_check or progress.check_rounds:
            practice_done = 1.0
        else:
            phase = phase_by_key(spec.family, progress.phase_key)
            current = min(1.0, getattr(progress.phase, phase.counter) / max(1, phase_target(spec, phase)))
            practice_done = (progress.phase_index + current) / len(practice)
        check_target = phase_target(spec, phase_by_key(spec.family, "check"), progress.kind)
        check_done = min(1.0, _check_count(spec, progress.phase) / check_target) if in_check else 0.0
        weight = PRACTICE_WEIGHT if practice else 0.0
        return min(99, round((weight * practice_done + (1 - weight) * check_done) * 100))
    criteria = lesson_criteria(spec, progress)
    if not criteria:
        return 0
    fraction = sum(min(1, item.count / item.target) for item in criteria if item.target) / len(criteria)
    return min(99, round(fraction * 100))


def lesson_summary(spec: LessonSpec, progress: LessonProgress) -> dict[str, Any]:
    """The `lesson.state` payload and the stored attempt result."""
    phase = phase_by_key(spec.family, progress.phase_key)
    return {
        "lesson_id": spec.id,
        "kind": progress.kind,
        "phase": {
            "key": phase.key,
            "label": phase.label,
            "index": progress.phase_index,
            "count": len(progress.phases),
            "steps": [phase_by_key(spec.family, key).label for key in progress.phases],
        },
        "criteria": [item.to_json() for item in lesson_criteria(spec, progress)],
        "percent": lesson_percent(spec, progress),
        "complete": progress.complete,
        "passed": progress.passed,
        "baseline": progress.baseline,
        "check_accuracy": progress.check_accuracy,
        "self_repairs": progress.self_repairs,
        "trigger_level": progress.trigger_level,
        "trigger_label": spec.triggers[progress.trigger_level].label if spec.triggers else None,
        "clue": progress.clue.model_dump(exclude={"better"}) if progress.clue else None,
        "check_rounds": progress.check_rounds,
        "introduced": list(progress.introduced),
    }
