"""Original sentences of a spaced copy, so a card made from one step gets the whole sentence.

The reader sees every step (and every part of a sentence cut by a page break) as a separate
block, so the copy carries its sentences in a marker file.
"""

from __future__ import annotations

import json
import zipfile
from bisect import bisect_right
from pathlib import Path

MARKER_PATH = "META-INF/immersion-spaced.json"


def is_spaced_copy(path: str | Path) -> bool:
    try:
        with zipfile.ZipFile(path) as archive:
            return MARKER_PATH in archive.namelist()
    except (OSError, zipfile.BadZipFile):
        return False


def _letters(text: str) -> str:
    """Letters and digits only: unaffected by line breaks, hyphenation and spacing."""
    return "".join(char for char in text.casefold() if char.isalnum())


class SpacedTextIndex:
    def __init__(self, sentences: list[str]):
        self.sentences = [sentence for sentence in sentences if _letters(sentence)]
        self._starts: list[int] = []
        parts = []
        offset = 0
        for sentence in self.sentences:
            letters = _letters(sentence)
            self._starts.append(offset)
            parts.append(letters)
            offset += len(letters)
        self._text = "".join(parts)

    @classmethod
    def load(cls, path: str | Path) -> "SpacedTextIndex | None":
        """The index stored in ``path``, or None when it isn't a (readable) spaced copy."""
        try:
            with zipfile.ZipFile(path) as archive:
                return cls([str(sentence) for sentence in json.loads(archive.read(MARKER_PATH))["sentences"]])
        except (OSError, KeyError, TypeError, ValueError, zipfile.BadZipFile):
            return None

    def sentence_at(self, before: str, word: str, after: str) -> str:
        """The sentence containing ``word``, located by the page text around it ("" if not found)."""
        before, word, after = _letters(before), _letters(word), _letters(after)
        # Less context when a contents list, picture caption or mark interrupts the text.
        for size in (120, 60, 25, 0):
            left, right = before[-size:] if size else "", after[:size]
            for head, tail in ((left, right), (left, ""), ("", right)):
                needle = head + word + tail
                if len(needle) < 8:
                    continue
                found = self._text.find(needle)
                if found >= 0:
                    return self.sentences[bisect_right(self._starts, found + len(head)) - 1]
        return ""
