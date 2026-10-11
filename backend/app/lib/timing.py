"""Monotonic measurements for non-overlapping milestones and named spans."""

from __future__ import annotations

import time


class TurnTimings:
    """Measure elapsed stages without adding overlapping work into one span."""

    def __init__(self, clock=time.monotonic) -> None:
        self._clock = clock
        self._start = clock()
        self._marks: dict[str, float] = {}

    def mark(self, name: str) -> None:
        self._marks.setdefault(name, self._clock())

    def elapsed_ms(self, since: str | None = None) -> float:
        start = self._marks.get(since, self._start) if since else self._start
        return round((self._clock() - start) * 1000, 2)

    def summary(self) -> dict[str, float]:
        ordered = sorted(self._marks.items(), key=lambda item: item[1])
        durations: dict[str, float] = {}
        previous = self._start
        for name, timestamp in ordered:
            durations[name] = round((timestamp - previous) * 1000, 2)
            previous = timestamp
        for source, target, begin in (
            ("llm_first_text", "llm_first_text_ms", "llm_start"),
            ("llm_complete", "llm_total_ms", "llm_start"),
            ("tts_first_pcm", "tts_first_pcm_ms", "turn_finalized"),
            ("audio_enqueued", "audio_delivery_ms", "tts_first_pcm"),
        ):
            if source in self._marks:
                start = self._marks.get(begin, self._start)
                durations[target] = round((self._marks[source] - start) * 1000, 2)
        durations["total_turn_ms"] = round((self._clock() - self._start) * 1000, 2)
        durations["total"] = durations["total_turn_ms"]
        return durations
