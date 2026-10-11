"""Text-to-speech contracts and adapters.

``StreamingTts`` is the contract: callers send text and flush while an
independent receive path yields PCM and completion events.

* ``DeepgramStreamingTts`` — persistent Deepgram Aura WebSocket. Text bytes
  are streamed as ``Speak`` messages; flush acknowledgements correlate to the
  flush that requested them and are rate limited across the connection.
* ``KokoroStreamingTts`` — the local Kokoro model adapted to the same
  contract. Each flush synthesizes the buffered text in a worker thread and
  emits PCM before its flush acknowledgement.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import threading
import time
from collections import deque
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Callable
from urllib.parse import urlencode

import numpy as np
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from kokoro_onnx import Kokoro
from websockets.asyncio.client import connect

from app import settings
from app.observability import log_event

logger = logging.getLogger("english_tutor.voice")

_FLUSH_WINDOW_SECONDS = 60.0
_TEXT_COALESCE_SECONDS = 0.04
KOKORO_DEFAULT_SAMPLE_RATE = 24000


@dataclass(frozen=True)
class TtsAudio:
    pcm: bytes


@dataclass(frozen=True)
class TtsFlushed:
    flush_id: int


@dataclass(frozen=True)
class TtsWarning:
    description: str


@dataclass(frozen=True)
class TtsClosed:
    reason: str


@dataclass(frozen=True)
class TtsError:
    message: str


TtsEvent = TtsAudio | TtsFlushed | TtsWarning | TtsClosed | TtsError


class TtsConfigError(RuntimeError):
    """The provider cannot run with the current configuration."""


class TtsConnectionError(RuntimeError):
    """The provider connection could not be established or was lost."""


class TtsFlushRejected(RuntimeError):
    """A flush could not be sent because the provider rate limit was reached."""


class TtsFlushTimeout(RuntimeError):
    """A flush was sent but its acknowledgement did not arrive."""


class TtsClearTimeout(RuntimeError):
    """A Clear was sent but its acknowledgement did not arrive."""


class FlushLimiter:
    """Rate limits flushes across one TTS connection.

    ``reserve`` slots are held back from optional (early) flushes so terminal
    flushes stay available. The caller's configured cap sits below the
    provider's documented limit to leave headroom.
    """

    def __init__(self, max_per_minute: int, reserve: int = 2) -> None:
        self.max_per_minute = max(1, max_per_minute)
        self.reserve = max(0, min(reserve, self.max_per_minute - 1))
        self._timestamps: deque[float] = deque()

    def allow(self, *, final: bool, now: float | None = None) -> bool:
        now = now if now is not None else time.monotonic()
        self._prune(now)
        return len(self._timestamps) < self._limit(final)

    def next_slot_delay(self, *, final: bool, now: float | None = None) -> float:
        """Seconds until a flush of this kind is allowed again."""
        now = now if now is not None else time.monotonic()
        self._prune(now)
        limit = self._limit(final)
        overflow = len(self._timestamps) - limit
        if overflow < 0:
            return 0.0
        return max(0.0, _FLUSH_WINDOW_SECONDS - (now - self._timestamps[overflow]))

    def record(self, now: float | None = None) -> None:
        self._timestamps.append(now if now is not None else time.monotonic())

    def _limit(self, final: bool) -> int:
        return self.max_per_minute if final else self.max_per_minute - self.reserve

    def _prune(self, now: float) -> None:
        while self._timestamps and now - self._timestamps[0] >= _FLUSH_WINDOW_SECONDS:
            self._timestamps.popleft()


class StreamingTts:
    """Contract: send text/flush/cancel while independently receiving PCM."""

    sample_rate: int = KOKORO_DEFAULT_SAMPLE_RATE

    async def connect(self) -> None:
        raise NotImplementedError

    async def send_text(self, text: str) -> None:
        raise NotImplementedError

    async def flush(self, *, final: bool) -> int | None:
        """Request generation of all buffered text.

        Returns the flush id whose ``TtsFlushed`` event marks completion, or
        ``None`` when an optional early flush was coalesced away by the rate
        limiter.
        """
        raise NotImplementedError

    async def clear(self, timeout: float | None = None) -> None:
        raise NotImplementedError

    def events(self) -> AsyncIterator[TtsEvent]:
        raise NotImplementedError

    async def close(self) -> None:
        raise NotImplementedError

    async def synthesize(self, text: str) -> tuple[bytes, int]:
        """Complete text -> one PCM buffer plus sample rate (for /speak)."""
        raise NotImplementedError


class DeepgramStreamingTts(StreamingTts):
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        sample_rate: int,
        url: str = settings.DEEPGRAM_TTS_URL,
        connector: Callable | None = None,
        max_flushes_per_minute: int | None = None,
        flush_timeout: float | None = None,
        queue_size: int = 512,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._url = url
        self._connector = connector
        self.sample_rate = sample_rate
        self._limiter = FlushLimiter(
            max_flushes_per_minute or settings.VOICE_TTS_MAX_FLUSHES_PER_MINUTE
        )
        self._flush_timeout = flush_timeout or settings.VOICE_TTS_FLUSH_TIMEOUT_SECONDS
        self._queue: asyncio.Queue[TtsEvent] = asyncio.Queue(maxsize=queue_size)
        self._ws = None
        self._receiver: asyncio.Task | None = None
        self._sender: asyncio.Task | None = None
        self._send_lock = asyncio.Lock()
        self._pending_text = ""
        self._text_signal = asyncio.Event()
        self._flush_counter = 0
        self._control_sequence = 0
        self._pending_flushes: deque[int] = deque()
        self._flush_by_sequence: dict[int, int] = {}
        self._clear_waiters: dict[int, asyncio.Future] = {}
        self._closed = False
        self.ready = False
        self._first_text_sent = False

    def _url_with_params(self) -> str:
        query = urlencode(
            {
                "model": self._model,
                "encoding": "linear16",
                "sample_rate": str(self.sample_rate),
            }
        )
        return f"{self._url}?{query}"

    async def connect(self) -> None:
        connector = self._connector or connect
        try:
            self._ws = await connector(
                self._url_with_params(),
                additional_headers={"Authorization": f"Token {self._api_key}"},
                open_timeout=10,
                max_size=2**20,
                ping_interval=20,
                ping_timeout=20,
            )
        except Exception as error:
            raise TtsConnectionError(_connection_message(error)) from error
        self._closed = False
        self._receiver = asyncio.create_task(self._receive_loop())
        self._sender = asyncio.create_task(self._send_loop())
        log_event("tts.connection.opened", model=self._model, sample_rate=self.sample_rate)

    async def send_text(self, text: str) -> None:
        if not text or self._closed:
            return
        self._pending_text += text
        self._text_signal.set()

    async def flush(self, *, final: bool) -> int | None:
        now = time.monotonic()
        if not self._limiter.allow(final=final, now=now):
            if not final:
                log_event("tts.flush.coalesced", reason="rate_limit")
                return None
            delay = self._limiter.next_slot_delay(final=True, now=now)
            if delay > 0:
                await asyncio.sleep(min(delay, 3.0))
            if not self._limiter.allow(final=True):
                raise TtsFlushRejected(
                    "Deepgram flush rate limit reached; the final flush could not be sent"
                )
        async with self._send_lock:
            await self._drain_text_locked()
            if self._ws is None:
                raise TtsConnectionError("TTS connection is closed")
            self._limiter.record()
            flush_id = self._flush_counter
            self._flush_counter += 1
            self._control_sequence += 1
            self._pending_flushes.append(flush_id)
            self._flush_by_sequence[self._control_sequence] = flush_id
            await self._ws.send(json.dumps({"type": "Flush"}))
        log_event("tts.flush.sent", flush_id=flush_id, final=final)
        return flush_id

    async def clear(self, timeout: float | None = None) -> None:
        timeout = timeout if timeout is not None else settings.VOICE_TTS_CLEAR_TIMEOUT_SECONDS
        loop = asyncio.get_running_loop()
        waiter: asyncio.Future = loop.create_future()
        async with self._send_lock:
            self._pending_text = ""
            if self._ws is None:
                raise TtsConnectionError("TTS connection is closed")
            self._control_sequence += 1
            sequence = self._control_sequence
            self._clear_waiters[sequence] = waiter
            await self._ws.send(json.dumps({"type": "Clear"}))
        try:
            await asyncio.wait_for(waiter, timeout)
            log_event("tts.clear.acknowledged")
        except asyncio.TimeoutError as error:
            self._clear_waiters.pop(sequence, None)
            raise TtsClearTimeout("Deepgram did not acknowledge Clear in time") from error

    async def events(self) -> AsyncIterator[TtsEvent]:
        while True:
            event = await self._queue.get()
            yield event
            if isinstance(event, TtsClosed):
                return

    async def close(self) -> None:
        self._closed = True
        self._pending_text = ""
        sender, self._sender = self._sender, None
        receiver, self._receiver = self._receiver, None
        for task in (sender, receiver):
            if task is not None:
                task.cancel()
        for task in (sender, receiver):
            if task is not None:
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass
        ws, self._ws = self._ws, None
        if ws is not None:
            try:
                await ws.send(json.dumps({"type": "Close"}))
            except Exception:
                pass
            try:
                await asyncio.wait_for(ws.close(), timeout=2)
            except Exception:
                pass
        for waiter in list(self._clear_waiters.values()):
            if not waiter.done():
                waiter.set_exception(TtsConnectionError("TTS connection closed"))
        self._clear_waiters.clear()
        self._pending_flushes.clear()
        self._flush_by_sequence.clear()
        self._put(TtsClosed("closed"), force=True)
        log_event("tts.connection.closed", text_sent=self._first_text_sent)

    async def synthesize(self, text: str) -> tuple[bytes, int]:
        await self.connect()
        try:
            await self.send_text(text)
            flush_id = await self.flush(final=True)
            if flush_id is None:
                raise TtsFlushRejected("final flush was rejected")
            chunks: list[bytes] = []
            async with asyncio.timeout(self._flush_timeout + 2):
                async for event in self.events():
                    if isinstance(event, TtsAudio):
                        chunks.append(event.pcm)
                    elif isinstance(event, TtsFlushed) and event.flush_id == flush_id:
                        break
                    elif isinstance(event, TtsClosed):
                        raise TtsConnectionError(event.reason)
                    elif isinstance(event, TtsError):
                        raise TtsConnectionError(event.message)
            return b"".join(chunks), self.sample_rate
        finally:
            await self.close()

    async def _drain_text_locked(self) -> None:
        text, self._pending_text = self._pending_text, ""
        if not text or self._ws is None:
            return
        await self._ws.send(json.dumps({"type": "Speak", "text": text}))
        if not self._first_text_sent:
            self._first_text_sent = True
            log_event("tts.text.first_sent", chars=len(text))
        else:
            logger.debug("sent %d chars of text to TTS", len(text))

    async def _send_loop(self) -> None:
        try:
            while True:
                await self._text_signal.wait()
                await asyncio.sleep(_TEXT_COALESCE_SECONDS)
                self._text_signal.clear()
                async with self._send_lock:
                    await self._drain_text_locked()
        except asyncio.CancelledError:
            raise
        except Exception as error:
            self._put(TtsError(f"sending text to TTS failed: {error}"), force=True)

    async def _receive_loop(self) -> None:
        reason = "connection closed"
        try:
            async for message in self._ws:
                if isinstance(message, (bytes, bytearray, memoryview)):
                    await self._queue.put(TtsAudio(bytes(message)))
                    continue
                self._handle_message(message)
        except asyncio.CancelledError:
            return
        except Exception as error:
            reason = str(error) or error.__class__.__name__
        if not self._closed:
            self._put(TtsClosed(reason), force=True)

    def _handle_message(self, text: str) -> None:
        try:
            payload = json.loads(text)
        except ValueError:
            return
        kind = payload.get("type")
        if kind == "Flushed":
            sequence = payload.get("sequence_id")
            flush_id = self._resolve_flush(sequence)
            if flush_id is not None:
                self._put(TtsFlushed(flush_id), force=True)
        elif kind == "Cleared":
            self._resolve_clear(payload.get("sequence_id"))
        elif kind == "Metadata":
            self.ready = True
            log_event(
                "tts.connection.ready",
                request_id=payload.get("request_id"),
                model=payload.get("model_name") or self._model,
            )
        elif kind == "Warning":
            description = str(payload.get("description") or payload.get("code") or "provider warning")
            log_event("tts.warning", description=description, code=payload.get("code"), level=logging.WARNING)
            self._put(TtsWarning(description))

    def _resolve_flush(self, sequence: object) -> int | None:
        if isinstance(sequence, int) and sequence in self._flush_by_sequence:
            flush_id = self._flush_by_sequence.pop(sequence)
            try:
                self._pending_flushes.remove(flush_id)
            except ValueError:
                pass
            return flush_id
        if self._pending_flushes:
            flush_id = self._pending_flushes.popleft()
            log_event(
                "tts.flush.ack.unmatched_sequence",
                sequence_id=sequence,
                matched_flush_id=flush_id,
                level=logging.WARNING,
            )
            return flush_id
        log_event("tts.flush.ack.unexpected", sequence_id=sequence, level=logging.WARNING)
        return None

    def _resolve_clear(self, sequence: object) -> None:
        if isinstance(sequence, int) and sequence in self._clear_waiters:
            waiter = self._clear_waiters.pop(sequence)
        elif len(self._clear_waiters) == 1:
            _, waiter = self._clear_waiters.popitem()
        else:
            log_event("tts.clear.ack.unexpected", sequence_id=sequence, level=logging.WARNING)
            return
        if not waiter.done():
            waiter.set_result(None)

    def _put(self, event: TtsEvent, *, force: bool = False) -> None:
        try:
            self._queue.put_nowait(event)
        except asyncio.QueueFull:
            if force:
                try:
                    self._queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
                try:
                    self._queue.put_nowait(event)
                except asyncio.QueueFull:
                    logger.warning("dropped terminal TTS event; queue full")
            else:
                logger.debug("dropped TTS event; queue full")


_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
_MAX_CHUNK_CHARS = 400


class KokoroStreamingTts(StreamingTts):
    def __init__(self) -> None:
        self.sample_rate = KOKORO_DEFAULT_SAMPLE_RATE
        self._service: Kokoro | None = None
        self._queue: asyncio.Queue[TtsEvent] = asyncio.Queue(maxsize=512)
        self._buffer = ""
        self._flush_counter = 0
        self._closed = False

    async def connect(self) -> None:
        self._service = await asyncio.to_thread(get_kokoro)
        global _kokoro_sample_rate
        if _kokoro_sample_rate is None:
            _, rate = await asyncio.to_thread(self._probe_rate)
            _kokoro_sample_rate = rate
        self.sample_rate = _kokoro_sample_rate
        self._closed = False
        log_event("tts.connection.ready", provider="local", model="kokoro", sample_rate=self.sample_rate)

    def _probe_rate(self) -> tuple[np.ndarray, int]:
        return self._require_service().create(
            "a",
            voice=settings.KOKORO_VOICE,
            speed=settings.KOKORO_SPEED,
            lang=settings.KOKORO_LANG,
        )

    async def send_text(self, text: str) -> None:
        if text and not self._closed:
            self._buffer += text

    async def flush(self, *, final: bool) -> int | None:
        text, self._buffer = self._buffer, ""
        flush_id = self._flush_counter
        self._flush_counter += 1
        if text.strip():
            service = self._require_service()
            for chunk in _split_chunks(text):
                if self._closed:
                    break
                samples, rate = await asyncio.to_thread(
                    service.create,
                    chunk,
                    voice=settings.KOKORO_VOICE,
                    speed=settings.KOKORO_SPEED,
                    lang=settings.KOKORO_LANG,
                )
                self.sample_rate = rate
                pcm = _samples_to_pcm16(samples)
                if pcm:
                    await self._queue.put(TtsAudio(pcm))
        await self._queue.put(TtsFlushed(flush_id))
        return flush_id

    async def clear(self, timeout: float | None = None) -> None:
        self._buffer = ""

    async def events(self) -> AsyncIterator[TtsEvent]:
        while True:
            event = await self._queue.get()
            yield event
            if isinstance(event, TtsClosed):
                return

    async def close(self) -> None:
        self._closed = True
        self._buffer = ""
        self._put(TtsClosed("closed"), force=True)

    async def synthesize(self, text: str) -> tuple[bytes, int]:
        await self.connect()
        try:
            service = self._require_service()
            chunks: list[bytes] = []
            for chunk in _split_chunks(text):
                samples, rate = await asyncio.to_thread(
                    service.create,
                    chunk,
                    voice=settings.KOKORO_VOICE,
                    speed=settings.KOKORO_SPEED,
                    lang=settings.KOKORO_LANG,
                )
                self.sample_rate = rate
                chunks.append(_samples_to_pcm16(samples))
            return b"".join(chunks), self.sample_rate
        finally:
            await self.close()

    def _require_service(self) -> Kokoro:
        if self._service is None:
            raise TtsConfigError("Kokoro has not been loaded; call connect() first")
        return self._service

    def _put(self, event: TtsEvent, *, force: bool = False) -> None:
        try:
            self._queue.put_nowait(event)
        except asyncio.QueueFull:
            if force:
                try:
                    self._queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
                try:
                    self._queue.put_nowait(event)
                except asyncio.QueueFull:
                    logger.warning("dropped terminal TTS event; queue full")
            else:
                logger.debug("dropped TTS event; queue full")


def _split_chunks(text: str) -> list[str]:
    sentences = [sentence.strip() for sentence in _SENTENCE_RE.split(text.strip()) if sentence.strip()]
    chunks: list[str] = []
    current = ""

    for sentence in sentences:
        while len(sentence) > _MAX_CHUNK_CHARS:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(sentence[:_MAX_CHUNK_CHARS])
            sentence = sentence[_MAX_CHUNK_CHARS:].strip()

        if not sentence:
            continue
        if not current:
            current = sentence
        elif len(current) + 1 + len(sentence) <= _MAX_CHUNK_CHARS:
            current = f"{current} {sentence}"
        else:
            chunks.append(current)
            current = sentence

    if current:
        chunks.append(current)
    return chunks


def _samples_to_pcm16(samples: np.ndarray) -> bytes:
    pcm = np.clip(samples, -1.0, 1.0)
    return (pcm * 32767.0).astype(np.int16).tobytes()


def _connection_message(error: Exception) -> str:
    text = str(error) or error.__class__.__name__
    lowered = text.lower()
    if "401" in lowered or "403" in lowered or "unauthorized" in lowered:
        return (
            "Deepgram rejected the API key while opening text-to-speech. "
            "Check DEEPGRAM_API_KEY in backend/.env."
        )
    if "402" in lowered:
        return "The Deepgram account has insufficient credit for text-to-speech."
    return f"Could not connect to Deepgram text-to-speech: {text[:200]}"


_kokoro: Kokoro | None = None
_kokoro_sample_rate: int | None = None
_kokoro_lock = threading.Lock()


def kokoro_available() -> bool:
    return (settings.KOKORO_DIR / "kokoro-v1.0.onnx").is_file() and (
        settings.KOKORO_DIR / "voices-v1.0.bin"
    ).is_file()


def get_kokoro() -> Kokoro:
    from kokoro_onnx import Kokoro
    global _kokoro
    if _kokoro is None:
        with _kokoro_lock:
            if _kokoro is None:
                model_path = settings.KOKORO_DIR / "kokoro-v1.0.onnx"
                voices_path = settings.KOKORO_DIR / "voices-v1.0.bin"
                if not model_path.is_file() or not voices_path.is_file():
                    raise TtsConfigError(
                        "Kokoro model files are missing. Run "
                        "`python scripts/download_models.py` from the backend directory, "
                        "or set TTS_PROVIDER=deepgram to use Deepgram."
                    )
                _kokoro = Kokoro(str(model_path), str(voices_path))
    return _kokoro
