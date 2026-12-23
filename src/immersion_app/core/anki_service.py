"""Core service for async Anki connection state and queue operations."""

from __future__ import annotations

import logging

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from immersion_app.core.anki import AnkiSetupStatus, add_anki_card, check_anki_setup, fetch_deck_words
from immersion_app.core.mining_card import MiningCard, SentenceCounter
from immersion_app.core.paths import PROCESSED_LOG_PATH
from immersion_app.core.signals import safe_emit
from immersion_app.core.queue_store import append_processed_log, append_queue_entry, load_queue_entries, save_queue_entries, queue_lock

logger = logging.getLogger(__name__)


def _card_options(entry: dict) -> dict:
    """Optional ``add_anki_card`` arguments carried by a card payload or queue entry."""
    options = {}
    if entry.get("tags"):
        options["extra_tags"] = entry["tags"]
    if entry.get("word_span"):
        options["word_span"] = entry["word_span"]
    return options


class AnkiStatusTaskSignals(QObject):
    finished = Signal(int, bool, object, object)  # (request_id, ready, words, AnkiSetupStatus)
    failed = Signal(int, str)


class AnkiStatusTask(QRunnable):
    def __init__(self, request_id: int):
        super().__init__()
        self.request_id = request_id
        self.signals = AnkiStatusTaskSignals()

    def run(self):
        try:
            status = check_anki_setup()
            words = fetch_deck_words() if status.ok else None
        except Exception as exc:
            logger.error("Anki status task failed (request_id=%s): %s", self.request_id, exc, exc_info=True)
            safe_emit(self.signals.failed, self.request_id, str(exc))
            return
        if not status.ok:
            logger.warning("Anki not ready: %s", status.message)
        safe_emit(self.signals.finished, self.request_id, status.ok, words, status)


class AnkiAddTaskSignals(QObject):
    finished = Signal(object)
    failed = Signal(object, str, bool)  # (payload, error message, is_connection_error)
    queued = Signal(object, str)


class AnkiAddTask(QRunnable):
    def __init__(self, payload: dict, *, queue_only: bool = False, queue_reason: str = ""):
        super().__init__()
        self.payload = payload
        self.queue_only = queue_only
        self.queue_reason = queue_reason
        self.signals = AnkiAddTaskSignals()

    def _queue(self, reason: str):
        try:
            append_queue_entry(self.payload["queue_payload"])
        except Exception as exc:
            safe_emit(self.signals.failed, self.payload, f"Queue write failed: {exc}", False)
            return
        safe_emit(self.signals.queued, self.payload, reason)

    def run(self):
        if self.queue_only:
            self._queue(self.queue_reason)
            return
        try:
            note_id = add_anki_card(
                self.payload["sentence"],
                self.payload["word"],
                self.payload["translation"],
                **_card_options(self.payload),
            )
        except Exception as exc:
            if isinstance(exc, ConnectionError) and self.payload.get("submission"):
                self.payload["connection_lost"] = True
                self._queue(str(exc))
                return
            # The last status check said Anki was not ready: keep the card unless it is a duplicate.
            if self.payload.get("unverified") and "duplicate" not in str(exc).lower():
                self._queue(str(exc))
                return
            # AnkiConnect errors (e.g. duplicate note) are RuntimeErrors and must reach the UI.
            safe_emit(self.signals.failed, dict(self.payload), str(exc), isinstance(exc, ConnectionError))
            return
        result = dict(self.payload)
        result["note_id"] = note_id
        safe_emit(self.signals.finished, result)


def process_entries(entries, sentence_counter=None):
    successful, failed = [], []
    counter = sentence_counter or SentenceCounter()
    for entry in entries:
        sentence = counter(entry["sentence"])
        try:
            add_anki_card(sentence, entry["word"], entry["translation"], **_card_options(entry))
            successful.append(entry)
        except Exception as exc:
            logger.warning("Queued card failed for %r: %s", entry.get("word"), exc)
            failed.append(entry)
    return successful, failed


def process_saved_queue(sentence_counter=None):
    """Process one snapshot and remove only successes, preserving concurrent additions."""
    with queue_lock(processing=True):
        with queue_lock():
            entries = load_queue_entries()
            if entries:
                # Materialize legacy records so their generated timestamps stay stable.
                save_queue_entries(entries)
        successful, failed = process_entries(entries, sentence_counter)
        with queue_lock():
            remaining = load_queue_entries()
            for entry in successful:
                if entry in remaining:
                    remaining.remove(entry)
            if successful:
                save_queue_entries(remaining)
                append_processed_log(successful)
        return successful, failed


class QueueProcessTaskSignals(QObject):
    finished = Signal(list, list)
    failed = Signal(str)


class QueueProcessTask(QRunnable):
    def __init__(self, entries: list[dict] | None = None, sentence_counter=None):
        super().__init__()
        self.entries = entries
        self.sentence_counter = sentence_counter
        self.signals = QueueProcessTaskSignals()

    def run(self):
        try:
            if self.entries is None:
                successful, failed = process_saved_queue(self.sentence_counter)
            else:
                successful, failed = process_entries(self.entries, self.sentence_counter)
        except Exception as exc:
            safe_emit(self.signals.failed, str(exc))
            return
        safe_emit(self.signals.finished, successful, failed)


class AnkiService(QObject):
    status_check_started = Signal(int)
    connection_changed = Signal(bool)
    setup_status_changed = Signal(object)  # AnkiSetupStatus: why Anki is (not) ready
    vocabulary_loaded = Signal(object)
    card_added = Signal(object)
    card_queued = Signal(object, str)
    card_failed = Signal(str)
    card_add_failed = Signal(object, str, bool)  # (payload, error message, is_connection_error)
    queue_entry_added = Signal(object)
    idle = Signal()
    queue_processing_failed = Signal(str)
    queue_processed = Signal(int, int, str)
    queue_entries_processed = Signal(list, list)  # (successful_entries, failed_entries)

    def __init__(self, thread_pool: QThreadPool | None = None, parent: QObject | None = None):
        super().__init__(parent)
        self._thread_pool = thread_pool or QThreadPool.globalInstance()
        self._request_id = 0
        self._is_connected = False
        self.setup_status: AnkiSetupStatus | None = None
        self._sentence_counter = SentenceCounter()
        self._processing_queue = False
        self._pending_adds = 0

    @property
    def busy(self):
        return self._processing_queue or self._pending_adds > 0

    def _finish_add(self):
        self._pending_adds = max(0, self._pending_adds - 1)
        if not self.busy:
            self.idle.emit()

    @property
    def is_connected(self) -> bool:
        return self._is_connected

    def refresh_connection(self) -> None:
        self._request_id += 1
        request_id = self._request_id
        self.status_check_started.emit(request_id)
        task = AnkiStatusTask(request_id)
        task.signals.finished.connect(self._on_status_finished)
        task.signals.failed.connect(self._on_status_failed)
        self._thread_pool.start(task)

    def queue_card(self, payload: dict):
        append_queue_entry(payload)
        self.queue_entry_added.emit(payload)

    def build_queue_payload(
        self,
        *,
        word: str,
        sentence: str,
        translation: str,
        source_name: str,
        source_type: str,
        location: str,
        tags: list[str] | None = None,
        word_span: tuple[int, int] | None = None,
    ):
        return MiningCard(word, sentence, translation, source_name, source_type, location,
                          tags or [], word_span).queue_payload()

    def submit_card_async(self, card: MiningCard, *, origin: str, queue_only: bool = False):
        """Validate and submit an immutable snapshot, saving offline on connection failure.

        The add is attempted even if the last status check failed, since Anki may
        have finished starting since then.
        """
        if not card.usable:
            return False
        queue_payload = card.queue_payload()
        payload = {
            **queue_payload,
            "sentence": queue_payload["sentence"] if queue_only else self._sentence_counter(queue_payload["sentence"]),
            "origin": origin,
            "submission": True,
            "queue_payload": queue_payload,
            "counted": not queue_only,
            "unverified": not queue_only and not self.is_connected,
        }
        task = AnkiAddTask(payload, queue_only=queue_only)
        self._start_add_task(task)
        return True

    def add_card_async(self, sentence: str, word: str, translation: str, **extra):
        """Add a card on a worker thread; emits ``card_added`` or ``card_add_failed``/``card_failed``."""
        payload = {"sentence": sentence, "word": word, "translation": translation, **extra}
        self._start_add_task(AnkiAddTask(payload))

    def _start_add_task(self, task):
        # Connect to methods of this QObject, not ``card_added.emit``: a bare emit is
        # dropped if the finished task is destroyed before the UI thread gets to it.
        task.signals.finished.connect(self._on_add_finished)
        task.signals.failed.connect(self._on_add_failed)
        task.signals.queued.connect(self._on_card_queued)
        self._pending_adds += 1
        self._thread_pool.start(task)

    def _on_card_queued(self, payload: dict, reason: str):
        if payload.get("connection_lost"):
            self._is_connected = False
            self.connection_changed.emit(False)
        if payload.get("counted"):
            # Never reached Anki, so queue processing should number it afresh.
            self._sentence_counter.release(payload["queue_payload"]["sentence"])
        self.queue_entry_added.emit(payload["queue_payload"])
        self.card_queued.emit(payload, reason)
        self._finish_add()

    def _on_add_finished(self, result: dict):
        self.card_added.emit(result)
        if result.get("unverified") and not self.is_connected:
            self.refresh_connection()  # Anki is up after all: update status and vocabulary
        self._finish_add()

    def _on_add_failed(self, payload: dict, message: str, is_connection_error: bool):
        if is_connection_error or payload.get("connection_lost"):
            self._is_connected = False
            self.connection_changed.emit(False)
        self.card_add_failed.emit(payload, message, is_connection_error)
        self.card_failed.emit(message)
        self._finish_add()

    def _on_queue_failed(self, message: str):
        self._processing_queue = False
        self.queue_processing_failed.emit(message)
        if not self.busy:
            self.idle.emit()

    def add_card_now(self, sentence: str, word: str, translation: str):
        note_id = add_anki_card(sentence, word, translation)
        payload = {"sentence": sentence, "word": word, "translation": translation, "note_id": note_id}
        self.card_added.emit(payload)
        return note_id

    def process_queue_async(self):
        if self._processing_queue:
            return
        self._processing_queue = True
        task = QueueProcessTask(sentence_counter=self._sentence_counter)
        task.signals.finished.connect(self._on_queue_processed)
        task.signals.failed.connect(self._on_queue_failed)
        self._thread_pool.start(task)

    def process_queue_now(self):
        successful, failed = process_saved_queue(self._sentence_counter)
        self._on_queue_processed(successful, failed)
        return successful, failed

    def _on_status_finished(self, request_id: int, connected: bool, words: object, status: object = None) -> None:
        if request_id != self._request_id:
            return
        self._is_connected = connected
        self.setup_status = status if isinstance(status, AnkiSetupStatus) else AnkiSetupStatus(
            connected=connected, deck_exists=connected, note_type_exists=connected, message="Ready" if connected else ""
        )
        self.setup_status_changed.emit(self.setup_status)
        self.connection_changed.emit(connected)
        if words is not None:
            self.vocabulary_loaded.emit(words)

    def _on_status_failed(self, request_id: int, error_message: str) -> None:
        if request_id != self._request_id:
            return
        logger.warning("Anki status refresh failed (request_id=%s): %s", request_id, error_message)
        self._is_connected = False
        self.setup_status = AnkiSetupStatus(connected=False, message=error_message)
        self.setup_status_changed.emit(self.setup_status)
        self.connection_changed.emit(False)

    def _on_queue_processed(self, successful_entries: list[dict], failed_entries: list[dict]):
        self._processing_queue = False
        self.queue_entries_processed.emit(successful_entries, failed_entries)
        self.queue_processed.emit(len(successful_entries), len(failed_entries), str(PROCESSED_LOG_PATH))
        if not self.busy:
            self.idle.emit()
