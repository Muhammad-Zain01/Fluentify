"""OpenRouter speech: fixed text per HTTP request, streamed PCM response.

This is NOT the ElevenLabs bidirectional WebSocket API. Flush boundaries
submit short accumulated text segments; ordered requests overlap the LLM.
"""
from __future__ import annotations

import asyncio
import contextlib
import time
import re
from collections.abc import AsyncIterator

import httpx

from app.audio import Pcm16Assembler
from app.observability import log_event
from app.services.tts import (
    StreamingTts, TtsAudio, TtsClosed, TtsConfigError, TtsConnectionError,
    TtsError, TtsEvent, TtsFlushed,
)


class OpenRouterStreamingTts(StreamingTts):
    sample_rate = 24000

    def __init__(self, *, api_key: str, model: str, voice: str, speed: float = 1.0,
                 client: httpx.AsyncClient | None = None) -> None:
        self._api_key = api_key
        self._model = model
        self._voice = voice
        self._speed = speed
        self._client = client
        self._owns_client = client is None
        self._pending = ""
        self._previous = ""
        self._jobs: asyncio.Queue[tuple[int, str, str]] = asyncio.Queue(maxsize=16)
        self._events: asyncio.Queue[TtsEvent] = asyncio.Queue(maxsize=256)
        self._worker: asyncio.Task | None = None
        self._counter = 0
        self._closed = False

    async def connect(self) -> None:
        if not self._api_key:
            raise TtsConfigError("Set OPENROUTER_API_KEY or LLM_API_KEY for speech replies.")
        if self._worker is not None:
            return
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=httpx.Timeout(60, connect=10))
        self._closed = False
        self._worker = asyncio.create_task(self._run())

    async def send_text(self, text: str) -> None:
        if self._closed:
            raise TtsConnectionError("Speech session is closed.")
        self._pending += text
        if len(self._pending) > 8000:
            raise TtsConnectionError("Speech text exceeded the buffer limit.")

    async def flush(self, *, final: bool) -> int | None:
        if self._closed:
            raise TtsConnectionError("Speech session is closed.")
        text = self._pending
        if not final and not re.search(r"(?:\s|[.!?…][\"')\]]*)$", text):
            # LLM deltas can end halfway through a word. Leave that suffix
            # buffered rather than speaking two halves in separate requests.
            boundary = text.rfind(" ")
            if boundary < 0:
                return None
            text = text[:boundary + 1]
        self._pending = self._pending[len(text):]
        if not text.strip() and not final:
            return None
        flush_id = self._counter
        self._counter += 1
        # The empty final job is a barrier behind all previously queued PCM.
        await self._jobs.put((flush_id, text, self._previous))
        self._previous = (self._previous + text)[-500:]
        if final:
            self._previous = ""
        return flush_id

    async def events(self) -> AsyncIterator[TtsEvent]:
        while True:
            event = await self._events.get()
            yield event
            if isinstance(event, TtsClosed):
                return

    async def _run(self) -> None:
        try:
            while True:
                flush_id, text, previous = await self._jobs.get()
                if text.strip():
                    await self._stream_request(text, previous)
                await self._events.put(TtsFlushed(flush_id))
        except asyncio.CancelledError:
            raise
        except Exception as error:
            message = str(error) if isinstance(error, TtsConnectionError) else "OpenRouter speech request failed. Please try again."
            await self._events.put(TtsError(message))

    async def _stream_request(self, text: str, previous: str) -> None:
        payload = {"model": self._model, "voice": self._voice,
                   "input": text, "response_format": "pcm"}
        if self._speed != 1.0:
            payload["speed"] = self._speed
        if previous and self._model.startswith("elevenlabs/"):
            payload["provider"] = {"options": {"elevenlabs": {"previous_text": previous}}}
        started = time.monotonic()
        assembler = Pcm16Assembler()
        received = 0
        async with self._client.stream(
            "POST", "https://openrouter.ai/api/v1/audio/speech",
            headers={"Authorization": f"Bearer {self._api_key}"}, json=payload,
        ) as response:
            if response.status_code != 200:
                # Consume/close the response without leaking upstream bodies or keys.
                await response.aread()
                messages = {
                    401: "OpenRouter rejected the API key. Check the backend key.",
                    402: "OpenRouter has insufficient credit for speech replies.",
                    429: "OpenRouter speech is rate limited. Try again shortly.",
                    400: "OpenRouter rejected the speech model, voice, or format. Check the speech settings.",
                    404: "The configured OpenRouter speech model is unavailable.",
                }
                raise TtsConnectionError(messages.get(response.status_code, "OpenRouter speech is unavailable. Please try again."))
            if "audio/pcm" not in response.headers.get("content-type", "").lower():
                raise TtsConnectionError("OpenRouter returned an unexpected audio format; expected PCM.")
            async for chunk in response.aiter_bytes():
                pcm = assembler.append(chunk)
                if pcm:
                    if not received:
                        log_event("tts.first_pcm", provider="openrouter", model=self._model,
                                  request_id=response.headers.get("x-generation-id"),
                                  first_pcm_ms=round((time.monotonic() - started) * 1000, 2))
                    received += len(pcm)
                    await self._events.put(TtsAudio(pcm))
        if assembler.finish():
            raise TtsConnectionError("OpenRouter returned an incomplete PCM sample.")
        if not received:
            raise TtsConnectionError("OpenRouter returned no speech audio.")
        log_event("tts.request.completed", provider="openrouter", model=self._model,
                  chars=len(text), audio_bytes=received,
                  elapsed_ms=round((time.monotonic() - started) * 1000, 2))

    async def clear(self, timeout: float | None = None) -> None:
        worker, self._worker = self._worker, None
        if worker:
            worker.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await worker
        self._pending = self._previous = ""
        for queue in (self._jobs, self._events):
            while not queue.empty():
                queue.get_nowait()
        if not self._closed:
            self._worker = asyncio.create_task(self._run())

    async def close(self) -> None:
        self._closed = True
        await self.clear()
        if self._client is not None and self._owns_client:
            await self._client.aclose()
            self._client = None
        self._events.put_nowait(TtsClosed("closed"))

    async def synthesize(self, text: str) -> tuple[bytes, int]:
        await self.connect()
        try:
            await self.send_text(text)
            flush_id = await self.flush(final=True)
            chunks = []
            async with asyncio.timeout(60):
                async for event in self.events():
                    if isinstance(event, TtsAudio):
                        chunks.append(event.pcm)
                    elif isinstance(event, TtsError):
                        raise TtsConnectionError(event.message)
                    elif isinstance(event, TtsFlushed) and event.flush_id == flush_id:
                        break
            return b"".join(chunks), self.sample_rate
        finally:
            await self.close()
