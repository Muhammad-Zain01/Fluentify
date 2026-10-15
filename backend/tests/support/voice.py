"""Shared streaming provider and socket fixtures."""

import asyncio
import json

import httpx

from app.contracts.llm import Completed, TextDelta
from app.contracts.stt import Transcription
from app.lib import protocol
from app.lib.tts.kokoro_fastapi import KokoroFastApiTts
from support.providers import voice_providers


class ByteStream(httpx.AsyncByteStream):
    async def __aiter__(self):
        # Deliberately split a PCM sample over HTTP chunk boundaries.
        yield b"\x01"
        await asyncio.sleep(0.001)
        yield b"\x00" * 2399


class FakeLlm:
    def __init__(self, calls):
        self.calls = calls

    async def stream_chat(self, history):
        self.calls.append(("llm_start", list(history)))
        yield TextDelta("That sounds good. ")
        await asyncio.sleep(0.03)
        self.calls.append(("llm_done", None))
        yield TextDelta("Tell me more.")
        yield Completed("stop", None)


class FakeBatch:
    def transcribe(self, recording, *, content_type=None):
        assert recording == b"fake recorded audio"
        assert content_type == "audio/webm;codecs=opus"
        return Transcription(text="I enjoyed my day.", segments=[])


def make_deps(calls, status=200):
    def handle(request):
        if request.method == "GET":
            calls.append(("voices", request.url.path))
            return httpx.Response(200, json={"voices": ["af_heart", "af_bella"]})
        body = json.loads(request.content)
        calls.append(("tts_request", body))
        if status != 200:
            return httpx.Response(status, json={"error": "local service detail"})
        return httpx.Response(200, headers={"content-type": "audio/pcm"}, stream=ByteStream())

    client = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    return voice_providers(
        create_llm=lambda: FakeLlm(calls),
        create_streaming_tts=lambda: KokoroFastApiTts(
            base_url="http://kokoro/v1", model="kokoro", voice="af_heart", speed=1.0, client=client
        ),
        create_batch_stt=lambda: FakeBatch(),
        live_stt_available=lambda: False,
        batch_stt_available=lambda: True,
    ), client


def receive_until(ws, target):
    result = []
    for _ in range(100):
        frame = ws.receive()
        if frame.get("bytes") is not None:
            result.append(protocol.decode_audio_frame(frame["bytes"]))
        elif frame.get("text"):
            event = json.loads(frame["text"])
            result.append(event)
            if event["type"] == target:
                return result
        else:
            raise AssertionError(f"unexpected socket close: {frame}")
    raise AssertionError("too many events")


def start(ws, resume_token=None):
    ws.send_json({"type": "session.start", "protocol_version": 1, "resume_token": resume_token})
    return ws.receive_json()


def sender(sent):
    async def send(value):
        await asyncio.sleep(0)
        sent.append(value)

    return send
