"""Whether Screen Miner can take pictures of other windows on this computer."""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping


def capture_problem(platform: str = "", environ: Mapping[str, str] | None = None) -> str:
    """A sentence for the user, or "" if capturing works. Pasting and typing always do."""
    platform = platform or sys.platform
    environ = os.environ if environ is None else environ
    if platform == "darwin":
        return "Capturing the screen isn't available on Mac yet."
    if platform.startswith("linux"):
        session = environ.get("XDG_SESSION_TYPE", "").lower()
        if session == "wayland" or (session != "x11" and environ.get("WAYLAND_DISPLAY")):
            return "Capturing the screen doesn't work on Wayland."
    return ""
