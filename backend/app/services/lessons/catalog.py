"""Find lessons: the seeded library plus the learner's generated lessons."""

from __future__ import annotations

import logging

from pydantic import ValidationError

from app.domain.lessons import CUSTOM_PREFIX, LessonSpec
from app.lib.logger import app_logger
from app.repositories.lessons import LessonRepository


class LessonCatalog:
    def __init__(self, library: list[LessonSpec], repository: LessonRepository) -> None:
        self.library = library
        self._by_id = {lesson.id: lesson for lesson in library}
        self._repository = repository

    async def custom(self) -> list[LessonSpec]:
        """Stored generated lessons; one that no longer validates is skipped, never fatal."""
        lessons: list[LessonSpec] = []
        for raw in await self._repository.list_custom():
            try:
                lessons.append(LessonSpec.model_validate(raw))
            except ValidationError:
                app_logger.event("lessons.custom.invalid", level=logging.WARNING, lesson_id=raw.get("id"))
        return lessons

    async def all(self) -> list[LessonSpec]:
        return [*await self.custom(), *self.library]

    async def get(self, lesson_id: str) -> LessonSpec | None:
        if not lesson_id.startswith(CUSTOM_PREFIX):
            return self._by_id.get(lesson_id)
        return next((lesson for lesson in await self.custom() if lesson.id == lesson_id), None)
