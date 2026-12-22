"""Combo box that the mouse wheel cannot change."""

from PySide6.QtWidgets import QComboBox


class NoScrollComboBox(QComboBox):
    """Ignores the wheel, so scrolling a form over it never edits the value (the open list still scrolls)."""

    def wheelEvent(self, event):
        event.ignore()  # lets a surrounding scroll area handle it
