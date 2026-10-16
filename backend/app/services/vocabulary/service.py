"""Vocabulary write workflows; SQL and transactions belong to the repository."""

from uuid import UUID

from app.contracts.vocabulary import VocabularyChanges, VocabularyRecord
from app.domain.vocabulary import VocabularyCreateData
from app.repositories.vocabulary import VocabularyRepository
from app.services.vocabulary.embeddings import MEANING_FIELDS, VocabularyEmbeddings


def _optional_text(fields: dict) -> dict:
    return {
        key: (None if key in {"part_of_speech", "example_sentence"} and value == "" else value)
        for key, value in fields.items()
    }


class VocabularyService:
    def __init__(self, repository: VocabularyRepository, embeddings: VocabularyEmbeddings) -> None:
        self._repository = repository
        self._embeddings = embeddings

    async def create(self, entry: VocabularyCreateData) -> VocabularyRecord:
        item = await self._repository.create(_optional_text(entry.model_dump()))
        await self._embeddings.refresh(item)
        return item

    async def update(self, item_id: UUID, changes: VocabularyChanges) -> VocabularyRecord:
        item = await self._repository.update(item_id, _optional_text(changes))
        if MEANING_FIELDS & changes.keys():
            await self._embeddings.refresh(item)
        return item
