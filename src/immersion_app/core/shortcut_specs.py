"""Every keyboard shortcut of the main window: what it is called, where it works and its usual keys.

No Qt here, so the settings CLI can use it.
"""

from __future__ import annotations

from dataclasses import dataclass

ANYWHERE, READING, VIDEO = "global", "pdf", "video"
CONTEXT_LABELS = {ANYWHERE: "Everywhere", READING: "Reading", VIDEO: "Video"}


@dataclass(frozen=True)
class ShortcutSpec:
    id: str
    context: str
    label: str
    keys: str
    fixed: bool = False  # shown to the user, but can't be changed


SHORTCUTS = (
    ShortcutSpec("mode-reading", ANYWHERE, "Switch to Reading", "Ctrl+1", fixed=True),
    ShortcutSpec("mode-video", ANYWHERE, "Switch to Video", "Ctrl+2", fixed=True),
    ShortcutSpec("mode-screen", ANYWHERE, "Switch to Screen Miner", "Ctrl+3", fixed=True),
    ShortcutSpec("mode-lookup", ANYWHERE, "Switch to Lookup", "Ctrl+4", fixed=True),
    ShortcutSpec("close", ANYWHERE, "Close the translation, or leave fullscreen", "Esc", fixed=True),
    ShortcutSpec("add-card", ANYWHERE, "Add the card", "Ctrl+Return"),
    ShortcutSpec("queue-card", ANYWHERE, "Keep the card for later", "Ctrl+Shift+Return"),
    ShortcutSpec("edit-card", ANYWHERE, "Edit the card first", "Ctrl+E"),
    ShortcutSpec("open", ANYWHERE, "Open a file", "Ctrl+O"),
    ShortcutSpec("load-subtitles", ANYWHERE, "Load subtitles", "Ctrl+L"),
    ShortcutSpec("settings", ANYWHERE, "Settings", "Ctrl+,"),
    ShortcutSpec("fullscreen", ANYWHERE, "Fullscreen", "F11"),
    ShortcutSpec("fullscreen-2", ANYWHERE, "Fullscreen (second key)", "F"),
    ShortcutSpec("quick-add", READING, "Add the card (second key)", "Ctrl+Space"),
    ShortcutSpec("previous-page", READING, "Previous page", "Left"),
    ShortcutSpec("next-page", READING, "Next page", "Right"),
    ShortcutSpec("contents", READING, "Contents and bookmarks", "Ctrl+B"),
    ShortcutSpec("bookmark", READING, "Bookmark this page", "Ctrl+D"),
    ShortcutSpec("complete-page", READING, "Mark the page complete", "Ctrl+M"),
    ShortcutSpec("find", READING, "Find in the book", "Ctrl+F"),
    ShortcutSpec("zoom-in", READING, "Zoom in", "Ctrl+="),
    ShortcutSpec("zoom-out", READING, "Zoom out", "Ctrl+-"),
    ShortcutSpec("fit-width", READING, "Fit to width", "Ctrl+0"),
    ShortcutSpec("play-pause", VIDEO, "Play or pause", "Space"),
    ShortcutSpec("back", VIDEO, "Back 5 seconds", "Left"),
    ShortcutSpec("forward", VIDEO, "Forward 5 seconds", "Right"),
    ShortcutSpec("previous-subtitle", VIDEO, "Previous subtitle", "Shift+Left"),
    ShortcutSpec("next-subtitle", VIDEO, "Next subtitle", "Shift+Right"),
    ShortcutSpec("replay-subtitle", VIDEO, "Replay the subtitle", "R"),
    ShortcutSpec("subtitles-earlier", VIDEO, "Subtitles half a second earlier", "Ctrl+Left"),
    ShortcutSpec("subtitles-later", VIDEO, "Subtitles half a second later", "Ctrl+Right"),
    ShortcutSpec("larger", VIDEO, "Larger subtitles", "Ctrl+="),
    ShortcutSpec("smaller", VIDEO, "Smaller subtitles", "Ctrl+-"),
)
_BY_ID = {spec.id: spec for spec in SHORTCUTS}


def clean_overrides(raw) -> dict[str, str]:
    """Keep only changed keys of shortcuts that exist. Empty keys switch a shortcut off."""
    if not isinstance(raw, dict):
        return {}
    return {name: keys.strip() for name, keys in raw.items()
            if name in _BY_ID and not _BY_ID[name].fixed and isinstance(keys, str) and keys.strip() != _BY_ID[name].keys}


def all_keys(overrides: dict[str, str]) -> dict[str, str]:
    return {spec.id: overrides.get(spec.id, spec.keys) for spec in SHORTCUTS}


def conflicts(overrides: dict[str, str]) -> list[tuple[ShortcutSpec, ShortcutSpec]]:
    """Pairs that use the same keys in the same place; Qt runs neither of them."""
    keys = {name: value.lower() for name, value in all_keys(overrides).items()}
    return [
        (one, other)
        for index, one in enumerate(SHORTCUTS) for other in SHORTCUTS[index + 1:]
        if keys[one.id] and keys[one.id] == keys[other.id]
        and (one.context == other.context or ANYWHERE in (one.context, other.context))
    ]


def parse_overrides(text: str) -> dict[str, str]:
    """``"add-card=Ctrl+D find="`` from the settings CLI. Raises ``ValueError``."""
    overrides = {}
    for part in text.split():
        name, separator, keys = part.partition("=")
        if not separator or name not in _BY_ID or _BY_ID[name].fixed:
            names = ", ".join(spec.id for spec in SHORTCUTS if not spec.fixed)
            raise ValueError(f"expected name=keys, e.g. add-card=Ctrl+D (names: {names})")
        overrides[name] = keys
    overrides = clean_overrides(overrides)
    if problems := conflicts(overrides):
        one, other = problems[0]
        raise ValueError(f"'{one.id}' and '{other.id}' would use the same keys")
    return overrides
