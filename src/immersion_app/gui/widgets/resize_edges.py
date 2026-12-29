"""Edges and corners to drag, for a window without the window manager's own border."""

from __future__ import annotations

from PySide6.QtCore import QObject, QPoint, QRect, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget

from immersion_app.gui.theme import Theme

_LEFT, _RIGHT, _TOP, _BOTTOM = Qt.Edge.LeftEdge, Qt.Edge.RightEdge, Qt.Edge.TopEdge, Qt.Edge.BottomEdge
_CURSORS = (
    (_LEFT, Qt.CursorShape.SizeHorCursor),
    (_RIGHT, Qt.CursorShape.SizeHorCursor),
    (_TOP, Qt.CursorShape.SizeVerCursor),
    (_BOTTOM, Qt.CursorShape.SizeVerCursor),
    (_LEFT | _TOP, Qt.CursorShape.SizeFDiagCursor),
    (_RIGHT | _BOTTOM, Qt.CursorShape.SizeFDiagCursor),
    (_RIGHT | _TOP, Qt.CursorShape.SizeBDiagCursor),
    (_LEFT | _BOTTOM, Qt.CursorShape.SizeBDiagCursor),
)


def dragged_geometry(start: QRect, edges: Qt.Edge, by: QPoint, smallest) -> QRect:
    """``start`` with ``edges`` moved ``by``; the opposite edges stay where they are."""
    result = QRect(start)
    if edges & _LEFT:
        result.setLeft(min(start.left() + by.x(), start.right() + 1 - smallest.width()))
    elif edges & _RIGHT:
        result.setWidth(max(start.width() + by.x(), smallest.width()))
    if edges & _TOP:
        result.setTop(min(start.top() + by.y(), start.bottom() + 1 - smallest.height()))
    elif edges & _BOTTOM:
        result.setHeight(max(start.height() + by.y(), smallest.height()))
    return result


class _Edge(QWidget):
    def __init__(self, owner: ResizeEdges, window: QWidget, edges: Qt.Edge, cursor: Qt.CursorShape):
        super().__init__(window)
        self._owner, self.edges = owner, edges
        self._start: tuple[QPoint, QRect] | None = None
        self.setCursor(cursor)

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        window = self.window()
        if QGuiApplication.platformName().startswith("wayland"):  # windows can't place themselves there
            window.windowHandle().startSystemResize(self.edges)
            return
        self._start = event.globalPosition().toPoint(), window.geometry()
        self._owner.dragging = True

    def mouseMoveEvent(self, event):
        if self._start is None:
            return
        pressed_at, geometry = self._start
        window = self.window()
        smallest = window.minimumSize().expandedTo(window.minimumSizeHint())
        window.setGeometry(
            dragged_geometry(geometry, self.edges, event.globalPosition().toPoint() - pressed_at, smallest)
        )

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._end()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._end()  # no release arrives for a hidden window

    def _end(self) -> None:
        if self._start is not None:
            self._start = None
            self._owner.dragging = False
            self._owner.finished.emit()


class ResizeEdges(QObject):
    """Lies over the margin of ``window``, which calls :meth:`place` when its size changes."""

    finished = Signal()

    def __init__(self, window: QWidget):
        super().__init__(window)
        self._window = window
        self.dragging = False
        self.handles = [_Edge(self, window, edges, cursor) for edges, cursor in _CURSORS]
        self.set_enabled(False)

    def set_enabled(self, enabled: bool) -> None:
        for handle in self.handles:
            handle.setVisible(enabled)
            handle.raise_()

    def place(self) -> None:
        width, height = self._window.width(), self._window.height()
        thick, corner = Theme.RESIZE_EDGE_WIDTH, Theme.RESIZE_CORNER_SIZE
        for handle in self.handles:
            sideways, upright = handle.edges & (_LEFT | _RIGHT), handle.edges & (_TOP | _BOTTOM)
            w = corner if sideways and upright else thick if sideways else width - 2 * corner
            h = corner if sideways and upright else thick if upright else height - 2 * corner
            x = 0 if handle.edges & _LEFT else width - w if handle.edges & _RIGHT else corner
            y = 0 if handle.edges & _TOP else height - h if handle.edges & _BOTTOM else corner
            handle.setGeometry(x, y, w, h)
