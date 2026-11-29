"""Download the local Parakeet MLX speech-to-text model; re-running resumes a partial download."""

from __future__ import annotations

import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app import settings  # noqa: E402 -- direct CLI execution adds the backend package root

REPO_ID = "mlx-community/parakeet-tdt-0.6b-v2"
TARGET_DIR = settings.MODELS_DIR / "parakeet"
FILES = ["config.json", "model.safetensors", "tokenizer.model", "tokenizer.vocab", "vocab.txt"]
REQUIRED = ("config.json", "model.safetensors")
ATTEMPTS = 5


def _files_present() -> bool:
    return all((TARGET_DIR / name).is_file() for name in REQUIRED)


def download_parakeet() -> None:
    print(f"Parakeet speech-to-text ({REPO_ID}, about 2.5 GB):")
    print(f"  target: {TARGET_DIR}")
    if _files_present():
        print("  already present, skipping")
        return
    try:
        from huggingface_hub import snapshot_download
    except ImportError:
        print("  huggingface_hub is not installed. Run `pip install -r requirements.txt` first.")
        sys.exit(1)
    TARGET_DIR.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, ATTEMPTS + 1):
        try:
            # Partial files are kept, so every attempt (and every re-run) continues where it stopped.
            snapshot_download(REPO_ID, local_dir=str(TARGET_DIR), allow_patterns=FILES)
            break
        except KeyboardInterrupt:
            raise
        except Exception as error:
            if attempt == ATTEMPTS:
                raise
            wait = 5 * attempt
            print(f"\n  attempt {attempt} failed ({error}); resuming in {wait}s...")
            time.sleep(wait)
    if not _files_present():
        raise RuntimeError("download finished without config.json and model.safetensors")
    size = sum(path.stat().st_size for path in TARGET_DIR.iterdir() if path.is_file())
    print(f"  done ({size / 1e9:.2f} GB)")
    print("  Next: in the app, open Settings → Voice & speech and choose This computer.")


if __name__ == "__main__":
    try:
        download_parakeet()
    except KeyboardInterrupt:
        print("\nInterrupted — re-run this script to continue from where it stopped.")
        sys.exit(1)
    except Exception as error:
        print(f"\nDownload failed: {error}")
        print("Re-run this script to continue; the partial download is kept.")
        sys.exit(1)
