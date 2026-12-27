"""Using the app without a mouse: a ring around the focused control, and Enter to press it."""

from __future__ import annotations

import shiboken6
from PySide6.QtCore import QEvent, QObject, QRect, Qt
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QAbstractScrollArea, QApplication, QLineEdit, QWidget

from immersion_app.gui.theme import Theme

_TAB_KEYS = (Qt.Key.Key_Tab, Qt.Key.Key_Backtab)
_ENTER_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter)


class _Ring(QWidget):
    def __init__(self, target: QWidget):
        super().__init__(target.parentWidget() or target)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.follow(target)
        self.show()
        self.raise_()

    def follow(self, target: QWidget) -> None:
        gap = Theme.FOCUS_RING_GAP
        area = target.geometry() if target.parentWidget() else target.rect()
        self.setGeometry(area.adjusted(-gap, -gap, gap, gap).intersected(QRect(self.parentWidget().rect())))

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = Theme.FOCUS_RING_WIDTH
        painter.setPen(QPen(Theme.to_qcolor(Theme.ACCENT), width))
        painter.drawRoundedRect(self.rect().adjusted(width // 2, width // 2, -width, -width), 6, 6)


class KeyboardFocus(QObject):
    """Watches only the focused widget, so ordinary events don't pass through here.

    The ring appears once Tab is used and goes away with the next mouse click. Widgets that
    act like a button without being one offer ``activate()``.
    """

    def __init__(self, window: QWidget):
        super().__init__(window)
        self._by_key = False
        self._target: QWidget | None = None
        self.ring: _Ring | None = None
        window.installEventFilter(self)  # Tab reaches the window when nothing has the focus
        self._window = window
        QApplication.instance().focusChanged.connect(self._on_focus_changed)

    def _on_focus_changed(self, _old, now) -> None:
        if self._target is not None and shiboken6.isValid(self._target) and self._target is not self._window:
            self._target.removeEventFilter(self)
        self._target = now
        if QApplication.mouseButtons() != Qt.MouseButton.NoButton:
            self._by_key = False
        if now is not None:
            now.installEventFilter(self)
        self._update_ring()

    def _update_ring(self) -> None:
        if self.ring is not None and shiboken6.isValid(self.ring):
            self.ring.hide()
            self.ring.deleteLater()
        self.ring = None
        target = self._target
        # Text boxes and lists already show where you are.
        if self._by_key and target is not None and not isinstance(target, (QLineEdit, QAbstractScrollArea)):
            self.ring = _Ring(target)

    def eventFilter(self, watched, event) -> bool:
        kind = event.type()
        if kind == QEvent.Type.KeyPress:
            if event.key() in _TAB_KEYS:
                self._by_key = True
            elif watched is self._target and self._press(watched, event):
                return True
        elif kind == QEvent.Type.MouseButtonPress and self._by_key:
            self._by_key = False
            self._update_ring()
        elif kind in (QEvent.Type.Move, QEvent.Type.Resize) and watched is self._target and self.ring is not None:
            if shiboken6.isValid(self.ring):
                self.ring.follow(watched)
        return False

    @staticmethod
    def _press(widget, event) -> bool:
        """Enter presses a button everywhere; Space can't in Video, where it plays."""
        if event.isAutoRepeat() or event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier:
            return False
        if isinstance(widget, QAbstractButton):
            if event.key() in _ENTER_KEYS:
                widget.click()
                return True
        elif hasattr(widget, "activate") and event.key() in (*_ENTER_KEYS, Qt.Key.Key_Space):
            widget.activate()
            return True
        return False
