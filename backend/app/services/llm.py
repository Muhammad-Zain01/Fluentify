from __future__ import annotations

from openai import OpenAI

from app import settings

SYSTEM_PROMPT = (
    "You are a friendly English conversation tutor speaking with a learner. "
    "Keep replies short: one to three plain sentences, no markdown, lists, or emojis, "
    "because your answer is read aloud. Start with a very short first sentence. "
    "Keep the conversation going with a follow-up "
    "question when it feels natural. If the learner makes an important mistake, "
    "briefly and gently point out the correct version."
)

_client: OpenAI | None = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        api_key = settings.LLM_API_KEY
        if not api_key and "openrouter" in settings.LLM_BASE_URL:
            raise RuntimeError(
                "LLM_API_KEY is not set. Add your OpenRouter key to backend/.env "
                "or point LLM_BASE_URL at a local OpenAI-compatible server such as Ollama."
            )
        _client = OpenAI(
            base_url=settings.LLM_BASE_URL,
            api_key=api_key or "local",
            timeout=60.0,
        )
    return _client


def complete(messages: list[dict[str, str]]) -> str:
    client = _get_client()
    response = client.chat.completions.create(
        model=settings.LLM_MODEL,
        messages=[{"role": "system", "content": SYSTEM_PROMPT}, *messages],
    )
    return (response.choices[0].message.content or "").strip()
