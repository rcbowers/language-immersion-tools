"""Split a subtitle line into clickable words, keeping each word's offsets.

Spaced languages use a regex, Japanese uses MeCab (``fugashi`` + ``unidic-lite``)
and anything else written without spaces falls back to one token per character.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging
import re
import threading

logger = logging.getLogger(__name__)

UNSPACED_LANGUAGES = frozenset({"ja", "zh"})
_ELIDING_LANGUAGES = frozenset({"fr", "it"})

_WORD = re.compile(r"\w+(?:['’\-]\w+)*")
# French/Italian elision: l'école is two words (l' + école).
_ELIDED_WORD = re.compile(r"\w+['’](?=\w)|\w+(?:-\w+)*")
_CHARACTER = re.compile(r"\w")

_tagger = None
_tagger_lock = threading.Lock()


@dataclass(frozen=True)
class Token:
    start: int
    end: int
    text: str
    lemma: str = ""  # dictionary form, when the tokenizer knows it


def _japanese_tagger():
    global _tagger
    if _tagger is None:
        import fugashi

        _tagger = fugashi.Tagger()
    return _tagger


def _japanese(line: str) -> list[Token]:
    tokens: list[Token] = []
    position = 0
    with _tagger_lock:  # MeCab taggers are not thread-safe
        for word in _japanese_tagger()(line):
            surface = word.surface
            start = line.find(surface, position)
            if start < 0:
                continue
            position = start + len(surface)
            if not _CHARACTER.search(surface):
                continue  # punctuation
            lemma = getattr(word.feature, "orthBase", None) or ""
            tokens.append(Token(start, position, surface, lemma if lemma != "*" else ""))
    return tokens


def tokenize(line: str, language: str) -> tuple[Token, ...]:
    if language == "ja":
        try:
            return tuple(_japanese(line))
        except (ImportError, RuntimeError) as exc:
            logger.warning("Japanese tokenizer unavailable, splitting by character: %s", exc)
    if language in UNSPACED_LANGUAGES:
        pattern = _CHARACTER
    else:
        pattern = _ELIDED_WORD if language in _ELIDING_LANGUAGES else _WORD
    return tuple(Token(m.start(), m.end(), m.group()) for m in pattern.finditer(line))
