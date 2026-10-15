"""PCM / WAV helpers used by the streaming pipeline.

All PCM in the voice pipeline is mono signed 16-bit little-endian. Provider
messages can split samples across chunk boundaries, so assembly always keeps
a trailing partial byte until its second half arrives; a WAV is only built
from complete samples and never from concatenated WAV headers.
"""

from __future__ import annotations

import io
import wave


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
