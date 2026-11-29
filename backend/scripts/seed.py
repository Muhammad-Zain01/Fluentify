"""Load starter data from backend/seeds/ into the database.

Run from backend/ after `alembic upgrade head`:

    .venv/bin/python scripts/seed.py                    # every seed
    .venv/bin/python scripts/seed.py vocabulary         # one seed
    .venv/bin/python scripts/seed.py --dry-run          # validate files and show counts only

Seeding is safe to repeat: existing items are skipped, and so are items the
learner archived. To add a new kind of seed data, add a folder under seeds/
and register a function in SEEDERS.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections import Counter
from collections.abc import Awaitable, Callable
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.lib.seed_files import SeedError, load_lesson_seed, load_vocabulary_seed  # noqa: E402


async def seed_lessons(dry_run: bool) -> None:
    lessons = load_lesson_seed()
    for track, count in sorted(Counter(item.track or "foundation" for item in lessons).items()):
        print(f"  {track:<14} {count}")
    linked = {(item.term, item.item_type) for lesson in lessons for item in lesson.vocabulary}
    print(f"lessons: {len(lessons)} valid lessons covering {len(linked)} vocabulary items")
    if dry_run:
        print("lessons: dry run, nothing written")
    else:
        print(
            "lessons: seeded files are loaded by the backend at startup; no lesson database import is needed"
        )


async def seed_vocabulary(dry_run: bool) -> None:
    entries = load_vocabulary_seed()
    by_category = Counter(entry["category"] for entry in entries)
    for category, count in sorted(by_category.items()):
        print(f"  {category:<14} {count}")
    if dry_run:
        print(f"vocabulary: {len(entries)} valid items (dry run, nothing written)")
        return
    # Imported here so --dry-run works without a database configuration.
    from app import settings
    from app.contracts.llm import EmbeddingError
    from app.domain.ai_settings import AiPreferences
    from app.lib.database import engine, session_factory
    from app.lib.llm.router import LlmRouter
    from app.lib.secret_store import FileSecretStore
    from app.repositories.vocabulary import VocabularyError, VocabularyRepository
    from app.services.vocabulary.embeddings import VocabularyEmbeddings

    repository = VocabularyRepository(session_factory)
    llm = LlmRouter(AiPreferences, FileSecretStore(settings.SECRETS_FILE).get)
    try:
        added = await repository.import_missing(entries)
        print(f"vocabulary: added {added}, skipped {len(entries) - added} already in your list")
        try:
            embedded = await VocabularyEmbeddings(llm, repository).backfill()
        except (EmbeddingError, VocabularyError):
            print("vocabulary: embeddings are unavailable now; the backend adds them when it starts")
        else:
            print(f"vocabulary: embedded {embedded} items for live suggestions")
    except VocabularyError as error:
        raise SeedError(f"vocabulary: {error} Is PostgreSQL running and migrated?") from None
    finally:
        await llm.aclose()
        await engine.dispose()


SEEDERS: dict[str, Callable[[bool], Awaitable[None]]] = {
    "lessons": seed_lessons,
    "vocabulary": seed_vocabulary,
}


async def main(names: list[str], dry_run: bool) -> None:
    for name in names:
        print(f"Seeding {name}…")
        await SEEDERS[name](dry_run)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Load starter data from backend/seeds/.")
    parser.add_argument(
        "seeds", nargs="*", metavar="seed", help=f"seeds to load: {', '.join(SEEDERS)} (default: all)"
    )
    parser.add_argument("--dry-run", action="store_true", help="validate the files without writing")
    args = parser.parse_args()
    if unknown := [name for name in args.seeds if name not in SEEDERS]:
        parser.error(f"unknown seed: {', '.join(unknown)} (choose from {', '.join(SEEDERS)})")
    try:
        asyncio.run(main(args.seeds or list(SEEDERS), args.dry_run))
    except SeedError as error:
        sys.exit(f"Seed failed: {error}")
