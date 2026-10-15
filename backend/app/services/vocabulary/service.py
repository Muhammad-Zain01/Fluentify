"""Vocabulary write workflows; SQL and transactions belong to the repository."""

from uuid import UUID

from app.contracts.vocabulary import VocabularyChanges, VocabularyRecord
from app.domain.vocabulary import VocabularyCreateData
from app.repositories.vocabulary import VocabularyRepository


def _optional_text(fields: dict) -> dict:
    return {
        key: (None if key in {"part_of_speech", "example_sentence"} and value == "" else value)
        for key, value in fields.items()
    }


class VocabularyService:
    def __init__(self, repository: VocabularyRepository) -> None:
        self._repository = repository

    async def create(self, entry: VocabularyCreateData) -> VocabularyRecord:
        return await self._repository.create(_optional_text(entry.model_dump()))

    async def update(self, item_id: UUID, changes: VocabularyChanges) -> VocabularyRecord:
        return await self._repository.update(item_id, _optional_text(changes))
