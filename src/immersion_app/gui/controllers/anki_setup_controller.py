"""Turns the state of Anki into one clear next step, and carries that step out."""

from __future__ import annotations

import logging

from PySide6.QtCore import QObject, QThreadPool, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QMessageBox

from immersion_app.core.anki import (
    ANKICONNECT_ADDON_CODE,
    find_anki_executable,
    get_anki_settings,
    start_anki_if_needed,
)
from immersion_app.core.anki_guide import CHECKING, STARTING, AnkiAction, AnkiGuide, anki_guide
from immersion_app.core.lookup_tasks import LookupTask

logger = logging.getLogger(__name__)

ANKI_DOWNLOAD_URL = "https://apps.ankiweb.net"


class AnkiSetupController(QObject):
    guide_changed = Signal(object)  # AnkiGuide
    settings_requested = Signal()

    def __init__(self, window, anki_service, thread_pool: QThreadPool | None = None):
        super().__init__(window)
        self.window = window
        self.anki_service = anki_service
        self._thread_pool = thread_pool or QThreadPool.globalInstance()
        self._starting = False
        self.guide: AnkiGuide = CHECKING
        anki_service.status_check_started.connect(self._on_check_started)
        anki_service.setup_status_changed.connect(self._on_status_changed)
        anki_service.deck_create_failed.connect(self._on_deck_create_failed)

    # ---- state ---------------------------------------------------------
    def _set_guide(self, guide: AnkiGuide) -> None:
        self.guide = guide
        self.guide_changed.emit(guide)

    def _on_check_started(self, _request_id: int) -> None:
        if not self._starting:
            self._set_guide(CHECKING)

    def _on_status_changed(self, status) -> None:
        if status.connected:
            self._starting = False
        if not self._starting:
            self.refresh()

    def refresh(self) -> None:
        """Say it again, e.g. after the deck was changed in Settings."""
        can_start = find_anki_executable() is not None
        self._set_guide(anki_guide(self.anki_service.setup_status, get_anki_settings(), can_start=can_start))

    # ---- the step that fixes it ------------------------------------------
    def fix(self) -> None:
        """Do what the current guide's button says."""
        if self._starting:
            return
        steps = {
            AnkiAction.START: self.start_anki,
            AnkiAction.GET_ANKI: self._open_download_page,
            AnkiAction.GET_ADDON: self._explain_addon,
            AnkiAction.CREATE_DECK: self.anki_service.create_deck_async,
            AnkiAction.SETTINGS: self.settings_requested.emit,
        }
        steps.get(self.guide.action, self.anki_service.refresh_connection)()

    def start_anki(self) -> None:
        if self._starting:
            return
        self._starting = True
        self._set_guide(STARTING)
        task = LookupTask(0, start_anki_if_needed)  # waits until AnkiConnect answers
        task.signals.finished.connect(self._on_started)
        task.signals.failed.connect(self._on_start_failed)
        self._thread_pool.start(task)

    def _on_started(self, _task_id: int, _launched) -> None:
        self._starting = False
        self.anki_service.refresh_connection()

    def _on_start_failed(self, _task_id: int, message: str) -> None:
        # Not an error dialog: Anki may only be waiting for a profile, and the next check will tell.
        logger.warning("Starting Anki: %s", message)
        self._starting = False
        self.anki_service.refresh_connection()

    @staticmethod
    def _open_download_page() -> None:
        QDesktopServices.openUrl(QUrl(ANKI_DOWNLOAD_URL))

    def _explain_addon(self) -> None:
        QGuiApplication.clipboard().setText(ANKICONNECT_ADDON_CODE)
        box = QMessageBox(self.window)
        box.setWindowTitle("Install AnkiConnect")
        box.setText("AnkiConnect is a free Anki add-on that lets this app add cards.")
        box.setInformativeText(
            "If Anki is asking for a profile, choose one first: that may be all it needs. Otherwise:\n\n"
            "1. In Anki, choose Tools → Add-ons → Get Add-ons…\n"
            f"2. Paste the code {ANKICONNECT_ADDON_CODE} (already copied) and press OK.\n"
            "3. Close Anki and open it again.\n\n"
            "This app notices by itself when it works."
        )
        box.setStandardButtons(QMessageBox.StandardButton.Ok)
        box.finished.connect(box.deleteLater)
        box.open()

    def _on_deck_create_failed(self, message: str) -> None:
        self.window._set_status(f"The deck could not be created: {message}", "error")
