"""Covers the window while the session is restored."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class StartupOverlay(QWidget):
    """Full-window overlay that blocks interaction while the session restores."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("StartupOverlay")
        self.setStyleSheet("background: rgba(0,0,0,0.45);")
        label = QLabel("Restoring session…", self)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setStyleSheet("color: white; font-size: 18px; background: transparent;")
        layout = QVBoxLayout(self)
        layout.addWidget(label, alignment=Qt.AlignmentFlag.AlignCenter)
        self._resize_to_parent()
        self.raise_()

    def _resize_to_parent(self):
        if self.parent():
            self.setGeometry(self.parent().rect())

    def resizeEvent(self, event):
        self._resize_to_parent()

    def mousePressEvent(self, event):
        event.accept()

    def mouseReleaseEvent(self, event):
        event.accept()

    def keyPressEvent(self, event):
        event.accept()
