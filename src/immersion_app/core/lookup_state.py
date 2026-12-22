"""Single source of truth for the Lookup mode screen."""

from __future__ import annotations

from enum import Enum, auto

from PySide6.QtCore import QObject, Signal

from immersion_app.core.auto_mining import MiningCandidate
from immersion_app.core.lookup_service import Bounds, LookupResult, SourceInfo


class LookupStatus(Enum):
    IDLE = auto()
    LOADING_SOURCE = auto()
    TRANSLATING = auto()
    READY = auto()
    ERROR = auto()


class LookupState(QObject):
    """Holds the current source, lookup result and chosen context window.

    Widgets read from here and never keep their own copy.
    """

    changed = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._status = LookupStatus.IDLE
        self._message = ""
        self._source: SourceInfo | None = None
        self._word = ""
        self._translation = ""
        self._duplicate = False
        self._candidates: tuple[MiningCandidate, ...] = ()
        self._selected = 0
        self._bounds: dict[int, Bounds] = {}
        self.has_result = False
        self.suggestions: tuple[str, ...] = ()
        self.reference = ""
        self.reference_pending = False
        self.reference_index: int | None = None

    # ---- read -------------------------------------------------------------
    @property
    def status(self) -> LookupStatus:
        return self._status

    @property
    def message(self) -> str:
        return self._message

    @property
    def source(self) -> SourceInfo | None:
        return self._source

    @property
    def word(self) -> str:
        return self._word

    @property
    def translation(self) -> str:
        return self._translation

    @property
    def duplicate(self) -> bool:
        return self._duplicate

    @property
    def candidates(self) -> tuple[MiningCandidate, ...]:
        return self._candidates

    @property
    def selected_index(self) -> int:
        return self._selected

    @property
    def has_word(self) -> bool:
        return bool(self._word)

    @property
    def selected_candidate(self) -> MiningCandidate | None:
        if not self._candidates:
            return None
        return self._candidates[self._selected]

    @property
    def selected_bounds(self) -> Bounds | None:
        return self._bounds.get(self._selected)

    # ---- write ------------------------------------------------------------
    def _set_status(self, status: LookupStatus, message: str = "") -> None:
        self._status = status
        self._message = message

    def begin_source_load(self) -> None:
        self._set_status(LookupStatus.LOADING_SOURCE, "Loading source…")
        self.changed.emit()

    def set_source(self, source: SourceInfo | None) -> None:
        self._source = source
        self._set_status(LookupStatus.IDLE, "")
        self.clear_lookup(emit=False)
        self.changed.emit()

    def set_error(self, message: str) -> None:
        self._set_status(LookupStatus.ERROR, message)
        self.changed.emit()

    def begin_lookup(self, word: str) -> None:
        self.clear_lookup(emit=False)
        self._word = word
        self._set_status(LookupStatus.TRANSLATING, "Translating…")
        self.changed.emit()

    def set_result(self, result: LookupResult, bounds_for, *, pending=False) -> None:
        """Apply a finished lookup. *bounds_for(candidate)* gives the initial window."""
        self.has_result = True
        self._word = result.word
        self._translation = result.translation
        self._duplicate = result.duplicate
        self._candidates = result.candidates
        self._selected = result.start
        self.suggestions = result.suggestions
        self._bounds = {index: bounds_for(candidate) for index, candidate in enumerate(result.candidates)}
        self._set_status(LookupStatus.TRANSLATING if pending else LookupStatus.READY, "Translating…" if pending else "")
        self.changed.emit()

    def set_translation(self, translation: str) -> None:
        self._translation = translation
        self._set_status(LookupStatus.READY, "")
        self.changed.emit()

    def set_reference(self, text: str, index: int | None = None, *, pending=False):
        self.reference = text
        self.reference_pending = pending
        self.reference_index = index
        self.changed.emit()

    def select_candidate(self, index: int) -> None:
        if not self._candidates:
            return
        self._selected = index % len(self._candidates)
        self.changed.emit()

    def step_candidate(self, delta: int) -> None:
        self.select_candidate(self._selected + delta)

    def set_bounds(self, bounds: Bounds) -> None:
        if self._candidates:
            self._bounds[self._selected] = bounds
            self.changed.emit()

    def clear_lookup(self, *, emit: bool = True) -> None:
        self._word = ""
        self._translation = ""
        self._duplicate = False
        self._candidates = ()
        self._selected = 0
        self._bounds = {}
        self.has_result = False
        self.suggestions = ()
        self.reference = ""
        self.reference_pending = False
        self.reference_index = None
        if self._status in (LookupStatus.READY, LookupStatus.TRANSLATING, LookupStatus.ERROR):
            self._set_status(LookupStatus.IDLE, "")
        if emit:
            self.changed.emit()
