"""One running app per data folder: a second start hands its request to the first and ends."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from pathlib import Path

from PySide6.QtCore import QLockFile, QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

logger = logging.getLogger(__name__)

ANSWER_TIMEOUT_S = 5.0  # the first app may still be starting


class SingleInstance(QObject):
    """Holds the lock for ``data_root``; two copies would overwrite each other's data."""

    open_requested = Signal(object, object)  # (mode, path), both None: just come forward

    def __init__(self, data_root: Path, parent: QObject | None = None):
        super().__init__(parent)
        data_root.mkdir(parents=True, exist_ok=True)
        self._name = "immersion-" + hashlib.sha256(str(data_root.resolve()).encode()).hexdigest()[:16]
        self._lock = QLockFile(str(data_root / "app.lock"))
        self._lock.setStaleLockTime(0)  # only a lock whose process is gone is taken over
        self._server: QLocalServer | None = None

    def acquire(self) -> bool:
        """True if this is the only app; otherwise use :meth:`hand_over`."""
        if not self._lock.tryLock(0):
            if self._lock.error() == QLockFile.LockError.LockFailedError:
                return False
            logger.warning("No lock file could be made; a second copy of the app won't be noticed")
            return True
        QLocalServer.removeServer(self._name)  # left behind by a crash; we hold the lock
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        if not self._server.listen(self._name):
            logger.warning("Can't listen for a second start: %s", self._server.errorString())
        return True

    def start_answering(self) -> None:
        """Call once the window exists; requests that came earlier are answered now."""
        if self._server is not None:
            self._server.newConnection.connect(self._on_connections)
            self._on_connections()

    def _on_connections(self) -> None:
        while (socket := self._server.nextPendingConnection()) is not None:
            socket.readyRead.connect(self._on_ready_read)
            socket.disconnected.connect(socket.deleteLater)
            if socket.canReadLine():
                self._answer(socket)

    def _on_ready_read(self) -> None:
        socket = self.sender()
        if socket.canReadLine():
            self._answer(socket)

    def _answer(self, socket: QLocalSocket) -> None:
        try:
            request = json.loads(bytes(socket.readLine().data()).decode("utf-8"))
            mode, path = request.get("mode"), request.get("path")
        except (ValueError, AttributeError):
            logger.warning("Ignored an unreadable request from a second start")
            return
        socket.write(b"ok\n")
        socket.flush()
        self.open_requested.emit(mode, path)

    def hand_over(self, mode: str | None, path: str | None, timeout_s: float = ANSWER_TIMEOUT_S) -> bool:
        """Ask the running app to come forward (and open something). False if it doesn't answer."""
        deadline = time.monotonic() + timeout_s
        while (left := deadline - time.monotonic()) > 0:
            socket = QLocalSocket()
            socket.connectToServer(self._name)
            if not socket.waitForConnected(int(left * 1000)):
                time.sleep(min(0.1, left))
                continue
            socket.write((json.dumps({"mode": mode, "path": path}) + "\n").encode("utf-8"))
            socket.flush()
            return socket.waitForReadyRead(max(1, int((deadline - time.monotonic()) * 1000)))
        return False

    def release(self) -> None:
        if self._server is not None:
            self._server.close()
            self._server = None
        self._lock.unlock()
