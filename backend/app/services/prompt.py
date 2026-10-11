"""Read the tutor prompt for every new model request."""

from app import settings


class PromptRepository:
    def __init__(self, path=None) -> None:
        self._path = path or (settings.BACKEND_DIR / "prompt.md")

    def load(self) -> str:
        try:
            prompt = self._path.read_text(encoding="utf-8").strip()
        except OSError as error:
            raise RuntimeError("Could not read backend/prompt.md. Add the tutor instructions there.") from error
        if not prompt:
            raise RuntimeError("The main prompt.md file is empty. Add the tutor instructions.")
        return prompt
