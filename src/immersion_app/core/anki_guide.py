"""What stands between the user and their first card, and the one step that fixes it."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto

from immersion_app.core.anki import ANKICONNECT_ADDON_CODE, AnkiSettings, AnkiSetupStatus


class AnkiState(Enum):
    CHECKING = auto()
    STARTING = auto()
    NOT_FOUND = auto()  # closed, and no Anki to start on this computer
    CLOSED = auto()
    ADDON_MISSING = auto()
    DECK_MISSING = auto()
    CARD_FORMAT = auto()  # the note type or its fields don't exist
    READY = auto()


class AnkiAction(Enum):
    GET_ANKI = auto()
    START = auto()
    GET_ADDON = auto()
    CREATE_DECK = auto()
    SETTINGS = auto()


@dataclass(frozen=True)
class AnkiGuide:
    state: AnkiState
    label: str  # a word or two, for the status bar
    detail: str  # one or two sentences
    action: AnkiAction | None = None
    button: str = ""

    @property
    def level(self) -> str:
        """``ok``, ``checking``, ``warning`` or ``error``."""
        if self.state == AnkiState.READY:
            return "ok"
        if self.state in (AnkiState.CHECKING, AnkiState.STARTING):
            return "checking"
        return "warning" if self.state in (AnkiState.DECK_MISSING, AnkiState.CARD_FORMAT) else "error"


CHECKING = AnkiGuide(AnkiState.CHECKING, "Checking…", "Checking for Anki…")
STARTING = AnkiGuide(AnkiState.STARTING, "Starting…", "Starting Anki. If it asks, choose your profile.")


def anki_guide(status: AnkiSetupStatus | None, settings: AnkiSettings, *, can_start: bool) -> AnkiGuide:
    """``can_start``: whether an Anki program was found on this computer."""
    if status is None:
        return CHECKING
    if status.ok:
        return AnkiGuide(AnkiState.READY, "Ready ✓", f"Cards go to the “{settings.deck_name}” deck.")
    if not status.connected:
        if status.anki_running:
            return AnkiGuide(
                AnkiState.ADDON_MISSING, "Add-on missing",
                f"Anki is open but not answering. It needs the free AnkiConnect add-on ({ANKICONNECT_ADDON_CODE}).",
                AnkiAction.GET_ADDON, "Get add-on",
            )
        if can_start:
            return AnkiGuide(AnkiState.CLOSED, "Closed", "Anki is closed. New cards wait in a queue until it opens.",
                             AnkiAction.START, "Start Anki")
        return AnkiGuide(AnkiState.NOT_FOUND, "Not found",
                         "Anki isn't open, and it wasn't found on this computer. It's a free flashcard program.",
                         AnkiAction.GET_ANKI, "Get Anki")
    if not status.deck_exists:
        return AnkiGuide(AnkiState.DECK_MISSING, "Deck missing",
                         f"Anki is open, but it has no deck called “{settings.deck_name}” yet.",
                         AnkiAction.CREATE_DECK, "Create deck")
    if not status.note_type_exists:
        detail = f"Anki has no note type called “{settings.note_type}”. Choose another in Settings."
    else:
        fields = ", ".join(f"“{name}”" for name in status.missing_fields)
        detail = f"The note type “{settings.note_type}” has no field {fields}. Choose another in Settings."
    return AnkiGuide(AnkiState.CARD_FORMAT, "Check settings", detail, AnkiAction.SETTINGS, "Settings…")
