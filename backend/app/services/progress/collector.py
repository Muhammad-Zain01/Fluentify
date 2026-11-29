"""Collect a report period's conversations, measure them and split them into segments.

Everything here is code: no LLM calls. Segments are runs of messages from one
session small enough for one analysis call.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import groupby
from typing import Any

from app.contracts.progress import ConversationMessage, SegmentKey
from app.domain.progress import (
    MIN_LEARNER_MESSAGES,
    MIN_LEARNER_WORDS,
    MIN_SEGMENT_LEARNER_MESSAGES,
    SEGMENT_CONTEXT_MESSAGES,
    practice_words_used,
    text_metrics,
    words,
)

CHARS_PER_TOKEN = 4


def _learner_texts(messages: list[ConversationMessage]) -> list[str]:
    return [message.content for message in messages if message.role == "user"]


@dataclass(frozen=True)
class Segment:
    key: SegmentKey
    messages: list[ConversationMessage]
    # Earlier messages shown for context only; never assessed.
    context: list[ConversationMessage] = field(default_factory=list)

    @property
    def learner_texts(self) -> list[str]:
        return _learner_texts(self.messages)

    @property
    def learner_words(self) -> int:
        return sum(len(words(text)) for text in self.learner_texts)


@dataclass(frozen=True)
class Week:
    messages: list[ConversationMessage]
    segments: list[Segment]
    metrics: dict[str, Any]

    @property
    def learner_texts(self) -> list[str]:
        return _learner_texts(self.messages)

    @property
    def session_count(self) -> int:
        return len({message.session_id for message in self.messages if message.role == "user"})

    @property
    def last_learner_message_at(self):
        times = [message.created_at for message in self.messages if message.role == "user"]
        return max(times) if times else None

    @property
    def enough_evidence(self) -> bool:
        return (
            self.metrics["learner_messages"] >= MIN_LEARNER_MESSAGES
            and self.metrics["learner_words"] >= MIN_LEARNER_WORDS
        )


def _learner_count(messages: Sequence[ConversationMessage]) -> int:
    return sum(message.role == "user" for message in messages)


def _chunks(messages: list[ConversationMessage], max_chars: int) -> list[list[ConversationMessage]]:
    """Split at message boundaries so each chunk stays under max_chars where possible."""
    chunks: list[list[ConversationMessage]] = [[]]
    size = 0
    for message in messages:
        if chunks[-1] and size + len(message.content) > max_chars:
            chunks.append([])
            size = 0
        chunks[-1].append(message)
        size += len(message.content)
    return chunks


def _merge_small(chunks: list[list[ConversationMessage]]) -> list[list[ConversationMessage]]:
    """Fold chunks with too few learner messages into a neighbour; drop a lone small chunk."""
    merged: list[list[ConversationMessage]] = []
    for chunk in chunks:
        if merged and _learner_count(merged[-1]) < MIN_SEGMENT_LEARNER_MESSAGES:
            merged[-1] = merged[-1] + chunk
        else:
            merged.append(chunk)
    if len(merged) > 1 and _learner_count(merged[-1]) < MIN_SEGMENT_LEARNER_MESSAGES:
        tail = merged.pop()
        merged[-1] = merged[-1] + tail
    return [chunk for chunk in merged if _learner_count(chunk) >= MIN_SEGMENT_LEARNER_MESSAGES]


def segment_session(messages: list[ConversationMessage], *, max_tokens: int) -> list[Segment]:
    segments = []
    for chunk in _merge_small(_chunks(messages, max_tokens * CHARS_PER_TOKEN)):
        start = messages.index(chunk[0])
        context = messages[max(0, start - SEGMENT_CONTEXT_MESSAGES) : start]
        key = SegmentKey(chunk[0].session_id, chunk[0].sequence_number, chunk[-1].sequence_number)
        segments.append(Segment(key=key, messages=chunk, context=context))
    return segments


def correction_patterns(messages: Sequence[ConversationMessage]) -> Counter[str]:
    """Patterns named by correction-card items in the tutor's stored replies."""
    counts: Counter[str] = Counter()
    for message in messages:
        if message.role != "assistant" or not message.parts:
            continue
        for part in message.parts:
            if isinstance(part, dict) and part.get("type") == "correction":
                for item in (part.get("data") or {}).get("items") or []:
                    if isinstance(item, dict) and isinstance(item.get("pattern"), str):
                        counts[item["pattern"]] += 1
    return counts


def build_week(
    messages: list[ConversationMessage],
    *,
    practice_terms: Sequence[str],
    known_patterns: set[str],
    max_segment_tokens: int,
) -> Week:
    learner_texts = [message.content for message in messages if message.role == "user"]
    measured = text_metrics(learner_texts)
    corrections = correction_patterns(messages)
    used = practice_words_used(learner_texts, practice_terms)
    metrics = {
        "learner_messages": measured.learner_messages,
        "learner_words": measured.learner_words,
        "words_per_message": measured.words_per_message,
        "filler_rate": measured.filler_rate,
        "vocabulary_variety": measured.vocabulary_variety,
        "practice_words_used": used,
        "practice_words_total": len(practice_terms),
        "corrections": sum(corrections.values()),
        "repeat_mistakes": sum(count for key, count in corrections.items() if key in known_patterns),
    }
    segments = [
        segment
        for _, session_messages in groupby(messages, key=lambda message: message.session_id)
        for segment in segment_session(list(session_messages), max_tokens=max_segment_tokens)
    ]
    return Week(messages=messages, segments=segments, metrics=metrics)
