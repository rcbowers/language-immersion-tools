"""Send real touch events to a widget (through the window, like a touchscreen would)."""

from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest

_device = None


class Finger:
    def __init__(self, widget):
        global _device
        if _device is None:
            _device = QTest.createTouchDevice()
        self.widget = widget

    def _send(self, action, points):
        # Name the window: otherwise Qt looks it up by screen position, and touches beyond the
        # small simulated screen are lost.
        top = self.widget.window()
        handle = top.windowHandle()
        sequence = QTest.touchEvent(handle, _device, False)
        for index, point in enumerate(points):
            getattr(sequence, action)(index, self.widget.mapTo(top, QPoint(*point)), handle)
        sequence.commit()

    def press(self, *points):
        self._send("press", points)

    def move(self, *points):
        self._send("move", points)

    def release(self, *points):
        self._send("release", points)

    def tap(self, point):
        self.press(point)
        self.release(point)
