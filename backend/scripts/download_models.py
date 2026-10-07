"""Download the local model files used by the voice pipeline."""

from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app import settings

KOKORO_RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
KOKORO_FILES = ("kokoro-v1.0.onnx", "voices-v1.0.bin")


def _report(block_count: int, block_size: int, total_size: int) -> None:
    if total_size <= 0:
        return
    percent = min(100, block_count * block_size * 100 // total_size)
    print(f"\r  {percent:3d}%", end="", flush=True)


def _download(url: str, destination: Path) -> None:
    if destination.is_file() and destination.stat().st_size > 0:
        print(f"  {destination.name}: already present, skipping")
        return
    print(f"  {destination.name}: downloading")
    urllib.request.urlretrieve(url, destination, reporthook=_report)
    print()


def download_kokoro() -> None:
    print("Kokoro text-to-speech:")
    settings.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    for name in KOKORO_FILES:
        _download(f"{KOKORO_RELEASE}/{name}", settings.MODELS_DIR / name)


def download_whisper() -> None:
    print(f"Whisper speech-to-text (faster-whisper '{settings.WHISPER_MODEL}'):")
    if Path(settings.WHISPER_MODEL).exists():
        print("  local model path configured, skipping download")
        return
    try:
        from faster_whisper.utils import download_model
    except ImportError:
        print("  faster-whisper is not installed. Run `pip install -r requirements.txt` first.")
        return
    download_model(settings.WHISPER_MODEL)
    print("  done")


if __name__ == "__main__":
    download_kokoro()
    download_whisper()
