"""Shows the selection's translation beside the selected word, and keeps it there."""

from __future__ import annotations

from PySide6.QtCore import QObject, QPoint, QRect

from immersion_app.core.mode import WorkspaceMode
from immersion_app.core.user_messages import explain_translation_error


class PopoverController(QObject):
    def __init__(self, window, popover, selection):
        super().__init__(window)
        self.window = window
        self.popover = popover
        self.selection = selection
        self._active = False  # stays True while the popover is only scrolled out of view

    def update(self) -> None:
        """Show the popover for the current selection, or close it when there is nothing to show."""
        if self.selection.word and self.selection.translation:
            self.show()
        else:
            self.close()

    def show(self) -> None:
        selection = self.selection
        if not selection.translation:
            return
        error = selection.translation_error
        if self._anchor_rect().isNull():
            self.close()
            if error is not None:  # no word on screen to put the message beside
                self.window._set_status(explain_translation_error(error), "error")
            return
        if error is not None:
            self.popover.set_error(explain_translation_error(error), error)
        else:
            shown = selection.translation.strip().rstrip(".,;:").casefold()
            self.popover.set_content(
                word=selection.word,
                meaning="Translating…" if selection.translation_pending else selection.translation,
                sentence=selection.sentence,
                alternatives=[text for text in selection.alternatives if text.casefold() != shown],
                pending=selection.translation_pending,
            )
        self.popover.set_mark(self.window.word_highlights.mark_of_selection())
        self._active = True
        self.place()

    def place(self) -> None:
        """Position the popover for the current layout; hide it while its word is scrolled out of view."""
        if not self._active:
            return
        anchor = self._anchor_rect()
        if anchor.isNull():
            self.close()
            return
        window = self.window
        word_rect = QRect(window.mapToGlobal(anchor.topLeft()), anchor.size())
        if window.mode_manager.current_mode == WorkspaceMode.PDF:
            viewport, label = window.scroll_area.viewport(), window.pdf_label
            bounds = QRect(viewport.mapToGlobal(QPoint(0, 0)), viewport.size())
            if not bounds.intersects(word_rect):
                self.popover.hide()
                return
            page = QRect(label.mapToGlobal(QPoint(0, 0)), label.size())
            self.popover.position_beside_page(word_rect, page, bounds)
        else:
            self.popover.position_near_word(word_rect)
        self.popover.show_animated()

    def close(self) -> None:
        self._active = False
        if self.popover.isVisible():
            self.popover.close()

    def _anchor_rect(self) -> QRect:
        """Where the selected word is, in window coordinates."""
        mode = self.window.mode_manager.current_mode
        if mode == WorkspaceMode.PDF:
            return self.window.pdf_controller.selection_anchor_rect()
        indices = self.selection.video.selected_indices
        if mode != WorkspaceMode.VIDEO or not indices:
            return QRect()
        label = self.window.subtitle_label
        rect = label.selection_anchor_rect(indices[0], indices[-1])
        return rect if rect.isNull() else QRect(label.mapTo(self.window, rect.topLeft()), rect.size())
