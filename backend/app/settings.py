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
PARAKEET_DIR = MODELS_DIR / "parakeet"

# Parakeet TDT on MLX (Apple Silicon only) transcribes every recording.
# PARAKEET_MODEL is a local model directory; scripts/download_parakeet.py fills the default.
PARAKEET_MODEL = os.getenv("PARAKEET_MODEL", "").strip() or str(PARAKEET_DIR)

KOKORO_VOICE = os.getenv("KOKORO_VOICE", "af_heart")
KOKORO_SPEED = float(os.getenv("KOKORO_SPEED", "1.0"))
# Range a learner may choose for the tutor's speaking speed.
KOKORO_MODEL = os.getenv("KOKORO_MODEL", "kokoro")
KOKORO_BASE_URL = os.getenv("KOKORO_BASE_URL", "http://127.0.0.1:8880/v1").rstrip("/")

LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://openrouter.ai/api/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "openai/gpt-6-luna")
LLM_MAX_HISTORY = int(os.getenv("LLM_MAX_HISTORY", "20"))
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "60"))

# Live performance evaluation: the last N persisted messages are scored after
# every Nth learner message, using the same LLM_MODEL as the tutor.
PERFORMANCE_WINDOW = int(os.getenv("PERFORMANCE_WINDOW", "10"))
PERFORMANCE_EVERY_LEARNER_MESSAGES = int(os.getenv("PERFORMANCE_EVERY_LEARNER_MESSAGES", "5"))
PERFORMANCE_TIMEOUT_SECONDS = float(os.getenv("PERFORMANCE_TIMEOUT_SECONDS", "30"))
VOCABULARY_TIMEOUT_SECONDS = float(os.getenv("VOCABULARY_TIMEOUT_SECONDS", "30"))

# Untitled conversations are named once, after this many learner messages, from
# the latest SESSION_TITLE_MESSAGES messages. Learners can rename or regenerate.
SESSION_TITLE_AFTER_LEARNER_MESSAGES = _env_int("SESSION_TITLE_AFTER_LEARNER_MESSAGES", 2)
SESSION_TITLE_MESSAGES = _env_int("SESSION_TITLE_MESSAGES", 30)
SESSION_TITLE_TIMEOUT_SECONDS = float(os.getenv("SESSION_TITLE_TIMEOUT_SECONDS", "20"))

# Weekly progress report: one call per conversation segment, then one call for the text.
PROGRESS_REPORT_MODEL = os.getenv("PROGRESS_REPORT_MODEL", "openai/gpt-6-luna").strip()
PROGRESS_REPORT_CONCURRENCY = _env_int("PROGRESS_REPORT_CONCURRENCY", 3)
# Approximate tokens of transcript per segment call (estimated as characters / 4).
PROGRESS_REPORT_SEGMENT_TOKENS = _env_int("PROGRESS_REPORT_SEGMENT_TOKENS", 6000)
PROGRESS_REPORT_TIMEOUT_SECONDS = float(os.getenv("PROGRESS_REPORT_TIMEOUT_SECONDS", "60"))
# Most recently changed active vocabulary items included in each tutor reply
# until the session has its own suggestions.
VOCABULARY_TUTOR_LIMIT = _env_int("VOCABULARY_TUTOR_LIMIT", 12)

# Vocabulary meanings are embedded through the same OpenAI-compatible endpoint as the LLM.
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "openai/text-embedding-3-small").strip()
EMBEDDING_TIMEOUT_SECONDS = float(os.getenv("EMBEDDING_TIMEOUT_SECONDS", "20"))

# Live vocabulary suggestions: after each tutor reply a cheap model describes the
# conversation, the closest VOCABULARY_SHORTLIST words are found by embedding, and
# the model picks at most VOCABULARY_SUGGESTIONS_MAX of them for the session panel.
VOCABULARY_SUGGEST_MODEL = os.getenv("VOCABULARY_SUGGEST_MODEL", "openai/gpt-6-luna").strip()
VOCABULARY_SUGGEST_MESSAGES = _env_int("VOCABULARY_SUGGEST_MESSAGES", 6)
VOCABULARY_SHORTLIST = _env_int("VOCABULARY_SHORTLIST", 40)
VOCABULARY_SUGGESTIONS_MAX = _env_int("VOCABULARY_SUGGESTIONS_MAX", 8)
VOCABULARY_SUGGEST_TIMEOUT_SECONDS = float(os.getenv("VOCABULARY_SUGGEST_TIMEOUT_SECONDS", "20"))

# Lessons: a cheap model checks every learner message against the lesson; the
# tutor model writes personal lessons. Memory is recalled by meaning for each reply.
LESSON_ASSESS_MODEL = os.getenv("LESSON_ASSESS_MODEL", "openai/gpt-6-luna").strip()
LESSON_ASSESS_TIMEOUT_SECONDS = float(os.getenv("LESSON_ASSESS_TIMEOUT_SECONDS", "20"))
# How long a lesson reply waits for the check of the message it answers before going on without it.
LESSON_ASSESS_WAIT_SECONDS = float(os.getenv("LESSON_ASSESS_WAIT_SECONDS", "2"))
LESSON_GENERATE_MODEL = os.getenv("LESSON_GENERATE_MODEL", "").strip() or LLM_MODEL
LESSON_GENERATE_TIMEOUT_SECONDS = float(os.getenv("LESSON_GENERATE_TIMEOUT_SECONDS", "60"))
MEMORY_RECALL_LIMIT = _env_int("MEMORY_RECALL_LIMIT", 5)
# Cosine distance (0 = same meaning, 2 = opposite) above which a memory is not related.
MEMORY_RECALL_MAX_DISTANCE = float(os.getenv("MEMORY_RECALL_MAX_DISTANCE", "0.75"))
# How long a reply waits for this turn's memory search before using the previous results.
MEMORY_RECALL_WAIT_SECONDS = float(os.getenv("MEMORY_RECALL_WAIT_SECONDS", "0.3"))

# Recordings are transcribed locally by Parakeet (MLX); spoken output uses local Kokoro-FastAPI.
TTS_PROVIDER = os.getenv("TTS_PROVIDER", "kokoro_fastapi").strip().lower()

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

VALID_TTS_PROVIDERS = ("kokoro_fastapi",)


def config_problems() -> list[str]:
    problems: list[str] = []
    if TTS_PROVIDER not in VALID_TTS_PROVIDERS:
        problems.append(
            f"TTS_PROVIDER must be one of {', '.join(VALID_TTS_PROVIDERS)} (got {TTS_PROVIDER!r})."
        )
    if not KOKORO_BASE_URL.startswith(("http://", "https://")):
        problems.append("KOKORO_BASE_URL must be an HTTP(S) URL for local Kokoro-FastAPI.")
    if LLM_MAX_HISTORY < 2:
        problems.append("LLM_MAX_HISTORY must be at least 2.")
    if PERFORMANCE_WINDOW < 2:
        problems.append("PERFORMANCE_WINDOW must be at least 2.")
    if PERFORMANCE_EVERY_LEARNER_MESSAGES < 1:
        problems.append("PERFORMANCE_EVERY_LEARNER_MESSAGES must be at least 1.")
    if PERFORMANCE_TIMEOUT_SECONDS <= 0:
        problems.append("PERFORMANCE_TIMEOUT_SECONDS must be greater than 0.")
    if SESSION_TITLE_AFTER_LEARNER_MESSAGES < 1:
        problems.append("SESSION_TITLE_AFTER_LEARNER_MESSAGES must be at least 1.")
    if SESSION_TITLE_MESSAGES < 2:
        problems.append("SESSION_TITLE_MESSAGES must be at least 2.")
    if SESSION_TITLE_TIMEOUT_SECONDS <= 0:
        problems.append("SESSION_TITLE_TIMEOUT_SECONDS must be greater than 0.")
    if not PROGRESS_REPORT_MODEL:
        problems.append("PROGRESS_REPORT_MODEL must name an OpenRouter model.")
    if not 1 <= PROGRESS_REPORT_CONCURRENCY <= 10:
        problems.append("PROGRESS_REPORT_CONCURRENCY must be between 1 and 10.")
    if PROGRESS_REPORT_SEGMENT_TOKENS < 1000:
        problems.append("PROGRESS_REPORT_SEGMENT_TOKENS must be at least 1000.")
    if PROGRESS_REPORT_TIMEOUT_SECONDS <= 0:
        problems.append("PROGRESS_REPORT_TIMEOUT_SECONDS must be greater than 0.")
    if not LESSON_ASSESS_MODEL:
        problems.append("LESSON_ASSESS_MODEL must name an OpenRouter model.")
    if LESSON_ASSESS_TIMEOUT_SECONDS <= 0 or LESSON_GENERATE_TIMEOUT_SECONDS <= 0:
        problems.append("Lesson timeouts must be greater than 0.")
    if not 0 <= LESSON_ASSESS_WAIT_SECONDS <= 5:
        problems.append("LESSON_ASSESS_WAIT_SECONDS must be between 0 and 5.")
    if not 1 <= MEMORY_RECALL_LIMIT <= 20:
        problems.append("MEMORY_RECALL_LIMIT must be between 1 and 20.")
    if not 0 < MEMORY_RECALL_MAX_DISTANCE <= 2:
        problems.append("MEMORY_RECALL_MAX_DISTANCE must be greater than 0 and at most 2.")
    if MEMORY_RECALL_WAIT_SECONDS < 0:
        problems.append("MEMORY_RECALL_WAIT_SECONDS cannot be negative.")
    if not EMBEDDING_MODEL:
        problems.append("EMBEDDING_MODEL must name an embedding model.")
    if EMBEDDING_TIMEOUT_SECONDS <= 0:
        problems.append("EMBEDDING_TIMEOUT_SECONDS must be greater than 0.")
    if not VOCABULARY_SUGGEST_MODEL:
        problems.append("VOCABULARY_SUGGEST_MODEL must name an OpenRouter model.")
    if VOCABULARY_SUGGEST_MESSAGES < 2:
        problems.append("VOCABULARY_SUGGEST_MESSAGES must be at least 2.")
    if not 5 <= VOCABULARY_SHORTLIST <= 100:
        problems.append("VOCABULARY_SHORTLIST must be between 5 and 100.")
    if not 1 <= VOCABULARY_SUGGESTIONS_MAX <= min(12, VOCABULARY_SHORTLIST):
        problems.append(
            "VOCABULARY_SUGGESTIONS_MAX must be between 1 and 12, and at most VOCABULARY_SHORTLIST."
        )
    if VOCABULARY_SUGGEST_TIMEOUT_SECONDS <= 0:
        problems.append("VOCABULARY_SUGGEST_TIMEOUT_SECONDS must be greater than 0.")
    return problems


def validate_voice_config() -> None:
    """Raise RuntimeError with actionable problems, if any."""
    problems = config_problems()
    if problems:
        raise RuntimeError("Invalid voice configuration:\n- " + "\n- ".join(problems))
