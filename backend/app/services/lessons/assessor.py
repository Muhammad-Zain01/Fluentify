"""Judge one learner message against the lesson with a cheap structured call."""

from __future__ import annotations

import json

from pydantic import ValidationError

from app import settings
from app.contracts.llm import LlmClient
from app.domain.evidence import normalize_quote
from app.domain.lessons import (
    LessonAssessment,
    LessonProgress,
    LessonSpec,
    assessment_json_schema,
    phase_by_key,
    verify_assessment,
)
from app.lib.prompts import PromptLoader
from app.services.lessons.context import lesson_data

SCHEMA_NAME = "lesson_assessment"
# Room for the model's reasoning as well as the short JSON answer.
ASSESS_MAX_TOKENS = 2000


class AssessmentError(RuntimeError):
    """The model's answer did not match the assessment schema."""


def build_request(spec: LessonSpec, progress: LessonProgress, tutor_text: str, learner_text: str) -> str:
    phase = phase_by_key(spec.family, progress.phase_key)
    clue = (
        f'"{progress.clue.sentence}" (level {progress.clue.level})' if progress.clue is not None else "none"
    )
    goals = ""
    if spec.scenario is not None:
        goals = "\nScenario goals (numbered from 0): " + " | ".join(
            f"{index}: {goal}" for index, goal in enumerate(spec.scenario.goals)
        )
    return (
        f"Lesson: {json.dumps(lesson_data(spec), ensure_ascii=False)}{goals}\n"
        f"Current step: {phase.label}\n"
        f"Open clue: {clue}\n\n"
        f"Tutor's last message: {' '.join(tutor_text.split()) or 'none'}\n\n"
        f"Learner's new message: {' '.join(learner_text.split())}"
    )


class LessonAssessor:
    def __init__(self, llm: LlmClient, *, model: str | None = None, timeout: float | None = None) -> None:
        self._llm = llm
        self._model = model or settings.LESSON_ASSESS_MODEL
        self._timeout = timeout or settings.LESSON_ASSESS_TIMEOUT_SECONDS
        self._prompt = PromptLoader("lessons/assessor")

    async def assess(
        self, spec: LessonSpec, progress: LessonProgress, *, tutor_text: str, learner_text: str
    ) -> LessonAssessment:
        """Raises LlmJsonError or AssessmentError."""
        raw = await self._llm.complete_json(
            self._prompt.load(),
            [{"role": "user", "content": build_request(spec, progress, tutor_text, learner_text)}],
            assessment_json_schema(),
            schema_name=SCHEMA_NAME,
            timeout=self._timeout,
            model=self._model,
            max_tokens=ASSESS_MAX_TOKENS,
        )
        try:
            assessment = LessonAssessment.model_validate(raw)
        except ValidationError as error:
            raise AssessmentError(
                f"The assessment did not match the schema: {error.error_count()} errors"
            ) from None
        if progress.clue is None:
            assessment = assessment.model_copy(update={"clue_result": "none"})
        assessment = verify_assessment(spec, assessment, learner_text)
        # A tutor-provided sentence is imitation, even if the model calls it original.
        answer = normalize_quote(learner_text)
        if answer and answer in normalize_quote(tutor_text):
            assessment = assessment.model_copy(update={"new_sentence": False, "independent": False})
        return assessment
