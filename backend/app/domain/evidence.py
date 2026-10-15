"""Prove that quoted learner words really come from the learner's message.

Transcripts vary in case, punctuation and apostrophes, so both sides are
normalized before an exact substring match. Nothing is fuzzy-matched: a quote
the learner did not say is rejected.
"""

from __future__ import annotations

import re


def normalize_quote(text: str) -> str:
    text = re.sub(r"[^\w\s']", " ", text.lower().replace("’", "'"))
    return " ".join(text.split())


def quoted_from(quote: str, source: str) -> bool:
    """True when `quote` appears in `source`, ignoring case, punctuation and spacing."""
    normalized = normalize_quote(quote)
    # Padding keeps matches on whole words: "go" is not quoted from "good".
    return bool(normalized) and f" {normalized} " in f" {normalize_quote(source)} "
