"""Which AI providers the app supports, their defaults, and valid model choices."""

import re
from dataclasses import asdict, dataclass

KEY_PROVIDERS = ("openrouter", "openai", "anthropic")
LLM_PROVIDERS = ("openrouter", "openai", "anthropic")
SPEECH_PROVIDERS = ("local", "openai", "openrouter")
PROVIDER_NAMES = {
    "local": "On this computer",
    "openrouter": "OpenRouter",
    "openai": "OpenAI",
    "anthropic": "Anthropic",
}

# (tutor model, model for background checks)
LLM_DEFAULTS = {
    "openrouter": ("openai/gpt-6-luna", "openai/gpt-6-luna"),
    "openai": ("gpt-6-luna", "gpt-6-luna"),
    "anthropic": ("claude-sonnet-5-5", "claude-haiku-5-5"),
}

LOCAL_STT_MODEL = "parakeet"
STT_DEFAULTS = {"local": LOCAL_STT_MODEL, "openai": "gpt-transcribe", "openrouter": "openai/gpt-transcribe"}

LOCAL_TTS_MODEL = "kokoro"
TTS_DEFAULTS = {
    "local": LOCAL_TTS_MODEL,
    "openai": "gpt-4o-mini-tts",
    "openrouter": "hexgrad/kokoro-82m",
}
_OPENAI_CLASSIC_VOICES = (
    "alloy",
    "ash",
    "coral",
    "echo",
    "fable",
    "nova",
    "onyx",
    "sage",
    "shimmer",
)
OPENAI_TTS_VOICES = {
    "gpt-4o-mini-tts": (*_OPENAI_CLASSIC_VOICES, "ballad", "cedar", "marin", "verse"),
    "tts-1": _OPENAI_CLASSIC_VOICES,
    "tts-1-hd": _OPENAI_CLASSIC_VOICES,
}
# OpenAI has announced that all three speech models stop working on this date.
OPENAI_TTS_SHUTDOWN = "2027-01-06"

# Replies play as raw PCM, and OpenRouter does not report its sample rate. Only
# model families with a known rate are offered, so speech never plays at the wrong speed.
_OPENROUTER_TTS_RATES = (
    ("hexgrad/kokoro-", 24000),
    ("google/gemini-", 24000),
    ("microsoft/mai-voice-", 24000),
    ("heygen/", 44100),
)
PREFERRED_VOICES = {"hexgrad/": "af_heart", "google/": "Kore", "heygen/": "nadine"}

MODEL_PATTERN = r"^[A-Za-z0-9~][A-Za-z0-9._:/~-]{0,119}$"
VOICE_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,119}$"
API_KEY_MIN, API_KEY_MAX = 16, 400


class InvalidChoice(ValueError):
    """A provider, model, voice or key that the app cannot use."""


@dataclass(frozen=True)
class AiPreferences:
    llm_provider: str = "openrouter"
    chat_model: str = LLM_DEFAULTS["openrouter"][0]
    helper_model: str = LLM_DEFAULTS["openrouter"][1]
    stt_provider: str = "local"
    stt_model: str = LOCAL_STT_MODEL
    tts_provider: str = "local"
    tts_model: str = LOCAL_TTS_MODEL
    # Only cloud voices; the local voice stays in the learner's preferences.
    tts_voice: str = ""


def openrouter_tts_rate(model: str) -> int | None:
    if model.startswith("google/") and "tts" not in model:
        return None
    return next((rate for prefix, rate in _OPENROUTER_TTS_RATES if model.startswith(prefix)), None)


def tts_sample_rate(provider: str, model: str) -> int:
    rate = openrouter_tts_rate(model) if provider == "openrouter" else 24000
    if rate is None:
        raise InvalidChoice("This voice model's audio format is not supported.")
    return rate


def default_voice(provider: str, model: str) -> str:
    if provider == "openai":
        return "coral"
    if provider == "openrouter":
        return next((voice for prefix, voice in PREFERRED_VOICES.items() if model.startswith(prefix)), "")
    return ""


def apply_changes(current: AiPreferences, changes: dict[str, str]) -> AiPreferences:
    """Merge a partial update; switching provider resets its models to safe defaults."""
    values = {**asdict(current), **changes}

    def switched(field: str) -> bool:
        return field in changes and changes[field] != getattr(current, field)

    if switched("llm_provider") and values["llm_provider"] in LLM_DEFAULTS:
        chat, helper = LLM_DEFAULTS[values["llm_provider"]]
        values["chat_model"] = changes.get("chat_model", chat)
        values["helper_model"] = changes.get("helper_model", helper)
    if switched("stt_provider") and values["stt_provider"] in STT_DEFAULTS:
        values["stt_model"] = changes.get("stt_model", STT_DEFAULTS[values["stt_provider"]])
    if switched("tts_provider") and values["tts_provider"] in TTS_DEFAULTS:
        values["tts_model"] = changes.get("tts_model", TTS_DEFAULTS[values["tts_provider"]])
    if (switched("tts_provider") or switched("tts_model")) and "tts_voice" not in changes:
        values["tts_voice"] = default_voice(values["tts_provider"], values["tts_model"])
    # The local models are fixed.
    if values["stt_provider"] == "local":
        values["stt_model"] = LOCAL_STT_MODEL
    if values["tts_provider"] == "local":
        values["tts_model"], values["tts_voice"] = LOCAL_TTS_MODEL, ""
    result = AiPreferences(**values)
    validate(result)
    return result


def validate(preferences: AiPreferences) -> None:
    if preferences.llm_provider not in LLM_PROVIDERS:
        raise InvalidChoice("Choose OpenRouter, OpenAI or Anthropic for the language model.")
    if preferences.stt_provider not in SPEECH_PROVIDERS or preferences.tts_provider not in SPEECH_PROVIDERS:
        raise InvalidChoice("Speech can run on this computer, OpenAI or OpenRouter.")
    models = (preferences.chat_model, preferences.helper_model, preferences.stt_model, preferences.tts_model)
    if not all(re.fullmatch(MODEL_PATTERN, model) for model in models):
        raise InvalidChoice("Enter a model ID without spaces.")
    provider, model, voice = preferences.tts_provider, preferences.tts_model, preferences.tts_voice
    if provider == "local":
        return
    if not re.fullmatch(VOICE_ID_PATTERN, voice):
        raise InvalidChoice("Choose a voice for this speech model.")
    if provider == "openai" and voice not in OPENAI_TTS_VOICES.get(model, ()):
        raise InvalidChoice("Choose an OpenAI speech model and one of its voices.")
    if provider == "openrouter" and openrouter_tts_rate(model) is None:
        raise InvalidChoice("This voice model's audio format is not supported.")


def clean_api_key(value: str) -> str:
    key = value.strip()
    if not API_KEY_MIN <= len(key) <= API_KEY_MAX or not all("!" <= char <= "~" for char in key):
        raise InvalidChoice("That doesn't look like an API key. Paste the whole key without spaces.")
    return key


def key_hint(key: str) -> str:
    """Enough to recognize a saved key, never enough to use it."""
    return f"…{key[-4:]}"
