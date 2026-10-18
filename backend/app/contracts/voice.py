"""Typed events that cross service boundaries."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from app.contracts.conversation import SessionRecord
from app.contracts.llm import ToolCall


@dataclass(frozen=True)
class TranscriptFinal:
    capture_id: str | None
    text: str
    turn_id: str | None = None
    reason: str | None = None


@dataclass(frozen=True)
class AssistantTextDelta:
    turn_id: str
    sequence: int
    text: str
    part_index: int = 0


@dataclass(frozen=True)
class AssistantUi:
    """One validated visual card at its position in the reply."""

    turn_id: str
    part_index: int
    ui: dict[str, Any]


@dataclass(frozen=True)
class AudioPcm:
    turn_id: str
    sequence: int
    sample_offset: int
    pcm: bytes
    sample_rate: int


@dataclass(frozen=True)
class TurnStarted:
    turn_id: str
    input_id: str | None = None


@dataclass(frozen=True)
class TurnCompleted:
    turn_id: str
    finish_reason: str | None = None


@dataclass(frozen=True)
class TurnCancelled:
    turn_id: str
    reason: str | None = None


@dataclass(frozen=True)
class TurnFailed:
    turn_id: str
    stage: str
    message: str


@dataclass(frozen=True)
class AssistantTextDone:
    turn_id: str
    text: str
    parts: list[dict[str, Any]] | None = None


@dataclass(frozen=True)
class AudioStarted:
    turn_id: str
    sample_rate: int


@dataclass(frozen=True)
class AudioEnded:
    turn_id: str


@dataclass(frozen=True)
class VoiceStatus:
    state: str
    message: str | None = None
    capture_id: str | None = None


@dataclass(frozen=True)
class ReplyText:
    text: str


@dataclass(frozen=True)
class SpeechPhrase:
    text: str


@dataclass(frozen=True)
class ReplyCard:
    card: dict[str, Any]


@dataclass(frozen=True)
class ReplyCardDropped:
    reason: str


@dataclass(frozen=True)
class ReplyTools:
    calls: Sequence[ToolCall]


@dataclass(frozen=True)
class ReplyComplete:
    finish_reason: str | None
    usage: dict[str, Any] | None


@dataclass(frozen=True)
class ReplyFailed:
    message: str
    stage: str


VoiceEvent = (
    TranscriptFinal
    | AssistantTextDelta
    | AssistantUi
    | AssistantTextDone
    | AudioPcm
    | AudioStarted
    | AudioEnded
    | VoiceStatus
    | TurnStarted
    | TurnCompleted
    | TurnCancelled
    | TurnFailed
)


class VoiceTransportError(RuntimeError):
    """The transport cannot safely deliver more reply events."""


class VoiceEventSink(Protocol):
    async def dispatch(self, event: VoiceEvent) -> None: ...
    def cancel_turn(self, turn_id: str) -> None: ...
    def forget_turn(self, turn_id: str) -> None: ...


class RegisteredSession(Protocol):
    session_id: str
    resume_token: str
    started: bool
    closed: bool

    @property
    def database_session_id(self) -> str: ...
    async def request_close(self) -> None: ...
    async def on_disconnect(self) -> None: ...
    async def send_performance(self, performance: dict) -> None: ...
    async def send_performance_failed(self) -> None: ...
    async def send_session_title(self, record: SessionRecord) -> None: ...
    async def send_vocabulary(self, suggestions: dict) -> None: ...
    async def send_lesson_state(self, state: dict) -> None: ...
