"""Shows status messages and card results over whatever mode is open."""

from __future__ import annotations

from PySide6.QtCore import QObject, QPoint, QRect, Signal

from immersion_app.core.anki import get_anki_settings
from immersion_app.core.status_state import StatusState
from immersion_app.core.user_messages import card_summary
from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.card_feedback_toast import CardFeedbackToast
from immersion_app.gui.widgets.status_message import StatusMessage


class FeedbackController(QObject):
    """Owns the status message and the card toast: what they say and where they float."""

    undo_requested = Signal(object)  # payload of the card in the toast

    def __init__(self, window, status: StatusState):
        super().__init__(window)
        self.window = window
        self.status = status
        self.toast = CardFeedbackToast(window)
        self.message = StatusMessage(window)
        self._undo_payload: dict | None = None
        self.toast.undo_requested.connect(self._on_undo)
        status.changed.connect(self._on_status_changed)

    # ---- content -------------------------------------------------------
    def show_card(self, title: str, payload: dict, variant: str, reason: str = "", undo: bool = False) -> None:
        """Report what happened to a card (``variant``: added or queued)."""
        self.status.clear()  # "Adding to Anki…" is over
        deck = get_anki_settings().deck_name if variant == "added" else ""
        self.show_toast(title, card_summary(payload, deck=deck, reason=reason), variant, payload if undo else None)

    def show_toast(self, title: str, body: str, variant: str = "added", undo_payload: dict | None = None) -> None:
        self._undo_payload = undo_payload
        if not self._can_show():
            return
        self.toast.show_message(title=title, body=body, variant=variant, undo=undo_payload is not None)
        self.reposition()

    def _on_undo(self) -> None:
        payload, self._undo_payload = self._undo_payload, None
        self.toast.hide()
        if payload is not None:
            self.undo_requested.emit(payload)

    def _on_status_changed(self, message: str, level: str) -> None:
        if message and self._can_show():
            self.message.show_message(message, level, self._window_rect(), self._bottom_margin())
        else:
            self.message.hide()

    # ---- placement -----------------------------------------------------
    def _can_show(self) -> bool:
        # Tool windows would otherwise float over the desktop, e.g. while only Screen Miner is open.
        return self.window.isVisible() and not self.window.isMinimized()

    def _window_rect(self) -> QRect:
        return QRect(self.window.mapToGlobal(QPoint(0, 0)), self.window.size())

    def _bottom_margin(self) -> int:
        """Clear of the bar at the bottom of the reading and video pages, and of the subtitle line."""
        if self.window.video_page.isVisible():
            return self.window.video_page.height_below_picture() + Theme.DIALOG_MARGIN
        return Theme.STATUS_BAR_HEIGHT + Theme.DIALOG_MARGIN

    def reposition(self) -> None:
        rect = self._window_rect()
        if self.message.isVisible():
            self.message.place(rect, self._bottom_margin())
        margin = Theme.DIALOG_MARGIN
        x = max(rect.x() + margin, rect.x() + rect.width() - self.toast.width() - margin)
        self.toast.move(x, rect.y() + self.window.command_bar.height() + margin)

    def hide_all(self) -> None:
        self.status.clear()
        self.toast.hide()

    def refresh_theme(self) -> None:
        self.toast.refresh_theme()
        self.message.refresh_theme()
