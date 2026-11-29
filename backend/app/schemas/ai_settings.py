"""AI settings HTTP contract. Responses carry key hints only, never keys."""

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator
from pydantic.alias_generators import to_camel

from app.domain.settings import PREVIEW_TEXT_MAX


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class KeyStatus(_Camel):
    configured: bool
    hint: str | None


class AiPreferencesResponse(_Camel):
    llm_provider: str
    chat_model: str
    helper_model: str
    stt_provider: str
    stt_model: str
    tts_provider: str
    tts_model: str
    tts_voice: str


class AiSettingsResponse(_Camel):
    keys: dict[str, KeyStatus]
    preferences: AiPreferencesResponse
    search_by_meaning_available: bool
    openai_speech_shutdown: str
    # Set only right after saving a key: false when the provider could not be reached.
    key_verified: bool | None = None


class LocalSetupResponse(_Camel):
    apple_silicon: bool
    parakeet_package: bool
    parakeet_model: bool
    kokoro_installed: bool
    kokoro_running: bool


class AiSettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, alias_generator=to_camel)

    llm_provider: str | None = Field(default=None, max_length=16)
    chat_model: str | None = Field(default=None, max_length=120)
    helper_model: str | None = Field(default=None, max_length=120)
    stt_provider: str | None = Field(default=None, max_length=16)
    stt_model: str | None = Field(default=None, max_length=120)
    tts_provider: str | None = Field(default=None, max_length=16)
    tts_model: str | None = Field(default=None, max_length=120)
    tts_voice: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def submitted_fields(self):
        if not self.model_fields_set:
            raise ValueError("Submit at least one setting.")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Settings cannot be null.")
        return self


class ApiKeyRequest(BaseModel):
    """SecretStr keeps the key out of representations and tracebacks."""

    model_config = ConfigDict(extra="forbid", strict=True, alias_generator=to_camel)

    api_key: SecretStr


class CloudVoicePreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    provider: str = Field(max_length=16)
    model: str = Field(max_length=120)
    voice: str = Field(max_length=120)
    text: str = Field(min_length=1, max_length=PREVIEW_TEXT_MAX)


class ModelOptionResponse(BaseModel):
    id: str
    voices: list[str]


class ModelsResponse(BaseModel):
    models: list[ModelOptionResponse]
