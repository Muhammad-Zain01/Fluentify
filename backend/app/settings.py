import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")

DATABASE_URL = os.getenv("DATABASE_URL", "")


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
    origin.strip() for origin in os.getenv("FRONTEND_ORIGINS", FRONTEND_ORIGIN).split(",") if origin.strip()
]

MODELS_DIR = Path(__file__).resolve().parents[2] / "models"
WHISPER_DIR = MODELS_DIR / "whisper"
PARAKEET_DIR = MODELS_DIR / "parakeet"

WHISPER_MODEL = os.getenv("WHISPER_MODEL", "large-v3-turbo")
WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "cpu")
WHISPER_COMPUTE_TYPE = os.getenv("WHISPER_COMPUTE_TYPE", "int8")
WHISPER_LANGUAGE = os.getenv("WHISPER_LANGUAGE", "en")
WHISPER_INITIAL_PROMPT = os.getenv(
    "WHISPER_INITIAL_PROMPT",
    "Umm, let me think, like, hmm... okay, so I, I was going to...",
)

# Parakeet TDT on MLX (Apple Silicon only); selected with STT_PROVIDER=parakeet.
# PARAKEET_MODEL is a local model directory; scripts/download_parakeet.py fills the default.
PARAKEET_MODEL = os.getenv("PARAKEET_MODEL", "").strip() or str(PARAKEET_DIR)

KOKORO_VOICE = os.getenv("KOKORO_VOICE", "af_heart")
KOKORO_SPEED = float(os.getenv("KOKORO_SPEED", "1.0"))
# Range a learner may choose for the tutor's speaking speed.
KOKORO_MODEL = os.getenv("KOKORO_MODEL", "kokoro")
KOKORO_BASE_URL = os.getenv("KOKORO_BASE_URL", "http://127.0.0.1:8880/v1").rstrip("/")

LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://openrouter.ai/api/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "google/gemini-2.5-flash-lite")
LLM_MAX_HISTORY = int(os.getenv("LLM_MAX_HISTORY", "20"))
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "60"))

# Live performance evaluation: the last N persisted messages are scored after
# every Nth learner message, using the same LLM_MODEL as the tutor.
PERFORMANCE_WINDOW = int(os.getenv("PERFORMANCE_WINDOW", "10"))
PERFORMANCE_EVERY_LEARNER_MESSAGES = int(os.getenv("PERFORMANCE_EVERY_LEARNER_MESSAGES", "5"))
PERFORMANCE_TIMEOUT_SECONDS = float(os.getenv("PERFORMANCE_TIMEOUT_SECONDS", "30"))
VOCABULARY_TIMEOUT_SECONDS = float(os.getenv("VOCABULARY_TIMEOUT_SECONDS", "30"))

# Weekly progress report: one call per conversation segment, then one call for the text.
PROGRESS_REPORT_MODEL = os.getenv("PROGRESS_REPORT_MODEL", "openai/gpt-6-luna").strip()
PROGRESS_REPORT_CONCURRENCY = _env_int("PROGRESS_REPORT_CONCURRENCY", 3)
# Approximate tokens of transcript per segment call (estimated as characters / 4).
PROGRESS_REPORT_SEGMENT_TOKENS = _env_int("PROGRESS_REPORT_SEGMENT_TOKENS", 6000)
PROGRESS_REPORT_TIMEOUT_SECONDS = float(os.getenv("PROGRESS_REPORT_TIMEOUT_SECONDS", "60"))
# Most recently changed active vocabulary items included in each tutor reply.
VOCABULARY_TUTOR_LIMIT = _env_int("VOCABULARY_TUTOR_LIMIT", 12)

# STT supports local Whisper, local Parakeet (MLX) and Deepgram; spoken output uses local Kokoro-FastAPI.
STT_PROVIDER = os.getenv("STT_PROVIDER", "local").strip().lower()
TTS_PROVIDER = os.getenv("TTS_PROVIDER", "kokoro_fastapi").strip().lower()

DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY", "")
DEEPGRAM_STT_MODEL = os.getenv("DEEPGRAM_STT_MODEL", "nova-3")
DEEPGRAM_STT_LANGUAGE = os.getenv("DEEPGRAM_STT_LANGUAGE", "en-US")
DEEPGRAM_STT_URL = "wss://api.deepgram.com/v1/listen"
DEEPGRAM_BATCH_URL = "https://api.deepgram.com/v1/listen"

# Voice pipeline tuning. VOICE_ENDPOINTING_MS deliberately tolerates learner
# hesitation; do not replace it with an aggressive chatbot default.
VOICE_INPUT_SAMPLE_RATE = _env_int("VOICE_INPUT_SAMPLE_RATE", 16000)
VOICE_ENDPOINTING_MS = _env_int("VOICE_ENDPOINTING_MS", 800)
VOICE_UTTERANCE_END_MS = _env_int("VOICE_UTTERANCE_END_MS", 1000)
VOICE_MAX_UTTERANCE_SECONDS = _env_int("VOICE_MAX_UTTERANCE_SECONDS", 120)
VOICE_TTS_FIRST_FLUSH_WAIT_MS = _env_int("VOICE_TTS_FIRST_FLUSH_WAIT_MS", 700)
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
VALID_STT_PROVIDERS = ("local", "parakeet", "deepgram")
VALID_TTS_PROVIDERS = ("kokoro_fastapi",)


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
    if STT_PROVIDER == "deepgram" and not DEEPGRAM_API_KEY:
        problems.append(
            "DEEPGRAM_API_KEY is required when STT_PROVIDER is 'deepgram'. "
            "Add your Deepgram key to backend/.env (Deepgram billing is separate from OpenRouter)."
        )
    if not KOKORO_BASE_URL.startswith(("http://", "https://")):
        problems.append("KOKORO_BASE_URL must be an HTTP(S) URL for local Kokoro-FastAPI.")
    if VOICE_INPUT_SAMPLE_RATE not in SUPPORTED_INPUT_SAMPLE_RATES:
        problems.append(
            f"VOICE_INPUT_SAMPLE_RATE must be one of {', '.join(map(str, SUPPORTED_INPUT_SAMPLE_RATES))}."
        )
    if LLM_MAX_HISTORY < 2:
        problems.append("LLM_MAX_HISTORY must be at least 2.")
    if PERFORMANCE_WINDOW < 2:
        problems.append("PERFORMANCE_WINDOW must be at least 2.")
    if PERFORMANCE_EVERY_LEARNER_MESSAGES < 1:
        problems.append("PERFORMANCE_EVERY_LEARNER_MESSAGES must be at least 1.")
    if PERFORMANCE_TIMEOUT_SECONDS <= 0:
        problems.append("PERFORMANCE_TIMEOUT_SECONDS must be greater than 0.")
    if not PROGRESS_REPORT_MODEL:
        problems.append("PROGRESS_REPORT_MODEL must name an OpenRouter model.")
    if not 1 <= PROGRESS_REPORT_CONCURRENCY <= 10:
        problems.append("PROGRESS_REPORT_CONCURRENCY must be between 1 and 10.")
    if PROGRESS_REPORT_SEGMENT_TOKENS < 1000:
        problems.append("PROGRESS_REPORT_SEGMENT_TOKENS must be at least 1000.")
    if PROGRESS_REPORT_TIMEOUT_SECONDS <= 0:
        problems.append("PROGRESS_REPORT_TIMEOUT_SECONDS must be greater than 0.")
    return problems


def validate_voice_config() -> None:
    """Raise RuntimeError with actionable problems, if any."""
    problems = config_problems()
    if problems:
        raise RuntimeError("Invalid voice configuration:\n- " + "\n- ".join(problems))
