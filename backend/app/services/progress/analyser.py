"""Analyse each conversation segment with one structured LLM call (the map step).

Results are verified against the learner's own words before use and cached by
segment, so a later report only sends segments that are new or changed.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from pydantic import ValidationError

from app.contracts.llm import LlmClient, LlmJsonError
from app.contracts.progress import ConversationMessage
from app.domain.mistakes import PATTERNS
from app.domain.progress import SKILLS, AnalysedSegment, SegmentAnalysis, segment_json_schema
from app.lib.logger import app_logger
from app.lib.prompts import PromptLoader
from app.repositories.progress import ProgressRepository
from app.services.progress.collector import Segment

SCHEMA_NAME = "conversation_segment_analysis"
SEGMENT_PROMPT_VERSION = "2026-10-16.1"
# Includes the model's own reasoning tokens, so it is far above the JSON's size.
SEGMENT_MAX_TOKENS = 8000
SKILLS_PLACEHOLDER = "{{SKILLS}}"
PATTERNS_PLACEHOLDER = "{{PATTERNS}}"
_SPEAKERS = {"user": "learner", "assistant": "tutor"}


@dataclass(frozen=True)
class AnalysisRun:
    analysed: list[AnalysedSegment]
    failed_words: int
    cached: int


def segment_prompt(template: str) -> str:
    """The segment prompt with the skills and mistake patterns filled in from the domain."""
    for placeholder in (SKILLS_PLACEHOLDER, PATTERNS_PLACEHOLDER):
        if placeholder not in template:
            raise RuntimeError(f"backend/prompts/progress_segment.md must contain {placeholder}.")
    skills = "\n".join(f"- `{skill.key}` ({skill.label}): {skill.description}" for skill in SKILLS)
    patterns = ", ".join(f"`{key}` ({pattern.label})" for key, pattern in PATTERNS.items())
    return template.replace(SKILLS_PLACEHOLDER, skills).replace(PATTERNS_PLACEHOLDER, patterns)


def _line(message: ConversationMessage) -> str:
    return f"{_SPEAKERS.get(message.role, message.role)}: {' '.join(message.content.split())}"


def segment_request(segment: Segment) -> str:
    context = "\n".join(_line(message) for message in segment.context) or "none"
    conversation = "\n".join(_line(message) for message in segment.messages)
    return (
        f"Learner messages in this segment: {len(segment.learner_texts)}; "
        f"learner words: {segment.learner_words}.\n\n"
        f"Earlier messages (context only, do not assess):\n{context}\n\n"
        f"Conversation to assess:\n{conversation}"
    )


class SegmentAnalyser:
    def __init__(
        self,
        llm: LlmClient,
        store: ProgressRepository,
        *,
        model: Callable[[], str],
        prompt_version: str,
        concurrency: int,
        timeout: float,
        prompt: PromptLoader | None = None,
        retries: int = 1,
    ) -> None:
        self._llm = llm
        self._store = store
        self._model = model
        self._prompt_version = prompt_version
        self._limit = asyncio.Semaphore(concurrency)
        self._timeout = timeout
        self._prompt = prompt or PromptLoader("progress_segment")
        self._retries = retries

    async def analyse(self, segments: Sequence[Segment]) -> AnalysisRun:
        cached = await self._store.cached_segments(
            (segment.key for segment in segments), prompt_version=self._prompt_version, model=self._model()
        )
        system = segment_prompt(self._prompt.load())
        results = await asyncio.gather(
            *(self._one(segment, system, cached.get(segment.key)) for segment in segments)
        )
        analysed = [result for result in results if result is not None]
        failed_words = sum(
            segment.learner_words for segment, result in zip(segments, results, strict=True) if result is None
        )
        return AnalysisRun(analysed=analysed, failed_words=failed_words, cached=len(cached))

    async def _one(self, segment: Segment, system: str, cached: dict | None) -> AnalysedSegment | None:
        if cached is not None:
            try:
                analysis = SegmentAnalysis.model_validate(cached).verified(segment.learner_texts)
                return AnalysedSegment(segment.learner_words, analysis, segment.key.session_id)
            except ValidationError:
                app_logger.event("progress.segment.cache_invalid", level=logging.WARNING)
        for attempt in range(self._retries + 1):
            try:
                async with self._limit:
                    raw = await self._llm.complete_json(
                        system,
                        [{"role": "user", "content": segment_request(segment)}],
                        segment_json_schema(),
                        schema_name=SCHEMA_NAME,
                        timeout=self._timeout,
                        model=self._model(),
                        max_tokens=SEGMENT_MAX_TOKENS,
                    )
                analysis = SegmentAnalysis.model_validate(raw).verified(segment.learner_texts)
            except (LlmJsonError, ValidationError) as error:
                app_logger.event(
                    "progress.segment.failed",
                    level=logging.WARNING,
                    attempt=attempt + 1,
                    error=type(error).__name__,
                    detail=str(error)[:200],
                )
                continue
            await self._store.save_segment(
                segment.key,
                prompt_version=self._prompt_version,
                model=self._model(),
                learner_words=segment.learner_words,
                analysis=json.loads(analysis.model_dump_json()),
            )
            return AnalysedSegment(segment.learner_words, analysis, segment.key.session_id)
        return None
