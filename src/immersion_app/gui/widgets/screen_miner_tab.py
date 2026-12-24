"""The collapsed Screen Miner: a slim tab stuck to the side of the screen. Presentation only."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QWidget

from immersion_app.gui.theme import Theme


class ScreenMinerTab(QWidget):
    """Click to expand; drag to move it up, down or to the other side."""

    expand_requested = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedSize(Theme.SCREEN_MINER_TAB_WIDTH, Theme.SCREEN_MINER_TAB_HEIGHT)
        self.setStyleSheet(f"ScreenMinerTab {{ background-color: {Theme.SCREEN_MINER_FOCUS_BORDER}; }}")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Show Screen Miner")
        self.setWindowOpacity(Theme.SCREEN_MINER_TAB_IDLE_OPACITY)
        self._press: QPoint | None = None
        self._grab = QPoint()
        self._dragging = False

    def show_beside(self, window: QRect) -> None:
        """Appear on the screen edge nearest to ``window``, level with its middle."""
        self._snap(window.center())
        self.show()
        self.raise_()

    def _snap(self, near: QPoint) -> None:
        screen = QGuiApplication.screenAt(near) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        x = area.left() if near.x() < area.center().x() else area.right() - self.width() + 1
        y = min(max(near.y() - self.height() // 2, area.top()), area.bottom() - self.height() + 1)
        self.move(x, y)

    def enterEvent(self, event):
        super().enterEvent(event)
        self.setWindowOpacity(1.0)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.setWindowOpacity(Theme.SCREEN_MINER_TAB_IDLE_OPACITY)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press = event.globalPosition().toPoint()
            self._grab = self._press - self.pos()
            self._dragging = False

    def mouseMoveEvent(self, event):
        if self._press is None:
            return
        position = event.globalPosition().toPoint()
        if (position - self._press).manhattanLength() >= QApplication.startDragDistance():
            self._dragging = True
        if self._dragging:
            self.move(position - self._grab)

    def mouseReleaseEvent(self, event):
        if self._press is None or event.button() != Qt.MouseButton.LeftButton:
            return
        self._press = None
        if self._dragging:
            self._snap(self.geometry().center())
        else:
            self.expand_requested.emit()
