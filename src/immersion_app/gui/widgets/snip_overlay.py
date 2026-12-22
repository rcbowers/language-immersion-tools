"""Full-screen frozen screenshot to drag a lasso rectangle over."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QScreen
from PySide6.QtWidgets import QWidget

from immersion_app.gui.theme import Theme


class SnipOverlay(QWidget):
    """Emits ``selected`` with the cropped screenshot, or ``cancelled`` (Esc, right-click)."""

    selected = Signal(QPixmap)
    cancelled = Signal()

    def __init__(self, screenshot: QPixmap, parent: QWidget | None = None):
        super().__init__(parent)
        self._screenshot = screenshot
        self._origin: QPoint | None = None
        self._rect = QRect()
        self.setWindowFlags(
            Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setCursor(Qt.CursorShape.CrossCursor)

    def show_on(self, screen: QScreen) -> None:
        self.setScreen(screen)
        self.setGeometry(screen.geometry())
        self.showFullScreen()
        self.raise_()
        self.activateWindow()
        self.grabKeyboard()  # a hotkey-opened window may not be given focus

    def crop(self, rect: QRect) -> QPixmap:
        """The screenshot pixels under *rect* (widget coordinates), allowing for display scaling."""
        x_scale = self._screenshot.width() / max(self.width(), 1)
        y_scale = self._screenshot.height() / max(self.height(), 1)
        cropped = self._screenshot.copy(
            QRect(
                round(rect.x() * x_scale),
                round(rect.y() * y_scale),
                round(rect.width() * x_scale),
                round(rect.height() * y_scale),
            )
        )
        cropped.setDevicePixelRatio(1.0)
        return cropped

    def _finish(self, signal, *args) -> None:
        self.releaseKeyboard()
        self.hide()
        signal.emit(*args)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.drawPixmap(self.rect(), self._screenshot)
        painter.fillRect(self.rect(), QColor(0, 0, 0, Theme.SNIP_DIM_ALPHA))
        if not self._rect.isEmpty():
            painter.drawPixmap(self._rect, self.crop(self._rect))
            painter.setPen(QPen(Theme.to_qcolor(Theme.ACCENT), Theme.SNIP_BORDER_WIDTH))
            painter.drawRect(self._rect)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._origin = event.position().toPoint()
            self._rect = QRect()
            self.update()
        else:
            self._finish(self.cancelled)

    def mouseMoveEvent(self, event):
        if self._origin is not None:
            self._rect = QRect(self._origin, event.position().toPoint()).normalized() & self.rect()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or self._origin is None:
            return
        self._origin = None
        if min(self._rect.width(), self._rect.height()) < Theme.SNIP_MIN_SIZE:
            self._rect = QRect()
            self.update()
            return
        self._finish(self.selected, self.crop(self._rect))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self._finish(self.cancelled)
