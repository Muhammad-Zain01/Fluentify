"""Application-owned settings cache, validation, and isolated voice previews."""

import asyncio
import logging
from dataclasses import replace

from app.contracts.settings import InvalidVoice, SettingsChanges, SettingsError, SettingsVoiceProvider
from app.contracts.tts import TtsConfigError, TtsConnectionError
from app.domain.settings import LearnerPreferences, selectable_voice
from app.lib.audio import pcm16_to_wav
from app.lib.logger import app_logger
from app.repositories.settings import SettingsRepository


class SettingsService:
    def __init__(
        self, store: SettingsRepository, provider: SettingsVoiceProvider, *, default_voice: str
    ) -> None:
        self._store, self._provider = store, provider
        self._default_voice = default_voice
        self._current: LearnerPreferences | None = None
        self._save_lock = asyncio.Lock()

    def snapshot(self) -> LearnerPreferences:
        if self._current is None:
            raise SettingsError("Settings have not been loaded yet.")
        return self._current

    async def load(self) -> None:
        async with self._save_lock:
            stored = await self._store.load()
            if stored.voice_id is not None:
                try:
                    await self._require_voice(stored.voice_id)
                except InvalidVoice:
                    raise
                except SettingsError:
                    # The local speech service may be off, for example with cloud voices.
                    app_logger.event("settings.voice.unchecked", level=logging.WARNING)
            self._current = self._effective(stored)

    def _effective(self, preferences: LearnerPreferences) -> LearnerPreferences:
        return replace(preferences, voice_id=preferences.voice_id or self._default_voice)

    async def voices(self) -> list[dict[str, str]]:
        try:
            available = await self._provider.available_voice_ids()
        except (TtsConnectionError, TtsConfigError, TimeoutError) as error:
            raise SettingsError(
                "Tutor voices are unavailable. Check that the speech service is running."
            ) from error
        ids = sorted({voice for voice in available if selectable_voice(voice)})
        return [
            {
                "id": voice,
                "name": voice[3:].capitalize(),
                "accent": "american" if voice.startswith("af_") else "british",
            }
            for voice in ids
        ]

    async def _require_voice(self, voice: str) -> None:
        if not selectable_voice(voice) or voice not in {item["id"] for item in await self.voices()}:
            raise InvalidVoice("Select an available female American or British English voice.")

    async def update(self, fields: SettingsChanges) -> LearnerPreferences:
        # Once accepted, complete the commit/cache publication even if the HTTP caller disconnects.
        saving = asyncio.create_task(self._save(fields.copy()))
        try:
            return await asyncio.shield(saving)
        except asyncio.CancelledError:
            await saving
            raise

    async def _save(self, fields: SettingsChanges) -> LearnerPreferences:
        async with self._save_lock:
            self.snapshot()
            if "voice_id" in fields:
                await self._require_voice(fields["voice_id"])
            saved = await self._store.patch(fields)
            self._current = self._effective(saved)
            return self._current

    async def preview(self, *, voice: str, text: str) -> bytes:
        await self._require_voice(voice)
        adapter = None
        try:
            adapter = self._provider.create_local_tts(voice)
            async with asyncio.timeout(90):
                pcm, rate = await adapter.synthesize(text)
            if not pcm or len(pcm) % 2 or rate <= 0:
                raise TtsConnectionError("Invalid preview audio.")
            return pcm16_to_wav(pcm, rate)
        except (TtsConnectionError, TtsConfigError, TimeoutError) as error:
            raise SettingsError("The voice preview could not be created. Please try again.") from error
        finally:
            if adapter is not None:
                await adapter.close()
