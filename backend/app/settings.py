import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return int(value)


FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")
FRONTEND_ORIGINS = [
    origin.strip()
    for origin in os.getenv("FRONTEND_ORIGINS", FRONTEND_ORIGIN).split(",")
    if origin.strip()
]

MODELS_DIR = Path(__file__).resolve().parents[2] / "models"
WHISPER_DIR = MODELS_DIR / "whisper"
KOKORO_DIR = MODELS_DIR / "kokoro"

WHISPER_MODEL = os.getenv("WHISPER_MODEL", "large-v3-turbo")
WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "cpu")
WHISPER_COMPUTE_TYPE = os.getenv("WHISPER_COMPUTE_TYPE", "int8")
WHISPER_LANGUAGE = os.getenv("WHISPER_LANGUAGE", "en")
WHISPER_INITIAL_PROMPT = os.getenv(
    "WHISPER_INITIAL_PROMPT",
    "Umm, let me think, like, hmm... okay, so I, I was going to...",
)

KOKORO_VOICE = os.getenv("KOKORO_VOICE", "af_heart")
KOKORO_SPEED = float(os.getenv("KOKORO_SPEED", "1.0"))
KOKORO_LANG = os.getenv("KOKORO_LANG", "en-us")

LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://openrouter.ai/api/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "google/gemini-2.5-flash-lite")
LLM_MAX_HISTORY = int(os.getenv("LLM_MAX_HISTORY", "20"))
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "60"))

# STT supports local/Deepgram; spoken output uses OpenRouter only.
STT_PROVIDER = os.getenv("STT_PROVIDER", "local").strip().lower()
TTS_PROVIDER = os.getenv("TTS_PROVIDER", "openrouter").strip().lower()
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "") or LLM_API_KEY
OPENROUTER_TTS_MODEL = os.getenv("OPENROUTER_TTS_MODEL", "elevenlabs/eleven-flash-v2.5")
OPENROUTER_TTS_VOICE = os.getenv("OPENROUTER_TTS_VOICE", "sarah")
OPENROUTER_TTS_SPEED = float(os.getenv("OPENROUTER_TTS_SPEED", "1.0"))

DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY", "")
DEEPGRAM_STT_MODEL = os.getenv("DEEPGRAM_STT_MODEL", "nova-3")
DEEPGRAM_TTS_MODEL = os.getenv("DEEPGRAM_TTS_MODEL", "aura-2-thalia-en")
DEEPGRAM_STT_LANGUAGE = os.getenv("DEEPGRAM_STT_LANGUAGE", "en-US")
DEEPGRAM_TTS_SAMPLE_RATE = _env_int("DEEPGRAM_TTS_SAMPLE_RATE", 24000)
DEEPGRAM_STT_URL = "wss://api.deepgram.com/v1/listen"
DEEPGRAM_TTS_URL = "wss://api.deepgram.com/v1/speak"
DEEPGRAM_BATCH_URL = "https://api.deepgram.com/v1/listen"

# Voice pipeline tuning. VOICE_ENDPOINTING_MS deliberately tolerates learner
# hesitation; do not replace it with an aggressive chatbot default.
VOICE_INPUT_SAMPLE_RATE = _env_int("VOICE_INPUT_SAMPLE_RATE", 16000)
VOICE_INPUT_FRAME_MS = _env_int("VOICE_INPUT_FRAME_MS", 40)
VOICE_ENDPOINTING_MS = _env_int("VOICE_ENDPOINTING_MS", 800)
VOICE_UTTERANCE_END_MS = _env_int("VOICE_UTTERANCE_END_MS", 1000)
VOICE_MAX_UTTERANCE_SECONDS = _env_int("VOICE_MAX_UTTERANCE_SECONDS", 120)
VOICE_PLAYBACK_PREBUFFER_MS = _env_int("VOICE_PLAYBACK_PREBUFFER_MS", 120)
VOICE_TTS_FIRST_FLUSH_WAIT_MS = _env_int("VOICE_TTS_FIRST_FLUSH_WAIT_MS", 700)
VOICE_TTS_MAX_FLUSHES_PER_MINUTE = _env_int("VOICE_TTS_MAX_FLUSHES_PER_MINUTE", 18)
VOICE_SESSION_IDLE_TIMEOUT_SECONDS = _env_int("VOICE_SESSION_IDLE_TIMEOUT_SECONDS", 60)
VOICE_MAX_SESSIONS = _env_int("VOICE_MAX_SESSIONS", 32)
VOICE_MAX_TEXT_CHARS = _env_int("VOICE_MAX_TEXT_CHARS", 2000)
VOICE_MAX_RECORDING_BYTES = _env_int("VOICE_MAX_RECORDING_BYTES", 8 * 1024 * 1024)
VOICE_LOG_CONTENT = _env_bool("VOICE_LOG_CONTENT", False)

VOICE_PROTOCOL_START_TIMEOUT_SECONDS = float(os.getenv("VOICE_PROTOCOL_START_TIMEOUT_SECONDS", "15"))
VOICE_TTS_READY_TIMEOUT_SECONDS = float(os.getenv("VOICE_TTS_READY_TIMEOUT_SECONDS", "10"))
VOICE_TTS_FLUSH_TIMEOUT_SECONDS = float(os.getenv("VOICE_TTS_FLUSH_TIMEOUT_SECONDS", "60"))
VOICE_TTS_CLEAR_TIMEOUT_SECONDS = float(os.getenv("VOICE_TTS_CLEAR_TIMEOUT_SECONDS", "2"))
VOICE_STT_FINALIZE_TIMEOUT_SECONDS = float(os.getenv("VOICE_STT_FINALIZE_TIMEOUT_SECONDS", "1.5"))

SUPPORTED_INPUT_SAMPLE_RATES = (8000, 16000, 24000, 32000, 48000)
VALID_STT_PROVIDERS = ("local", "deepgram")
VALID_TTS_PROVIDERS = ("openrouter",)


def config_problems() -> list[str]:
    problems: list[str] = []
    if STT_PROVIDER not in VALID_STT_PROVIDERS:
        problems.append(
            f"STT_PROVIDER must be one of {', '.join(VALID_STT_PROVIDERS)} (got {STT_PROVIDER!r})."
        )
    if TTS_PROVIDER not in VALID_TTS_PROVIDERS:
        problems.append(
            f"TTS_PROVIDER must be one of {', '.join(VALID_TTS_PROVIDERS)} (got {TTS_PROVIDER!r})."
        )
    if "deepgram" in (STT_PROVIDER, TTS_PROVIDER) and not DEEPGRAM_API_KEY:
        problems.append(
            "DEEPGRAM_API_KEY is required when STT_PROVIDER or TTS_PROVIDER is 'deepgram'. "
            "Add your Deepgram key to backend/.env (Deepgram billing is separate from OpenRouter)."
        )
    if TTS_PROVIDER == "openrouter" and not OPENROUTER_API_KEY:
        problems.append("Set OPENROUTER_API_KEY or LLM_API_KEY in backend/.env for speech replies.")
    if VOICE_TTS_MAX_FLUSHES_PER_MINUTE < 1:
        problems.append("VOICE_TTS_MAX_FLUSHES_PER_MINUTE must be at least 1.")
    if VOICE_INPUT_SAMPLE_RATE not in SUPPORTED_INPUT_SAMPLE_RATES:
        problems.append(
            f"VOICE_INPUT_SAMPLE_RATE must be one of {', '.join(map(str, SUPPORTED_INPUT_SAMPLE_RATES))}."
        )
    if LLM_MAX_HISTORY < 2:
        problems.append("LLM_MAX_HISTORY must be at least 2.")
    return problems


def validate_voice_config() -> None:
    """Raise RuntimeError with actionable problems, if any."""
    problems = config_problems()
    if problems:
        raise RuntimeError("Invalid voice configuration:\n- " + "\n- ".join(problems))
