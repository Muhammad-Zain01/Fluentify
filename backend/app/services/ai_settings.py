"""Application-owned AI provider choices and API keys."""

import asyncio
from collections.abc import Callable

from app.contracts.ai_settings import (
    AiRuntime,
    AiSettingsError,
    AiSettingsStore,
    InvalidAiSetting,
    KeyCheck,
    LocalSetup,
    ModelKind,
    ModelOption,
    ProviderDirectory,
    SecretStore,
)
from app.contracts.tts import TtsConfigError, TtsConnectionError
from app.domain.ai_settings import (
    KEY_PROVIDERS,
    PROVIDER_NAMES,
    AiPreferences,
    InvalidChoice,
    apply_changes,
    clean_api_key,
    key_hint,
)
from app.lib.audio import pcm16_to_wav

_PROVIDER_FIELDS = ("llm_provider", "stt_provider", "tts_provider")


class AiSettingsService:
    def __init__(
        self,
        store: AiSettingsStore,
        secrets: SecretStore,
        directory: ProviderDirectory,
        runtime: AiRuntime,
        *,
        on_key_saved: Callable[[], None] | None = None,
    ) -> None:
        self._store, self._secrets, self._directory = store, secrets, directory
        self._runtime = runtime
        self.on_key_saved = on_key_saved
        self._current: AiPreferences | None = None
        self._save_lock = asyncio.Lock()

    async def load(self) -> None:
        self._current = await self._store.load()

    def snapshot(self) -> AiPreferences:
        if self._current is None:
            raise AiSettingsError("AI settings have not been loaded yet.")
        return self._current

    def key(self, provider: str) -> str | None:
        return self._secrets.get(provider)

    def key_status(self) -> dict[str, str | None]:
        """A recognizable hint for each saved key, or None. Full keys never leave the backend."""
        keys = {provider: self._secrets.get(provider) for provider in KEY_PROVIDERS}
        return {provider: key_hint(key) if key else None for provider, key in keys.items()}

    async def update(self, changes: dict[str, str]) -> AiPreferences:
        async with self._save_lock:
            current = self.snapshot()
            try:
                updated = apply_changes(current, changes)
            except InvalidChoice as error:
                raise InvalidAiSetting(str(error)) from None
            for field in _PROVIDER_FIELDS:
                provider = getattr(updated, field)
                if provider != getattr(current, field) and provider != "local" and not self.key(provider):
                    raise InvalidAiSetting(f"Add your {PROVIDER_NAMES[provider]} API key first.")
            self._current = await self._store.save(updated)
            return self._current

    async def local_setup(self) -> LocalSetup:
        return await self._runtime.local_setup()

    def search_by_meaning_available(self) -> bool:
        return self._runtime.search_by_meaning_available()

    async def preview(self, *, provider: str, model: str, voice: str, text: str) -> bytes:
        """Sample audio for a cloud voice that has not necessarily been saved."""
        if provider == "local":
            raise InvalidAiSetting("Preview local voices with the local voice preview.")
        try:
            choice = apply_changes(
                self.snapshot(), {"tts_provider": provider, "tts_model": model, "tts_voice": voice}
            )
        except InvalidChoice as error:
            raise InvalidAiSetting(str(error)) from None
        if not self.key(provider):
            raise InvalidAiSetting(f"Add your {PROVIDER_NAMES[provider]} API key first.")
        adapter = self._runtime.create_cloud_tts(choice)
        try:
            async with asyncio.timeout(90):
                pcm, rate = await adapter.synthesize(text)
        except (TtsConnectionError, TtsConfigError, TimeoutError) as error:
            raise AiSettingsError("The voice preview could not be created. Please try again.") from error
        finally:
            await adapter.close()
        if not pcm or len(pcm) % 2:
            raise AiSettingsError("The voice preview could not be created. Please try again.")
        return pcm16_to_wav(pcm, rate)

    async def save_key(self, provider: str, value: str) -> KeyCheck:
        self._require_provider(provider)
        try:
            key = clean_api_key(value)
        except InvalidChoice as error:
            raise InvalidAiSetting(str(error)) from None
        result = await self._directory.check_key(provider, key)
        if result == "rejected":
            raise InvalidAiSetting(f"{PROVIDER_NAMES[provider]} rejected this key. Check it and try again.")
        self._secrets.set(provider, key)
        if self.on_key_saved is not None:
            self.on_key_saved()
        return result

    def delete_key(self, provider: str) -> None:
        self._require_provider(provider)
        self._secrets.delete(provider)

    async def models(self, provider: str, kind: ModelKind) -> list[ModelOption]:
        self._require_provider(provider)
        return await self._directory.models(provider, kind, self.key(provider))

    @staticmethod
    def _require_provider(provider: str) -> None:
        if provider not in KEY_PROVIDERS:
            raise InvalidAiSetting("Unknown provider.")
