"""Finger gestures for widgets that show words: tap, drag to scroll, double-tap-drag, pinch.

``TouchGestures`` accepts the touch events of one widget, which also stops Qt from turning
them into mouse clicks. Mouse input is untouched.
"""

from __future__ import annotations

import time
from enum import Enum, auto
from typing import Callable

from PySide6.QtCore import QEvent, QObject, QPointF, Qt, Signal
from PySide6.QtGui import QEventPoint
from PySide6.QtWidgets import QAbstractScrollArea, QApplication, QScroller, QScrollerProperties, QWidget

TAP_SLOP_PX = 12  # a finger wobbles more than a mouse
DOUBLE_TAP_SECONDS = 0.4
DOUBLE_TAP_DISTANCE_PX = 40


class _State(Enum):
    IDLE = auto()
    PRESSED = auto()
    ARMED = auto()  # second tap is down; moving now selects instead of scrolling
    SCROLLING = auto()
    SELECTING = auto()
    PINCHING = auto()
    IGNORED = auto()  # wait until every finger is lifted


class TouchGestures(QObject):
    """Recognizes gestures on ``widget``.

    Tap and selection points are in widget coordinates. Scroll and pinch points are global,
    because the widget itself moves while it is being scrolled.
    """

    tapped = Signal(QPointF)
    scroll_started = Signal(QPointF)
    scroll_moved = Signal(QPointF)
    scroll_finished = Signal(QPointF)
    selection_started = Signal(QPointF)
    selection_moved = Signal(QPointF)
    selection_finished = Signal()
    pinch_moved = Signal(float)  # scale relative to the start of the pinch
    pinch_finished = Signal(float, QPointF)  # (scale, global centre)

    def __init__(self, widget: QWidget, *, stop_motion: Callable[[], bool] | None = None,
                 clock: Callable[[], float] = time.monotonic):
        """``stop_motion`` halts a running flick and returns True if there was one; that touch is no tap."""
        super().__init__(widget)
        self._stop_motion = stop_motion
        self._clock = clock
        self._state = _State.IDLE
        self._start_local = QPointF()
        self._start_global = QPointF()
        self._last_global = QPointF()
        self._last_tap: tuple[float, QPointF] | None = None
        self._stopped_flick = False
        self._pinch_distance = 1.0
        self._pinch_scale = 1.0
        self._pinch_center = QPointF()
        widget.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents, True)
        widget.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 (Qt API)
        kind = event.type()
        if kind == QEvent.Type.TouchCancel:
            self._cancel()
        elif kind in (QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate, QEvent.Type.TouchEnd):
            points = event.points()
            down = [point for point in points if point.state() != QEventPoint.State.Released]
            if kind == QEvent.Type.TouchBegin and points:
                self._begin(points[0])
            if len(down) >= 2:
                self._two_fingers(down[0], down[1])
            elif down:
                self._move(down[0])
            if kind == QEvent.Type.TouchEnd:
                self._end()
        else:
            return False
        event.accept()
        return True

    # ---- transitions ----------------------------------------------------
    def _begin(self, point) -> None:
        self._start_local = QPointF(point.position())
        self._start_global = QPointF(point.globalPosition())
        self._last_global = QPointF(self._start_global)
        self._stopped_flick = bool(self._stop_motion and self._stop_motion())
        self._state = _State.PRESSED
        if self._last_tap is not None:
            tapped_at, position = self._last_tap
            near = (position - self._start_global).manhattanLength() <= DOUBLE_TAP_DISTANCE_PX
            if near and self._clock() - tapped_at <= DOUBLE_TAP_SECONDS:
                self._state = _State.ARMED
        self._last_tap = None

    def _move(self, point) -> None:
        self._last_global = QPointF(point.globalPosition())
        if self._state in (_State.PRESSED, _State.ARMED):
            delta = self._last_global - self._start_global
            if max(abs(delta.x()), abs(delta.y())) < TAP_SLOP_PX:
                return
            if self._state == _State.PRESSED:
                self._state = _State.SCROLLING
                self.scroll_started.emit(self._start_global)
            else:
                self._state = _State.SELECTING
                self.selection_started.emit(self._start_local)
        if self._state == _State.SCROLLING:
            self.scroll_moved.emit(self._last_global)
        elif self._state == _State.SELECTING:
            self.selection_moved.emit(QPointF(point.position()))
        elif self._state == _State.PINCHING:  # one of the two fingers was lifted
            self._finish_pinch()

    def _two_fingers(self, first, second) -> None:
        a, b = first.globalPosition(), second.globalPosition()
        distance = max(1.0, ((a.x() - b.x()) ** 2 + (a.y() - b.y()) ** 2) ** 0.5)
        if self._state == _State.SCROLLING:
            self.scroll_finished.emit(self._last_global)
        if self._state in (_State.PRESSED, _State.ARMED, _State.SCROLLING):
            self._state = _State.PINCHING
            self._pinch_distance = distance
            self._pinch_scale = 1.0
        if self._state == _State.PINCHING:
            self._pinch_center = (a + b) / 2
            self._pinch_scale = distance / self._pinch_distance
            self.pinch_moved.emit(self._pinch_scale)

    def _end(self) -> None:
        state = self._state
        if state in (_State.PRESSED, _State.ARMED):
            if not self._stopped_flick:
                self._last_tap = (self._clock(), QPointF(self._start_global))
                self._state = _State.IDLE
                self.tapped.emit(self._start_local)
        elif state == _State.SCROLLING:
            self.scroll_finished.emit(self._last_global)
        elif state == _State.SELECTING:
            self.selection_finished.emit()
        elif state == _State.PINCHING:
            self._finish_pinch()
        self._state = _State.IDLE

    def _finish_pinch(self) -> None:
        self._state = _State.IGNORED
        self.pinch_finished.emit(self._pinch_scale, self._pinch_center)

    def _cancel(self) -> None:
        """The system took the touch away: end what was started, but never count it as a tap."""
        state, self._state = self._state, _State.IDLE
        self._last_tap = None
        if state == _State.SCROLLING:
            self.scroll_finished.emit(self._last_global)
        elif state == _State.SELECTING:
            self.selection_finished.emit()
        elif state == _State.PINCHING:
            self.pinch_finished.emit(1.0, self._pinch_center)


class TouchScroller(QObject):
    """Scrolls ``area`` with momentum from the scroll signals of any number of ``TouchGestures``."""

    def __init__(self, area: QAbstractScrollArea):
        super().__init__(area)
        self._viewport = area.viewport()
        self._scroller = QScroller.scroller(self._viewport)
        _set_scroll_properties(self._scroller, drag_start_distance=0.0)

    def attach(self, gestures: TouchGestures) -> None:
        gestures.scroll_started.connect(lambda point: self._feed(QScroller.Input.InputPress, point))
        gestures.scroll_moved.connect(lambda point: self._feed(QScroller.Input.InputMove, point))
        gestures.scroll_finished.connect(lambda point: self._feed(QScroller.Input.InputRelease, point))

    def stop(self) -> bool:
        """Stop a running flick; True if the page was still moving."""
        moving = self._scroller.state() == QScroller.State.Scrolling
        if moving:
            self._scroller.stop()
        return moving

    def _feed(self, kind, global_point: QPointF) -> None:
        self._scroller.handleInput(kind, self._viewport.mapFromGlobal(global_point), int(time.monotonic() * 1000))


def _set_scroll_properties(scroller: QScroller, drag_start_distance: float | None = None) -> None:
    metric = QScrollerProperties.ScrollMetric
    properties = scroller.scrollerProperties()
    off = QScrollerProperties.OvershootPolicy.OvershootAlwaysOff
    properties.setScrollMetric(metric.HorizontalOvershootPolicy, off)
    properties.setScrollMetric(metric.VerticalOvershootPolicy, off)
    if drag_start_distance is not None:
        properties.setScrollMetric(metric.DragStartDistance, drag_start_distance)
    scroller.setScrollerProperties(properties)


def enable_touch_scrolling(area: QAbstractScrollArea) -> None:
    """Finger scrolling for an ordinary scroll area (lists, forms, dialogs)."""
    viewport = area.viewport()
    QScroller.grabGesture(viewport, QScroller.ScrollerGestureType.TouchGesture)
    _set_scroll_properties(QScroller.scroller(viewport))


def is_click(widget: QWidget, press_pos: QPointF | None, release_event) -> bool:
    """True if a left press on ``widget`` was released in place, i.e. it was not the start of a scroll."""
    if press_pos is None or release_event.button() != Qt.MouseButton.LeftButton:
        return False
    position = release_event.position()
    moved = (position - press_pos).manhattanLength()
    return widget.rect().contains(position.toPoint()) and moved <= max(TAP_SLOP_PX, QApplication.startDragDistance())
