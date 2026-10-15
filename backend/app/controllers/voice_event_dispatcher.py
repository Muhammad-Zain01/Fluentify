"""Translate domain events to the existing version-1 websocket protocol."""

from __future__ import annotations

from dataclasses import asdict

from app.contracts.voice import (
    AssistantTextDelta,
    AssistantTextDone,
    AssistantUi,
    AudioEnded,
    AudioPcm,
    AudioStarted,
    TranscriptFinal,
    TranscriptPartial,
    TurnCancelled,
    TurnCompleted,
    TurnFailed,
    TurnStarted,
    VoiceEvent,
    VoiceStatus,
)
from app.lib import protocol
from app.lib.socket_writer import SocketWriter


class VoiceEventDispatcher:
    """Domain-event-to-wire mapping; SocketWriter remains the sole socket writer."""

    def __init__(self, session_id: str, writer: SocketWriter) -> None:
        self._session_id = session_id
        self._writer = writer
        self._audio_started: set[str] = set()

    async def dispatch(self, event: VoiceEvent) -> None:
        if isinstance(event, AssistantTextDelta):
            await self._writer.send_control(
                protocol.event(
                    "assistant.text.delta",
                    session_id=self._session_id,
                    turn_id=event.turn_id,
                    seq=event.sequence,
                    part_index=event.part_index,
                    text=event.text,
                )
            )
        elif isinstance(event, AssistantUi):
            await self._writer.send_control(
                protocol.event(
                    "assistant.ui",
                    session_id=self._session_id,
                    turn_id=event.turn_id,
                    part_index=event.part_index,
                    ui=event.ui,
                )
            )
        elif isinstance(event, TranscriptFinal):
            await self._writer.send_control(
                protocol.event(
                    "transcript.final",
                    session_id=self._session_id,
                    capture_id=event.capture_id,
                    text=event.text,
                    turn_id=event.turn_id,
                    reason=event.reason,
                )
            )
        elif isinstance(event, AudioPcm):
            await self.start_audio(event.turn_id, event.sample_rate)
            frame = protocol.encode_audio_frame(
                kind=protocol.KIND_OUTPUT_AUDIO,
                stream_id=event.turn_id,
                sequence=event.sequence,
                sample_offset=event.sample_offset,
                payload=event.pcm,
            )
            await self._writer.send_audio(event.turn_id, frame)
        elif isinstance(event, AudioStarted):
            await self.start_audio(event.turn_id, event.sample_rate)
        else:
            event_types = {
                TranscriptPartial: "transcript.partial",
                AssistantTextDone: "assistant.text.done",
                AudioEnded: "audio.end",
                VoiceStatus: "status",
                TurnStarted: "turn.started",
                TurnCompleted: "turn.completed",
                TurnCancelled: "turn.cancelled",
                TurnFailed: "turn.error",
            }
            await self._writer.send_control(
                protocol.event(event_types[type(event)], session_id=self._session_id, **asdict(event)),
                droppable=isinstance(event, (VoiceStatus, TranscriptPartial)),
            )

    async def start_audio(self, turn_id: str, sample_rate: int) -> bool:
        """Dispatch audio.start once. Return true only for the first PCM event."""
        if turn_id in self._audio_started:
            return False
        self._audio_started.add(turn_id)
        await self._writer.send_control(
            protocol.event(
                "audio.start",
                session_id=self._session_id,
                turn_id=turn_id,
                encoding="pcm_s16le",
                sample_rate=sample_rate,
                channels=1,
            )
        )
        return True

    def forget_turn(self, turn_id: str) -> None:
        self._audio_started.discard(turn_id)

    def cancel_turn(self, turn_id: str) -> None:
        self._writer.cancel_turn(turn_id)
