from __future__ import annotations

import logging
from dataclasses import replace

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QMessageBox

from immersion_app.core.mining_card import MiningCard, source_tag
from immersion_app.core.paths import PROCESSED_LOG_PATH
from immersion_app.core.queue_store import load_queue_entries
from immersion_app.gui.widgets.card_edit_dialog import CardEditDialog

logger = logging.getLogger(__name__)


class MiningController(QObject):
    editing_started = Signal()
    editing_finished = Signal()

    def __init__(self, window, selection_state, translation_service, anki_service, anki_analytics, parent=None):
        super().__init__(parent)
        self.window = window
        self.selection = selection_state
        self.translation_service = translation_service
        self.anki_service = anki_service
        self.anki_analytics = anki_analytics
        self.current_request_id = 0
        self._pending_translation_text = ""
        self._add_in_flight = False
        self._queue_processing = False
        self.edit_dialog: CardEditDialog | None = None

        self.selection.selection_changed.connect(self.window._update_selection_panel)
        self.selection.selection_changed.connect(self.window._update_action_buttons)
        self.translation_service.translation_ready.connect(self._on_translation_ready)
        self.translation_service.translation_failed.connect(self._on_translation_failed)
        self.translation_service.alternatives_ready.connect(self._on_alternatives_ready)
        self.translation_service.batch_failed.connect(lambda message: logger.warning("Batch translation prefetch failed: %s", message))
        self.anki_service.card_added.connect(self._record_card_added)
        self.anki_service.card_added.connect(self._on_card_added)
        self.anki_service.queue_entry_added.connect(self._on_queue_entry_added)
        self.anki_service.card_add_failed.connect(self._on_card_add_failed)
        self.anki_service.card_queued.connect(self._on_card_queued)
        self.anki_service.queue_entries_processed.connect(self._on_queue_entries_processed)
        self.anki_service.queue_processing_failed.connect(self._on_queue_processing_failed)
        self.selection.cleared.connect(self._invalidate_translation)

    def set_languages(self, learning_language: str, native_language: str):
        self.translation_service.set_languages(learning_language, native_language)

    def set_translation_mode(self, mode: str):
        self.translation_service.set_mode(mode)

    def request_translation(self, text: str):
        if not text:
            return
        self._pending_translation_text = text
        cached = self.translation_service.cached_translation(text)
        if cached is not None:
            self.selection.set_translation(cached)
            self.translation_service.alternatives_async(text)
            return
        request_id = self.translation_service.translate_async(text, visible=True)
        if request_id is None:
            return
        if request_id != 0:
            self.current_request_id = request_id
            self.selection.set_translation_pending()
        self.translation_service.alternatives_async(text)

    def retry_translation(self):
        """Translate the selection again after a failure."""
        if self.selection.translation_error is not None:
            self.request_translation(self._pending_translation_text or self.selection.word)

    def choose_translation(self, translation: str):
        """Use an alternative as the selection's translation (and so on its card)."""
        self.current_request_id = 0
        self._pending_translation_text = ""  # a late main result must not overwrite the choice
        self.selection.set_translation(translation)

    def _on_alternatives_ready(self, source_text: str, alternatives: list):
        if source_text == self._pending_translation_text:
            self.selection.set_alternatives(alternatives)

    def prefetch_translations(self, texts: list[str]):
        self.translation_service.prefetch_async(texts)

    def submit_manual_word(self, text: str):
        text = text.strip()
        if not text:
            self.selection.clear_all()
            return
        self.selection.set_manual_word(text)
        self.request_translation(text)

    def cancel_translation(self):
        """Drop a pending translation; its late result is ignored."""
        self._invalidate_translation()

    def _invalidate_translation(self):
        self.current_request_id = 0
        self._pending_translation_text = ""

    def clear_selection(self):
        self.selection.clear_all()

    def card(self):
        source = self.window.current_source_name
        tag = source_tag(source)
        return MiningCard(
            word=self.selection.word,
            sentence=self.selection.sentence or self.selection.word,
            translation=self.selection.translation,
            source_name=source,
            source_type=self._source_type(),
            location=self.window.current_source_location,
            tags=[tag] if tag else [],
        )

    def queue_payload(self):
        return self.card().queue_payload()

    def _has_usable_translation(self) -> bool:
        return bool(self.selection.word and self.card().usable)

    def _submit(self, *, queue_only=False):
        if self._has_usable_translation():
            self._submit_card(self.card(), queue_only=queue_only)

    def _submit_card(self, card: MiningCard, *, queue_only=False):
        if self._add_in_flight:
            return
        self._add_in_flight = True
        self.window._set_status("Saving card…" if queue_only else "Adding to Anki…")
        if not self.anki_service.submit_card_async(card, origin="viewer", queue_only=queue_only):
            self._add_in_flight = False

    def add_now(self):
        self._submit()

    def add_to_queue(self):
        self._submit(queue_only=True)

    def edit_card(self):
        """Let the user change the selection's card before adding it. Also works without a translation."""
        if not self.selection.word or self.selection.translation_pending or self.edit_dialog is not None:
            return
        card = self.card()  # a snapshot: a playing video may move on to the next line
        translation = "" if self.selection.translation_error is not None else card.translation
        dialog = CardEditDialog(self.window, word=card.word, sentence=card.sentence, translation=translation)
        dialog.save_requested.connect(
            lambda sentence, text: self._submit_card(replace(card, sentence=sentence, translation=text))
        )
        dialog.finished.connect(self._on_edit_finished)
        self.edit_dialog = dialog
        self.window._close_popover()
        self.editing_started.emit()
        dialog.open()

    def _on_edit_finished(self, result: int):
        dialog, self.edit_dialog = self.edit_dialog, None
        dialog.deleteLater()
        if result != CardEditDialog.DialogCode.Accepted:
            self.window._update_selection_panel()  # bring the translation back
        self.editing_finished.emit()

    def _record_card_added(self, result: dict):
        self.window._record_successful_card_add(result["word"])

    def _on_queue_entry_added(self, payload):
        self.window._refresh_queue_summary()

    def _on_card_added(self, result: dict):
        if result.get("origin") != "viewer":
            return
        self._add_in_flight = False
        self.window._show_card_feedback("Added to Anki", result, "added")
        self.window._close_popover()

    def _on_card_queued(self, result: dict, reason: str):
        if result.get("origin") != "viewer":
            return
        self._add_in_flight = False
        title = "Queued for later" if reason else "Saved to queue"
        self.window._show_card_feedback(title, result["queue_payload"], "queued", reason=reason)

    def _on_card_add_failed(self, payload: dict, message: str, is_connection_error: bool):
        if payload.get("origin") != "viewer":
            return
        self._add_in_flight = False
        QMessageBox.critical(self.window, "Card Save Failed", message)

    def process_queue(self):
        """Send all queued cards to Anki on a worker thread."""
        if self._queue_processing:
            return
        entries_count = len(load_queue_entries())
        if not entries_count:
            QMessageBox.information(self.window, "Queue Empty", "No queued cards found.")
            return
        if not self.anki_service.is_connected:
            QMessageBox.warning(self.window, "Anki Not Connected", "AnkiConnect is not available.")
            return
        self._queue_processing = True
        self.window._set_status(f"Sending {entries_count} queued card(s) to Anki…")
        self.anki_service.process_queue_async()

    def _on_queue_processing_failed(self, message):
        self._queue_processing = False
        QMessageBox.critical(self.window, "Queue Processing Failed", message)

    def _on_queue_entries_processed(self, successful_entries: list, failed_entries: list):
        was_user_request = self._queue_processing
        self._queue_processing = False
        for entry in successful_entries:
            self.window._record_successful_card_add(entry["word"])
        self.window._refresh_queue_summary()
        if hasattr(self.window, "queue_dialog") and self.window.queue_dialog is not None:
            self.window.queue_dialog.refresh(load_queue_entries())
        if not was_user_request:
            return
        QMessageBox.information(
            self.window,
            "Queue Processed",
            f"Added: {len(successful_entries)}\nFailed: {len(failed_entries)}\nLog: {PROCESSED_LOG_PATH}",
        )

    def _on_translation_ready(self, request_id: int, source_text: str, translated_text: str, visible: bool):
        if not visible:
            return
        if request_id and request_id != self.current_request_id:
            return
        if source_text != self._pending_translation_text:
            return
        self.selection.set_translation(translated_text)

    def _on_translation_failed(self, request_id: int, source_text: str, error_message: str, visible: bool):
        if not visible:
            return
        if request_id and request_id != self.current_request_id:
            return
        if source_text != self._pending_translation_text:
            return
        self.selection.set_translation_error(error_message)

    def _source_type(self) -> str:
        """Mode string, refined to the document kind ("pdf"/"epub") while reading a document."""
        source_type = self.window.mode_manager.mode_string()
        pdf_service = getattr(self.window, "pdf_service", None)
        if source_type == "pdf" and isinstance(getattr(pdf_service, "doc_kind", None), str):
            return pdf_service.doc_kind
        return source_type
