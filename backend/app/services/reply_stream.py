"""Stream reply text and extract speech phrases on independent deadlines."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator

from app import settings
from app.domain.voice_events import ReplyComplete, ReplyFailed, ReplyText, ReplyTools, SpeechPhrase
from app.services.llm import Completed, LlmClient, TextDelta, ToolCallAssembler, ToolCallDelta, StreamError
from app.services.text_segmenter import TextSegmenter

ReplyEvent = ReplyText | SpeechPhrase | ReplyTools | ReplyComplete | ReplyFailed


class ReplyStreamService:
    def __init__(self, *, max_phrase_chars: int = 360, flush_wait_ms: float | None = None) -> None:
        self._max_phrase_chars = max_phrase_chars
        self._flush_wait = (settings.VOICE_TTS_FIRST_FLUSH_WAIT_MS if flush_wait_ms is None
                            else flush_wait_ms) / 1000

    async def stream_reply(self, llm: LlmClient, messages: list[dict[str, str]]) -> AsyncIterator[ReplyEvent]:
        segmenter = TextSegmenter(max_chars=self._max_phrase_chars)
        tool_calls = ToolCallAssembler()
        finish_reason, usage = None, None
        deadline: float | None = None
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
                            yield SpeechPhrase(partial)
                        continue
                    try:
                        event = pending.result()
                    except StopAsyncIteration:
                        break
                    finally:
                        pending = None
                    if isinstance(event, TextDelta):
                        phrases = segmenter.feed(event.text)
                        if deadline is None or phrases:
                            deadline = loop.time() + self._flush_wait
                        yield ReplyText(event.text)
                        for phrase in phrases:
                            yield SpeechPhrase(phrase)
                        if deadline is not None and loop.time() >= deadline:
                            partial = segmenter.flush_safe_prefix(minimum_chars=48)
                            deadline = None
                            if partial:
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
        remainder = segmenter.finish()
        if remainder:
            yield SpeechPhrase(remainder)
        calls = tool_calls.calls()
        if calls:
            yield ReplyTools(calls)
        yield ReplyComplete(finish_reason, usage)
