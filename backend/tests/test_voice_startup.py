"""Regression checks for dependency startup and process ownership."""

import io
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

import kokoro_service
import start_voice_backend as launcher


class VoiceStartupTests(unittest.TestCase):
    def test_readiness_requires_configured_voice_and_valid_payload(self):
        for payload, expected in (
            ('{"voices":["af_heart"]}', True),
            ('{"voices":[{"id":"af_heart"}]}', True),
            ('{"voices":["af_bella"]}', False),
            ('{"voices":[null,123]}', False),
            ('{"voices":null}', False),
            ("[]", False),
            ("invalid JSON", False),
        ):
            with self.subTest(payload=payload):
                with (
                    patch.object(launcher.settings, "KOKORO_VOICE", "af_heart"),
                    patch.object(launcher, "urlopen", return_value=io.StringIO(payload)) as open_url,
                ):
                    self.assertEqual(launcher.speech_ready("http://localhost:8880/v1/"), expected)
                    open_url.assert_called_once_with("http://localhost:8880/v1/audio/voices", timeout=1)

    def test_preexisting_speech_service_is_not_owned_or_stopped(self):
        backend = Mock()
        backend.wait.return_value = 0
        backend.poll.return_value = 0
        with (
            patch.object(sys, "argv", ["start_voice_backend.py"]),
            patch.object(launcher, "speech_ready", return_value=True),
            patch.object(launcher.subprocess, "Popen", return_value=backend) as start,
        ):
            self.assertEqual(launcher.main(), 0)
        self.assertEqual(start.call_count, 1)
        self.assertIn("app.main:app", start.call_args.args[0])
        self.assertIn("--reload", start.call_args.args[0])
        backend.terminate.assert_not_called()

    def test_reload_can_be_disabled(self):
        backend = Mock()
        backend.wait.return_value = 0
        backend.poll.return_value = 0
        with (
            patch.object(sys, "argv", ["start_voice_backend.py", "--no-reload"]),
            patch.object(launcher, "speech_ready", return_value=True),
            patch.object(launcher.subprocess, "Popen", return_value=backend) as start,
        ):
            self.assertEqual(launcher.main(), 0)
        self.assertNotIn("--reload", start.call_args.args[0])

    def test_failed_speech_start_stops_owned_process_and_skips_backend(self):
        speech = Mock()
        speech.poll.return_value = None
        with (
            patch.object(sys, "argv", ["start_voice_backend.py", "--speech-start-timeout", "0"]),
            patch.object(launcher.settings, "KOKORO_BASE_URL", "http://127.0.0.1:8880/v1"),
            patch.object(launcher, "speech_ready", return_value=False),
            patch.object(launcher, "start_command", return_value=["speech"]),
            patch.object(launcher.subprocess, "Popen", return_value=speech) as start,
            patch.object(sys, "stderr", io.StringIO()),
        ):
            self.assertEqual(launcher.main(), 1)
        self.assertEqual(start.call_count, 1)
        speech.terminate.assert_called_once()
        speech.wait.assert_called_once_with(timeout=10)

    def test_shutdown_kills_only_when_termination_times_out(self):
        process = Mock()
        process.poll.return_value = None
        process.wait.side_effect = [subprocess.TimeoutExpired("speech", 10), 0]
        launcher.stop_owned(process)
        process.terminate.assert_called_once()
        process.kill.assert_called_once()

    def test_native_environment_selects_mps_on_apple_silicon(self):
        with (
            patch.object(kokoro_service.platform, "system", return_value="Darwin"),
            patch.object(kokoro_service.platform, "machine", return_value="arm64"),
        ):
            env = kokoro_service.service_environment()
        self.assertEqual(env["DEVICE_TYPE"], "mps")
        self.assertEqual(env["USE_GPU"], "true")
        self.assertEqual(env["DEFAULT_VOICE"], "af_heart")
        self.assertTrue(env["HF_HOME"].startswith(str(kokoro_service.RUNTIME_DIR)))


if __name__ == "__main__":
    unittest.main()
