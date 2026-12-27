"""Whether a newer version has been released."""

from __future__ import annotations

import logging
import re

from PySide6.QtCore import QObject, QRunnable, Signal

from immersion_app import __version__

logger = logging.getLogger(__name__)

LATEST_URL = "https://api.github.com/repos/rcbowers/language-immersion-tools/releases/latest"
DOWNLOAD_URL = "https://github.com/rcbowers/language-immersion-tools/releases/latest"
_TIMEOUT_SECONDS = 10


def _numbers(version: str) -> tuple[int, ...] | None:
    match = re.fullmatch(r"v?(\d+(?:\.\d+)*)", version.strip())
    if match is None:
        return None
    numbers = [int(part) for part in match[1].split(".")]
    while numbers and not numbers[-1]:  # 1.0 is 1.0.0
        numbers.pop()
    return tuple(numbers)


def is_newer(tag: str, current: str = __version__) -> bool:
    """Tags that aren't plain version numbers (a beta, an Android release) don't count."""
    latest, mine = _numbers(tag), _numbers(current)
    return latest is not None and mine is not None and latest > mine


class _Signals(QObject):
    found = Signal(str)  # the version, without "v"


class UpdateCheckTask(QRunnable):
    def __init__(self):
        super().__init__()
        self.signals = _Signals()

    def run(self):
        import requests

        try:
            response = requests.get(LATEST_URL, timeout=_TIMEOUT_SECONDS, headers={"Accept": "application/vnd.github+json"})
            response.raise_for_status()
            tag = str(response.json().get("tag_name", ""))
        except (requests.RequestException, ValueError, AttributeError) as exc:  # offline is normal: say nothing
            logger.info("No update check: %s", type(exc).__name__)
            return
        if is_newer(tag):
            self.signals.found.emit(tag.lstrip("v"))
