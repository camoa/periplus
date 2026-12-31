"""How ``find`` compares a searched word with a text: as written, or word by word.

``QuotaManager``, ``quota_manager``, ``quota-manager`` and ``quota.manager`` are one name in four
spellings: split at each mark and at each capital that follows a small letter, they are the same
words. Nothing looser is compared, no likeness and no word form."""

from __future__ import annotations

import re
from functools import cached_property

__all__ = ["Word", "split"]

#: Between two humps of a camel case name: before a capital that follows a small letter or a
#: digit, and before the last capital of a run that a small letter follows, as in ``HTMLParser``.
_HUMP = re.compile(r"(?<=[^\W_A-Z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_WORDS = re.compile(r"[^\W_]+")
#: A text that is a name and no code: words with only these marks between them. Any other text,
#: as ``#cache`` or ``$this->x``, is looked for as written alone.
_NAME = re.compile(r"[\w.:/\\-]+")


def split(text: str) -> str:
    """The words of ``text``, case folded, each after one space."""
    return "".join(f" {word}" for word in _WORDS.findall(_HUMP.sub(" ", text))).casefold()


class Word:
    """One searched word. A text holds it when it holds the text as written, ignoring case, or,
    for a name of several words, when it holds those words in a row, the last one perhaps cut."""

    def __init__(self, text: str) -> None:
        self.raw = text.casefold()
        words = split(text) if _NAME.fullmatch(text) else ""
        #: The words in a row, or empty when the word is one word or no name.
        self._words = words if words.count(" ") > 1 else ""

    @cached_property
    def _each(self) -> tuple[str, ...]:
        return tuple(self._words.split())

    def _split(self, text: str) -> str | None:
        """``text`` in words, or ``None`` when it cannot hold this word's words."""
        if not self._words:
            return None
        folded = text.casefold()
        return split(text) if all(word in folded for word in self._each) else None

    def within(self, text: str) -> bool:
        """Whether ``text`` holds the word."""
        if self.raw in text.casefold():
            return True
        words = self._split(text)
        return words is not None and self._words in words

    def starts(self, name: str) -> bool:
        """Whether ``name`` starts with the word."""
        if name.casefold().startswith(self.raw):
            return True
        words = self._split(name)
        return words is not None and words.startswith(self._words)

    def same(self, name: str) -> bool:
        """Whether ``name`` is the word."""
        return name.casefold() == self.raw or bool(self._words) and self._split(name) == self._words
