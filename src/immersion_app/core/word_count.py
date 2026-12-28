"""The different words of a text: base form, how common, an example, and whether it is a name. Pure Python."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from immersion_app.core.sentence_splitter import split_sentences
from immersion_app.core.tokenizer import UNSPACED_LANGUAGES, tokenize
from immersion_app.core.word_forms import WordForms, normal

# English writes these with a capital anywhere, so a capital doesn't make them names.
_ENGLISH_CAPITALS = frozenset("""i i'm i've i'll i'd monday tuesday wednesday thursday friday saturday sunday january february
march april may june july august september october november december""".split())
EXAMPLE_LENGTH = 240
# Fewer different words than this say nothing about which language a text is in.
ENOUGH_TO_JUDGE = 60
RECOGNISED_SHARE = 0.4


@dataclass
class CountedWord:
    base: str
    form: str  # as first seen
    rank: int | None
    listed: bool
    example: str
    lower: bool = False  # seen without a capital, or in a place where a capital is normal only
    name: bool = False  # seen with a capital inside a sentence, or marked as a name by the splitter

    @property
    def is_name(self) -> bool:
        return self.name and not self.lower


Words = dict[str, CountedWord]


def count_words(paragraphs: Iterable[str], language: str, forms: WordForms) -> Words:
    words: Words = {}
    unspaced = language in UNSPACED_LANGUAGES
    for paragraph in paragraphs:
        for sentence in split_sentences(" ".join(paragraph.split()), prose=True):
            tokens = [part for token in tokenize(sentence, language) for part in forms.split(token)]
            capitals = sum(token.text[0].isupper() for token in tokens[1:])  # the first one always has one
            title = capitals > (len(tokens) - 1) * 0.6  # a heading or a shouted line
            for index, token in enumerate(tokens):
                if not any(character.isalpha() for character in token.text):
                    continue
                found = forms.look_up(token)
                if not found.base:
                    continue
                word = words.get(found.base)
                if word is None:
                    word = words[found.base] = CountedWord(
                        found.base, token.text, found.rank, found.listed, sentence[:EXAMPLE_LENGTH])
                if unspaced:
                    word.name, word.lower = word.name or token.is_name, word.lower or not token.is_name
                elif not token.text[0].isupper() or (language == "en" and normal(token.text) in _ENGLISH_CAPITALS):
                    word.lower = True
                elif index and not title and _continues(sentence, token.start):
                    word.name = True
    return words


def _continues(sentence: str, position: int) -> bool:
    """Whether the word at ``position`` follows another word directly: «Dijo: "Ven"» starts anew after the colon."""
    before = sentence[:position].rstrip()
    return bool(before) and (before[-1].isalnum() or before[-1] == ",")


def merge(total: Words, more: Words) -> Words:
    for base, word in more.items():
        known = total.get(base)
        if known is None:
            total[base] = word
        else:
            known.lower, known.name = known.lower or word.lower, known.name or word.name
    return total


def looks_like_another_language(words: Words) -> bool:
    considered = [word for word in words.values() if not word.is_name]
    return len(considered) >= ENOUGH_TO_JUDGE and \
        sum(word.rank is not None for word in considered) < len(considered) * RECOGNISED_SHARE
