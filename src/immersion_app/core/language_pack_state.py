"""What is happening with the download of an offline language pack."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

Pair = tuple[str, str]  # (from, to), the app's language codes


class LanguagePackState(QObject):
    """One download at a time."""

    changed = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.pair: Pair | None = None  # being downloaded
        self.share = 0.0
        self.problem: tuple[Pair, str] | None = None

    def start(self, pair: Pair) -> None:
        self.pair, self.share, self.problem = pair, 0.0, None
        self.changed.emit()

    def progress(self, share: float) -> None:
        if self.pair is not None and round(share * 100) != round(self.share * 100):
            self.share = share
            self.changed.emit()

    def finish(self, problem: str = "") -> None:
        self.problem = (self.pair, problem) if problem and self.pair else None
        self.pair = None
        self.changed.emit()
