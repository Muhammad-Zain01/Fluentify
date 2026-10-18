"""Keep every personal memory's meaning vector current, and recall memories by meaning.

Memories are saved inside evaluation transactions, so they are embedded
afterwards: at startup and after each evaluation saves memory. A failed
embedding is retried by the next backfill and never fails a save or a reply.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import date
from uuid import UUID

from app import settings
from app.contracts.llm import EmbeddingError, TextEmbedder
from app.contracts.memory import MemoryStorageError, PersonalMemoryRecord
from app.contracts.vocabulary import EMBEDDING_DIMENSIONS
from app.lib.logger import app_logger
from app.repositories.memory import MemoryRepository

BATCH_SIZE = 128


def memory_text(memory: PersonalMemoryRecord) -> str:
    return f"{memory['label']}: {memory['value']}"


class MemoryEmbeddings:
    def __init__(
        self,
        embedder: TextEmbedder,
        repository: MemoryRepository,
        *,
        model: str | None = None,
        timeout: float | None = None,
    ) -> None:
        self._embedder = embedder
        self._repository = repository
        self.model = model or settings.EMBEDDING_MODEL
        self._timeout = timeout or settings.EMBEDDING_TIMEOUT_SECONDS
        # One backfill at a time; a second request while one runs is already covered by it.
        self._lock = asyncio.Lock()

    async def _embed(self, texts: list[str]) -> list[list[float]]:
        return await self._embedder.embed(
            texts, model=self.model, dimensions=EMBEDDING_DIMENSIONS, timeout=self._timeout
        )

    async def recall(self, text: str, *, today: date) -> list[PersonalMemoryRecord]:
        """Memories related to `text`; raises EmbeddingError or MemoryStorageError."""
        vector = (await self._embed([text]))[0]
        return await self._repository.recall(
            vector,
            model=self.model,
            today=today,
            limit=settings.MEMORY_RECALL_LIMIT,
            max_distance=settings.MEMORY_RECALL_MAX_DISTANCE,
        )

    async def backfill(self) -> int:
        """Embed every memory without a vector from the current model; returns how many."""
        if self._lock.locked():
            return 0
        async with self._lock:
            done = 0
            seen: set[UUID] = set()
            while batch := await self._repository.memories_needing_embeddings(self.model, BATCH_SIZE):
                ids = {memory["id"] for memory in batch}
                if ids & seen:
                    break  # Saved vectors did not stick; never loop forever.
                seen |= ids
                vectors = await self._embed([memory_text(memory) for memory in batch])
                await self._repository.save_memory_embeddings(
                    {memory["id"]: vector for memory, vector in zip(batch, vectors, strict=True)}, self.model
                )
                done += len(batch)
            if done:
                app_logger.event("memory.embeddings.backfilled", memories=done, model=self.model)
            return done

    async def backfill_quietly(self) -> None:
        try:
            await self.backfill()
        except (EmbeddingError, MemoryStorageError) as error:
            app_logger.event(
                "memory.embeddings.backfill_failed", level=logging.WARNING, error=type(error).__name__
            )
