"""Typo suggestions for Lookup Mode: source words within a small edit distance of a query.

Pure Python (no Qt). Matching is case- and accent-insensitive (the same folding as
``find_candidates``), and a swap of two neighbouring letters counts as one edit.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Iterable

from immersion_app.core.auto_mining import MiningContext, normalize_for_match

_WORD = re.compile(r"\w+")
SHORT_WORD_LENGTH = 4  # words this short only allow one edit; two would match almost anything
MAX_SUGGESTIONS = 5


@dataclass
class VocabularyEntry:
    spelling: str  # the first spelling seen in the source (keeps its accents)
    context_indices: list[int] = field(default_factory=list)


def build_vocabulary(contexts: Iterable[MiningContext]) -> dict[str, VocabularyEntry]:
    """Map each folded word in *contexts* to its spelling and the contexts it appears in."""
    vocabulary: dict[str, VocabularyEntry] = {}
    for index, context in enumerate(contexts):
        for token in _WORD.findall(context.text):
            if token.isdigit():
                continue
            key = normalize_for_match(token)
            entry = vocabulary.get(key)
            if entry is None:
                vocabulary[key] = VocabularyEntry(token, [index])
            elif entry.context_indices[-1] != index:
                entry.context_indices.append(index)
    return vocabulary


def max_edits_for(word: str) -> int:
    return 1 if len(word) <= SHORT_WORD_LENGTH else 2


def edit_distance(a: str, b: str, limit: int) -> int:
    """Optimal-string-alignment distance, or ``limit + 1`` once it must exceed *limit*."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    previous_previous: list[int] = []
    previous = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        current = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            value = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                value = min(value, previous_previous[j - 2] + 1)
            current[j] = value
        if min(current) > limit:
            return limit + 1
        previous_previous, previous = previous, current
    return previous[-1]


def suggest_words(
    query: str,
    vocabulary: dict[str, VocabularyEntry],
    *,
    anchor: int | None = None,
    limit: int = MAX_SUGGESTIONS,
) -> list[str]:
    """Source spellings one or two edits from *query*, closest first.

    Ties go to words seen nearest the *anchor* context (where the reader last was),
    then to more frequent words. Multi-word queries get no suggestions.
    """
    folded = normalize_for_match(query).strip()
    if not folded or not _WORD.fullmatch(folded):
        return []
    max_edits = max_edits_for(folded)
    scored = []
    for key, entry in vocabulary.items():
        if key == folded:
            continue
        distance = edit_distance(folded, key, max_edits)
        if distance > max_edits:
            continue
        nearness = min(abs(i - anchor) for i in entry.context_indices) if anchor is not None else 0
        scored.append((distance, nearness, -len(entry.context_indices), key, entry.spelling))
    scored.sort()
    return [spelling for *_, spelling in scored[:limit]]
