"""Run the app without tying up, or needing, a terminal.

``run_immersion.sh`` sets ``IMMERSION_DETACH=1``. From a terminal the app then restarts itself in
its own session, so the prompt returns and closing the terminal leaves the app open. Without a
terminal (the menu entry) it carries on in the same process. Either way raw output such as a crash
traceback goes to ``launcher.log``; the session logs are separate (``logging_config.py``).
"""

from __future__ import annotations

import os
import subprocess
import sys
from typing import TextIO

from immersion_app.core import paths

DETACH_ENV_VAR = "IMMERSION_DETACH"
LAUNCHER_LOG_NAME = "launcher.log"
MAX_LAUNCHER_LOG_BYTES = 1_000_000


def _open_launcher_log() -> TextIO:
    """Append, so the next start doesn't erase a crash; start over once the file is large."""
    paths.LOG_DIR.mkdir(parents=True, exist_ok=True)
    path = paths.LOG_DIR / LAUNCHER_LOG_NAME
    too_large = path.exists() and path.stat().st_size > MAX_LAUNCHER_LOG_BYTES
    return open(path, "w" if too_large else "a", encoding="utf-8", errors="replace", buffering=1)


def ensure_output_streams() -> None:
    """Give a process without a console (``pythonw``) somewhere to write."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    log = _open_launcher_log()
    sys.stdout = sys.stdout or log
    sys.stderr = sys.stderr or log


def _has_terminal() -> bool:
    return any(os.isatty(fd) for fd in (0, 1, 2))


def detach_if_requested(argv: list[str]) -> bool:
    """Return True if a detached copy of the app was started and this process should exit.

    Call it before creating the ``QApplication`` and after checking ``argv``, so that mistakes are
    still reported in the terminal.
    """
    # Removed so that the detached copy, and programs the app starts, don't see it.
    if os.environ.pop(DETACH_ENV_VAR, "") != "1":
        return False
    with _open_launcher_log() as log:
        if _has_terminal():
            subprocess.Popen(
                [sys.executable, "-m", "immersion_app.app", *argv],
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
                start_new_session=True,
            )
            return True
        # File descriptors rather than sys.stderr, so Qt's and other native messages are kept too.
        os.dup2(log.fileno(), 1)
        os.dup2(log.fileno(), 2)
    return False
