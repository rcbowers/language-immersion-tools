"""Words on a Japanese or Chinese page.

MuPDF splits words at spaces, so there it reports whole lines. Here each paragraph
is split by the tokenizer, and every word gets its place from the characters in it.
"""

from __future__ import annotations

from collections import Counter
import re
from typing import NamedTuple

from immersion_app.core.tokenizer import has_unspaced_script, tokenize

_SENTENCE = re.compile(r".+?(?:[。．！？!?…]+[」』）)”’》〉】]*|$)", re.DOTALL)
_KANA_ONLY = re.compile("[\u3040-\u30ff\\s]+")
_FURIGANA_SIZE = 0.65  # of the text it belongs to


class SplitWord(NamedTuple):
    """A word, or the part of it on one line. The first eight fields are those of a MuPDF word."""

    x0: float
    y0: float
    x1: float
    y1: float
    text: str
    block: int
    line: int
    number: int  # position in the paragraph
    token: int  # shared by the parts of a word that runs over a line end
    whole: str  # the complete word
    start: int  # offset in the paragraph


def same_token(a: tuple, b: tuple) -> bool:
    return isinstance(a, SplitWord) and isinstance(b, SplitWord) and (a.block, a.token) == (b.block, b.token)


def whole_text(word: tuple) -> str:
    return word.whole if isinstance(word, SplitWord) else word[4]


def _usual_size(spans: list[dict]) -> float:
    sizes = Counter()
    for span in spans:
        sizes[round(span["size"], 1)] += len(span["chars"])
    return sizes.most_common(1)[0][0] if sizes else 0.0


def _is_furigana(span: dict, text_size: float) -> bool:
    return (span["size"] <= _FURIGANA_SIZE * text_size
            and _KANA_ONLY.fullmatch("".join(char["c"] for char in span["chars"])) is not None)


def split_page(raw: dict, language: str) -> list[SplitWord]:
    """The words of a page given as MuPDF's ``rawdict``, in reading order; punctuation separately."""
    blocks = [block for block in raw["blocks"] if block.get("lines")]
    page_size = _usual_size([span for block in blocks for line in block["lines"] for span in line["spans"]])
    words: list[SplitWord] = []
    for block_number, block in enumerate(blocks):
        spans = [span for line in block["lines"] for span in line["spans"]]
        # In a PDF the readings are often a block of their own, so compare those with the page.
        all_kana = all(_KANA_ONLY.fullmatch(char["c"]) for span in spans for char in span["chars"])
        text_size = page_size if all_kana else _usual_size(spans)
        chars: list[tuple[str, tuple | None, int]] = []
        for line_number, line in enumerate(block["lines"]):
            line_chars = [
                (char["c"], char["bbox"], line_number)
                for span in line["spans"] if not (language == "ja" and _is_furigana(span, text_size))
                for char in span["chars"]
            ]
            if chars and line_chars and not has_unspaced_script(chars[-1][0] + line_chars[0][0]):
                chars.append((" ", None, line_number))
            chars += line_chars
        words += _split_block(chars, block_number, language)
    return words


def _split_block(chars: list[tuple[str, tuple | None, int]], block_number: int, language: str) -> list[SplitWord]:
    text = "".join(char for char, _bbox, _line in chars)
    spans: list[tuple[int, int]] = []
    for chunk in re.finditer(r"\S+", text):
        if not has_unspaced_script(chunk.group()):
            spans.append(chunk.span())
            continue
        position = chunk.start()
        for token in tokenize(chunk.group(), language):
            start, end = chunk.start() + token.start, chunk.start() + token.end
            if start > position:
                spans.append((position, start))  # punctuation
            spans.append((start, end))
            position = end
        if position < chunk.end():
            spans.append((position, chunk.end()))
    words: list[SplitWord] = []
    for token_number, (start, end) in enumerate(spans):
        while start < end:
            line = chars[start][2]
            stop = start
            while stop < end and chars[stop][2] == line:
                stop += 1
            boxes = [bbox for _char, bbox, _line in chars[start:stop]]
            words.append(SplitWord(
                min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes),
                text[start:stop], block_number, line, len(words), token_number, text[slice(*spans[token_number])], start,
            ))
            start = stop
    return words


def text_of(words: list[SplitWord]) -> str:
    """Neighbouring words as written, with a space only where the page has one."""
    parts: list[str] = []
    previous: SplitWord | None = None
    for word in words:
        if previous is not None and (word.block != previous.block or word.start > previous.start + len(previous.text)):
            parts.append(" ")
        parts.append(word.text)
        previous = word
    return "".join(parts)


def sentence_around(selected: list[SplitWord], paragraph: list[SplitWord]) -> tuple[str, int]:
    """The sentence(s) of ``paragraph`` with the selected words, and where in it the first one starts."""
    text = text_of(paragraph)
    first = next(i for i, word in enumerate(paragraph) if word.number == selected[0].number)
    start = len(text_of(paragraph[:first + 1])) - len(paragraph[first].text)
    end = start + len(text_of([word for word in selected if word.block == selected[0].block]))
    touched = [match for match in _SENTENCE.finditer(text) if match.start() < end and match.end() > start]
    begin, stop = touched[0].start(), touched[-1].end()
    begin += len(text[begin:stop]) - len(text[begin:stop].lstrip())
    return text[begin:stop].strip(), start - begin
