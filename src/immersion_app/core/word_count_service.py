"""Runs ``word_count_job`` in its own process and reports how far it is."""

from __future__ import annotations

import logging
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal

from immersion_app.core.word_count_job import CountRequest, command, note_crash, read_json

logger = logging.getLogger(__name__)

LOOK_EVERY_MS = 150
SLOW_AFTER = 30  # seconds without any progress
MEASURED_AFTER = 3  # seconds of reading before a guess at the time left means anything
CRASH_LIMIT = 3  # each crash leaves out the section that caused it, then counting goes on


@dataclass(frozen=True)
class CountStatus:
    step: str = "prepare"  # "prepare", "read", "cards" or "done"
    done: int = 0
    total: int = 0
    detail: str = ""  # the chapter or episode being read
    error: str = ""  # why it can't be done, for the user
    cards_problem: str = ""  # "closed" or "error"
    crashed: bool = False
    slow: bool = False
    seconds_left: int | None = None


class WordCountService(QObject):
    """One job at a time. ``finished`` comes once per job, except after ``cancel``."""

    progress = Signal(object)  # CountStatus
    finished = Signal(object, object)  # (CountRequest, CountStatus)

    def __init__(self, parent: QObject | None = None, clock=time.monotonic):
        super().__init__(parent)
        self._clock = clock
        self._process: QProcess | None = None
        self._crashes = 0
        self._timer = QTimer(self)
        self._timer.setInterval(LOOK_EVERY_MS)
        self._timer.timeout.connect(self._look)
        self.request: CountRequest | None = None
        self.status = CountStatus()

    @property
    def running(self) -> bool:
        return self._process is not None

    def start(self, request: CountRequest) -> None:
        self.cancel()
        self._crashes = 0
        self._launch(request)

    def _launch(self, request: CountRequest) -> None:
        self.request, self.status = request, CountStatus()
        self._changed_at, self._read_since = self._clock(), None
        process = QProcess(self)
        environment = QProcessEnvironment.systemEnvironment()
        if not getattr(sys, "frozen", False):
            environment.insert("PYTHONPATH", str(Path(__file__).resolve().parents[2]))  # this checkout, not an installed one
        environment.insert("PYTHONIOENCODING", "utf-8")
        process.setProcessEnvironment(environment)
        process.finished.connect(self._on_exit)
        process.errorOccurred.connect(self._on_error)
        self._process = process
        try:
            program, *arguments = command(request)
        except OSError as exc:
            logger.error("The count couldn't be prepared: %s", type(exc).__name__)
            self._end(replace(self.status, error="The data folder can't be written to. Check that the disk isn't full."))
            return
        self.progress.emit(self.status)
        process.start(program, arguments)
        self._timer.start()

    def cancel(self) -> None:
        """Stop at once. Finished sections are kept."""
        process = self._drop_process()
        if process is not None:
            process.kill()
            process.waitForFinished(2000)
            process.deleteLater()

    def _drop_process(self) -> QProcess | None:
        self._timer.stop()
        process, self._process = self._process, None
        if process is not None:
            process.finished.disconnect(self._on_exit)
            process.errorOccurred.disconnect(self._on_error)
        return process

    def _look(self) -> None:
        status, now = self._read(), self._clock()
        if (status.step, status.done, status.detail) != (self.status.step, self.status.done, self.status.detail):
            self._changed_at = now
        if status.step == "read" and self._read_since is None:
            self._read_since = (now, status.done)
        status = replace(status, slow=now - self._changed_at > SLOW_AFTER, seconds_left=self._time_left(status, now))
        if status != self.status:
            self.status = status
            self.progress.emit(status)

    def _time_left(self, status: CountStatus, now: float) -> int | None:
        if status.step != "read" or self._read_since is None:
            return None
        since, first = self._read_since
        done = status.done - first
        if now - since < MEASURED_AFTER or done < 3:
            return None
        return max(1, round((now - since) / done * (status.total - status.done)))

    def _read(self) -> CountStatus:
        data = read_json(self.request.folder / "progress.json")
        if data is None:
            return replace(self.status, slow=False, seconds_left=None)
        return CountStatus(**{name: data[name] for name in ("step", "done", "total", "detail", "error", "cards_problem")
                              if name in data})

    def _on_error(self, error) -> None:
        if error == QProcess.ProcessError.FailedToStart:  # there is no ``finished`` signal then
            logger.error("The counting process couldn't start")
            self._end(replace(self.status, crashed=True))

    def _on_exit(self, code: int, _how) -> None:
        data = read_json(self.request.folder / "progress.json") or {}
        if data.get("finished"):
            self._end(self._read())
            return
        output = bytes(self._process.readAllStandardError()).decode("utf-8", "replace")
        logger.error("The counting process stopped with code %s: %s", code, output[-1500:])
        self._crashes += 1
        if note_crash(self.request) and self._crashes < CRASH_LIMIT:
            self._drop_process().deleteLater()
            self._launch(self.request)
            return
        self._end(replace(self._read(), crashed=True))

    def _end(self, status: CountStatus) -> None:
        process = self._drop_process()
        if process is not None:
            process.deleteLater()
        self.status = status
        self.finished.emit(self.request, status)
