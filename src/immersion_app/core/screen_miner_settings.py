"""Screen Miner's own preferences (hotkey, window position, invisible colors, what is on the screen).

Kept in a separate file so the main app, which rewrites the shared user-data file
from memory, can't undo them.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import logging
import os
from pathlib import Path

from immersion_app.core.paths import STATE_DIR

logger = logging.getLogger(__name__)

SETTINGS_PATH = STATE_DIR / "screen_miner.json"
DEFAULT_HOTKEY = "Ctrl+Shift+Space"
PASTE_HOTKEY = "Ctrl+Alt+V"  # fixed; pastes the clipboard from any window

_MODIFIERS = ("ctrl", "shift", "alt", "super")
# Hotkey name -> X11 keysym name.
_NAMED_KEYS = {
    "space": "space", "enter": "Return", "tab": "Tab", "insert": "Insert", "home": "Home", "end": "End",
    "page_up": "Prior", "page_down": "Next", "pause": "Pause", "print_screen": "Print",
    **{f"f{number}": f"F{number}" for number in range(1, 13)},
}


def parse_hotkey(hotkey: str) -> tuple[tuple[str, ...], str]:
    """``Ctrl+Shift+Space`` -> ``(("ctrl", "shift"), "space")``. Raises ``ValueError``.

    The key is an X11 keysym name. A plain letter or space needs a modifier, or
    typing would trigger captures.
    """
    parts = [part.strip().lower().replace(" ", "_") for part in hotkey.split("+")]
    modifiers, key = tuple(parts[:-1]), parts[-1]
    if any(part not in _MODIFIERS for part in modifiers) or len(set(modifiers)) != len(modifiers):
        raise ValueError(f"Unrecognised hotkey '{hotkey}' (example: {DEFAULT_HOTKEY})")
    function_key = key[:1] == "f" and key[1:].isdigit()
    if key in _NAMED_KEYS:
        keysym = _NAMED_KEYS[key]
    elif len(key) == 1 and key.isascii() and key.isalnum():
        keysym = key
    else:
        raise ValueError(f"Unrecognised hotkey '{hotkey}' (example: {DEFAULT_HOTKEY})")
    if not function_key and not set(modifiers) - {"shift"}:
        raise ValueError("The hotkey needs Ctrl, Alt or Super (or be a function key)")
    return modifiers, keysym


@dataclass
class ScreenMinerSettings:
    hotkey: str = DEFAULT_HOTKEY
    geometry: list[int] | None = None  # x, y, width, height
    invisible: bool = False  # transparent window showing only the lines until hovered
    title: str = ""  # what is being played or watched, for the study time and the immersion log

    @classmethod
    def load(cls, path: Path | None = None) -> "ScreenMinerSettings":
        try:
            data = json.loads((path or SETTINGS_PATH).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(data, dict):
            return cls()
        geometry = data.get("geometry")
        if not (isinstance(geometry, list) and len(geometry) == 4 and all(isinstance(v, int) for v in geometry)):
            geometry = None
        return cls(hotkey=str(data.get("hotkey") or DEFAULT_HOTKEY), geometry=geometry,
                   invisible=data.get("invisible") is True, title=str(data.get("title") or ""))

    def save(self, path: Path | None = None) -> None:
        target = path or SETTINGS_PATH
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            temp = target.with_suffix(".tmp")
            temp.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
            os.replace(temp, target)
        except OSError as exc:
            logger.warning("Could not save Screen Miner settings: %s", exc)
