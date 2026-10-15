"""Download local Whisper files; Kokoro-FastAPI owns its own separate model cache."""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app import settings  # noqa: E402 -- direct CLI execution adds the backend package root


def _whisper_files_present() -> bool:
    required = ("config.json", "model.bin", "tokenizer.json")
    if not all((settings.WHISPER_DIR / name).is_file() for name in required):
        return False
    return any(settings.WHISPER_DIR.glob("vocabulary.*"))


def download_whisper() -> None:
    print(f"Whisper speech-to-text (faster-whisper '{settings.WHISPER_MODEL}'):")
    if Path(settings.WHISPER_MODEL).is_dir():
        print("  local model path configured, skipping download")
        return
    if _whisper_files_present():
        print("  already present, skipping")
        return
    try:
        from faster_whisper import utils as faster_whisper_utils
        from huggingface_hub import snapshot_download
    except ImportError:
        print("  faster-whisper is not installed. Run `pip install -r requirements.txt` first.")
        return
    model_map = getattr(faster_whisper_utils, "_MODELS", {})
    repo_id = model_map.get(settings.WHISPER_MODEL, settings.WHISPER_MODEL)
    settings.WHISPER_DIR.mkdir(parents=True, exist_ok=True)
    snapshot_download(
        repo_id,
        local_dir=str(settings.WHISPER_DIR),
        allow_patterns=[
            "config.json",
            "preprocessor_config.json",
            "model.bin",
            "tokenizer.json",
            "vocabulary.*",
        ],
    )
    print("  done")


if __name__ == "__main__":
    try:
        download_whisper()
    except KeyboardInterrupt:
        print("\nInterrupted — re-run this script to continue.")
        sys.exit(1)
    except Exception as error:
        print(f"\nDownload failed: {error}")
        print("Re-run this script to continue; finished files are kept.")
        sys.exit(1)
