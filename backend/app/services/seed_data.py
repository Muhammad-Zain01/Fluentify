"""Read and validate the JSON seed files in backend/seeds/ (no database access)."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app import settings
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
