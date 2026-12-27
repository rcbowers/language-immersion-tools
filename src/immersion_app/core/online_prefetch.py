"""Paces background translation of a page's words over the internet.

Only the newest page counts, a page has to stay open for a moment, words go out in a few
batches one after the other, and after an error the service is left alone for a while.
"""

from __future__ import annotations

import time
from typing import Callable

from PySide6.QtCore import QObject, QTimer

SETTLE_MS = 700  # flicking through pages sends nothing
BETWEEN_BATCHES_MS = 1000
BATCH_TEXTS = 40
BATCH_CHARS = 1000
FIRST_PAUSE_S = 60
LONGEST_PAUSE_S = 15 * 60


class OnlinePrefetcher(QObject):
    def __init__(self, send: Callable[[list[str]], None], parent: QObject | None = None,
                 clock: Callable[[], float] = time.monotonic):
        """``send`` starts one batch; report its end with :meth:`succeeded` or :meth:`failed`."""
        super().__init__(parent)
        self._send = send
        self._clock = clock
        self._waiting: list[str] = []
        self._sending = False
        self._allowed = True
        self._pause_s = 0
        self._paused_until = 0.0
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._send_next)

    def request(self, texts: list[str]) -> None:
        """Translate ``texts`` next, instead of whatever is still waiting."""
        self._waiting = [text for text in texts if "\n" not in text]
        self._schedule(SETTLE_MS)

    def set_allowed(self, allowed: bool) -> None:
        self._allowed = allowed
        self._schedule(SETTLE_MS)

    def clear(self) -> None:
        self._waiting = []
        self._timer.stop()

    def succeeded(self) -> None:
        self._sending = False
        self._pause_s = 0
        self._schedule(BETWEEN_BATCHES_MS)

    def failed(self) -> None:
        self._sending = False
        self.back_off()

    def back_off(self) -> None:
        """Leave the service alone, twice as long as the last time."""
        self._pause_s = min(LONGEST_PAUSE_S, self._pause_s * 2 or FIRST_PAUSE_S)
        self._paused_until = self._clock() + self._pause_s
        self._schedule(0)

    def _schedule(self, delay_ms: int) -> None:
        if self._waiting and self._allowed and not self._sending:
            left_ms = int((self._paused_until - self._clock()) * 1000)
            self._timer.start(max(delay_ms, left_ms))

    def _send_next(self) -> None:
        if not self._waiting or not self._allowed or self._sending:
            return
        batch, size = [], 0
        while self._waiting and len(batch) < BATCH_TEXTS and (not batch or size + len(self._waiting[0]) <= BATCH_CHARS):
            batch.append(self._waiting.pop(0))
            size += len(batch[-1]) + 1
        self._sending = True
        self._send(batch)
