"""Read named prompts from backend/prompts/ for every new model request."""

import json
from pathlib import Path

from app import settings
from app.domain.learning_ui import card_json_schema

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


SCHEMA_PLACEHOLDER = "{{CARD_SCHEMA}}"


def visual_card_instructions() -> str:
    """The visual-card rules with the generated schema; never a hand-written copy."""
    prompt = PromptRepository("visual_cards").load()
    if SCHEMA_PLACEHOLDER not in prompt:
        raise RuntimeError(f"backend/prompts/visual_cards.md must contain {SCHEMA_PLACEHOLDER}.")
    return prompt.replace(SCHEMA_PLACEHOLDER, json.dumps(card_json_schema(), separators=(",", ":")))
