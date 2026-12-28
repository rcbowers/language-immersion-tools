"""What the user knows, for each language: their choices, marks and cards. Single source of truth."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QObject, Signal

from immersion_app.core.known_words import CardWords, KnownChoices, WordState, word_state
from immersion_app.core.language_profiles import get_profile
from immersion_app.core.user_data import save_user_data
from immersion_app.core.word_count_job import CountRequest, load_cards
from immersion_app.core.word_marks import WordMarks


class KnownWordsState(QObject):
    changed = Signal(str)  # language

    def __init__(self, user_data: dict, marks: WordMarks | None = None, parent: QObject | None = None):
        super().__init__(parent)
        self.user_data = user_data
        self.marks = marks or WordMarks(parent=self)
        self.marks.changed.connect(self.changed)
        self._cards: dict[str, CardWords | None] = {}

    # ---- choices ---------------------------------------------------------
    @property
    def _saved(self) -> dict:
        if not isinstance(self.user_data.get("known_words"), dict):
            self.user_data["known_words"] = {}
        return self.user_data["known_words"]

    def choices(self, language: str) -> KnownChoices:
        return KnownChoices.from_dict(self._saved.get(language))

    def set_choices(self, language: str, choices: KnownChoices) -> bool:
        """True when other cards have to be read for them."""
        before = self.request(language).cards_key
        if choices == self.choices(language):
            return False
        self._saved[language] = choices.to_dict()
        save_user_data(self.user_data)
        other_cards = self.request(language).cards_key != before
        if other_cards:
            self._cards.pop(language, None)
        self.changed.emit(language)
        return other_cards

    # ---- cards -----------------------------------------------------------
    def request(self, language: str, source: str = "") -> CountRequest:
        choices, profile = self.choices(language), get_profile(self.user_data, language)
        decks = choices.decks or (profile.deck_name,)
        others = {get_profile(self.user_data, code).deck_name for code in self.user_data.get("anki_by_language") or {}
                  if code != language}
        return CountRequest(language, source, decks, tuple(sorted(others - set(decks))),
                            choices.sentence_field or profile.sentence_field, profile.connect_url)

    def cards(self, language: str) -> CardWords | None:
        """As last read from Anki, or None."""
        if language not in self._cards:
            self._cards[language] = load_cards(self.request(language))
        return self._cards[language]

    def reload_cards(self, language: str) -> None:
        """Newer ones were read, or the deck has changed."""
        self._cards.pop(language, None)
        self.changed.emit(language)

    def cards_age(self, language: str) -> float:
        """Seconds since the cards were read; infinite if they never were."""
        cards = self.cards(language)
        try:
            return (datetime.now() - datetime.fromisoformat(cards.fetched_at)).total_seconds()
        except (AttributeError, ValueError):
            return float("inf")

    # ---- words -----------------------------------------------------------
    def judge(self, language: str):
        """A function (base form, rank) -> ``WordState``, for many words at once."""
        choices, cards, marks = self.choices(language), self.cards(language) or CardWords(), self.marks.of(language)
        return lambda base, rank: word_state(base, rank, choices, cards, marks)

    def is_empty(self, language: str) -> bool:
        """No cards, marks or common words yet: "0% known" would only say that."""
        return not (self.cards(language) or self.marks.of(language) or self.choices(language).common_limit)

    def mark(self, language: str, words, state: WordState | None) -> int:
        return self.marks.mark(language, words, state)
