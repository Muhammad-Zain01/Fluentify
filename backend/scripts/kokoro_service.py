"""Install or run the pinned local Kokoro-FastAPI service in an isolated environment."""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
RUNTIME_DIR = BACKEND_DIR / ".runtime"
SERVICE_DIR = RUNTIME_DIR / "kokoro-fastapi"
SERVICE_PYTHON = SERVICE_DIR / ".venv" / "bin" / "python"
RELEASE = "v0.8.2"
SOURCE = "https://github.com/remsky/Kokoro-FastAPI.git"


def service_environment() -> dict[str, str]:
    env = dict(os.environ)
    env.update(
        {
            "UV_CACHE_DIR": str(RUNTIME_DIR / "uv-cache"),
            "HF_HOME": str(RUNTIME_DIR / "huggingface"),
            "PYTHONPATH": os.pathsep.join((str(SERVICE_DIR), str(SERVICE_DIR / "api"))),
            "MODEL_DIR": "src/models",
            "VOICES_DIR": "src/voices/v1_0",
            "WEB_PLAYER_PATH": str(SERVICE_DIR / "web"),
            "DEFAULT_VOICE": "af_heart",
            "PYTORCH_ENABLE_MPS_FALLBACK": "1",
            "API_LOG_LEVEL": "INFO",
        }
    )
    apple_silicon = platform.system() == "Darwin" and platform.machine() == "arm64"
    env["USE_GPU"] = "true" if apple_silicon else "false"
    env["DEVICE_TYPE"] = "mps" if apple_silicon else "cpu"
    return env


def setup() -> None:
    uv = shutil.which("uv")
    if uv is None:
        raise RuntimeError("Install uv first (on macOS: brew install uv), then rerun setup.")
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    if not SERVICE_DIR.exists():
        subprocess.run(
            ["git", "clone", "--depth", "1", "--branch", RELEASE, SOURCE, str(SERVICE_DIR)], check=True
        )
    revision = subprocess.check_output(
        ["git", "describe", "--tags", "--exact-match"], cwd=SERVICE_DIR, text=True
    ).strip()
    if revision != RELEASE:
        raise RuntimeError(
            f"Expected Kokoro-FastAPI {RELEASE}, found {revision}; use a separate checkout for another version."
        )
    # This app uses English voices only. Keep the upstream API/model code,
    # but avoid optional Japanese/Chinese/Korean dictionaries and build tools.
    project_file = SERVICE_DIR / "pyproject.toml"
    project = project_file.read_text()
    english_project = project.replace("misaki[en,ja,ko,zh]==0.9.4", "misaki[en]==0.9.4")
    if project != english_project:
        project_file.write_text(english_project)
    env = service_environment()
    env["HF_HUB_OFFLINE"] = "0"
    if not SERVICE_PYTHON.exists():
        subprocess.run(
            [uv, "venv", "--python", sys.executable, str(SERVICE_DIR / ".venv")], env=env, check=True
        )
    subprocess.run(
        [uv, "pip", "install", "--python", str(SERVICE_PYTHON), "-e", str(SERVICE_DIR), "torch==2.8.0"],
        env=env,
        check=True,
    )
    subprocess.run(
        [str(SERVICE_PYTHON), "docker/scripts/download_model.py", "--output", "api/src/models/v1_0"],
        cwd=SERVICE_DIR,
        env=env,
        check=True,
    )
    print("Kokoro setup complete. Run: .venv/bin/python scripts/start_voice_backend.py", flush=True)


def start_command(port: int = 8880) -> list[str]:
    if not SERVICE_PYTHON.exists():
        raise RuntimeError(
            "Local Kokoro-FastAPI is not installed. Run `.venv/bin/python scripts/kokoro_service.py setup` from backend first."
        )
    return [
        str(SERVICE_PYTHON),
        "-m",
        "uvicorn",
        "api.src.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("setup", "start"))
    parser.add_argument("--port", type=int, default=8880)
    args = parser.parse_args()
    try:
        if args.action == "setup":
            setup()
        else:
            subprocess.run(start_command(args.port), cwd=SERVICE_DIR, env=service_environment(), check=True)
    except (RuntimeError, OSError, subprocess.CalledProcessError) as error:
        print(f"Kokoro service: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
