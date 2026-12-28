"""The words of the book or show whose page is open, with what the user knows of them."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from immersion_app.core.known_words import Summary, WordState, band_of, summarise
from immersion_app.core.known_words_state import KnownWordsState
from immersion_app.core.word_count_job import CountResult

NAMES, ALL = "names", "all"  # lists besides those of each state


@dataclass(frozen=True)
class BookWord:
    base: str
    form: str
    rank: int | None
    example: str
    state: WordState
    is_name: bool  # and not marked by hand, so it isn't counted


def percent_known(result: CountResult, judge, marks: dict[str, str]) -> int:
    return summarise((rank, judge(base, rank)) for base, _form, rank, _example, name in result.words
                     if not name or base in marks).percent


def words_of(result: CountResult, judge, marks: dict[str, str]) -> list[BookWord]:
    """Most common in the language first."""
    words = [BookWord(base, form, rank, example, judge(base, rank), name and base not in marks)
             for base, form, rank, example, name in result.words]
    return sorted(words, key=lambda word: (word.rank is None, word.rank or 0, word.base))


class BookWords(QObject):
    changed = Signal()

    def __init__(self, known: KnownWordsState, parent: QObject | None = None):
        super().__init__(parent)
        self.known = known
        self.source = self.title = self.language = ""
        self.result: CountResult | None = None
        self.words: list[BookWord] = []
        self.summary = summarise(())
        known.changed.connect(self._on_known_changed)

    def show(self, source: str, title: str, language: str, result: CountResult | None) -> None:
        self.source, self.title, self.language, self.result = source, title, language, result
        self._update()

    def _on_known_changed(self, language: str) -> None:
        if self.result is not None and language == self.language:
            self._update()

    def _update(self) -> None:
        self.words = words_of(
            self.result, self.known.judge(self.language), self.known.marks.of(self.language)) if self.result else []
        self.summary = summarise((word.rank, word.state) for word in self.words if not word.is_name)
        self.changed.emit()

    def listed(self, which: str = WordState.NEW.value, band: int | None = None, search: str = "") -> list[BookWord]:
        """``which``: a state, ``NAMES`` or ``ALL``. ``band``: only words this common (see ``known_words.BANDS``)."""
        search = search.strip().lower()
        return [word for word in self.words
                if (which == ALL or (word.is_name if which == NAMES else not word.is_name and word.state.value == which))
                and (band is None or (band_of(word.rank) == band and not word.is_name))
                and (not search or search in word.base or search in word.form.lower())]


def write_csv(path: str | Path, words: list[BookWord]) -> None:
    with open(path, "w", encoding="utf-8-sig", newline="") as file:  # the mark at the start makes Excel read it right
        writer = csv.writer(file)
        writer.writerow(("Word", "In the text", "Rank", "Status", "Example"))
        for word in words:
            writer.writerow((word.base, word.form, word.rank or "", "name" if word.is_name else word.state.value, word.example))
