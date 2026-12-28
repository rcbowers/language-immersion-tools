"""The base form of a word and how common it is, from the lists made by ``tools/build_word_lists.py``."""

from __future__ import annotations

import gzip
import threading
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from immersion_app.core.tokenizer import Token, simplified

LIST_FOLDER = Path(__file__).resolve().parents[1] / "words"
LISTED = 60_000  # ranks go this far
_load_lock = threading.Lock()


@dataclass(frozen=True)
class WordForm:
    base: str  # what all forms of the word share: "hablar" for "hablaron"
    rank: int | None  # 1 is the most used word of the language; None: not among the first LISTED
    listed: bool  # whether the list knows this form at all


def normal(word: str) -> str:
    """As the lists write it: lower case, without the apostrophe of an elided "l'"."""
    return unicodedata.normalize("NFC", word).lower().replace("’", "'").strip("'")


class WordForms:
    """One language's list. It stays one block of bytes: a dictionary would take ten times the memory."""

    def __init__(self, language: str, compressed: bytes):
        self.language = language
        lines, previous = [], ""
        for line in gzip.decompress(compressed).decode("utf-8").splitlines():
            shared, rest, record = line.split("\t", 2)
            previous = previous[:int(shared)] + rest
            lines.append(f"{previous}\t{record}")
        self._data = ("\n" + "\n".join(lines) + "\n").encode("utf-8")

    def look_up(self, token: Token | str) -> WordForm:
        """``token`` may carry its own dictionary form (Japanese), which then decides."""
        text, lemma = (token, "") if isinstance(token, str) else (token.text, token.lemma)
        word = normal(lemma or text)
        if self.language == "zh":
            word = simplified(word)
        return self._find(word)

    def split(self, token: Token) -> list[Token]:
        """``token``, or its parts when only those are words: "veux-tu", "franco-alemán"."""
        pieces = token.text.split("-")
        if len(pieces) == 1 or not all(pieces) or self.look_up(token).listed or \
                not all(self.look_up(piece).listed for piece in pieces):
            return [token]
        parts, start = [], token.start
        for piece in pieces:
            parts.append(Token(start, start + len(piece), piece))
            start += len(piece) + 1
        return parts

    def _find(self, word: str) -> WordForm:
        data, key = self._data, word.encode("utf-8")
        low, high = 0, len(data) - 1  # both stand on line breaks
        while low < high:
            start = data.rfind(b"\n", low, (low + high) // 2 + 1)
            end = data.find(b"\n", start + 1)
            form, cut, ending, rank = data[start + 1:end].split(b"\t")
            if form == key:
                base = word[:len(word) - int(cut)] + ending.decode("utf-8")
                return WordForm(base, int(rank) if rank else None, True)
            if form < key:
                low = end
            else:
                high = start
        return WordForm(word, None, False)


@lru_cache(maxsize=2)
def _load(language: str) -> WordForms | None:
    path = LIST_FOLDER / f"{language}.txt.gz"
    return WordForms(language, path.read_bytes()) if path.is_file() else None


def word_forms(language: str) -> WordForms | None:
    """The list for ``language``, or None without one. The first call takes a second: not on the UI thread."""
    with _load_lock:
        return _load(language)
