"""Stream reply text and extract speech phrases on independent deadlines.

Only the first phrase may be flushed early (at a clause break when possible) to start
audio quickly; everything after it is spoken as whole sentences so TTS keeps natural
intonation instead of restarting mid-sentence.

Visual `<json>` blocks are separated before any text reaches chat or speech.
Corrections are then spoken from the validated card's fields.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator, Callable

from app import settings
from app.contracts.llm import Completed, LlmClient, StreamError, TextDelta, ToolCallDelta
from app.contracts.voice import (
    ReplyCard,
    ReplyCardDropped,
    ReplyComplete,
    ReplyFailed,
    ReplyText,
    ReplyTools,
    SpeechPhrase,
)
from app.domain.learning_ui import card_speech
from app.services.voice.text_segmenter import TextSegmenter
from app.services.voice.tools import ToolCallAssembler
from app.services.voice.visual_blocks import BlockDropped, BlockText, VisualBlockParser

ReplyEvent = (
    ReplyText | SpeechPhrase | ReplyCard | ReplyCardDropped | ReplyTools | ReplyComplete | ReplyFailed
)


class ReplyStreamService:
    def __init__(self, *, max_phrase_chars: int = 360, flush_wait_ms: float | None = None) -> None:
        self._max_phrase_chars = max_phrase_chars
        self._flush_wait = (
            settings.VOICE_TTS_FIRST_FLUSH_WAIT_MS if flush_wait_ms is None else flush_wait_ms
        ) / 1000

    async def stream_reply(
        self,
        llm: LlmClient,
        messages: list[dict[str, str]],
        *,
        review_card: Callable[[dict], dict | str] | None = None,
    ) -> AsyncIterator[ReplyEvent]:
        """`review_card` returns the card to show, possibly adjusted, or why a valid card must still be dropped."""
        segmenter = TextSegmenter(max_chars=self._max_phrase_chars)
        blocks = VisualBlockParser()
        tool_calls = ToolCallAssembler()
        finish_reason, usage = None, None
        deadline: float | None = None
        spoken = False
        pending: asyncio.Task | None = None
        loop = asyncio.get_running_loop()
        async with contextlib.aclosing(llm.stream_chat(messages)) as provider_events:
            try:
                while True:
                    if pending is None:
                        pending = asyncio.create_task(anext(provider_events))
                    wait = None if deadline is None else max(0, deadline - loop.time())
                    done, _ = await asyncio.wait({pending}, timeout=wait)
                    if not done:
                        # A timer must not cancel an in-flight provider read.
                        partial = segmenter.flush_safe_prefix(minimum_chars=48)
                        deadline = None
                        if partial:
                            spoken = True
                            yield SpeechPhrase(partial)
                        continue
                    try:
                        event = pending.result()
                    except StopAsyncIteration:
                        break
                    finally:
                        pending = None
                    if isinstance(event, TextDelta):
                        for item in blocks.feed(event.text):
                            if isinstance(item, BlockText):
                                phrases = segmenter.feed(item.text)
                                if phrases:
                                    spoken, deadline = True, None
                                elif not spoken and deadline is None:
                                    deadline = loop.time() + self._flush_wait
                                yield ReplyText(item.text)
                                for phrase in phrases:
                                    yield SpeechPhrase(phrase)
                                continue
                            # A block ends the paragraph before it, so text on either
                            # side never merges into one spoken sentence.
                            remainder = segmenter.finish()
                            deadline = None
                            if remainder:
                                spoken = True
                                yield SpeechPhrase(remainder)
                            if isinstance(item, BlockDropped):
                                yield ReplyCardDropped(item.reason)
                                continue
                            card = item.card if review_card is None else review_card(item.card)
                            if isinstance(card, str):
                                yield ReplyCardDropped(card)
                                continue
                            yield ReplyCard(card)
                            spoken = True
                            # Spoken from the validated card, never from the raw JSON.
                            for phrase in segmenter.feed(card_speech(card)):
                                yield SpeechPhrase(phrase)
                            remainder = segmenter.finish()
                            if remainder:
                                yield SpeechPhrase(remainder)
                        if deadline is not None and loop.time() >= deadline:
                            partial = segmenter.flush_safe_prefix(minimum_chars=48)
                            deadline = None
                            if partial:
                                spoken = True
                                yield SpeechPhrase(partial)
                    elif isinstance(event, ToolCallDelta):
                        tool_calls.add(event)
                    elif isinstance(event, Completed):
                        finish_reason, usage = event.finish_reason, event.usage
                    elif isinstance(event, StreamError):
                        yield ReplyFailed(event.message, event.stage)
                        return
            finally:
                if pending is not None:
                    pending.cancel()
                    with contextlib.suppress(asyncio.CancelledError, StopAsyncIteration):
                        await pending
        for item in blocks.finish():
            if isinstance(item, BlockDropped):
                yield ReplyCardDropped(item.reason)
        remainder = segmenter.finish()
        if remainder:
            yield SpeechPhrase(remainder)
        calls = tool_calls.calls()
        if calls:
            yield ReplyTools(calls)
        yield ReplyComplete(finish_reason, usage)
