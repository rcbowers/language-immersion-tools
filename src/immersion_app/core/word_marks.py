"""Words the user marked by hand as known, learning or ignored, per language."""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Iterable
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from immersion_app.core import data_backup
from immersion_app.core.known_words import WordState
from immersion_app.core.paths import STATE_DIR

logger = logging.getLogger(__name__)

WORD_MARKS_PATH = STATE_DIR / "word_marks.json"
MARKS = (WordState.KNOWN, WordState.LEARNING, WordState.IGNORED)


class WordMarks(QObject):
    changed = Signal(str)  # language

    def __init__(self, path: Path | None = None, parent: QObject | None = None):
        super().__init__(parent)
        self._path = path or WORD_MARKS_PATH
        self._marks: dict[str, dict[str, str]] = {}
        self._undo: tuple[str, dict[str, str | None]] | None = None
        self._load()

    def _load(self):
        if not self._path.exists():
            return
        try:
            loaded = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            loaded, _recovery = data_backup.recover(self._path)
        allowed = {state.value for state in MARKS}
        for language, marks in (loaded if isinstance(loaded, dict) else {}).items():
            if isinstance(marks, dict):
                self._marks[language] = {word: mark for word, mark in marks.items() if mark in allowed}

    def _save(self):
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_suffix(".tmp")
        temp.write_text(json.dumps(self._marks, ensure_ascii=False, sort_keys=True, indent=0), encoding="utf-8")
        data_backup.back_up(self._path, min_age=data_backup.BACKUP_INTERVAL)
        os.replace(temp, self._path)

    def of(self, language: str) -> dict[str, str]:
        """Base form -> state. Don't change it."""
        return self._marks.get(language, {})

    def mark(self, language: str, words: Iterable[str], state: WordState | None) -> int:
        """Mark base forms; ``None`` or ``NEW`` removes the mark. Returns how many changed."""
        return self.mark_all(language, dict.fromkeys(words, state))

    def mark_all(self, language: str, states: dict[str, WordState | None]) -> int:
        """Like :meth:`mark`, each word with its own state."""
        marks = self._marks.setdefault(language, {})
        values = {word: None if state in (None, WordState.NEW) else WordState(state).value for word, state in states.items()}
        values = {word: value for word, value in values.items() if marks.get(word) != value}
        if not values:
            return 0
        # First, so that whoever hears of the change can offer to undo it.
        self._undo = (language, {word: marks.get(word) for word in values})
        self._apply(language, values)
        return len(values)

    @property
    def can_undo(self) -> bool:
        return self._undo is not None

    def undo(self) -> bool:
        """Take back the last change."""
        if self._undo is None:
            return False
        (language, before), self._undo = self._undo, None
        self._apply(language, before)
        return True

    def _apply(self, language: str, values: dict[str, str | None]):
        marks = self._marks.setdefault(language, {})
        for word, value in values.items():
            if value is None:
                marks.pop(word, None)
            else:
                marks[word] = value
        try:
            self._save()
        except OSError as exc:
            logger.error("Could not save the word marks: %s", exc)
        self.changed.emit(language)
