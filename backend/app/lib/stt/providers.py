"""Local Whisper and optional Deepgram STT provider adapters."""

from __future__ import annotations

import asyncio
import json
import threading
import wave
from collections.abc import AsyncIterator
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path
from urllib.parse import urlencode

import httpx
import numpy as np
from faster_whisper import WhisperModel
from websockets.asyncio.client import connect

from app import settings
from app.contracts.stt import (
    LiveSttEvent,
    Segment,
    SttClosed,
    SttConfigError,
    SttConnectionError,
    SttErrorEvent,
    SttInterim,
    SttSegmentFinal,
    SttSpeechStarted,
    SttUtteranceEnd,
    Transcription,
)
from app.lib.logger import app_logger

logger = app_logger


class LocalWhisperStt:
    def __init__(self) -> None:
        if Path(settings.WHISPER_MODEL).is_dir():
            model_path = settings.WHISPER_MODEL
        elif (settings.WHISPER_DIR / "model.bin").is_file():
            model_path = str(settings.WHISPER_DIR)
        else:
            raise SttConfigError(
                "Whisper model files are missing. Run "
                "`python scripts/download_models.py` from the backend directory, "
                "or set STT_PROVIDER=deepgram to use Deepgram."
            )
        self._model = WhisperModel(
            model_path,
            device=settings.WHISPER_DEVICE,
            compute_type=settings.WHISPER_COMPUTE_TYPE,
        )

    def transcribe(self, audio: bytes, *, content_type: str | None = None) -> Transcription:
        segments, _info = self._model.transcribe(
            BytesIO(audio),
            language=settings.WHISPER_LANGUAGE,
            beam_size=1,
            vad_filter=True,
            initial_prompt=settings.WHISPER_INITIAL_PROMPT,
        )
        items = [
            Segment(start=segment.start, end=segment.end, text=segment.text.strip()) for segment in segments
        ]
        text = " ".join(item.text for item in items).strip()
        return Transcription(text=text, segments=items)


def local_whisper_available() -> bool:
    return Path(settings.WHISPER_MODEL).is_dir() or (settings.WHISPER_DIR / "model.bin").is_file()


class ParakeetMlxStt:
    """Parakeet TDT on Apple's MLX; weights load from a local directory, never the network."""

    _WARMUP_SECONDS = 1.0

    def __init__(self) -> None:
        model_dir = Path(settings.PARAKEET_MODEL)
        if not _parakeet_files_present(model_dir):
            raise SttConfigError(
                "Parakeet model files are missing. Run `python scripts/download_parakeet.py` "
                "from the backend directory, or set STT_PROVIDER=local to use Whisper."
            )
        try:
            import mlx.core as mx
            from parakeet_mlx import from_pretrained
            from parakeet_mlx.audio import get_logmel
        except ImportError as error:
            raise SttConfigError(
                "Parakeet needs the parakeet-mlx package, which runs only on Apple Silicon. "
                "Run `pip install -r requirements.txt`, or set STT_PROVIDER=local to use Whisper."
            ) from error
        self._mx = mx
        # get_logmel is wrapped in an unbounded lru_cache keyed by the audio array, which would
        # keep every recording alive; call the undecorated function instead.
        self._logmel = getattr(get_logmel, "__wrapped__", get_logmel)
        self._model = from_pretrained(str(model_dir.resolve()))
        self._sample_rate = self._model.preprocessor_config.sample_rate
        # MLX calls arrive from asyncio.to_thread and sessions may overlap; run one at a time.
        self._lock = threading.Lock()
        self._warm_up()

    def _warm_up(self) -> None:
        silence = np.zeros(int(self._WARMUP_SECONDS * self._sample_rate), dtype=np.float32)
        self._infer(silence)

    def _infer(self, samples: np.ndarray):
        with self._lock:
            mel = self._logmel(self._mx.array(samples), self._model.preprocessor_config)
            return self._model.generate(mel)[0]

    def transcribe(self, audio: bytes, *, content_type: str | None = None) -> Transcription:
        samples = _decode_wav(audio, self._sample_rate)
        # The mel front end needs at least one hop of audio; anything shorter is silence.
        if samples.size < self._model.preprocessor_config.hop_length:
            return Transcription(text="", segments=[])
        result = self._infer(samples)
        segments = [
            Segment(start=sentence.start, end=sentence.end, text=sentence.text.strip())
            for sentence in result.sentences
            if sentence.text.strip()
        ]
        text = " ".join(segment.text for segment in segments).strip()
        return Transcription(text=text, segments=segments)


def _decode_wav(audio: bytes, sample_rate: int) -> np.ndarray:
    """Decode 16-bit PCM WAV bytes to mono float32 at `sample_rate` without ffmpeg."""
    try:
        with wave.open(BytesIO(audio), "rb") as reader:
            channels = reader.getnchannels()
            width = reader.getsampwidth()
            source_rate = reader.getframerate()
            frames = reader.readframes(reader.getnframes())
    except (wave.Error, EOFError) as error:
        raise ValueError("The recording is not a readable WAV file.") from error
    if width != 2:
        raise ValueError("Only 16-bit PCM WAV recordings are supported.")
    samples = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0
    if channels > 1:
        samples = samples[: samples.size // channels * channels].reshape(-1, channels).mean(axis=1)
    if source_rate != sample_rate and samples.size:
        target = round(samples.size * sample_rate / source_rate)
        samples = np.interp(np.linspace(0, samples.size - 1, target), np.arange(samples.size), samples)
    return samples.astype(np.float32, copy=False)


def _parakeet_files_present(model_dir: Path) -> bool:
    return all((model_dir / name).is_file() for name in ("config.json", "model.safetensors"))


def parakeet_mlx_available() -> bool:
    return find_spec("parakeet_mlx") is not None and _parakeet_files_present(Path(settings.PARAKEET_MODEL))


class DeepgramBatchStt:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        language: str,
        url: str = settings.DEEPGRAM_BATCH_URL,
        timeout: float = 60.0,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._language = language
        self._url = url
        self._timeout = timeout

    def transcribe(self, audio: bytes, *, content_type: str | None = None) -> Transcription:
        try:
            response = httpx.post(
                self._url,
                params={
                    "model": self._model,
                    "language": self._language,
                    "punctuate": "true",
                    "smart_format": "true",
                },
                headers={
                    "Authorization": f"Token {self._api_key}",
                    "Content-Type": content_type or "audio/webm",
                },
                content=audio,
                timeout=self._timeout,
            )
        except httpx.HTTPError as error:
            raise SttConnectionError("Could not reach Deepgram speech-to-text. Please try again.") from error
        _raise_for_status(response)
        body = response.json()
        try:
            alternative = body["results"]["channels"][0]["alternatives"][0]
        except (KeyError, IndexError, TypeError):
            return Transcription(text="", segments=[])
        text = (alternative.get("transcript") or "").strip()
        duration = float(body.get("metadata", {}).get("duration") or 0.0)
        segments = [Segment(start=0.0, end=duration, text=text)] if text else []
        return Transcription(text=text, segments=segments)


def _raise_for_status(response: httpx.Response) -> None:
    if response.status_code < 400:
        return
    status = response.status_code
    if status in (401, 403):
        raise SttConfigError(
            f"Deepgram rejected the API key (HTTP {status}). Check DEEPGRAM_API_KEY in backend/.env."
        )
    if status == 402:
        raise SttConfigError("The Deepgram account has insufficient credit for speech-to-text.")
    if status == 429:
        raise SttConnectionError("Deepgram rate limit reached. Wait a moment and try again.")
    raise SttConnectionError(f"Deepgram speech-to-text failed (HTTP {status}). Please try again.")


class DeepgramLiveStt:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        language: str,
        sample_rate: int,
        endpointing_ms: int,
        utterance_end_ms: int,
        url: str = settings.DEEPGRAM_STT_URL,
        queue_size: int = 256,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._language = language
        self._endpointing_ms = endpointing_ms
        self._utterance_end_ms = utterance_end_ms
        self._url = url
        self.sample_rate = sample_rate
        self._ws = None
        self._queue: asyncio.Queue[LiveSttEvent] = asyncio.Queue(maxsize=queue_size)
        self._receiver: asyncio.Task | None = None
        self._closing = False

    def _url_with_params(self) -> str:
        query = urlencode(
            {
                "model": self._model,
                "language": self._language,
                "encoding": "linear16",
                "sample_rate": str(self.sample_rate),
                "channels": "1",
                "interim_results": "true",
                "punctuate": "true",
                "smart_format": "true",
                "endpointing": str(self._endpointing_ms),
                "utterance_end_ms": str(self._utterance_end_ms),
                "vad_events": "true",
            }
        )
        return f"{self._url}?{query}"

    async def connect(self) -> None:
        try:
            self._ws = await connect(
                self._url_with_params(),
                additional_headers={"Authorization": f"Token {self._api_key}"},
                open_timeout=10,
                max_size=2**20,
                ping_interval=20,
                ping_timeout=20,
            )
        except Exception as error:
            raise SttConnectionError(_connection_message(error)) from error
        self._closing = False
        self._receiver = asyncio.create_task(self._receive_loop())
        app_logger.event(
            "stt.live.connected",
            model=self._model,
            sample_rate=self.sample_rate,
            endpointing_ms=self._endpointing_ms,
        )

    async def send_audio(self, pcm: bytes) -> None:
        if self._ws is None:
            raise SttConnectionError("live STT is not connected")
        await self._ws.send(pcm)

    async def finalize(self) -> None:
        if self._ws is not None:
            await self._ws.send(json.dumps({"type": "Finalize"}))

    async def keepalive(self) -> None:
        if self._ws is not None:
            await self._ws.send(json.dumps({"type": "KeepAlive"}))

    async def events(self) -> AsyncIterator[LiveSttEvent]:
        while True:
            event = await self._queue.get()
            yield event
            if isinstance(event, SttClosed):
                return

    async def close(self) -> None:
        self._closing = True
        ws, self._ws = self._ws, None
        receiver, self._receiver = self._receiver, None
        if receiver is not None:
            receiver.cancel()
            try:
                await receiver
            except (asyncio.CancelledError, Exception):
                pass
        if ws is not None:
            try:
                await ws.send(json.dumps({"type": "CloseStream"}))
            except Exception:
                pass
            try:
                await asyncio.wait_for(ws.close(), timeout=2)
            except Exception:
                pass
        app_logger.event("stt.live.closed")

    async def _receive_loop(self) -> None:
        reason = "connection closed"
        try:
            async for message in self._ws:
                if isinstance(message, bytes):
                    continue
                self._handle_message(message)
        except asyncio.CancelledError:
            return
        except Exception as error:
            reason = str(error) or error.__class__.__name__
        if not self._closing:
            self._put(SttClosed(reason), force=True)

    def _handle_message(self, text: str) -> None:
        try:
            payload = json.loads(text)
        except ValueError:
            return
        kind = payload.get("type")
        if kind == "Results":
            channel = payload.get("channel") or {}
            alternatives = channel.get("alternatives") or [{}]
            transcript = (alternatives[0].get("transcript") or "").strip()
            if not transcript:
                return
            if payload.get("is_final"):
                self._put(
                    SttSegmentFinal(
                        text=transcript,
                        speech_final=bool(payload.get("speech_final")),
                        from_finalize=bool(payload.get("from_finalize")),
                    )
                )
            else:
                self._put(SttInterim(transcript))
        elif kind == "UtteranceEnd":
            last_word_end = payload.get("last_word_end")
            self._put(
                SttUtteranceEnd(last_word_end=float(last_word_end) if last_word_end is not None else None)
            )
        elif kind == "SpeechStarted":
            timestamp = payload.get("timestamp")
            self._put(SttSpeechStarted(timestamp=float(timestamp) if timestamp is not None else 0.0))
        elif kind == "Metadata":
            app_logger.event("stt.live.metadata", request_id=payload.get("request_id"))
        elif kind == "Error":
            self._put(
                SttErrorEvent(
                    message=str(payload.get("description") or payload.get("code") or "provider error")
                )
            )
        # Other message types (e.g. Configure acknowledgements) carry no session signal.

    def _put(self, event: LiveSttEvent, *, force: bool = False) -> None:
        try:
            self._queue.put_nowait(event)
        except asyncio.QueueFull:
            # High-rate transcript events may be dropped when the consumer lags;
            # terminal events always make room.
            if force:
                try:
                    self._queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
                try:
                    self._queue.put_nowait(event)
                except asyncio.QueueFull:
                    logger.warning("dropped terminal STT event; queue full")
            else:
                logger.debug("dropped STT event; queue full")


def _connection_message(error: Exception) -> str:
    text = str(error) or error.__class__.__name__
    lowered = text.lower()
    if "401" in lowered or "403" in lowered or "unauthorized" in lowered:
        return (
            "Deepgram rejected the API key while opening live speech-to-text. "
            "Check DEEPGRAM_API_KEY in backend/.env."
        )
    if "402" in lowered:
        return "The Deepgram account has insufficient credit for live speech-to-text."
    return "Could not connect to Deepgram live speech-to-text. Please try again."
