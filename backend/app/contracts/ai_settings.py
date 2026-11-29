"""Internal AI settings boundary: key storage, provider checks and safe errors."""

from dataclasses import dataclass
from typing import Literal, Protocol

from app.contracts.tts import StreamingTts
from app.domain.ai_settings import AiPreferences

KeyCheck = Literal["verified", "rejected", "unverified"]
ModelKind = Literal["llm", "stt", "tts"]


class AiSettingsError(RuntimeError):
    """A safe AI settings operation failure."""


class InvalidAiSetting(AiSettingsError):
    pass


class SecretStoreError(AiSettingsError):
    pass


@dataclass(frozen=True)
class ModelOption:
    id: str
    voices: tuple[str, ...] = ()


class AiSettingsStore(Protocol):
    async def load(self) -> AiPreferences: ...
    async def save(self, preferences: AiPreferences) -> AiPreferences: ...


class SecretStore(Protocol):
    def get(self, provider: str) -> str | None: ...
    def set(self, provider: str, key: str) -> None: ...
    def delete(self, provider: str) -> None: ...


class ProviderDirectory(Protocol):
    async def check_key(self, provider: str, key: str) -> KeyCheck: ...
    async def models(self, provider: str, kind: ModelKind, key: str | None) -> list[ModelOption]:
        """Models the provider offers for `kind`; raises AiSettingsError."""
        ...


@dataclass(frozen=True)
class LocalSetup:
    """What this computer has for running speech locally."""

    apple_silicon: bool
    parakeet_package: bool
    parakeet_model: bool
    kokoro_installed: bool
    kokoro_running: bool


class AiRuntime(Protocol):
    """What the running app can do with the current choices."""

    def create_cloud_tts(self, preferences: AiPreferences) -> StreamingTts: ...
    async def local_setup(self) -> LocalSetup: ...
    def search_by_meaning_available(self) -> bool: ...
