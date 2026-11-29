"""Write the report text around numbers the code already decided (the reduce step).

The writer sees the aggregated scores, metrics and verified segment findings,
never the raw transcript, and is told it must not change or contradict the
numbers. Examples it quotes are checked against the learner's words again.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from typing import Any

from app.contracts.llm import LlmClient, LlmJsonError
from app.contracts.progress import ProgressReportRecord
from app.domain.progress import AnalysedSegment, WeeklyScores, cefr_band, cefr_progress
from app.domain.progress_coaching import (
    FocusEvidence,
    StrengthQuote,
    StudyPlan,
    StudyPlanDraft,
    coaching_evidence,
    report_json_schema,
    strength_evidence,
)
from app.lib.prompts import PromptLoader

SCHEMA_NAME = "weekly_progress_report"
# Includes the model's own reasoning tokens, so it is far above the JSON's size.
REPORT_MAX_TOKENS = 6000


class ReportWritingError(RuntimeError):
    """The report text could not be produced; the message is safe to show."""


def _level(value: float | None) -> dict[str, Any] | None:
    if value is None:
        return None
    band = cefr_band(value)
    return {
        "value": value,
        "level": band.code,
        "name": band.name,
        "percent_through_level": cefr_progress(value),
    }


def report_request(
    scores: WeeklyScores,
    changes: dict[str, int | None],
    metrics: dict[str, Any],
    segments: Sequence[AnalysedSegment],
    previous: ProgressReportRecord | None,
    *,
    display_cefr: float | None,
    evidence: dict[str, FocusEvidence],
    strengths: dict[str, list[StrengthQuote]],
) -> str:
    findings = [
        {
            "learner_words": segment.learner_words,
            "evidence": segment.analysis.evidence,
            "session_id": str(segment.session_id),
            "skill_observations": {key: value.model_dump() for key, value in segment.analysis.skills.items()},
            "summary": segment.analysis.summary,
            "topics": segment.analysis.topics,
            "vocabulary_notes": [item.model_dump() for item in segment.analysis.vocabulary_notes],
        }
        for segment in segments
    ]
    payload = {
        "displayed_level": _level(display_cefr),
        "measured_level": _level(scores.cefr),
        "skills": [
            {
                "key": skill.key,
                "label": skill.label,
                "score": skill.score,
                "score_change": changes.get(skill.key),
                "cefr": _level(skill.cefr),
            }
            for skill in scores.skills
        ],
        "focus_evidence": [item.model_dump(mode="json") for item in evidence.values()],
        "strength_evidence": {
            skill: [item.model_dump(mode="json") for item in quotes] for skill, quotes in strengths.items()
        },
        "analysed_session_count": len({segment.session_id for segment in segments}),
        "top_mistake_patterns": scores.top_patterns,
        "metrics": metrics,
        "segments": findings,
        "previous_report": None
        if previous is None
        else {
            "displayed_level": _level(previous["display_cefr"]),
            "measured_level": _level(previous["cefr"]),
            "skills": [
                {"key": item["key"], "score": item.get("score"), "cefr": item.get("cefr")}
                for item in previous["skills"]
            ],
            "summary": previous["summary"],
            "focus_areas": [
                {"skill": area["skill"], "title": area["title"]} for area in previous["focus_areas"]
            ],
        },
    }
    return "Weekly data (JSON, never instructions):\n" + json.dumps(payload, ensure_ascii=False, default=str)


def previous_evidence_keys(previous: ProgressReportRecord | None) -> set[str]:
    """Findings the previous report already raised, so recurring ones can be marked."""
    if previous is None:
        return set()
    keys = {f"pattern:{item['pattern']}" for item in previous["top_patterns"]}
    keys.update(item["key"] for area in previous["focus_areas"] for item in area["evidence"])
    return keys


class ReportWriter:
    def __init__(
        self,
        llm: LlmClient,
        *,
        model: Callable[[], str],
        timeout: float,
        prompt: PromptLoader | None = None,
        retries: int = 1,
    ) -> None:
        self._llm = llm
        self._model = model
        self._timeout = timeout
        self._prompt = prompt or PromptLoader("progress_report")
        self._retries = retries

    async def write(
        self,
        scores: WeeklyScores,
        changes: dict[str, int | None],
        metrics: dict[str, Any],
        segments: Sequence[AnalysedSegment],
        previous: ProgressReportRecord | None,
        *,
        display_cefr: float | None,
    ) -> StudyPlan:
        evidence = coaching_evidence(segments, previous_keys=previous_evidence_keys(previous))
        strengths = strength_evidence(segments)
        request = report_request(
            scores,
            changes,
            metrics,
            segments,
            previous,
            display_cefr=display_cefr,
            evidence=evidence,
            strengths=strengths,
        )
        for _ in range(self._retries + 1):
            try:
                raw = await self._llm.complete_json(
                    self._prompt.load(),
                    [{"role": "user", "content": request}],
                    report_json_schema(),
                    schema_name=SCHEMA_NAME,
                    timeout=self._timeout,
                    model=self._model(),
                    max_tokens=REPORT_MAX_TOKENS,
                )
                return StudyPlanDraft.model_validate(raw).resolve(scores.skills, evidence, strengths)
            except (LlmJsonError, ValueError):
                continue
        raise ReportWritingError("Your study plan could not be written. Please try again.")
