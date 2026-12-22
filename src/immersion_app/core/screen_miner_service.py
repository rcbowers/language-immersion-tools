"""Screen Miner domain logic: translating an OCR'd line and building its card. No Qt."""

from __future__ import annotations

import re

from immersion_app.core.mining_card import MiningCard
from immersion_app.core.tokenizer import UNSPACED_LANGUAGES, Token

Selection = tuple[int, int]  # first and last token index, inclusive

SOURCE_TYPE = "screen"
SOURCE_TAG = "source:screen"


ScreenCard = MiningCard


def join_lines(text: str, language: str) -> str:
    """The subtitle as one sentence: line breaks become spaces (nothing for Japanese/Chinese)."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return ("" if language in UNSPACED_LANGUAGES else " ").join(lines)


# A sentence runs to its closing punctuation; Latin punctuation also needs a space after it.
_SENTENCE = re.compile(r""".+?(?:[。！？]+[」』）"”]*|[.!?…]+["'»”’)\]]*(?=\s|$)|$)""")
_NOT_AN_END = re.compile(r"(?:\b(?:sr|sra|srta|dr|dra|ud|uds|mr|mrs|mme)\.|…|\.\.\.)$", re.IGNORECASE)


def split_sentences(text: str) -> list[str]:
    sentences: list[str] = []
    carry = ""
    for match in _SENTENCE.finditer(text):
        piece = carry + match.group()
        rest = text[match.end():].lstrip()
        trailing = _NOT_AN_END.search(piece)
        # "Sr. García" and "es que… no sé" carry on; "Espera… No." does not.
        if rest and trailing and (trailing.group() not in ("…", "...") or rest[0].islower()):
            carry = piece
            continue
        carry = ""
        if piece.strip():
            sentences.append(piece.strip())
    return sentences


def translation_blocks(line: str, language: str, *, split_lines: bool) -> list[list[str]]:
    """The sentences to translate one at a time (MarianMT drops sentences from longer input).

    Each block becomes one line of the translation. Pasted line breaks are kept
    (``split_lines``); a captured subtitle is usually one sentence wrapped over
    two lines, so only a leading dash (a new speaker) starts a new block there.
    """
    lines = [part.strip() for part in line.splitlines() if part.strip()]
    if not split_lines:
        groups: list[list[str]] = []
        for part in lines:
            if groups and not part.startswith(("-", "–", "—")):
                groups[-1].append(part)
            else:
                groups.append([part])
        lines = [join_lines("\n".join(group), language) for group in groups]
    return [split_sentences(part) for part in lines]


def selected_text(line: str, tokens: tuple[Token, ...], selection: Selection) -> str:
    first, last = selection
    return line[tokens[first].start:tokens[last].end]


def gloss_query(line: str, tokens: tuple[Token, ...], selection: Selection, language: str) -> str:
    """What to translate for a selection: a single conjugated Japanese word uses its dictionary form."""
    first, last = selection
    if first == last and tokens[first].lemma and language == "ja":
        return tokens[first].lemma
    return join_lines(selected_text(line, tokens, selection), language)


def build_card(
    line: str,
    tokens: tuple[Token, ...],
    selection: Selection | None,
    *,
    language: str,
    line_translation: str,
    gloss: str,
) -> ScreenCard:
    """With a selection the back is the word's translation, otherwise the whole line's."""
    sentence = join_lines(line, language)
    if selection is None:
        return ScreenCard("", sentence, line_translation.strip(), "Screen capture", SOURCE_TYPE, tags=[SOURCE_TAG])
    start = tokens[selection[0]].start
    word = join_lines(selected_text(line, tokens, selection), language)
    # Offset of the selection once lines are joined: the length of everything before it.
    before = join_lines(line[:start], language)
    offset = sentence.find(word, max(0, len(before)))
    span = (offset, offset + len(word)) if offset >= 0 else None
    return ScreenCard(word, sentence, gloss.strip(), "Screen capture", SOURCE_TYPE, tags=[SOURCE_TAG], word_span=span)

