"""QRunnable workers for Lookup mode (source loading and word lookups)."""

from __future__ import annotations

import logging
from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, Signal

from immersion_app.core.signals import safe_emit

logger = logging.getLogger(__name__)


class LookupTaskSignals(QObject):
    finished = Signal(int, object)  # (request_id, result)
    failed = Signal(int, str)  # (request_id, message)


class LookupTask(QRunnable):
    """Run ``fn()`` off the UI thread and report the result tagged with *request_id*."""

    def __init__(self, request_id: int, fn: Callable[[], Any]):
        super().__init__()
        self.request_id = request_id
        self._fn = fn
        self.signals = LookupTaskSignals()

    def run(self):
        try:
            result = self._fn()
        except Exception as exc:
            logger.warning("Lookup task %s failed: %s", self.request_id, exc)
            safe_emit(self.signals.failed, self.request_id, str(exc))
            return
        safe_emit(self.signals.finished, self.request_id, result)
