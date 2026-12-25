"""Splitting text into sentences, and long sentences into shorter steps. Pure Python."""

from __future__ import annotations

import re

# Sentences longer than this are broken into steps at natural pauses.
STEP_SENTENCE_WORDS = 14
MIN_STEP_WORDS = 4
# Japanese and Chinese have no spaces between words, so characters are counted instead.
STEP_SENTENCE_CHARS = 40
MIN_STEP_CHARS = 8

_CLOSERS = "\"'»”’)\\]"
# A sentence runs to its closing punctuation; Latin punctuation also needs a space after it.
_SENTENCE = re.compile(rf""".+?(?:[。！？]+[」』）"”]*|[.!?…]+[{_CLOSERS}]*(?=\s|$)|$)""")
# Book text also has footnote numbers stuck to the full stop: "intacto.3 Por eso", "intacto.[3] Por eso".
_PROSE_SENTENCE = re.compile(
    rf""".+?(?:[。！？]+[」』）"”]*"""
    rf"""|(?<=[^\W\d])[.!?…]+[{_CLOSERS}]*\[?\d{{1,3}}\]?(?=\s+[^\w\s]*[^\W\d_a-zà-öø-ÿ])"""
    rf"""|[.!?…]+[{_CLOSERS}]*(?=\s|$)|$)"""
)
_NOT_AN_END = re.compile(
    r"(?:\b(?:sr|sra|sres|srta|dr|dra|ud|uds|mr|mrs|mme|prof|profa|núm|págs?|p\.\s?ej|cf|vs)\.|…|\.\.\.)$",
    re.IGNORECASE,
)
# Only in prose: too short or ambiguous to trust in a subtitle.
_PROSE_NOT_AN_END = re.compile(
    r"(?:\b(?:pp?|vol|cap|art|fig|ed|gral|lic|ing|st|ee)\.|^\W*\d{1,3}\.)$",
    re.IGNORECASE,
)
_INITIAL = re.compile(r"(?:^|[\s(«“\"])[^\W\d_a-zà-öø-ÿ]\.$")  # "J. R. Pérez"
_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")
# After a comma, semicolon, colon or closing dash; or before an opening dash.
_PAUSE = re.compile(rf"(?<=[,;:])[{_CLOSERS}]*\s+|(?<=\S[—–])\s+|\s+(?=[—–])")
_CJK_PAUSE = re.compile(r"(?<=[、；：，])")


def split_sentences(text: str, *, prose: bool = False) -> list[str]:
    """Sentences in ``text``. ``prose`` adds rules for well-punctuated book text.

    Subtitles are often all lowercase, so a lowercase start only means "same sentence" in prose.
    """
    sentences: list[str] = []
    carry = ""
    for match in (_PROSE_SENTENCE if prose else _SENTENCE).finditer(text):
        piece = carry + match.group()
        rest = text[match.end():match.end() + 40].lstrip()
        if rest and _carries_on(piece, rest, prose):
            carry = piece
            continue
        carry = ""
        if prose and sentences and not any(char.isalpha() for char in piece):
            sentences[-1] += f" {piece.strip()}" if piece.strip() else ""  # a note number: "… mentiras». [41]"
        elif piece.strip():
            sentences.append(piece.strip())
    if carry.strip():
        sentences.append(carry.strip())
    return sentences


def _carries_on(piece: str, rest: str, prose: bool) -> bool:
    # "Sr. García" and "es que… no sé" carry on; "Espera… No." does not.
    trailing = _NOT_AN_END.search(piece)
    if trailing and (trailing.group() not in ("…", "...") or rest[0].islower()):
        return True
    if not prose:
        return False
    # "—¿Vienes? —preguntó Ana" is one sentence, as is "etc. y otros".
    if rest.lstrip("—–-«“\"'( ")[:1].islower():
        return True
    return bool(_PROSE_NOT_AN_END.search(piece) or _INITIAL.search(piece))


def _is_unspaced(text: str) -> bool:
    return len(_CJK.findall(text)) * 3 > len(text)


def split_steps(sentence: str) -> list[str]:
    """A long sentence as pieces that each end at a natural pause; a short one unchanged."""
    if _is_unspaced(sentence):
        size, limit, minimum = len, STEP_SENTENCE_CHARS, MIN_STEP_CHARS
        pattern, joiner = _CJK_PAUSE, ""
    else:
        size, limit, minimum = (lambda part: len(part.split())), STEP_SENTENCE_WORDS, MIN_STEP_WORDS
        pattern, joiner = _PAUSE, " "
    if size(sentence) <= limit:
        return [sentence]
    steps: list[str] = []
    start = 0
    for end, following in [(m.start(), m.end()) for m in pattern.finditer(sentence)] + [(len(sentence),) * 2]:
        # Closing quotes matched with the pause stay with the text before it.
        gap = sentence[end:following]
        end += len(gap.rstrip())
        part = sentence[start:end].strip()
        start = following
        if not part:
            continue
        if steps and (size(steps[-1]) < minimum or (following == len(sentence) and size(part) < minimum)):
            steps[-1] += joiner + part
        else:
            steps.append(part)
    return steps
