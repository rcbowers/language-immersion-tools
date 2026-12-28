"""Split a subtitle line into clickable words, keeping each word's offsets.

Spaced languages use a regex, Japanese uses MeCab (``fugashi`` + ``unidic-lite``)
and Chinese uses ``rjieba``. Without those packages, one token per character.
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
_UNSPACED_SCRIPT = re.compile("[\u3005-\u3007\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0003ffff]")

_tagger = None
_to_simplified = None
_tagger_lock = threading.Lock()


@dataclass(frozen=True)
class Token:
    start: int
    end: int
    text: str
    lemma: str = ""  # dictionary form, when the tokenizer knows it
    is_name: bool = False  # a person, place or brand, when the tokenizer knows it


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
            if surface.isdecimal() and tokens and tokens[-1].end == start and tokens[-1].text.isdecimal():
                number = tokens.pop()  # MeCab reports every digit
                tokens.append(Token(number.start, position, number.text + surface))
                continue
            lemma = getattr(word.feature, "orthBase", None) or ""
            is_name = getattr(word.feature, "pos2", "") == "固有名詞"
            tokens.append(Token(start, position, surface, lemma if lemma != "*" else "", is_name))
    return tokens


def simplified(line: str) -> str:
    """``line`` in Simplified characters, one for one: the splitter knows few Traditional words."""
    global _to_simplified
    if _to_simplified is None:
        from opencc import OpenCC

        _to_simplified = OpenCC("t2s")
    converted = _to_simplified.convert(line)
    return converted if len(converted) == len(line) else line


def _chinese(line: str) -> list[Token]:
    import rjieba

    tokens: list[Token] = []
    position = 0
    with _tagger_lock:
        words = rjieba.cut(simplified(line))
    for word in words:
        start, position = position, position + len(word)
        if _CHARACTER.search(word):
            tokens.append(Token(start, position, line[start:position]))
    return tokens


def has_unspaced_script(text: str) -> bool:
    """Whether ``text`` has kana or Chinese characters."""
    return _UNSPACED_SCRIPT.search(text) is not None


def tokenize(line: str, language: str) -> tuple[Token, ...]:
    if language in UNSPACED_LANGUAGES:
        try:
            return tuple(_japanese(line) if language == "ja" else _chinese(line))
        except (ImportError, RuntimeError) as exc:
            logger.warning("Word splitter for %r unavailable, splitting by character: %s", language, exc)
    if language in UNSPACED_LANGUAGES:
        pattern = _CHARACTER
    else:
        pattern = _ELIDED_WORD if language in _ELIDING_LANGUAGES else _WORD
    return tuple(Token(m.start(), m.end(), m.group()) for m in pattern.finditer(line))
