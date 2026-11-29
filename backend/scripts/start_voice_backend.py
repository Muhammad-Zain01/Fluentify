"""Start the local speech dependency and backend together without opening the UI."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import urlopen

from kokoro_service import BACKEND_DIR, SERVICE_DIR, service_environment, start_command

sys.path.insert(0, str(BACKEND_DIR))
from app import settings


def speech_ready(base_url: str) -> bool:
    try:
        with urlopen(f"{base_url.rstrip('/')}/audio/voices", timeout=1) as response:
            payload = json.load(response)
        if not isinstance(payload, dict) or not isinstance(payload.get("voices"), list):
            return False
        return any(
            (voice if isinstance(voice, str) else voice.get("id") if isinstance(voice, dict) else None)
            == settings.KOKORO_VOICE
            for voice in payload["voices"]
        )
    except (URLError, TimeoutError, ValueError, OSError):
        return False


def stop_owned(process: subprocess.Popen | None) -> None:
    if process is not None and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--speech-start-timeout", type=float, default=180)
    parser.add_argument(
        "--reload",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Reload backend code during local development; use --no-reload to disable.",
    )
    args = parser.parse_args()
    speech, backend = None, None
    try:
        if not speech_ready(settings.KOKORO_BASE_URL) and not SERVICE_DIR.is_dir():
            print(
                "Voice startup: local Kokoro speech is not installed, so only the backend starts. "
                "Choose a cloud voice in Settings, or run `python scripts/kokoro_service.py setup`."
            )
        elif not speech_ready(settings.KOKORO_BASE_URL):
            url = urlsplit(settings.KOKORO_BASE_URL)
            if url.scheme != "http" or url.hostname not in ("localhost", "127.0.0.1"):
                raise RuntimeError(
                    "The configured speech service is unavailable; this launcher only starts a local HTTP service."
                )
            speech = subprocess.Popen(
                start_command(url.port or 80), cwd=SERVICE_DIR, env=service_environment()
            )
            deadline = time.monotonic() + args.speech_start_timeout
            while not speech_ready(settings.KOKORO_BASE_URL):
                if speech.poll() is not None:
                    raise RuntimeError("Kokoro exited during startup. Check the speech service output above.")
                if time.monotonic() >= deadline:
                    raise RuntimeError(
                        "Kokoro did not become ready in time. Check model setup and the configured voice."
                    )
                time.sleep(0.5)
        command = [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(args.port),
        ]
        if args.reload:
            command.extend(["--reload", "--reload-dir", str(BACKEND_DIR / "app")])
        backend = subprocess.Popen(command, cwd=BACKEND_DIR)
        return backend.wait()
    except (RuntimeError, OSError) as error:
        print(f"Voice startup: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    finally:
        stop_owned(backend)
        stop_owned(speech)


if __name__ == "__main__":
    raise SystemExit(main())
