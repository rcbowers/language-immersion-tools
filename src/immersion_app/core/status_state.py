"""The short message the app is currently telling the user (one at a time)."""

from __future__ import annotations

from PySide6.QtCore import QObject, QTimer, Signal

INFO, WARNING, ERROR = "info", "warning", "error"
# Problems stay long enough to be read by someone who was looking at the page.
DEFAULT_TIMEOUT_MS = {INFO: 4000, WARNING: 10_000, ERROR: 10_000}


class StatusState(QObject):
    """Single source of truth for the status message. ``changed("", "info")`` means there is none."""

    changed = Signal(str, str)  # (message, level)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.message = ""
        self.level = INFO
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.clear)

    def show(self, message: str, level: str = INFO, timeout_ms: int | None = None) -> None:
        """Replace the message. ``timeout_ms=0`` keeps it until the next one."""
        if level not in DEFAULT_TIMEOUT_MS:
            raise ValueError(f"unknown status level: {level}")
        message = message.strip()
        if not message:
            self.clear()
            return
        self.message, self.level = message, level
        timeout = DEFAULT_TIMEOUT_MS[level] if timeout_ms is None else timeout_ms
        if timeout > 0:
            self._timer.start(timeout)
        else:
            self._timer.stop()
        self.changed.emit(message, level)

    def clear(self) -> None:
        self._timer.stop()
        if self.message:
            self.message, self.level = "", INFO
            self.changed.emit("", INFO)
