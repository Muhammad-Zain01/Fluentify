"""Turn streamed LLM deltas into safe, ordered TTS phrase boundaries."""

from __future__ import annotations


class TextSegmenter:
    """Buffer partial tokens and emit complete phrases suitable for TTS."""

    _abbreviations = {"mr.", "mrs.", "ms.", "dr.", "prof.", "st.", "vs.", "e.g.", "i.e."}

    def __init__(self, *, max_chars: int = 360) -> None:
        self._buffer = ""
        self._max_chars = max_chars

    def feed(self, text: str) -> list[str]:
        self._buffer += text
        phrases: list[str] = []
        while True:
            end = self._find_boundary()
            if end is not None:
                phrase, self._buffer = self._buffer[:end], self._buffer[end:]
                if phrase.strip():
                    phrases.append(phrase)
                continue
            if len(self._buffer) > self._max_chars:
                split = self._buffer.rfind(" ", 0, self._max_chars)
                if split > 0:
                    phrase, self._buffer = self._buffer[: split + 1], self._buffer[split + 1 :]
                    if phrase.strip():
                        phrases.append(phrase)
                    continue
            break
        return phrases

    def _find_boundary(self) -> int | None:
        for index, char in enumerate(self._buffer):
            if char not in ".!?…":
                continue
            if char == "." and index > 0 and index + 1 < len(self._buffer):
                if self._buffer[index - 1].isdigit() and self._buffer[index + 1].isdigit():
                    continue
            end = index + 1
            while end < len(self._buffer) and self._buffer[end] in "\"')]”’":
                end += 1
            if end >= len(self._buffer) or not self._buffer[end].isspace():
                continue
            if char == ".":
                token = self._buffer[: index + 1].rsplit(None, 1)[-1].lower()
                if token in self._abbreviations:
                    continue
            while end < len(self._buffer) and self._buffer[end].isspace():
                end += 1
            return end
        return None

    def finish(self) -> str:
        phrase, self._buffer = self._buffer, ""
        return phrase if phrase.strip() else ""

    def flush_safe_prefix(self, *, minimum_chars: int = 64) -> str | None:
        """Return buffered text through the latest complete word, if useful."""
        if len(self._buffer) < minimum_chars:
            return None
        split = self._buffer.rfind(" ")
        if split < minimum_chars // 2:
            return None
        phrase, self._buffer = self._buffer[: split + 1], self._buffer[split + 1 :]
        return phrase
