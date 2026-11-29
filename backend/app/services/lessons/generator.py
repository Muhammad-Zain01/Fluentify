"""Write a personal lesson for the learner's needs.

The library lessons the learner chose fix the lesson's family, targets and
finish line; the tutor model writes the parts that make it personal: title,
goal, rule, contrasts, examples and the trigger questions, built from the
learner's real mistakes and the situation they chose. The result is validated
like any lesson. If the model fails, the lesson is put together from the
chosen library lessons instead, so the learner always gets one.
"""

from __future__ import annotations

import json
import logging
import secrets
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from app import settings
from app.contracts.llm import LlmClient, LlmJsonError
from app.contracts.memory import MistakeExample
from app.domain.lessons import CUSTOM_PREFIX, INTENSITY_SCALE, SITUATIONS, Intensity, LessonSpec, Success
from app.lib.logger import app_logger
from app.lib.prompts import PromptLoader

_LEVELS = ("A2", "B1", "B2", "C1")


@dataclass(frozen=True)
class GenerateRequest:
    sources: list[LessonSpec]
    minutes: int
    situation: str
    intensity: Intensity
    mistakes: list[MistakeExample]


def generated_json_schema() -> dict[str, Any]:
    text = {"type": "string"}
    texts = {"type": "array", "items": text}
    return {
        "type": "object",
        "properties": {
            "title": text,
            "goal": text,
            "rule": text,
            "contrasts": texts,
            "examples": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"said": text, "better": text, "why": text},
                    "required": ["said", "better", "why"],
                    "additionalProperties": False,
                },
            },
            "triggers": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"label": text, "prompts": texts},
                    "required": ["label", "prompts"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["title", "goal", "rule", "contrasts", "examples", "triggers"],
        "additionalProperties": False,
    }


def new_lesson_id() -> str:
    return f"{CUSTOM_PREFIX}{secrets.token_hex(5)}"


def fixed_fields(request: GenerateRequest) -> dict[str, Any]:
    """What the chosen library lessons decide, never the model."""
    sources = request.sources
    fix = [lesson for lesson in sources if lesson.family == "fix"]
    family = "fix" if fix else sources[0].family
    patterns = list(dict.fromkeys(key for lesson in sources for key in lesson.patterns))[:4]
    expressions = list(dict.fromkeys(item for lesson in sources for item in lesson.expressions))[:12]
    scale = INTENSITY_SCALE[request.intensity] * request.minutes / 15
    base = sources[0].success
    success = Success(
        uses=max(3, min(20, round(base.uses * scale))),
        distinct=min(len(expressions), base.distinct) if family != "fix" else 0,
        accuracy=base.accuracy,
        independent_distinct=min(len(expressions), base.independent_distinct) if family != "fix" else 0,
    )
    fields: dict[str, Any] = {
        "id": new_lesson_id(),
        "family": family,
        "category": sources[0].category if len({lesson.category for lesson in sources}) == 1 else "fluency",
        "level": max((lesson.level for lesson in sources), key=_LEVELS.index),
        "minutes": request.minutes,
        "patterns": patterns,
        "expressions": expressions if family != "fix" else [],
        "vocabulary": list(
            {
                item.term: item.model_dump(mode="json")
                for source in sources
                for item in source.vocabulary
                if item.term in expressions
            }.values()
        )
        if family != "fix"
        else [],
        "success": success.model_dump(),
        "custom": True,
        "model_sentences": list(sources[0].model_sentences),
    }
    if family == "style":
        fields["styles"] = sources[0].styles.model_dump() if sources[0].styles else None
    if family == "roleplay":
        fields["scenario"] = sources[0].scenario.model_dump() if sources[0].scenario else None
    return fields


def fallback_lesson(request: GenerateRequest) -> LessonSpec:
    """The chosen library lessons combined, with the learner's own mistakes as examples."""
    sources = request.sources
    triggers = [level for lesson in sources for level in lesson.triggers][:6]
    own = [
        {"said": item["said"], "better": item["better"], **({"why": item["why"]} if item.get("why") else {})}
        for item in request.mistakes
        if item.get("said") and item.get("better")
    ][:2]
    examples = (
        own
        or [example.model_dump(exclude_none=True) for lesson in sources for example in lesson.examples][:4]
    )
    titles = [lesson.title for lesson in sources]
    spec = {
        **fixed_fields(request),
        "title": titles[0] if len(titles) == 1 else f"Your mix: {', '.join(titles)}"[:80],
        "goal": " ".join(lesson.goal for lesson in sources)[:300],
        "rule": " ".join(lesson.rule for lesson in sources)[:300],
        "contrasts": [item for lesson in sources for item in lesson.contrasts][:4],
        "examples": examples,
        "triggers": [level.model_dump() for level in triggers],
    }
    return LessonSpec.model_validate(spec)


class LessonGenerator:
    def __init__(self, llm: LlmClient, *, model: str | None = None, timeout: float | None = None) -> None:
        self._llm = llm
        # None means the tutor model chosen in Settings.
        self._model = model
        self._timeout = timeout or settings.LESSON_GENERATE_TIMEOUT_SECONDS
        self._prompt = PromptLoader("lessons/generator")

    async def generate(self, request: GenerateRequest) -> LessonSpec:
        fixed = fixed_fields(request)
        try:
            raw = await self._llm.complete_json(
                self._prompt.load(),
                [{"role": "user", "content": _request_text(request, fixed)}],
                generated_json_schema(),
                schema_name="personal_lesson",
                timeout=self._timeout,
                model=self._model,
                max_tokens=2500,
            )
            return LessonSpec.model_validate({**_clean(raw), **fixed})
        except (LlmJsonError, ValidationError, TypeError) as error:
            app_logger.event("lessons.generate.fallback", level=logging.WARNING, error=type(error).__name__)
            return fallback_lesson(request)


def _clean(raw: dict[str, Any]) -> dict[str, Any]:
    """Trim the model's lists to the lesson limits instead of rejecting a slightly long answer."""
    triggers = [
        {"label": level.get("label"), "prompts": list(level.get("prompts") or [])[:6]}
        for level in raw.get("triggers") or []
        if isinstance(level, dict)
    ][:6]
    examples = [
        {key: value for key, value in example.items() if value}
        for example in raw.get("examples") or []
        if isinstance(example, dict)
    ][:4]
    return {
        "title": str(raw.get("title") or "")[:80],
        "goal": raw.get("goal"),
        "rule": raw.get("rule"),
        "contrasts": list(raw.get("contrasts") or [])[:4],
        "examples": examples,
        "triggers": triggers,
    }


def _request_text(request: GenerateRequest, fixed: dict[str, Any]) -> str:
    sources = [
        {
            "title": lesson.title,
            "goal": lesson.goal,
            "rule": lesson.rule,
            "trigger_levels": [level.label for level in lesson.triggers],
        }
        for lesson in request.sources
    ]
    mistakes = [
        {"said": item["said"], "better": item["better"]} for item in request.mistakes if item.get("said")
    ][:6]
    return (
        f"Library lessons to combine (data): {json.dumps(sources, ensure_ascii=False)}\n"
        f"Lesson family: {fixed['family']}\n"
        f"Target expressions: {', '.join(fixed['expressions']) or 'none'}\n"
        f"Situation: {SITUATIONS.get(request.situation, SITUATIONS['everyday'])}\n"
        f"Length: {request.minutes} minutes, intensity: {request.intensity}\n"
        f"The learner's own recent mistakes (data): {json.dumps(mistakes, ensure_ascii=False)}"
    )
