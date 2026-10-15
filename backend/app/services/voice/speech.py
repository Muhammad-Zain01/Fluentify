"""One-shot transcription and speech workflows for HTTP callers."""

from app.contracts.providers import ProviderConfigError, VoiceProviders
from app.contracts.speech import (
    InvalidRecording,
    InvalidSpeechOutput,
    SpeechTimeout,
    SpeechUnavailable,
)
from app.contracts.stt import SttConfigError, SttConnectionError, Transcription
from app.contracts.tts import TtsConfigError, TtsConnectionError
from app.lib.audio import pcm16_to_wav
from app.services.voice.input import VoiceInputService


class SpeechService:
    def __init__(self, providers: VoiceProviders) -> None:
        self._providers = providers
        self._input = VoiceInputService(providers.create_batch_stt)

    async def transcribe(self, recording: bytes, *, content_type: str | None) -> Transcription:
        try:
            return await self._input.transcribe(
                recording, content_type=content_type, session_id="http-transcribe", capture_id="http-upload"
            )
        except TimeoutError as error:
            raise SpeechTimeout("Transcription timed out. Please try again.") from error
        except (SttConfigError, SttConnectionError, ProviderConfigError, OSError) as error:
            raise SpeechUnavailable("Transcription is unavailable. Please try again.") from error
        except ValueError as error:
            raise InvalidRecording("The recording could not be read. Try recording again.") from error

    async def speak(self, text: str) -> bytes:
        try:
            adapter = self._providers.create_streaming_tts()
            try:
                pcm, rate = await adapter.synthesize(text)
            finally:
                await adapter.close()
        except TimeoutError as error:
            raise SpeechTimeout("Speech generation timed out. Please try again.") from error
        except (TtsConnectionError, TtsConfigError, ProviderConfigError, OSError) as error:
            raise SpeechUnavailable(
                "Speech is unavailable. Check that the speech service is running."
            ) from error
        if not pcm or len(pcm) % 2 or rate <= 0:
            raise InvalidSpeechOutput("The speech provider returned invalid audio.")
        return pcm16_to_wav(pcm, rate)
