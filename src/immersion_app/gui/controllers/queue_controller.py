"""The queue of cards waiting for Anki: its window, and sending, editing and deleting cards."""

from __future__ import annotations

import logging

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QMessageBox

from immersion_app.core.queue_store import load_queue_entries, remove_queue_entry, replace_queue_entry
from immersion_app.gui.widgets.card_edit_dialog import CardEditDialog
from immersion_app.gui.widgets.queue_dialog import QueueDialog

logger = logging.getLogger(__name__)


def _cards(count: int) -> str:
    return "1 card" if count == 1 else f"{count} cards"


class QueueController(QObject):
    count_changed = Signal(int)

    def __init__(self, window, anki_service, setup_controller):
        super().__init__(window if isinstance(window, QObject) else None)
        self.window = window
        self.anki_service = anki_service
        self.setup = setup_controller
        self.dialog: QueueDialog | None = None
        self.edit_dialog: CardEditDialog | None = None
        anki_service.queue_processing_started.connect(self._on_started)
        anki_service.queue_entry_added.connect(self._on_entry_added)
        anki_service.queue_entries_processed.connect(self._on_processed)
        anki_service.queue_processing_failed.connect(self._on_failed)
        anki_service.card_removed.connect(self._on_entry_added)
        setup_controller.guide_changed.connect(self._on_guide_changed)

    # ---- window ----------------------------------------------------------
    def show(self) -> None:
        if self.dialog is None:
            self.dialog = QueueDialog(self.window)
            self.dialog.send_requested.connect(self.send)
            self.dialog.edit_requested.connect(self.edit)
            self.dialog.delete_requested.connect(self.delete)
            self.dialog.fix_requested.connect(self.setup.fix)
        self.dialog.set_guide(self.setup.guide)
        self.dialog.set_busy(self.anki_service.processing_queue)
        self.dialog.set_message("")
        self.refresh()
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()

    def refresh(self) -> None:
        entries = load_queue_entries()
        self.count_changed.emit(len(entries))
        if self.dialog is not None:
            self.dialog.refresh(entries)

    def refresh_theme(self) -> None:
        if self.dialog is not None:
            self.dialog.refresh_theme()

    def _on_entry_added(self, _payload) -> None:
        self.refresh()

    def _on_guide_changed(self, guide) -> None:
        if self.dialog is not None:
            self.dialog.set_guide(guide)

    # ---- sending -----------------------------------------------------------
    def send(self, entries: list[dict] | None = None) -> None:
        """Send ``entries`` (default: every queued card) to Anki in the background."""
        if self.anki_service.processing_queue:
            return
        if not self.anki_service.is_connected:
            self._report(self.setup.guide.detail, "warning")
            return
        count = len(load_queue_entries()) if entries is None else len(entries)
        if not count:
            self._report("No cards are waiting.", "info")
            return
        self._report(f"Sending {_cards(count)} to Anki…", "info")
        self.anki_service.process_queue_async(None if entries is None else lambda entry: entry in entries)

    def _on_started(self) -> None:
        if self.dialog is not None:
            self.dialog.set_busy(True)

    def _on_processed(self, successful: list, failed: list) -> None:
        for entry in successful:
            self.window._record_successful_card_add(entry["word"])
        self._finish_sending()
        if failed:
            sent = f"{_cards(len(successful))} added to Anki. " if successful else ""
            hint = "The reason is shown with each card." if self.dialog is not None and self.dialog.isVisible() else (
                "Open the waiting cards to see why.")
            self._report(f"{sent}{_cards(len(failed))} could not be added. {hint}", "warning")
        elif successful:
            self._report(f"{_cards(len(successful))} added to Anki.", "info")

    def _on_failed(self, message: str) -> None:
        self._finish_sending()
        self._report(f"The waiting cards could not be sent: {message}", "error")

    def _finish_sending(self) -> None:
        self.refresh()
        if self.dialog is not None:
            self.dialog.set_busy(False)

    # ---- changing cards ------------------------------------------------------
    def edit(self, entry: dict) -> None:
        if self.edit_dialog is not None:
            return
        dialog = CardEditDialog(self.dialog, word=entry.get("word", ""), sentence=entry.get("sentence", ""),
                                translation=entry.get("translation", ""), save_text="Save")
        dialog.save_requested.connect(lambda sentence, translation: self._save(entry, sentence, translation))
        dialog.finished.connect(self._on_edit_finished)
        self.edit_dialog = dialog
        dialog.open()

    def _on_edit_finished(self, _result: int) -> None:
        dialog, self.edit_dialog = self.edit_dialog, None
        dialog.deleteLater()

    def _save(self, entry: dict, sentence: str, translation: str) -> None:
        edited = {**entry, "sentence": sentence, "translation": translation}
        edited.pop("error", None)
        if sentence != entry.get("sentence"):
            edited.pop("word_span", None)  # the word has moved; mark it wherever it occurs
        self._change([(entry, edited)])

    def delete(self, entries: list[dict]) -> None:
        question = "Delete this card?" if len(entries) == 1 else f"Delete these {len(entries)} cards?"
        answer = QMessageBox.question(self.dialog, "Delete cards", f"{question}\n\nNothing is deleted from Anki.")
        if answer == QMessageBox.StandardButton.Yes:
            self._change([(entry, None) for entry in entries])

    def _change(self, changes: list[tuple[dict, dict | None]]) -> None:
        if self.anki_service.processing_queue:  # started by itself while the dialog was open
            self._report("The waiting cards are being sent to Anki. Try again in a moment.", "warning")
            return
        try:
            done = [
                remove_queue_entry(entry) if replacement is None else replace_queue_entry(entry, replacement)
                for entry, replacement in changes
            ]
        except Exception as exc:
            logger.error("Changing the queue failed: %s", exc)
            self._report(f"The waiting cards could not be changed: {exc}", "error")
        else:
            missing = done.count(False)
            self._report(f"{_cards(missing)} had already been sent or changed." if missing else "", "warning")
        self.refresh()

    # ---- messages --------------------------------------------------------------
    def _report(self, message: str, level: str) -> None:
        """In the queue window if it is open, else in the main window."""
        if self.dialog is not None and self.dialog.isVisible():
            self.dialog.set_message(message, "muted" if level == "info" else level)
        elif message:
            self.window._set_status(message, level)

