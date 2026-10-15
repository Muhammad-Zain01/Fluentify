"""PCM / WAV helpers used by the streaming pipeline.

All PCM in the voice pipeline is mono signed 16-bit little-endian. Provider
messages can split samples across chunk boundaries, so assembly always keeps
a trailing partial byte until its second half arrives; a WAV is only built
from complete samples and never from concatenated WAV headers.
"""

from __future__ import annotations

import io
import math
import wave

import numpy as np


def pcm16_to_wav(pcm: bytes, sample_rate: int, channels: int = 1) -> bytes:
    """Wrap complete PCM in a single valid WAV container."""
    if sample_rate <= 0:
        raise ValueError("sample_rate must be positive")
    if channels <= 0:
        raise ValueError("channels must be positive")
    payload = pcm[: len(pcm) - (len(pcm) % 2)]
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(channels)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(payload)
    return buffer.getvalue()


class Pcm16Assembler:
    """Carries a partial trailing sample across PCM chunks."""

    def __init__(self) -> None:
        self._pending = b""

    def append(self, data: bytes) -> bytes:
        data = self._pending + data
        if len(data) % 2:
            self._pending = data[-1:]
            data = data[:-1]
        else:
            self._pending = b""
        return data

    def finish(self) -> bytes:
        """Return the unpaired trailing byte, if any (it cannot be a sample)."""
        pending, self._pending = self._pending, b""
        return pending


class Pcm16WavBuilder:
    """Builds one valid WAV from streamed PCM chunks (for replay assets)."""

    def __init__(self, sample_rate: int, channels: int = 1) -> None:
        self._sample_rate = sample_rate
        self._channels = channels
        self._assembler = Pcm16Assembler()
        self._chunks: list[bytes] = []

    def append(self, pcm: bytes) -> None:
        complete = self._assembler.append(pcm)
        if complete:
            self._chunks.append(complete)

    def build(self) -> bytes:
        return pcm16_to_wav(b"".join(self._chunks), self._sample_rate, self._channels)


class LinearResampler:
    """Stateful linear-interpolation resampler for mono s16le PCM.

    Carries the last input sample and the fractional read position between
    chunks so output timing, speed, and pitch stay consistent across chunk
    boundaries. Chunked processing produces the same samples as one-shot
    processing.
    """

    def __init__(self, in_rate: int, out_rate: int) -> None:
        if in_rate <= 0 or out_rate <= 0:
            raise ValueError("sample rates must be positive")
        self._in_rate = in_rate
        self._out_rate = out_rate
        self._step = in_rate / out_rate
        self._pos = 0.0
        self._last = 0.0
        self._started = False

    @property
    def active(self) -> bool:
        return self._in_rate != self._out_rate

    def process(self, pcm: bytes) -> bytes:
        if not self.active:
            return pcm
        samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
        if samples.size == 0:
            return b""
        if not self._started:
            self._started = True
            self._last = float(samples[0])
            self._pos = 0.0
        combined = np.concatenate((np.array([self._last], dtype=np.float32), samples))
        limit = combined.size - 1
        count = 0
        if limit > 0 and self._pos < limit:
            count = math.ceil((limit - self._pos) / self._step)
        if count > 0:
            positions = self._pos + self._step * np.arange(count, dtype=np.float64)
            indexes = positions.astype(np.int64)
            fractions = (positions - indexes).astype(np.float32)
            values = combined[indexes] * (1.0 - fractions) + combined[indexes + 1] * fractions
            self._pos = float(positions[-1]) + self._step
            output = np.clip(values, -32768.0, 32767.0).astype("<i2").tobytes()
        else:
            output = b""
        self._last = float(combined[-1])
        self._pos -= limit
        if self._pos < 0:
            self._pos = 0.0
        return output


def pcm16_length_ms(pcm: bytes, sample_rate: int) -> float:
    if sample_rate <= 0:
        return 0.0
    return (len(pcm) // 2) * 1000.0 / sample_rate
