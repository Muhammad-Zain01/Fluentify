"""Turn a whole piece of text into one playable recording."""

import asyncio

from app.contracts.tts import StreamingTts, TtsInvalidAudio
from app.lib.audio import pcm16_to_wav

SYNTHESIS_TIMEOUT_SECONDS = 90


async def synthesize_wav(adapter: StreamingTts, text: str) -> bytes:
    """Speak `text` and close the adapter. Raises its errors, TimeoutError or TtsInvalidAudio."""
    try:
        async with asyncio.timeout(SYNTHESIS_TIMEOUT_SECONDS):
            pcm, rate = await adapter.synthesize(text)
    finally:
        await adapter.close()
    if not pcm or len(pcm) % 2 or rate <= 0:
        raise TtsInvalidAudio("The speech provider returned invalid audio.")
    return pcm16_to_wav(pcm, rate)
