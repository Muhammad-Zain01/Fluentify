"""Live vocabulary suggestions: what a word's meaning text is, when a learner used a
word, and the suggestion state stored on a session and sent to the client."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError

from app.domain.vocabulary import ItemType

MAX_EXAMPLE_CHARS = 200
MAX_SCENARIO_CHARS = 300

# Common irregular forms of verbs that start phrasal verbs and collocations.
_IRREGULAR = {
    "be": ("am", "is", "are", "was", "were", "been", "being"),
    "break": ("broke", "broken"),
    "bring": ("brought",),
    "buy": ("bought",),
    "catch": ("caught",),
    "come": ("came",),
    "do": ("did", "done", "does", "doing"),
    "fall": ("fell", "fallen"),
    "feel": ("felt",),
    "find": ("found",),
    "fly": ("flew", "flown"),
    "get": ("got", "gotten", "getting"),
    "give": ("gave", "given"),
    "go": ("went", "gone", "goes"),
    "have": ("has", "had", "having"),
    "hold": ("held",),
    "keep": ("kept",),
    "leave": ("left",),
    "let": ("letting",),
    "lose": ("lost",),
    "make": ("made",),
    "meet": ("met",),
    "pay": ("paid",),
    "put": ("putting",),
    "run": ("ran", "running"),
    "say": ("said",),
    "see": ("saw", "seen"),
    "sell": ("sold",),
    "send": ("sent",),
    "set": ("setting",),
    "sit": ("sat", "sitting"),
    "speak": ("spoke", "spoken"),
    "spend": ("spent",),
    "stand": ("stood",),
    "take": ("took", "taken"),
    "tell": ("told",),
    "think": ("thought",),
    "throw": ("threw", "thrown"),
    "wake": ("woke", "woken"),
    "wear": ("wore", "worn"),
    "write": ("wrote", "written"),
}
# Dictionary placeholders that stand for any one word ("keep an eye on something").
_PLACEHOLDERS = {"someone", "something", "somebody", "sb", "sth", "one's", "someone's", "somebody's"}
# A phrasal verb may be split by a short object ("pick it up", "turn the music down").
_PHRASAL_GAP = 2
_WORD = re.compile(r"[a-z]+(?:'[a-z]+)*")
_VOWELS = "aeiou"


def embedding_text(item: Mapping[str, Any]) -> str:
    """The text whose meaning vector represents a vocabulary item."""
    kind = item.get("part_of_speech") or str(item.get("item_type") or "").replace("_", " ")
    lines = [f"{item['term']} ({kind}): {item['definition']}"]
    if item.get("example_sentence"):
        lines.append(f"Example: {item['example_sentence']}")
    synonyms = [synonym["term"] for synonym in item.get("synonyms") or [] if synonym.get("term")]
    if synonyms:
        lines.append(f"Similar: {', '.join(synonyms)}")
    if item.get("category"):
        lines.append(f"Topic: {str(item['category']).replace('_', ' ')}")
    return "\n".join(lines)


def _words(text: str) -> list[str]:
    return _WORD.findall(text.lower().replace("’", "'"))


def word_forms(word: str) -> set[str]:
    """The word with common inflections; extra forms are harmless because they must still be said."""
    forms = {word, f"{word}s", f"{word}es", f"{word}ed", f"{word}d", f"{word}ing"}
    if word.endswith("e"):
        forms.add(f"{word[:-1]}ing")
    if len(word) > 2 and word.endswith("y") and word[-2] not in _VOWELS:
        forms |= {f"{word[:-1]}ies", f"{word[:-1]}ied"}
    if len(word) > 2 and word[-1] not in _VOWELS + "wxy" and word[-2] in _VOWELS and word[-3] not in _VOWELS:
        forms |= {f"{word}{word[-1]}ed", f"{word}{word[-1]}ing"}
    return forms | set(_IRREGULAR.get(word, ()))


def _same(expected: str, said: str) -> bool:
    return expected in _PLACEHOLDERS or expected == said


def uses_term(text: str, term: str, item_type: str) -> bool:
    """Whether `text` contains `term`, allowing an inflected first word and split phrasal verbs."""
    if "..." in term or "…" in term:
        # Correlative constructions such as "not only ... but also" have a
        # variable clause between their two fixed pieces.
        pieces = re.split(r"\.{3}|…", term)
        normalized = " ".join(_words(text))
        pattern = r"\b" + r"\b.*?\b".join(re.escape(" ".join(_words(piece))) for piece in pieces) + r"\b"
        return re.search(pattern, normalized) is not None
    said, wanted = _words(text), _words(term)
    if not wanted:
        return False
    first, rest = word_forms(wanted[0]), wanted[1:]
    gaps = range(_PHRASAL_GAP + 1) if item_type == "phrasal_verb" and rest else range(1)
    for index, word in enumerate(said):
        if word not in first:
            continue
        for gap in gaps:
            start = index + 1 + gap
            window = said[start : start + len(rest)]
            if len(window) == len(rest) and all(map(_same, rest, window)):
                return True
    return False


def clean_example(value: object) -> str | None:
    text = " ".join(str(value or "").split())
    if not text:
        return None
    return text if len(text) <= MAX_EXAMPLE_CHARS else text[: MAX_EXAMPLE_CHARS - 1].rstrip() + "…"


def clean_scenario(value: object) -> str | None:
    text = " ".join(str(value or "").split()).rstrip(".")
    if not text:
        return None
    return text if len(text) <= MAX_SCENARIO_CHARS else text[: MAX_SCENARIO_CHARS - 1].rstrip() + "…"


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)]


class SuggestedWord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    term: Text
    item_type: ItemType
    part_of_speech: str | None = None
    definition: Text
    # A sentence the learner could say next with this word.
    example: str | None = None
    used: bool = False


class SuggestionState(BaseModel):
    """One session's current suggestions and every suggested word used in it."""

    model_config = ConfigDict(extra="forbid")

    # The conversation described for the search, for example "Planning a trip to Japan on a budget".
    scenario: str | None = None
    items: list[SuggestedWord] = []
    # Used words stay out of later searches in the same session.
    used_ids: list[UUID] = []

    @classmethod
    def stored(cls, raw: object) -> SuggestionState | None:
        """The state saved on a session; unreadable data counts as none."""
        if not isinstance(raw, dict):
            return None
        try:
            return cls.model_validate(raw)
        except ValidationError:
            return None

    def to_json(self) -> dict:
        return self.model_dump(mode="json")

    def client(self) -> dict:
        """What the session panel shows."""
        return self.model_dump(mode="json", exclude={"used_ids"})

    def mark_used(self, text: str) -> bool:
        """Tick the suggested words the learner said; True when anything changed."""
        changed = False
        for item in self.items:
            if not item.used and uses_term(text, item.term, item.item_type):
                item.used = True
                if item.id not in self.used_ids:
                    self.used_ids.append(item.id)
                changed = True
        return changed
