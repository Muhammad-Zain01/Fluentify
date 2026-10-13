"""Read named prompts from backend/prompts/ for every new model request."""

from pathlib import Path

from app import settings

PROMPTS_DIR = settings.BACKEND_DIR / "prompts"


class PromptRepository:
    def __init__(self, name: str = "tutor", path: Path | None = None) -> None:
        self._path = path or (PROMPTS_DIR / f"{name}.md")

    def load(self) -> str:
        label = f"backend/prompts/{self._path.name}"
        try:
            prompt = self._path.read_text(encoding="utf-8").strip()
        except OSError as error:
            raise RuntimeError(f"Could not read {label}. Add the prompt instructions there.") from error
        if not prompt:
            raise RuntimeError(f"The prompt file {label} is empty. Add the prompt instructions.")
        return prompt
