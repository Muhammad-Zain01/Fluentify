"""Shared application event sink and streaming speech fake."""

import asyncio

from app.contracts.tts import TtsAudio, TtsClosed, TtsFlushed
from app.contracts.voice import AssistantTextDelta, AudioPcm


class RecordingSink:
    def __init__(self):
        self.events = []
        self.cancelled = set()
        self.first_audio = asyncio.Event()

    async def dispatch(self, event):
        if isinstance(event, (AudioPcm, AssistantTextDelta)) and event.turn_id in self.cancelled:
            return
        self.events.append(event)
        if isinstance(event, AudioPcm):
            self.first_audio.set()

    def cancel_turn(self, turn_id):
        self.cancelled.add(turn_id)

    def forget_turn(self, turn_id):
        pass


class FakeSpeech:
    sample_rate = 24000

    def __init__(self, *, acknowledge=True):
        self.queue = asyncio.Queue()
        self.text = ""
        self.phrases = []
        self.flush_id = 0
        self.acknowledge = acknowledge
        self.closed = False

    async def connect(self):
        pass

    async def send_text(self, text):
        self.text += text

    async def flush(self, *, final):
        flush_id = self.flush_id
        self.flush_id += 1
        if self.text:
            self.phrases.append(self.text)
            self.text = ""
            await self.queue.put(TtsAudio(b"\x00\x00" * 120))
        if self.acknowledge:
            await self.queue.put(TtsFlushed(flush_id))
        return flush_id

    async def events(self):
        while True:
            event = await self.queue.get()
            yield event
            if isinstance(event, TtsClosed):
                return

    async def clear(self, timeout=None):
        self.text = ""
        while not self.queue.empty():
            self.queue.get_nowait()

    async def close(self):
        self.closed = True
        await self.queue.put(TtsClosed("closed"))
