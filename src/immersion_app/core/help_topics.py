"""What the help window lists for each mode: gestures, colours and keyboard shortcuts."""

from __future__ import annotations

from immersion_app.core.mode import WorkspaceMode
from immersion_app.core.screen_miner_settings import PASTE_HOTKEY
from immersion_app.core.shortcut_specs import ANYWHERE, LOOKUP, READING, SHORTCUTS, VIDEO, current_keys, readable

Section = tuple[str, tuple[tuple[str, str], ...]]  # title, (how, what)

_COLOURS = ("Word colours", (
    ("New", "Not in your Anki deck yet"),
    ("Learning", "Already on a card in your Anki deck"),
    ("Selected", "The word or phrase you picked"),
))
_GESTURES: dict[WorkspaceMode, Section] = {
    WorkspaceMode.WELCOME: ("Mouse", (
        ("Drop a file on the window", "Open it"),
        ("Right-click a file in the library", "Remove it from the library"),
    )),
    WorkspaceMode.PDF: ("Mouse and touch", (
        ("Click or tap a word", "Translate it"),
        ("Shift+click another word", "Select everything from the first word to this one"),
        ("Hold Ctrl and point at words", "Translate them without clicking"),
        ("Double-tap and drag", "Select a phrase with your finger"),
        ("Pinch with two fingers", "Zoom"),
        ("Click beside the text", "Close the translation"),
    )),
    WorkspaceMode.VIDEO: ("Mouse and touch", (
        ("Click or tap a word in the subtitle", "Translate it. The video pauses until you close the translation"),
        ("Shift+click another word", "Select everything from the first word to this one"),
        ("Double-tap and drag", "Select a phrase with your finger"),
        ("Click the picture", "Close the translation"),
    )),
    WorkspaceMode.LOOKUP: ("How it works", (
        ("Type a word and press Enter", "Translate it"),
        ("Find example sentences in a book…", "Look the word up in a book or subtitles, and put its sentence on the card"),
    )),
}
_SCREEN = (
    ("{hotkey}", "Capture text on screen (works from any window)"),
    ("L", "Capture text: drag a box over it"),
    (PASTE_HOTKEY, "Translate the copied text (works from any window)"),
    ("Ctrl+V", "Paste text instead of capturing it"),
    ("T, then Enter", "Type text to translate (Shift+Enter: new line)"),
    ("Delete", "Clear the line"),
    ("Click, or ← and →", "Select a word"),
    ("Shift+click, or Shift+← and Shift+→", "Extend to a phrase"),
    ("Ctrl+Enter", "Add the card (no word selected: the whole line)"),
    ("E, then Enter", "Fix the recognised text"),
    ("H", "Hide to a tab on the screen edge (click it to come back)"),
    ("Esc", "Cancel editing, clear the selection or remove the line"),
    ("Ctrl+,", "Settings"),
    ("Ctrl+1, 2 or 4", "Switch to Reading, Video or Lookup"),
    ("Ctrl+Q", "Return to the start page"),
    ("F1", "Show this help"),
)
_CONTEXTS = {WorkspaceMode.PDF: READING, WorkspaceMode.VIDEO: VIDEO, WorkspaceMode.LOOKUP: LOOKUP}
MODE_NAMES = {WorkspaceMode.WELCOME: "Start page", WorkspaceMode.PDF: "Reading", WorkspaceMode.VIDEO: "Video",
              WorkspaceMode.LOOKUP: "Lookup", WorkspaceMode.SCREEN: "Screen Miner"}


def help_sections(mode: WorkspaceMode, *, hotkey: str = "") -> list[Section]:
    if mode == WorkspaceMode.SCREEN:
        return [("Keyboard and mouse", tuple(
            (keys.format(hotkey=hotkey), what) for keys, what in _SCREEN if hotkey or keys != "{hotkey}"))]
    sections = [_GESTURES[mode]]
    if mode in _CONTEXTS:
        sections.append(("Keyboard", _shortcuts(_CONTEXTS[mode])))
    if mode in (WorkspaceMode.PDF, WorkspaceMode.VIDEO):
        sections.append(_COLOURS)
    sections.append(("Keyboard, everywhere", _shortcuts(ANYWHERE)))
    return sections


def _shortcuts(context: str) -> tuple[tuple[str, str], ...]:
    keys = current_keys()
    return tuple((readable(keys[spec.id]), spec.label) for spec in SHORTCUTS if spec.context == context and keys[spec.id])


def matching(sections: list[Section], query: str) -> list[Section]:
    """The rows that contain every word of ``query``."""
    words = query.casefold().split()
    found = [(title, tuple(row for row in rows if all(word in " ".join(row).casefold() for word in words)))
             for title, rows in sections]
    return [(title, rows) for title, rows in found if rows]
