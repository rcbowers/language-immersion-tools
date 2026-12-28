"""Which words count as known: from cards, from how common they are, and marked by hand. Pure Python."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass, field, fields
from enum import Enum


class WordState(str, Enum):
    NEW = "new"
    LEARNING = "learning"  # on a card that doesn't count yet
    KNOWN = "known"
    IGNORED = "ignored"  # left out everywhere: names, words of another language


COMMON_LIMITS = (0, 500, 1000, 1500, 2000, 3000, 5000)  # 0: none
LARGEST_LIMIT = 60_000


class CardLevel(int, Enum):
    """How far a card is. A choice of level means "at least this far"."""

    ANY = 0
    REVIEWED = 1
    MATURE = 2


@dataclass(frozen=True)
class KnownChoices:
    """What the user counts as known, for one language."""

    card_words: bool = True
    sentence_words: bool = True
    common_limit: int = 0  # the most used words of the language, up to this rank
    cards: CardLevel = CardLevel.REVIEWED
    decks: tuple[str, ...] = ()  # empty: the deck cards are added to
    sentence_field: str = ""  # empty: the field the app writes sentences to

    @classmethod
    def from_dict(cls, data) -> "KnownChoices":
        """Whatever a settings file holds; anything unusable becomes the default."""
        data, default = data if isinstance(data, dict) else {}, cls()
        try:
            limit = max(0, min(LARGEST_LIMIT, int(data.get("common_limit", 0))))
        except (TypeError, ValueError):
            limit = 0
        try:
            level = CardLevel(data.get("cards", default.cards))
        except ValueError:
            level = default.cards
        decks = data.get("decks")
        name = data.get("sentence_field")
        return cls(
            card_words=bool(data.get("card_words", True)), sentence_words=bool(data.get("sentence_words", True)),
            common_limit=limit, cards=level,
            decks=tuple(deck for deck in decks if isinstance(deck, str) and deck) if isinstance(decks, (list, tuple)) else (),
            sentence_field=name if isinstance(name, str) else "",
        )

    def to_dict(self) -> dict:
        return {**asdict(self), "cards": int(self.cards), "decks": list(self.decks)}


@dataclass
class CardWords:
    """Base forms on the user's cards, with the furthest level among the cards they are on."""

    targets: dict[str, int] = field(default_factory=dict)
    sentences: dict[str, int] = field(default_factory=dict)
    notes: int = 0
    fetched_at: str = ""  # ISO time

    @classmethod
    def from_dict(cls, data: dict) -> "CardWords":
        return cls(**{item.name: data[item.name] for item in fields(cls) if item.name in data})

    def to_dict(self) -> dict:
        return asdict(self)


def word_state(base: str, rank: int | None, choices: KnownChoices, cards: CardWords, marks: dict[str, str]) -> WordState:
    """A mark made by hand always wins."""
    if mark := marks.get(base):
        return WordState(mark)
    if rank is not None and rank <= choices.common_limit:
        return WordState.KNOWN
    target, sentence = cards.targets.get(base), cards.sentences.get(base) if choices.sentence_words else None
    levels = [level for level in (target if choices.card_words else None, sentence) if level is not None]
    if levels and max(levels) >= choices.cards:
        return WordState.KNOWN
    return WordState.LEARNING if target is not None or sentence is not None else WordState.NEW


# How common the words of a text are: up to each rank, and rarer.
BANDS = (1_000, 2_000, 5_000, 10_000, 20_000)


def band_of(rank: int | None) -> int:
    return next((index for index, limit in enumerate(BANDS) if rank is not None and rank <= limit), len(BANDS))


def band_name(index: int) -> str:
    if index == 0:
        return f"Top {BANDS[0]:,}"
    if index == len(BANDS):
        return f"Rarer than {BANDS[-1]:,}"
    return f"{BANDS[index - 1]:,}–{BANDS[index]:,}"


@dataclass(frozen=True)
class Summary:
    """How many of a text's different words are known. Ignored words and names aren't counted."""

    total: int
    known: int
    bands: tuple[dict[WordState, int], ...]

    @property
    def percent(self) -> int:
        """Rounded down, so 100 means every word."""
        return self.known * 100 // self.total if self.total else 0


def summarise(states: Iterable[tuple[int | None, WordState]]) -> Summary:
    """``states``: the rank and state of each different word."""
    counted = (WordState.KNOWN, WordState.LEARNING, WordState.NEW)
    bands = tuple({state: 0 for state in counted} for _ in range(len(BANDS) + 1))
    for rank, state in states:
        if state != WordState.IGNORED:
            bands[band_of(rank)][state] += 1
    return Summary(sum(sum(band.values()) for band in bands), sum(band[WordState.KNOWN] for band in bands), bands)
