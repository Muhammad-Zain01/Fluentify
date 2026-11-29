"""Provider API keys in one local file that only the current user can read.

Keys stay out of the database, so database dumps never contain them, and the
file's directory is ignored by Git.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from app.contracts.ai_settings import SecretStoreError
from app.lib.logger import app_logger

UNREADABLE = "Saved API keys could not be read. Check the key file's permissions and contents."


class FileSecretStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    def get(self, provider: str) -> str | None:
        return self._read().get(provider)

    def set(self, provider: str, key: str) -> None:
        self._write({**self._read(), provider: key})

    def delete(self, provider: str) -> None:
        keys = self._read()
        if keys.pop(provider, None) is not None:
            self._write(keys)

    def _read(self) -> dict[str, str]:
        try:
            raw = self._path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {}
        except OSError as error:
            app_logger.error("secrets.read.failed", exception=error)
            raise SecretStoreError(UNREADABLE) from None
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            # Never overwrite a damaged file: the keys in it may still be recoverable.
            app_logger.error("secrets.read.invalid")
            raise SecretStoreError(UNREADABLE) from None
        if not isinstance(data, dict):
            raise SecretStoreError(UNREADABLE)
        return {name: value for name, value in data.items() if isinstance(value, str) and value}

    def _write(self, keys: dict[str, str]) -> None:
        try:
            self._path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            # mkstemp creates the file readable by its owner only; the rename is atomic.
            handle, temporary = tempfile.mkstemp(dir=self._path.parent, prefix=".keys-")
            try:
                with os.fdopen(handle, "w", encoding="utf-8") as file:
                    json.dump(keys, file)
                os.replace(temporary, self._path)
            finally:
                Path(temporary).unlink(missing_ok=True)
        except OSError as error:
            app_logger.error("secrets.write.failed", exception=error)
            raise SecretStoreError("The API key could not be saved on this computer.") from None
