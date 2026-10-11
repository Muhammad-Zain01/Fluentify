"""Versioned WebSocket protocol for the streaming voice session.

Control messages are JSON objects. Every event carries ``protocol_version``;
events tied to a session or turn also carry ``session_id`` / ``turn_id``.

Binary frames use a fixed 38-byte header followed by the payload::

    offset  size  field
    0       1     protocol version (u8)
    1       1     kind (u8): 1 capture PCM, 2 complete recording, 3 reply PCM
    2       16    stream UUID (RFC 4122 bytes): capture_id for input frames,
                  turn_id for reply audio
    18      8     sequence number (u64, big-endian), starts at 0 per stream
    26      8     sample offset (u64, big-endian): index of the first PCM
                  sample of this frame within its stream; 0 for complete
                  recordings
    34      4     payload length in bytes (u32, big-endian)

Header integers are big-endian (network order). The PCM payload itself is
signed 16-bit little-endian, mono, at the sample rate announced in
``session.ready``.
"""

from __future__ import annotations

import struct
import uuid
from dataclasses import dataclass
from typing import Any

PROTOCOL_VERSION = 1

KIND_CAPTURE_AUDIO = 1
KIND_UTTERANCE_AUDIO = 2
KIND_OUTPUT_AUDIO = 3

VALID_KINDS = (KIND_CAPTURE_AUDIO, KIND_UTTERANCE_AUDIO, KIND_OUTPUT_AUDIO)

HEADER_SIZE = 38
_HEADER = struct.Struct(">BB16sQQI")
_MAX_SEQUENCE = (1 << 32) - 1


class ProtocolError(ValueError):
    """Raised for malformed protocol events or binary frames."""


@dataclass(frozen=True)
class AudioFrame:
    version: int
    kind: int
    stream_id: str
    sequence: int
    sample_offset: int
    payload: bytes


def new_id() -> str:
    return str(uuid.uuid4())


def encode_audio_frame(
    *,
    kind: int,
    stream_id: str,
    sequence: int,
    sample_offset: int,
    payload: bytes,
) -> bytes:
    """Build one binary frame with the fixed header.

    ``stream_id`` must be a UUID string (capture_id for input frames, turn_id
    for output frames).
    """
    if kind not in VALID_KINDS:
        raise ProtocolError(f"unknown binary frame kind {kind!r}")
    if sequence < 0 or sample_offset < 0:
        raise ProtocolError("sequence and sample_offset must be non-negative")
    if len(payload) > 0xFFFFFFFF:
        raise ProtocolError("payload is too large for one frame")
    try:
        stream_bytes = uuid.UUID(stream_id).bytes
    except (ValueError, AttributeError) as error:
        raise ProtocolError(f"stream id {stream_id!r} is not a UUID") from error
    header = _HEADER.pack(PROTOCOL_VERSION, kind, stream_bytes, sequence, sample_offset, len(payload))
    return header + payload


def decode_audio_frame(data: bytes) -> AudioFrame:
    """Parse and validate one binary frame from the client."""
    if len(data) < HEADER_SIZE:
        raise ProtocolError("binary frame is shorter than the 38-byte header")
    version, kind, stream_bytes, sequence, sample_offset, length = _HEADER.unpack_from(data)
    if version != PROTOCOL_VERSION:
        raise ProtocolError(f"unsupported protocol version {version} in binary frame")
    if kind not in VALID_KINDS:
        raise ProtocolError(f"unknown binary frame kind {kind!r}")
    payload = data[HEADER_SIZE:]
    if len(payload) != length:
        raise ProtocolError(
            f"declared payload length {length} does not match frame size {len(payload)}"
        )
    if kind == KIND_CAPTURE_AUDIO and len(payload) % 2:
        raise ProtocolError("capture PCM payload must contain complete 16-bit samples")
    if sequence > _MAX_SEQUENCE:
        raise ProtocolError("sequence number is out of range")
    return AudioFrame(
        version=version,
        kind=kind,
        stream_id=str(uuid.UUID(bytes=stream_bytes)),
        sequence=sequence,
        sample_offset=sample_offset,
        payload=payload,
    )


def event(type_: str, *, session_id: str | None = None, turn_id: str | None = None, **fields: Any) -> dict:
    """Build a JSON control event with the protocol version attached."""
    payload: dict[str, Any] = {"type": type_, "protocol_version": PROTOCOL_VERSION}
    if session_id is not None:
        payload["session_id"] = session_id
    if turn_id is not None:
        payload["turn_id"] = turn_id
    payload.update({key: value for key, value in fields.items() if value is not None})
    return payload
