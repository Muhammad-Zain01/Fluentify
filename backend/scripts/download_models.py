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
    part = destination.with_name(f"{destination.name}.part")
    print(f"  {destination.name}: downloading")
    try:
        urllib.request.urlretrieve(url, part, reporthook=_report)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    part.replace(destination)
    print()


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


def download_kokoro() -> None:
    print("Kokoro text-to-speech:")
    settings.KOKORO_DIR.mkdir(parents=True, exist_ok=True)
    for name in KOKORO_FILES:
        _download(f"{KOKORO_RELEASE}/{name}", settings.KOKORO_DIR / name)


if __name__ == "__main__":
    try:
        download_whisper()
        download_kokoro()
    except KeyboardInterrupt:
        print("\nInterrupted — re-run this script to continue.")
        sys.exit(1)
    except Exception as error:
        print(f"\nDownload failed: {error}")
        print("Re-run this script to continue; finished files are kept.")
        sys.exit(1)
