"""Explicit provider fakes for tests that exercise only selected capabilities."""

from app.contracts.providers import VoiceProviders


def unavailable(*args, **kwargs):
    raise AssertionError("This test did not configure the requested provider capability.")


def voice_providers(**overrides) -> VoiceProviders:
    factories = dict(
        create_live_stt=unavailable,
        create_batch_stt=unavailable,
        create_streaming_tts=unavailable,
        create_llm=unavailable,
        live_stt_available=lambda: False,
        batch_stt_available=lambda: False,
    )
    factories.update(overrides)
    return VoiceProviders(**factories)
