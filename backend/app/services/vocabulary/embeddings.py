"""Keep every vocabulary item's meaning vector current, and embed search queries.

Items are embedded when they are saved, never during a conversation. A failed
embedding never fails the save: the item is picked up by the next backfill, which
runs at startup and after seeding.
"""

from __future__ import annotations

import logging
from uuid import UUID

from app import settings
from app.contracts.llm import EmbeddingError, TextEmbedder
from app.contracts.vocabulary import EMBEDDING_DIMENSIONS, VocabularyError, VocabularyRecord
from app.domain.vocabulary_suggestions import embedding_text
from app.lib.logger import app_logger
from app.repositories.vocabulary import VocabularyRepository

# Changing any of these changes what an item means, so its vector is rewritten.
MEANING_FIELDS = frozenset(
    {"term", "item_type", "part_of_speech", "definition", "example_sentence", "category", "synonyms"}
)
BATCH_SIZE = 256


class VocabularyEmbeddings:
    def __init__(
        self,
        embedder: TextEmbedder,
        repository: VocabularyRepository,
        *,
        model: str | None = None,
        timeout: float | None = None,
    ) -> None:
        self._embedder = embedder
        self._repository = repository
        self.model = model or settings.EMBEDDING_MODEL
        self._timeout = timeout or settings.EMBEDDING_TIMEOUT_SECONDS

    async def _embed(self, texts: list[str]) -> list[list[float]]:
        return await self._embedder.embed(
            texts, model=self.model, dimensions=EMBEDDING_DIMENSIONS, timeout=self._timeout
        )

    async def query(self, text: str) -> list[float]:
        """The meaning vector of a search text; raises EmbeddingError."""
        return (await self._embed([text]))[0]

    async def store(self, items: list[VocabularyRecord]) -> None:
        """Embed and save `items`; raises EmbeddingError or VocabularyError."""
        for start in range(0, len(items), BATCH_SIZE):
            batch = items[start : start + BATCH_SIZE]
            vectors = await self._embed([embedding_text(item) for item in batch])
            await self._repository.save_embeddings(
                {item["id"]: vector for item, vector in zip(batch, vectors, strict=True)}, self.model
            )

    async def refresh(self, item: VocabularyRecord) -> None:
        """Embed one saved item; a failure is logged and left for the next backfill."""
        try:
            await self.store([item])
        except (EmbeddingError, VocabularyError) as error:
            app_logger.event(
                "vocabulary.embedding.failed",
                level=logging.WARNING,
                item_id=str(item["id"]),
                error=type(error).__name__,
            )

    async def backfill(self) -> int:
        """Embed every live item that has no vector from the current model; returns how many.

        Raises EmbeddingError or VocabularyError; batches stored before a failure are kept.
        """
        done = 0
        seen: set[UUID] = set()
        while batch := await self._repository.needing_embeddings(self.model, BATCH_SIZE):
            ids = {item["id"] for item in batch}
            if ids & seen:
                break  # Saved vectors did not stick; never loop forever.
            seen |= ids
            # An EmbeddingError stops the backfill; nothing is lost and the next one retries.
            await self.store(batch)
            done += len(batch)
        if done:
            app_logger.event("vocabulary.embeddings.backfilled", items=done, model=self.model)
        return done
