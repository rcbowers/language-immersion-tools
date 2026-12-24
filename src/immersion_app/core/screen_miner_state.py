"""Single source of truth for the Screen Miner window."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from immersion_app.core.screen_miner_service import Selection
from immersion_app.core.tokenizer import Token


class ScreenMinerState(QObject):
    """The captured line, its translation, the selected word(s) and the status message."""

    changed = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.line = ""
        self.language = ""
        self.split_lines = False  # pasted text: translate line by line
        self.tokens: tuple[Token, ...] = ()
        self.translation = ""
        self.translating = False
        self.selection: Selection | None = None
        self.gloss = ""
        self.glossing = False
        self.editing = False
        self.typing = False  # editing an empty box for new text
        self.collapsed = False  # tucked away as a tab on the screen edge
        self.status = ""
        self.status_kind = "muted"  # muted | ok | warning | error
        self._anchor = 0
        self._cursor = 0

    def _reset_line(self) -> None:
        self.line = ""
        self.tokens = ()
        self.translation = ""
        self.translating = False
        self.selection = None
        self.gloss = ""
        self.glossing = False
        self.editing = False
        self.typing = False

    def set_status(self, message: str, kind: str = "muted") -> None:
        self.status, self.status_kind = message, kind
        self.changed.emit()

    def set_collapsed(self, collapsed: bool) -> None:
        if collapsed != self.collapsed:
            self.collapsed = collapsed
            self.changed.emit()

    def clear(self) -> None:
        """Back to an empty window."""
        self._reset_line()
        self.set_status("")

    def begin_capture(self) -> None:
        self._reset_line()
        self.set_status("Reading text…")

    def set_line(self, line: str, tokens: tuple[Token, ...], language: str, *, split_lines: bool = False) -> None:
        """Show a new line; its translation is still pending."""
        self._reset_line()
        self.line, self.tokens, self.language = line, tokens, language
        self.split_lines = split_lines
        self.translating = True
        self.set_status("")

    def set_translation(self, translation: str) -> None:
        self.translation = translation
        self.translating = False
        self.changed.emit()

    def set_editing(self, editing: bool) -> None:
        self.editing = editing
        self.typing = False
        self.changed.emit()

    def start_typing(self) -> None:
        """Open an empty editor; the current line stays until new text replaces it."""
        self.editing = self.typing = True
        self.changed.emit()

    # ---- selection ----------------------------------------------------------
    def select(self, index: int, extend: bool = False) -> None:
        """Click a word; ``extend`` grows a phrase from the first one. Clicking it again clears."""
        if not 0 <= index < len(self.tokens):
            return
        if extend and self.selection is not None:
            selection = (min(self._anchor, index), max(self._anchor, index))
        elif self.selection == (index, index):
            self.clear_selection()
            return
        else:
            self._anchor = index
            selection = (index, index)
        self._cursor = index
        self._set_selection(selection)

    def step(self, delta: int, extend: bool = False) -> None:
        """Move (or extend) the selection with the arrow keys."""
        if not self.tokens:
            return
        if self.selection is None:
            index = 0 if delta > 0 else len(self.tokens) - 1
        else:
            index = min(max(self._cursor + delta, 0), len(self.tokens) - 1)
            if index == self._cursor:
                return
        self.select(index, extend)

    def clear_selection(self) -> None:
        self._set_selection(None)

    def _set_selection(self, selection: Selection | None) -> None:
        if selection == self.selection:
            return
        self.selection = selection
        self.gloss = ""
        self.glossing = selection is not None
        self.changed.emit()

    def set_gloss(self, gloss: str) -> None:
        self.gloss = gloss
        self.glossing = False
        self.changed.emit()
