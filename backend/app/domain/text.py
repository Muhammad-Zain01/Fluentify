"""Text rules shared by the domain models."""

import re
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, StringConstraints

_WORD = re.compile(r"[a-z]+(?:'[a-z]+)*")


def bounded_text(max_length: int) -> Any:
    """A required, trimmed string of at most `max_length` characters."""
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)]


def words(text: str) -> list[str]:
    """Lower-case words, keeping contractions together."""
    return _WORD.findall(text.lower().replace("’", "'"))


class FrozenModel(BaseModel):
    """An immutable value that rejects unknown fields."""

    model_config = ConfigDict(extra="forbid", frozen=True)
