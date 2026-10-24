"""Read and validate the JSON seed files in backend/seeds/ (no database access)."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app import settings
from app.domain.lessons import FAMILIES, LessonSpec
from app.domain.vocabulary import Category, VocabularyEntry, normalize_term

SEEDS_DIR = settings.BACKEND_DIR / "seeds"


class SeedError(ValueError):
    """A seed file is unreadable or invalid; nothing is written."""


class VocabularySeedFile(BaseModel):
    """One topic file: its items inherit `category` unless they set their own."""

    model_config = ConfigDict(extra="forbid")

    category: Category
    description: str = Field(min_length=1, max_length=500)
    items: list[dict] = Field(min_length=1)


def _read(path: Path) -> VocabularySeedFile:
    try:
        return VocabularySeedFile.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, ValidationError) as error:
        raise SeedError(f"{path.name}: {error}") from None


def load_vocabulary_seed(directory: Path | None = None) -> list[dict]:
    """All vocabulary seed items, validated like API input, in file then list order.

    The same term and type may appear only once across all files.
    """
    directory = directory or SEEDS_DIR / "vocabulary"
    paths = sorted(directory.glob("*.json"))
    if not paths:
        raise SeedError(f"No vocabulary seed files found in {directory}.")
    entries: list[dict] = []
    seen: dict[tuple[str, str], str] = {}
    for path in paths:
        seed = _read(path)
        for index, raw in enumerate(seed.items, start=1):
            try:
                entry = VocabularyEntry.model_validate({"category": seed.category, **raw})
            except ValidationError as error:
                raise SeedError(f"{path.name} item {index} ({raw.get('term', '?')}): {error}") from None
            key = (normalize_term(entry.term), entry.item_type)
            if key in seen:
                raise SeedError(f"{path.name}: “{entry.term}” ({entry.item_type}) is already in {seen[key]}.")
            seen[key] = path.name
            entries.append(entry.model_dump())
    return entries


class LessonSeedFile(BaseModel):
    """One family's lessons: each lesson inherits the file's `family`."""

    model_config = ConfigDict(extra="forbid")

    family: str
    description: str = Field(min_length=1, max_length=500)
    lessons: list[dict] = Field(min_length=1)


def load_lesson_seed(
    directory: Path | None = None, *, vocabulary_directory: Path | None = None
) -> list[LessonSpec]:
    """The lesson library, read at startup from backend/seeds/lessons/ (never stored in the database).

    Every lesson is validated like a generated one, and each id may appear only once.
    """
    directory = directory or SEEDS_DIR / "lessons"
    paths = sorted(directory.glob("*.json"))
    if not paths:
        raise SeedError(f"No lesson seed files found in {directory}.")
    lessons: list[LessonSpec] = []
    seen: dict[str, str] = {}
    vocabulary = {
        (normalize_term(item["term"]), item["item_type"]): item
        for item in load_vocabulary_seed(vocabulary_directory)
    }
    for path in paths:
        try:
            seed = LessonSeedFile.model_validate(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError, ValidationError) as error:
            raise SeedError(f"{path.name}: {error}") from None
        if seed.family not in FAMILIES:
            raise SeedError(f"{path.name}: unknown lesson family {seed.family!r}.")
        for index, raw in enumerate(seed.lessons, start=1):
            try:
                raw = dict(raw)
                linked = []
                for ref in raw.get("vocabulary", []):
                    if set(ref) != {"term", "item_type"}:
                        raise ValueError("seed vocabulary must reference a term and item_type")
                    key = (normalize_term(ref["term"]), ref["item_type"])
                    if key not in vocabulary:
                        raise ValueError(f"unknown vocabulary reference: {ref['term']}")
                    linked.append(vocabulary[key])
                raw["vocabulary"] = linked
                lesson = LessonSpec.model_validate({"family": seed.family, **raw})
            except (ValueError, TypeError, KeyError) as error:
                raise SeedError(f"{path.name} lesson {index} ({raw.get('id', '?')}): {error}") from None
            if lesson.id in seen:
                raise SeedError(f"{path.name}: lesson {lesson.id!r} is already in {seen[lesson.id]}.")
            seen[lesson.id] = path.name
            lessons.append(lesson)
    by_id = {lesson.id: lesson for lesson in lessons}
    visited: set[str] = set()
    visiting: set[str] = set()

    def visit(lesson: LessonSpec) -> None:
        if lesson.id in visiting:
            raise SeedError(f"Cyclic lesson prerequisite: {lesson.id}.")
        if lesson.id in visited:
            return
        visiting.add(lesson.id)
        for required in lesson.prerequisites:
            if required not in by_id:
                raise SeedError(f"{lesson.id}: unknown prerequisite {required!r}.")
            visit(by_id[required])
        visiting.remove(lesson.id)
        visited.add(lesson.id)

    for lesson in lessons:
        visit(lesson)
    return lessons
