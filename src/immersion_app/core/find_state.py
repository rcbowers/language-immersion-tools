"""State of the find-in-document bar (query, matches, current match)."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal


class FindState(QObject):
    changed = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._reset("")

    def _reset(self, query: str):
        self.query = query
        self.matches: list[tuple[int, tuple]] = []
        self.index = -1
        self.searching = bool(query)

    def start(self, query: str):
        self._reset(query)
        self.changed.emit()

    def clear(self):
        self.start("")

    def set_matches(self, matches: list, from_page: int = 0):
        """Store results and select the first match on or after ``from_page`` (wrapping)."""
        self.matches = list(matches)
        self.searching = False
        self.index = next((i for i, (page, _) in enumerate(self.matches) if page >= from_page), 0 if matches else -1)
        self.changed.emit()

    def step(self, delta: int):
        if not self.matches:
            return
        self.index = (self.index + delta) % len(self.matches)
        self.changed.emit()

    @property
    def current(self) -> tuple[int, tuple] | None:
        return self.matches[self.index] if 0 <= self.index < len(self.matches) else None

    def rects_on_page(self, page_index: int) -> list[tuple]:
        return [rect for page, rect in self.matches if page == page_index]
