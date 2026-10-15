"""Ordered bounded WebSocket frame writer.

``send_control`` and ``send_audio`` enqueue protocol payloads; ``_run`` is the
only method that writes frames to the WebSocket.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections import deque
from collections.abc import Awaitable, Callable

from app.contracts.voice import VoiceTransportError
from app.lib.logger import app_logger

CONTROL_SEND_TIMEOUT_SECONDS = 5.0
WRITER_SEND_TIMEOUT_SECONDS = 15.0


class BackpressureError(VoiceTransportError):
    """The client is not consuming audio fast enough."""


class SocketWriter:
    """One ordered queue: audio.end may never overtake its PCM frames."""

    def __init__(
        self,
        websocket,
        *,
        control_queue_size=256,
        audio_queue_size=256,
        send_timeout=WRITER_SEND_TIMEOUT_SECONDS,
    ):
        self._websocket = websocket
        self._queue = asyncio.Queue(maxsize=control_queue_size + audio_queue_size)
        self._cancelled_turns = set()
        self._audio_enqueued_at = {}
        self._audio_delivered = set()
        self._audio_delivered_order = deque()
        self._send_timeout = send_timeout
        self._closing = False
        self.closed = False
        self.failure = None
        self.on_failure: Callable[[str], Awaitable[None]] | None = None
        self._task = asyncio.create_task(self._run())

    async def send_control(self, payload, *, droppable=False):
        if self.closed or self._closing:
            return
        try:
            self._queue.put_nowait(("control", payload))
        except asyncio.QueueFull:
            if droppable:
                return
            await asyncio.wait_for(self._queue.put(("control", payload)), CONTROL_SEND_TIMEOUT_SECONDS)

    async def send_audio(self, turn_id, frame):
        if self.closed or self._closing or turn_id in self._cancelled_turns:
            return
        try:
            self._queue.put_nowait(("audio", (turn_id, frame)))
            self._audio_enqueued_at.setdefault(turn_id, time.monotonic())
        except asyncio.QueueFull as error:
            raise BackpressureError("The connection cannot keep up with the audio stream.") from error

    def cancel_turn(self, turn_id):
        self._cancelled_turns.add(turn_id)
        self._audio_enqueued_at.pop(turn_id, None)

    async def drain(self):
        if not self.closed:
            await asyncio.wait_for(self._queue.join(), self._send_timeout)

    async def close(self, timeout=3.0):
        self._closing = True
        if not self._task.done():
            try:
                await asyncio.wait_for(self._queue.put(None), timeout)
                await asyncio.wait_for(asyncio.shield(self._task), timeout)
            except (TimeoutError, asyncio.CancelledError):
                self._task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await self._task
        self.closed = True

    async def _run(self):
        try:
            while True:
                item = await self._queue.get()
                try:
                    if item is None:
                        return
                    kind, value = item
                    if kind == "audio":
                        turn_id, frame = value
                        if turn_id not in self._cancelled_turns:
                            await asyncio.wait_for(self._websocket.send_bytes(frame), self._send_timeout)
                            if turn_id not in self._audio_delivered:
                                self._audio_delivered.add(turn_id)
                                self._audio_delivered_order.append(turn_id)
                                if len(self._audio_delivered_order) > 512:
                                    expired = self._audio_delivered_order.popleft()
                                    self._audio_delivered.discard(expired)
                                queued_at = self._audio_enqueued_at.pop(turn_id, time.monotonic())
                                app_logger.event(
                                    "audio.first_delivery",
                                    turn_id=turn_id,
                                    writer_queue_ms=round((time.monotonic() - queued_at) * 1000, 2),
                                )
                    else:
                        turn_id = value.get("turn_id")
                        if turn_id in self._cancelled_turns and value.get("type") in (
                            "assistant.text.delta",
                            "assistant.text.done",
                            "audio.start",
                            "audio.end",
                            "turn.completed",
                        ):
                            continue
                        await asyncio.wait_for(self._websocket.send_json(value), self._send_timeout)
                finally:
                    self._queue.task_done()
        except asyncio.CancelledError:
            raise
        except Exception as error:
            self.failure = str(error) or error.__class__.__name__
            app_logger.event("socket.writer.failed", error=self.failure, level=logging.WARNING)
            if self.on_failure is not None:
                await self.on_failure(self.failure)
        finally:
            self.closed = True
