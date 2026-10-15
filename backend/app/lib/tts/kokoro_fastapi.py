"""Streaming PCM adapter for a locally hosted Kokoro-FastAPI server."""

from __future__ import annotations

import asyncio
import contextlib
import re
import time
from collections.abc import AsyncIterator

import httpx

from app import settings
from app.contracts.tts import (
    TtsAudio,
    TtsClearTimeout,
    TtsClosed,
    TtsConfigError,
    TtsConnectionError,
    TtsError,
    TtsEvent,
    TtsFlushed,
)
from app.lib.audio import Pcm16Assembler
from app.lib.logger import AppLogger, app_logger


async def fetch_voice_ids(client: httpx.AsyncClient, base_url: str) -> list[str]:
    """Read both upstream catalogue formats, ignoring malformed individual entries."""
    try:
        async with asyncio.timeout(settings.VOICE_TTS_READY_TIMEOUT_SECONDS):
            response = await client.get(f"{base_url.rstrip('/')}/audio/voices")
            response.raise_for_status()
            payload = response.json()
            available = payload.get("voices") if isinstance(payload, dict) else None
            if not isinstance(available, list):
                raise ValueError("Invalid voice catalogue.")
            ids = [
                item if isinstance(item, str) else item.get("id")
                for item in available
                if isinstance(item, (str, dict))
            ]
            return [voice for voice in ids if isinstance(voice, str)]
    except (httpx.HTTPError, ValueError, TimeoutError) as error:
        raise TtsConnectionError("The speech voice catalogue is unavailable.") from error


class KokoroFastApiTts:
    sample_rate = 24000

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        voice: str,
        speed: float,
        client: httpx.AsyncClient | None = None,
        logger: AppLogger = app_logger,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model, self._voice, self._speed = model, voice, speed
        self._client = client
        self._owns_client = client is None
        self._logger = logger
        self._events: asyncio.Queue[TtsEvent] = asyncio.Queue(maxsize=128)
        self._jobs: asyncio.Queue[tuple[int, str]] = asyncio.Queue(maxsize=8)
        self._worker: asyncio.Task | None = None
        self._buffer = ""
        self._flush_id = 0
        self._closed = False
        self._retired = False

    def set_speed(self, speed: float) -> None:
        """Speed for phrases synthesized from now on."""
        self._speed = speed

    async def connect(self) -> None:
        if self._retired:
            raise TtsConnectionError(
                "This Kokoro speech session was retired after a cancellation timeout. Create a new session."
            )
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=httpx.Timeout(90, connect=3))
        try:
            voice_ids = await fetch_voice_ids(self._client, self._base_url)
            if self._voice not in voice_ids:
                raise TtsConfigError(
                    f"Kokoro voice {self._voice!r} is unavailable. Check the local Kokoro-FastAPI voices."
                )
        except TtsConfigError:
            await self.close()
            raise
        except Exception as error:
            await self.close()
            raise TtsConnectionError(
                f"Local Kokoro-FastAPI is unavailable at {self._base_url}. "
                "From backend, run `.venv/bin/python scripts/start_voice_backend.py`. "
                "If not installed, first run `.venv/bin/python scripts/kokoro_service.py setup`."
            ) from error
        self._closed = False
        self._worker = asyncio.create_task(self._run())
        self._logger.event(
            "tts.connection.ready",
            provider="kokoro_fastapi",
            voice=self._voice,
            sample_rate=self.sample_rate,
            model_host="long_lived_local_service",
        )

    async def send_text(self, text: str) -> None:
        if self._closed:
            raise TtsConnectionError("Kokoro speech session is closed.")
        self._buffer += text
        if len(self._buffer) > settings.VOICE_MAX_TEXT_CHARS:
            raise TtsConnectionError("Speech text exceeded the configured limit.")

    async def flush(self, *, final: bool) -> int | None:
        if self._closed:
            raise TtsConnectionError("Kokoro speech session is closed.")
        text = self._buffer
        if not final and not re.search(r"(?:\s|[.!?…][\"')\]]*)$", text):
            boundary = text.rfind(" ")
            if boundary < 0:
                return None
            text = text[: boundary + 1]
        self._buffer = self._buffer[len(text) :]
        flush_id = self._flush_id
        self._flush_id += 1
        await self._jobs.put((flush_id, text))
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
                flush_id, text = await self._jobs.get()
                if text.strip():
                    await self._stream_phrase(flush_id, text)
                if self._closed:
                    return
                await self._events.put(TtsFlushed(flush_id))
        except asyncio.CancelledError:
            raise
        except TtsConnectionError as error:
            # These errors are constructed by this adapter with safe status/readiness details.
            if not self._closed:
                await self._events.put(TtsError(str(error)))
        except Exception as error:
            if not self._closed:
                self._logger.error("tts.provider.failed", exception=error)
                await self._events.put(
                    TtsError("Kokoro could not synthesize speech. Check that the speech service is running.")
                )

    async def _stream_phrase(self, segment_id: int, text: str) -> None:
        started = time.monotonic()
        first_pcm = True
        total_bytes = 0
        assembler = Pcm16Assembler()
        payload = {
            "model": self._model,
            "input": text,
            "voice": self._voice,
            "response_format": "pcm",
            "stream": True,
            "speed": self._speed,
        }
        assert self._client is not None
        async with self._client.stream("POST", f"{self._base_url}/audio/speech", json=payload) as response:
            if response.status_code != 200:
                await response.aread()
                raise TtsConnectionError(
                    f"Local Kokoro-FastAPI returned HTTP {response.status_code}. Check its logs and model readiness."
                )
            async for chunk in response.aiter_bytes():
                if self._closed:
                    raise asyncio.CancelledError
                pcm = assembler.append(chunk)
                if pcm:
                    if first_pcm:
                        first_pcm = False
                        self._logger.event(
                            "tts.first_pcm",
                            provider="kokoro_fastapi",
                            segment_id=segment_id,
                            first_pcm_ms=round((time.monotonic() - started) * 1000, 2),
                        )
                    total_bytes += len(pcm)
                    await self._events.put(TtsAudio(pcm))
        if assembler.finish():
            raise TtsConnectionError("Kokoro returned an incomplete PCM sample.")
        if total_bytes == 0:
            raise TtsConnectionError("Kokoro returned no speech audio.")
        self._logger.event(
            "tts.segment.completed",
            provider="kokoro_fastapi",
            segment_id=segment_id,
            chars=len(text),
            audio_bytes=total_bytes,
            elapsed_ms=round((time.monotonic() - started) * 1000, 2),
        )

    async def clear(self, timeout: float | None = None) -> None:
        timeout = settings.VOICE_TTS_CLEAR_TIMEOUT_SECONDS if timeout is None else timeout
        worker = self._worker
        if worker is not None:
            worker.cancel()
            done, _ = await asyncio.wait({worker}, timeout=max(0, timeout))
            if not done:
                # Retire this adapter instead of letting delayed cleanup share
                # an audio stream with a subsequent turn.
                self._closed = True
                self._retired = True
                self._worker = None
                worker.add_done_callback(self._consume_worker_result)
                raise TtsClearTimeout(
                    "Kokoro speech cancellation exceeded its deadline; reconnect the speech session."
                )
            self._worker = None
            self._consume_worker_result(worker)
        self._buffer = ""
        for queue in (self._jobs, self._events):
            while not queue.empty():
                with contextlib.suppress(asyncio.QueueEmpty):
                    queue.get_nowait()
        if not self._closed:
            self._worker = asyncio.create_task(self._run())

    async def close(self) -> None:
        self._closed = True
        worker, self._worker = self._worker, None
        if worker is not None:
            worker.cancel()
            done, _ = await asyncio.wait({worker}, timeout=settings.VOICE_TTS_CLEAR_TIMEOUT_SECONDS)
            if done:
                self._consume_worker_result(worker)
            else:
                self._retired = True
                worker.add_done_callback(self._consume_worker_result)
        if self._client is not None and self._owns_client:
            await self._client.aclose()
            self._client = None
        with contextlib.suppress(asyncio.QueueFull):
            self._events.put_nowait(TtsClosed("closed"))

    @staticmethod
    def _consume_worker_result(worker: asyncio.Task) -> None:
        with contextlib.suppress(asyncio.CancelledError, Exception):
            worker.result()

    async def synthesize(self, text: str) -> tuple[bytes, int]:
        try:
            await self.connect()
            await self.send_text(text)
            final_id = await self.flush(final=True)
            chunks: list[bytes] = []
            async with asyncio.timeout(90):
                async for event in self.events():
                    if isinstance(event, TtsAudio):
                        chunks.append(event.pcm)
                    elif isinstance(event, TtsError):
                        raise TtsConnectionError(event.message)
                    elif isinstance(event, TtsFlushed) and event.flush_id == final_id:
                        break
            return b"".join(chunks), self.sample_rate
        finally:
            await self.close()
