"""Dashboard numbers from stored practice: daily minutes per kind and the streak.

Pure rules over plain values. Days are the learner's local calendar days, so
the caller converts timestamps to local dates before calling these.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

PracticeKind = Literal["conversation", "lesson", "review"]
PRACTICE_KINDS: tuple[PracticeKind, ...] = ("conversation", "lesson", "review")
# A day counts toward the streak once this much practice is recorded on it.
MIN_PRACTICE_SECONDS = 60
MIN_ACTIVITY_WEEKS, MAX_ACTIVITY_WEEKS = 1, 12


@dataclass(frozen=True)
class PracticeEntry:
    day: date
    kind: PracticeKind
    seconds: int


@dataclass
class PracticeDay:
    day: date
    seconds: dict[PracticeKind, int] = field(default_factory=lambda: dict.fromkeys(PRACTICE_KINDS, 0))

    @property
    def total(self) -> int:
        return sum(self.seconds.values())


def practice_kind(attempt_kind: str | None) -> PracticeKind:
    """A session's kind from its lesson attempt: none is a free conversation."""
    if attempt_kind == "review":
        return "review"
    return "lesson" if attempt_kind == "lesson" else "conversation"


def daily_practice(entries: Iterable[PracticeEntry], *, start: date, end: date) -> list[PracticeDay]:
    """One row per day from `start` to `end` inclusive, with seconds per kind; empty days stay at zero."""
    days = {
        start + timedelta(days=offset): PracticeDay(start + timedelta(days=offset))
        for offset in range((end - start).days + 1)
    }
    for entry in entries:
        if entry.day in days and entry.seconds > 0:
            days[entry.day].seconds[entry.kind] += entry.seconds
    return list(days.values())


def seconds_between(entries: Iterable[PracticeEntry], start: date, end: date) -> int:
    """Total practice on days in [start, end]."""
    return sum(entry.seconds for entry in entries if start <= entry.day <= end and entry.seconds > 0)


def streak_days(entries: Sequence[PracticeEntry], today: date) -> int:
    """Consecutive practised days ending today, or yesterday while today has no practice yet."""
    totals: dict[date, int] = {}
    for entry in entries:
        totals[entry.day] = totals.get(entry.day, 0) + max(entry.seconds, 0)
    practised = {day for day, seconds in totals.items() if seconds >= MIN_PRACTICE_SECONDS}
    day = today if today in practised else today - timedelta(days=1)
    streak = 0
    while day in practised:
        streak += 1
        day -= timedelta(days=1)
    return streak


def month_start(today: date) -> date:
    return today.replace(day=1)


def previous_month_start(today: date) -> date:
    return (month_start(today) - timedelta(days=1)).replace(day=1)


def clamp_weeks(weeks: int) -> int:
    return min(MAX_ACTIVITY_WEEKS, max(MIN_ACTIVITY_WEEKS, weeks))
