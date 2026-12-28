"""Which meaning of a word its sentence uses, judged by the sentence's translation. Pure Python."""

from __future__ import annotations

import re

_WORD = re.compile(r"\w+(?:['’]\w+)*")
_ENDS = ".,;:!?…-–—#\"“” "


def _words(text: str) -> list[str]:
    return [match.group().casefold() for match in _WORD.finditer(text)]


def _find(candidate: str, sentence: str) -> str:
    """The words of ``candidate`` as ``sentence`` writes them, or "" when they aren't there side by side."""
    wanted, places = _words(candidate), list(_WORD.finditer(sentence))
    if len(wanted) > 1 and wanted[0] in ("a", "an", "the", "to"):
        wanted = wanted[1:]
    for start in range(len(places) - len(wanted) + 1 if wanted else 0):
        if [place.group().casefold() for place in places[start:start + len(wanted)]] == wanted:
            return sentence[places[start].start():places[start + len(wanted) - 1].end()]
    return ""


def _tidy(text: str, original: str, candidates: list[str]) -> str:
    """Without the full stop and capital that a translator adds to a single word."""
    if original.strip()[-1:] not in _ENDS:
        text = text.strip(_ENDS) or text
    lowered = text[:1].lower() + text[1:]
    seen = {candidate.strip(_ENDS) for candidate in candidates}
    return lowered if original[:1].islower() and lowered in seen else text


def meaning_in_context(original: str, candidates: list[str], sentence: str) -> str:
    """The first of ``candidates`` (best first) that ``sentence``, a translation, uses; otherwise the first."""
    chosen = next((found for candidate in candidates if (found := _find(candidate, sentence))), candidates[0])
    return _tidy(chosen, original, candidates)
