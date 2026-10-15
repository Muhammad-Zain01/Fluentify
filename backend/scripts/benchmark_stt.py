"""Compare faster-whisper (CPU) and Parakeet (MLX) speed and transcripts on a folder of WAV clips.

Run from backend/:

    .venv/bin/python scripts/benchmark_stt.py path/to/clips [--repeat 3]

Both providers load once and are warmed up before timing, so the printed latency matches
steady-state turns in the app. Read the transcripts side by side to check whether a learner's
grammar mistakes survive: Whisper tends to quietly correct them.
"""

from __future__ import annotations

import argparse
import io
import statistics
import sys
import time
import wave
from collections.abc import Callable
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.contracts.stt import BatchStt  # noqa: E402 -- direct CLI execution adds the backend package root
from app.lib.stt import providers  # noqa: E402

PROVIDERS: dict[str, Callable[[], BatchStt]] = {
    "whisper": providers.LocalWhisperStt,
    "parakeet": providers.ParakeetMlxStt,
}


def audio_seconds(audio: bytes) -> float:
    with wave.open(io.BytesIO(audio), "rb") as reader:
        return reader.getnframes() / reader.getframerate()


def load_providers() -> dict[str, BatchStt]:
    loaded: dict[str, BatchStt] = {}
    for name, factory in PROVIDERS.items():
        started = time.perf_counter()
        try:
            loaded[name] = factory()
        except Exception as error:
            print(f"[skip] {name}: {error}")
            continue
        print(f"[load] {name}: {time.perf_counter() - started:.1f}s")
    return loaded


def time_transcribe(stt: BatchStt, audio: bytes, repeat: int) -> tuple[float, str]:
    """Return the median latency over `repeat` runs and the transcript of the last one."""
    durations: list[float] = []
    text = ""
    for _ in range(repeat):
        started = time.perf_counter()
        text = stt.transcribe(audio, content_type="audio/wav").text
        durations.append(time.perf_counter() - started)
    return statistics.median(durations), text


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("folder", type=Path, help="Folder of .wav clips (16 kHz mono matches the app)")
    parser.add_argument("--repeat", type=int, default=1, help="Timed runs per clip; the median is shown")
    args = parser.parse_args()

    clips = sorted(args.folder.glob("*.wav"))
    if not clips:
        print(f"No .wav files found in {args.folder}")
        return 2

    stts = load_providers()
    if not stts:
        print("No STT provider could be loaded.")
        return 1

    first = clips[0].read_bytes()
    for stt in stts.values():
        stt.transcribe(first, content_type="audio/wav")  # warm-up, not timed

    latencies: dict[str, list[float]] = {name: [] for name in stts}
    for clip in clips:
        audio = clip.read_bytes()
        print(f"\n== {clip.name} ({audio_seconds(audio):.1f}s of audio)")
        for name, stt in stts.items():
            seconds, text = time_transcribe(stt, audio, args.repeat)
            latencies[name].append(seconds)
            print(f"  {name:<9} {seconds:6.2f}s  {text}")

    print("\n== Mean latency per clip")
    for name, values in latencies.items():
        print(f"  {name:<9} {statistics.mean(values):6.2f}s over {len(values)} clip(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
