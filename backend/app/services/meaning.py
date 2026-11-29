"""The shared base of the services that keep meaning vectors."""

from app import settings
from app.contracts.llm import TextEmbedder
from app.contracts.vocabulary import EMBEDDING_DIMENSIONS


class MeaningIndex:
    def __init__(self, embedder: TextEmbedder, *, model: str | None, timeout: float | None) -> None:
        self._embedder = embedder
        self.model = model or settings.EMBEDDING_MODEL
        self._timeout = timeout or settings.EMBEDDING_TIMEOUT_SECONDS

    async def _embed(self, texts: list[str]) -> list[list[float]]:
        return await self._embedder.embed(
            texts, model=self.model, dimensions=EMBEDDING_DIMENSIONS, timeout=self._timeout
        )
