"""Title bars that go with the app's theme."""

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication

from immersion_app.gui.theme import Theme


def match_title_bars() -> None:
    """Windows and macOS draw the title bar from the colour scheme; on Linux the desktop decides."""
    hints = QGuiApplication.styleHints()
    if sys.platform in ("win32", "darwin") and hasattr(hints, "setColorScheme"):  # Qt 6.8
        hints.setColorScheme(Qt.ColorScheme.Dark if Theme.is_dark() else Qt.ColorScheme.Light)
