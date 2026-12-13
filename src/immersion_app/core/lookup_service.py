"""Lookup mode domain logic: find a typed word's context in a source and build a card.

Pure Python (no Qt). Blocking calls (``load_source``, ``lookup``) are meant to be
run on a worker thread by the GUI controller or called directly by the CLI.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
import re
from typing import Callable, Iterable

from immersion_app.core.auto_mining import (
    MiningCandidate,
    adjust_context_window,
    context_window_bounds,
    find_candidates,
    normalize_for_match,
    render_context_neighbor_words,
    render_context_window,
)
from immersion_app.core.automine_queue import is_url
from immersion_app.core.word_suggestions import VocabularyEntry, build_vocabulary, suggest_words
from immersion_app.media.source_context import load_source_contexts

Bounds = tuple[int, int]


@dataclass(frozen=True)
class SourceInfo:
    """A loaded source document."""

    path: str
    label: str
    source_type: str  # pdf | epub | srt | url
    context_count: int


@dataclass(frozen=True)
class LookupResult:
    """Everything the UI needs after the user submits a word."""

    word: str
    candidates: tuple[MiningCandidate, ...]
    translation: str
    duplicate: bool
    start: int = 0  # candidate to show first: the one nearest where the reader last was
    suggestions: tuple[str, ...] = ()  # near spellings in the source when nothing matched

    @property
    def has_match(self) -> bool:
        return bool(self.candidates)


@dataclass
class LookupCard:
    """The payload for one card, ready for AnkiService."""

    word: str
    sentence: str
    translation: str
    source_name: str
    source_type: str
    location: str
    tags: list[str] = field(default_factory=list)


def source_type_for(path: str) -> str:
    """Return ``url``/``pdf``/``epub``/``srt`` (or ``""``) for a source path."""
    text = str(path).strip()
    if is_url(text):
        return "url"
    suffix = Path(text).suffix.lower().lstrip(".")
    return suffix if suffix in {"pdf", "epub", "srt"} else ""


def source_label_for(path: str) -> str:
    text = str(path).strip()
    if is_url(text):
        return text
    return Path(text).name or text


def source_tag(label: str) -> str:
    """An Anki-safe ``source:<name>`` tag (tags cannot contain spaces)."""
    cleaned = re.sub(r"\s+", "_", label.strip())
    return f"source:{cleaned}" if cleaned else ""


def normalize_word(word: str) -> str:
    """Case-, accent- and whitespace-insensitive form used for duplicate checks."""
    return " ".join(normalize_for_match(word).split())


class LookupService:
    """Loads one source at a time and answers word lookups against it."""

    def __init__(
        self,
        translate: Callable[[str], str],
        known_words: Callable[[], Iterable[str]] | None = None,
        *,
        context_loader: Callable[[str], list] = load_source_contexts,
    ):
        self._translate = translate
        self._known_words = known_words or (lambda: ())
        self._context_loader = context_loader
        self._contexts: list = []
        self._vocabulary: dict[str, VocabularyEntry] | None = None  # built on first typo check
        self._anchor: int | None = None  # context index the reader was last at
        self.source: SourceInfo | None = None

    # ---- source -----------------------------------------------------------
    def load_source(self, path: str) -> SourceInfo:
        """Load and index *path*. Raises FileNotFoundError/ValueError/RuntimeError."""
        path = str(path).strip().strip('"')
        if not path:
            raise ValueError("Enter or browse to a source file first.")
        contexts = self._context_loader(path)
        if not contexts:
            raise ValueError("No readable text found in that source.")
        self._contexts = list(contexts)
        self._vocabulary = None
        self._anchor = None
        self.source = SourceInfo(
            path=path,
            label=source_label_for(path),
            source_type=source_type_for(path),
            context_count=len(self._contexts),
        )
        return self.source

    def clear_source(self) -> None:
        self._contexts = []
        self._vocabulary = None
        self._anchor = None
        self.source = None

    # ---- reading position ---------------------------------------------------
    @property
    def anchor(self) -> int | None:
        return self._anchor

    def note_position(self, context_index: int | None) -> None:
        """Remember where the reader is (e.g. the match a card was made from).

        The next ``find`` starts from the match nearest this context instead of the
        first one in the source.
        """
        if context_index is not None and 0 <= context_index < len(self._contexts):
            self._anchor = context_index

    def _nearest(self, candidates: tuple[MiningCandidate, ...]) -> int:
        """Index of the candidate closest to the anchor; ties go to the one ahead."""
        anchor = self._anchor
        if anchor is None or not candidates:
            return 0

        def key(item: tuple[int, MiningCandidate]):
            index = item[1].context_index
            if index is None:
                return (len(self._contexts) + 1, 1, item[0])
            return (abs(index - anchor), 0 if index >= anchor else 1, item[0])

        return min(enumerate(candidates), key=key)[0]

    def suggestions(self, word: str) -> list[str]:
        """Source words one or two typos away from *word* (nearest the reader first)."""
        if not self._contexts:
            return []
        if self._vocabulary is None:
            self._vocabulary = build_vocabulary(self._contexts)
        return suggest_words(word, self._vocabulary, anchor=self._anchor)

    @property
    def has_source(self) -> bool:
        return self.source is not None

    # ---- lookup -----------------------------------------------------------
    def find(self, word: str) -> LookupResult:
        """Find *word*'s occurrences without translating (``translation`` is ``""``).

        Matching ignores case and accents, so ``cancion`` finds ``canción``. When the
        source has a match, ``result.word`` is the source's spelling (with its
        accents), and that is what is checked for duplicates and should be translated.

        Candidates stay in source order; ``result.start`` is the one nearest the last
        ``note_position``. With no match, ``result.suggestions`` lists likely typos.
        """
        word = " ".join(word.split())
        if not word:
            return LookupResult("", (), "", False)
        candidates = tuple(find_candidates(word, self._contexts)) if self._contexts else ()
        start = self._nearest(candidates)
        spelled = " ".join(candidates[start].matched_text.split()) if candidates else word
        suggestions = () if candidates else tuple(self.suggestions(word))
        return LookupResult(spelled, candidates, "", self.is_duplicate(spelled), start, suggestions)

    def translate_word(self, word: str) -> str:
        """Translate a word (normally ``find(...).word``) for the card back."""
        return self._translate(word)

    def lookup(self, word: str) -> LookupResult:
        """``find`` plus the word's translation, in one blocking call."""
        result = self.find(word)
        if not result.word:
            return result
        return replace(result, translation=self.translate_word(result.word))

    def translate_context(self, candidate: MiningCandidate, bounds: Bounds | None = None) -> str:
        """Translate the context window shown on the card front (reference only, never stored)."""
        sentence = render_context_window(candidate, bounds or context_window_bounds(candidate))
        return self._translate(sentence).strip()

    # ---- browsing the source sentence by sentence ---------------------------
    @property
    def context_count(self) -> int:
        return len(self._contexts)

    def context_at(self, index: int):
        """The loaded context (``.text``, ``.source_name``, ``.location``) at *index*."""
        return self._contexts[index]

    def translate_text(self, text: str) -> str:
        """Translate arbitrary source text (reference only, never stored)."""
        return self._translate(text).strip()

    # ---- whole page (PDF / EPUB) --------------------------------------------
    def page_range(self, context_index: int | None) -> range | None:
        """Indices of the contexts on the same page as *context_index*.

        Only paged sources (PDF, EPUB) have pages; for others, or a bad index, ``None``.
        """
        if (
            self.source is None
            or self.source.source_type not in {"pdf", "epub"}
            or context_index is None
            or not 0 <= context_index < len(self._contexts)
        ):
            return None
        location = self._contexts[context_index].location
        start = end = context_index
        while start > 0 and self._contexts[start - 1].location == location:
            start -= 1
        while end + 1 < len(self._contexts) and self._contexts[end + 1].location == location:
            end += 1
        return range(start, end + 1)

    def is_duplicate(self, word: str) -> bool:
        target = normalize_word(word)
        return bool(target) and target in {normalize_word(known) for known in self._known_words()}

    # ---- context window ---------------------------------------------------
    @staticmethod
    def initial_bounds(candidate: MiningCandidate) -> Bounds:
        return context_window_bounds(candidate)

    @staticmethod
    def adjust(candidate: MiningCandidate, bounds: Bounds, direction: str) -> Bounds:
        return adjust_context_window(candidate, bounds, direction)

    @staticmethod
    def render(candidate: MiningCandidate, bounds: Bounds) -> str:
        return render_context_window(candidate, bounds)

    @staticmethod
    def front_parts(candidate: MiningCandidate, bounds: Bounds) -> dict[str, str]:
        """The card front in pieces for display: dim ``before``/``after`` neighbour words
        and the context window split around the ``match`` (``pre`` + ``match`` + ``post``).

        If the match can't be found in the window, it is all in ``pre`` and ``match`` is ``""``.
        """
        before, after = render_context_neighbor_words(candidate, bounds)
        context = render_context_window(candidate, bounds)
        matched = candidate.matched_text
        index = context.find(matched)
        if index < 0:
            return {"before": before, "pre": context, "match": "", "post": "", "after": after}
        return {
            "before": before,
            "pre": context[:index],
            "match": matched,
            "post": context[index + len(matched):],
            "after": after,
        }

    # ---- card -------------------------------------------------------------
    def build_card(
        self,
        word: str,
        translation: str,
        *,
        candidate: MiningCandidate | None = None,
        bounds: Bounds | None = None,
        sentence_override: str = "",
    ) -> LookupCard:
        """Build the card payload.

        The front is, in order of preference: the user's sentence override, the
        selected context window, or the bare word (existing no-context fallback).
        The word placed on the card is the text actually matched in the source.
        """
        card_word = candidate.matched_text if candidate is not None else word
        sentence = sentence_override.strip()
        if not sentence and candidate is not None:
            sentence = render_context_window(candidate, bounds or context_window_bounds(candidate))
        if not sentence:
            sentence = card_word
        label = self.source.label if self.source else ""
        tag = source_tag(label)
        return LookupCard(
            word=card_word,
            sentence=sentence,
            translation=translation.strip(),
            source_name=candidate.source_name if candidate is not None else label,
            source_type=self.source.source_type if self.source else "",
            location=candidate.location if candidate is not None else "",
            tags=[tag] if tag else [],
        )
