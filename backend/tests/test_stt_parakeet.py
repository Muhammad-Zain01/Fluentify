"""Parakeet (MLX) STT: config validation, provider selection and adapter behaviour with a mocked model."""

import io
import sys
import tempfile
import threading
import time
import types
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import numpy as np

from app import settings
from app.bootstrap import VoiceProviderRuntime, batch_stt_available
from app.contracts.providers import ProviderConfigError
from app.contracts.stt import SttConfigError
from app.lib.stt import providers


def wav_bytes(samples: np.ndarray, *, rate: int = 16000, channels: int = 1, width: int = 2) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(channels)
        writer.setsampwidth(width)
        writer.setframerate(rate)
        writer.writeframes(samples.tobytes())
    return buffer.getvalue()


def pcm(seconds: float, *, rate: int = 16000, channels: int = 1) -> np.ndarray:
    return (np.ones(int(seconds * rate) * channels) * 1000).astype("<i2")


class FakeParakeetModel:
    """Stands in for parakeet_mlx.BaseParakeet; records mel inputs and concurrent entries."""

    def __init__(self, sentences=()):
        self.preprocessor_config = SimpleNamespace(sample_rate=16000, hop_length=160)
        self.sentences = list(sentences)
        self.mels = []
        self.active = 0
        self.max_active = 0
        self.delay = 0.0
        self._guard = threading.Lock()

    def generate(self, mel):
        with self._guard:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        time.sleep(self.delay)
        self.mels.append(mel)
        with self._guard:
            self.active -= 1
        return [SimpleNamespace(text=" ".join(s.text for s in self.sentences), sentences=self.sentences)]


def sentence(text, start=0.0, end=1.0):
    return SimpleNamespace(text=text, start=start, end=end)


class FakeMlxModules:
    """Context manager installing fake mlx / parakeet_mlx modules so tests never need MLX."""

    def __init__(self, model):
        self.model = model
        self.loaded_from = []

    def __enter__(self):
        core = types.ModuleType("mlx.core")
        core.array = lambda samples: ("mx", samples)
        mlx = types.ModuleType("mlx")
        mlx.core = core
        audio = types.ModuleType("parakeet_mlx.audio")
        audio.get_logmel = lambda audio_array, args: ("mel", audio_array)
        parakeet = types.ModuleType("parakeet_mlx")
        parakeet.audio = audio

        def from_pretrained(path):
            self.loaded_from.append(path)
            return self.model

        parakeet.from_pretrained = from_pretrained
        self._patch = patch.dict(
            sys.modules,
            {"mlx": mlx, "mlx.core": core, "parakeet_mlx": parakeet, "parakeet_mlx.audio": audio},
        )
        self._patch.start()
        return self

    def __exit__(self, *exc):
        self._patch.stop()


class ParakeetModelDir(tempfile.TemporaryDirectory):
    def __init__(self, *, weights=True):
        super().__init__()
        for name in ("config.json", "model.safetensors") if weights else ("config.json",):
            (Path(self.name) / name).write_bytes(b"{}")


class ParakeetConfigTests(unittest.TestCase):
    def test_parakeet_is_a_valid_provider_and_defaults_to_the_local_model_directory(self):
        self.assertIn("parakeet", settings.VALID_STT_PROVIDERS)
        self.assertIn("local", settings.VALID_STT_PROVIDERS)
        self.assertEqual(settings.PARAKEET_DIR, settings.MODELS_DIR / "parakeet")
        self.assertTrue(settings.PARAKEET_MODEL)

    def test_parakeet_needs_no_credentials_but_unknown_providers_are_rejected(self):
        with patch.object(settings, "STT_PROVIDER", "parakeet"):
            self.assertFalse([p for p in settings.config_problems() if "STT_PROVIDER" in p])
        with patch.object(settings, "STT_PROVIDER", "vosk"):
            problems = [p for p in settings.config_problems() if "STT_PROVIDER must be" in p]
        self.assertEqual(len(problems), 1)
        self.assertIn("parakeet", problems[0])


class ParakeetSelectionTests(unittest.IsolatedAsyncioTestCase):
    def test_availability_requires_package_and_local_weights(self):
        with ParakeetModelDir() as complete, ParakeetModelDir(weights=False) as partial:
            with patch.object(settings, "STT_PROVIDER", "parakeet"):
                with patch.object(settings, "PARAKEET_MODEL", complete):
                    with patch.object(providers, "find_spec", return_value=object()):
                        self.assertTrue(batch_stt_available())
                    with patch.object(providers, "find_spec", return_value=None):
                        self.assertFalse(batch_stt_available())
                with patch.object(settings, "PARAKEET_MODEL", partial):
                    with patch.object(providers, "find_spec", return_value=object()):
                        self.assertFalse(batch_stt_available())

    def test_availability_does_not_fall_back_to_whisper_files(self):
        with (
            patch.object(settings, "STT_PROVIDER", "parakeet"),
            patch.object(providers, "parakeet_mlx_available", return_value=False),
            patch.object(providers, "local_whisper_available", return_value=True),
        ):
            self.assertFalse(batch_stt_available())

    async def test_factory_requires_started_model(self):
        runtime = VoiceProviderRuntime()
        with patch("app.bootstrap.settings.STT_PROVIDER", "parakeet"):
            with self.assertRaises(ProviderConfigError):
                runtime.create_batch_stt()
        await runtime.close()

    async def test_start_loads_only_the_selected_provider_and_serves_it(self):
        model = object()
        client = httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, json={"voices": [settings.KOKORO_VOICE]})
            )
        )
        runtime = VoiceProviderRuntime()
        try:
            with (
                patch("app.bootstrap.settings.STT_PROVIDER", "parakeet"),
                patch("app.bootstrap.settings.validate_voice_config"),
                patch("app.bootstrap.stt_adapters.ParakeetMlxStt", return_value=model) as parakeet,
                patch("app.bootstrap.stt_adapters.LocalWhisperStt") as whisper,
                patch("app.bootstrap.httpx.AsyncClient", return_value=client),
            ):
                await runtime.start()
                self.assertIs(runtime.create_batch_stt(), model)
            parakeet.assert_called_once_with()
            whisper.assert_not_called()
        finally:
            await runtime.close()

    async def test_startup_reports_missing_weights_with_the_download_command(self):
        runtime = VoiceProviderRuntime()
        with ParakeetModelDir(weights=False) as directory:
            with (
                patch("app.bootstrap.settings.STT_PROVIDER", "parakeet"),
                patch("app.bootstrap.settings.validate_voice_config"),
                patch.object(settings, "PARAKEET_MODEL", directory),
            ):
                with self.assertRaisesRegex(SttConfigError, "download_parakeet.py"):
                    await runtime.start()


class ParakeetAdapterTests(unittest.TestCase):
    def build(self, model, directory):
        stack = FakeMlxModules(model)
        stack.__enter__()
        self.addCleanup(stack.__exit__)
        with patch.object(settings, "PARAKEET_MODEL", directory):
            return providers.ParakeetMlxStt(), stack

    def test_loads_local_directory_once_and_warms_up_with_silence(self):
        model = FakeParakeetModel()
        with ParakeetModelDir() as directory:
            stt, stack = self.build(model, directory)
            self.assertEqual(stack.loaded_from, [str(Path(directory).resolve())])
        self.assertEqual(len(model.mels), 1)
        _, (_, warmup_audio) = model.mels[0]
        self.assertTrue(np.all(warmup_audio == 0))
        self.assertGreater(warmup_audio.size, 0)
        stt.transcribe(wav_bytes(pcm(1)), content_type="audio/wav")
        self.assertEqual(len(stack.loaded_from), 1)

    def test_returns_text_and_segments_from_decoded_wav(self):
        model = FakeParakeetModel([sentence("He go to school.", 0.0, 1.5), sentence("  ", 1.5, 1.6)])
        with ParakeetModelDir() as directory:
            stt, _ = self.build(model, directory)
            result = stt.transcribe(wav_bytes(pcm(2)), content_type="audio/wav")
        self.assertEqual(result.text, "He go to school.")
        self.assertEqual(
            [(s.start, s.end, s.text) for s in result.segments], [(0.0, 1.5, "He go to school.")]
        )
        _, (_, audio) = model.mels[-1]
        self.assertEqual(audio.dtype, np.float32)
        self.assertEqual(audio.size, 32000)
        self.assertAlmostEqual(float(audio[0]), 1000 / 32768, places=6)

    def test_decodes_stereo_and_other_sample_rates_to_mono_model_rate(self):
        model = FakeParakeetModel([sentence("Hello.")])
        with ParakeetModelDir() as directory:
            stt, _ = self.build(model, directory)
            stt.transcribe(wav_bytes(pcm(1, channels=2), channels=2), content_type="audio/wav")
            stt.transcribe(wav_bytes(pcm(1, rate=48000), rate=48000), content_type="audio/wav")
        for _, (_, audio) in model.mels[1:]:
            self.assertEqual(audio.size, 16000)

    def test_silence_shorter_than_one_hop_is_empty_not_an_error(self):
        model = FakeParakeetModel([sentence("never used")])
        with ParakeetModelDir() as directory:
            stt, _ = self.build(model, directory)
            before = len(model.mels)
            result = stt.transcribe(wav_bytes(pcm(0.005)), content_type="audio/wav")
        self.assertEqual((result.text, result.segments), ("", []))
        self.assertEqual(len(model.mels), before)

    def test_unreadable_recordings_are_value_errors(self):
        model = FakeParakeetModel()
        with ParakeetModelDir() as directory:
            stt, _ = self.build(model, directory)
            for payload in (b"", b"not a wav file", wav_bytes(np.ones(1600, dtype="<i4"), width=4)):
                with self.subTest(size=len(payload)), self.assertRaises(ValueError):
                    stt.transcribe(payload, content_type="audio/wav")

    def test_overlapping_calls_are_serialised(self):
        model = FakeParakeetModel([sentence("ok")])
        with ParakeetModelDir() as directory:
            stt, _ = self.build(model, directory)
            model.delay = 0.02
            audio = wav_bytes(pcm(1))
            threads = [
                threading.Thread(target=stt.transcribe, args=(audio,), kwargs={"content_type": "audio/wav"})
                for _ in range(6)
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(model.max_active, 1)

    def test_missing_weights_point_to_the_download_script(self):
        with (
            ParakeetModelDir(weights=False) as directory,
            patch.object(settings, "PARAKEET_MODEL", directory),
        ):
            with self.assertRaisesRegex(SttConfigError, "download_parakeet.py"):
                providers.ParakeetMlxStt()

    def test_missing_package_is_a_config_error_naming_the_fallback(self):
        with ParakeetModelDir() as directory, patch.object(settings, "PARAKEET_MODEL", directory):
            with patch.dict(sys.modules, {"parakeet_mlx": None}):
                with self.assertRaisesRegex(SttConfigError, "STT_PROVIDER=local"):
                    providers.ParakeetMlxStt()


if __name__ == "__main__":
    unittest.main()
