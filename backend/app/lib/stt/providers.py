"""Local Parakeet (MLX) speech-to-text adapter."""

from __future__ import annotations

import platform
import threading
import wave
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path

import numpy as np

from app import settings
from app.contracts.stt import Segment, SttConfigError, Transcription


class ParakeetMlxStt:
    """Parakeet TDT on Apple's MLX; weights load from a local directory, never the network."""

    _WARMUP_SECONDS = 1.0

    def __init__(self) -> None:
        model_dir = Path(settings.PARAKEET_MODEL)
        if not _parakeet_files_present(model_dir):
            raise SttConfigError(
                "Parakeet model files are missing. Run `python scripts/download_parakeet.py` "
                "from the backend directory."
            )
        try:
            import mlx.core as mx
            from parakeet_mlx import from_pretrained
            from parakeet_mlx.audio import get_logmel
        except ImportError as error:
            raise SttConfigError(
                "Parakeet needs the parakeet-mlx package, which runs only on Apple Silicon. "
                "Run `pip install -r requirements.txt` on an Apple Silicon Mac."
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


def apple_silicon() -> bool:
    return platform.system() == "Darwin" and platform.machine() == "arm64"


def parakeet_setup() -> tuple[bool, bool]:
    """Whether the package and the model files are installed."""
    return find_spec("parakeet_mlx") is not None, _parakeet_files_present(Path(settings.PARAKEET_MODEL))


def _parakeet_files_present(model_dir: Path) -> bool:
    return all((model_dir / name).is_file() for name in ("config.json", "model.safetensors"))


def parakeet_mlx_available() -> bool:
    return find_spec("parakeet_mlx") is not None and _parakeet_files_present(Path(settings.PARAKEET_MODEL))
