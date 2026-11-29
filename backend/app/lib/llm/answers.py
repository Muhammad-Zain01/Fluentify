"""Messages and answer checks shared by the language model adapters."""

from __future__ import annotations

import json
from typing import Any

from app.contracts.llm import LlmJsonError

UNAVAILABLE = "The language model is unavailable. Please try again."
INCOMPLETE_REPLY = "The language model could not complete the reply. Please try again."


def json_answer(content: str | None, *, cut_off: bool, refused: bool) -> dict[str, Any]:
    """The answer's JSON object. A cut-off or refused answer is never accepted."""
    if cut_off:
        # It may still parse; never treat it as complete.
        raise LlmJsonError("The language model answer was cut off before it finished.")
    if refused or not content:
        raise LlmJsonError("The language model returned no structured content.")
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as error:
        raise LlmJsonError(f"The language model returned invalid JSON: {error}") from error
    if not isinstance(parsed, dict):
        raise LlmJsonError("The language model returned JSON that is not an object.")
    return parsed
