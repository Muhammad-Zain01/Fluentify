"""Recurring mistake groups and how one correction card becomes mistake memory.

A pattern is a stable group such as `subject_verb_agreement`. Every pattern
key is unique across categories, so a card only names the pattern and the
category follows from it. The same list drives the card JSON schema, input
validation and stored rows; adding a pattern needs no database migration.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from app.domain.evidence import quoted_from
from app.domain.performance import Category

PatternKey = Literal[
    "verb_tense",
    "subject_verb_agreement",
    "articles",
    "prepositions",
    "plurals_countability",
    "pronouns",
    "word_order",
    "question_formation",
    "verb_forms",
    "auxiliary_verbs",
    "conditionals",
    "sentence_structure",
    "other_grammar",
    "word_choice",
    "collocations",
    "confused_words",
    "phrasal_verbs",
    "register",
    "redundancy",
    "other_vocabulary",
    "incomplete_thought",
    "run_on",
    "repetition",
    "idea_connection",
    "other_fluency",
]
PATTERN_KEYS: tuple[str, ...] = PatternKey.__args__


@dataclass(frozen=True)
class Pattern:
    category: Category
    label: str


PATTERNS: dict[str, Pattern] = {
    "verb_tense": Pattern("grammar", "Verb tense"),
    "subject_verb_agreement": Pattern("grammar", "Subject–verb agreement"),
    "articles": Pattern("grammar", "Articles"),
    "prepositions": Pattern("grammar", "Prepositions"),
    "plurals_countability": Pattern("grammar", "Plurals and countable nouns"),
    "pronouns": Pattern("grammar", "Pronouns"),
    "word_order": Pattern("grammar", "Word order"),
    "question_formation": Pattern("grammar", "Question formation"),
    "verb_forms": Pattern("grammar", "Verb forms (-ing or to)"),
    "auxiliary_verbs": Pattern("grammar", "Auxiliary verbs"),
    "conditionals": Pattern("grammar", "Conditionals"),
    "sentence_structure": Pattern("grammar", "Sentence structure"),
    "other_grammar": Pattern("grammar", "Other grammar"),
    "word_choice": Pattern("vocabulary", "Word choice"),
    "collocations": Pattern("vocabulary", "Word combinations"),
    "confused_words": Pattern("vocabulary", "Easily confused words"),
    "phrasal_verbs": Pattern("vocabulary", "Phrasal verbs"),
    "register": Pattern("vocabulary", "Formal or informal tone"),
    "redundancy": Pattern("vocabulary", "Unnecessary words"),
    "other_vocabulary": Pattern("vocabulary", "Other vocabulary"),
    "incomplete_thought": Pattern("fluency", "Incomplete thoughts"),
    "run_on": Pattern("fluency", "Run-on sentences"),
    "repetition": Pattern("fluency", "Repetition"),
    "idea_connection": Pattern("fluency", "Connecting ideas"),
    "other_fluency": Pattern("fluency", "Other fluency"),
}
if set(PATTERNS) != set(PATTERN_KEYS):  # pragma: no cover - guards the two lists above
    raise RuntimeError("PATTERNS and PatternKey must list the same keys.")

# Each mistake group keeps only its latest examples; the count keeps growing.
MAX_RECENT_EXAMPLES = 5


@dataclass(frozen=True)
class MistakeObservation:
    """One corrected mistake in one learner message, ready to be counted."""

    pattern_key: str
    said: str
    better: str
    why: str | None = None

    @property
    def pattern(self) -> Pattern:
        return PATTERNS[self.pattern_key]

    def example(self, seen_at: str) -> dict[str, Any]:
        """The JSON stored in `recent_examples`; `seen_at` is an ISO-8601 timestamp."""
        example = {"said": self.said, "better": self.better, "seen_at": seen_at}
        if self.why:
            example["why"] = self.why
        return example


def observations_from_parts(parts: list[dict[str, Any]], learner_text: str) -> list[MistakeObservation]:
    """Mistakes to count from the correction cards in one validated tutor reply.

    Only items that name a pattern and quote the learner's message count. A
    pattern counts once per message, however many items repeat it.
    """
    observations: dict[str, MistakeObservation] = {}
    for part in parts:
        if part["type"] != "correction":
            continue
        for item in part["data"]["items"]:
            key = item.get("pattern")
            if key is None or key in observations or not quoted_from(item["original"], learner_text):
                continue
            observations[key] = MistakeObservation(
                key, item["original"], item["corrected"], item.get("reason")
            )
    return list(observations.values())
