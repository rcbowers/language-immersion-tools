"""Core service for async Anki connection state and queue operations."""

from __future__ import annotations

import logging

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Signal

from immersion_app.core.anki import (
    AnkiSetupStatus,
    add_anki_card,
    check_anki_setup,
    create_deck,
    delete_note,
    fetch_deck_words,
    get_anki_language,
    get_anki_settings,
    is_setup_error,
)
from immersion_app.core.lookup_tasks import LookupTask
from immersion_app.core.mining_card import MiningCard, SentenceCounter
from immersion_app.core.paths import PROCESSED_LOG_PATH
from immersion_app.core.signals import safe_emit
from immersion_app.core.queue_store import (
    append_processed_log,
    append_queue_entry,
    load_queue_entries,
    queue_lock,
    remove_queue_entry,
    same_card,
    save_queue_entries,
)

logger = logging.getLogger(__name__)

WATCH_INTERVAL_MS = 10_000  # how soon a newly opened Anki is noticed


def _card_options(entry: dict) -> dict:
    """Optional ``add_anki_card`` arguments carried by a card payload or queue entry."""
    options = {}
    if entry.get("tags"):
        options["extra_tags"] = entry["tags"]
    if entry.get("word_span"):
        options["word_span"] = entry["word_span"]
    if entry.get("language"):
        options["language"] = entry["language"]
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
        entry = self.payload["queue_payload"]
        if not self.queue_only:
            # Meant for Anki right away, so it may go there by itself later. Cards the
            # user chose to queue wait until they send them.
            entry["auto_send"] = True
        try:
            append_queue_entry(entry)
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
            if self.payload.get("submission") and is_setup_error(str(exc)):
                self.payload["setup_changed"] = True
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
    """Send ``entries``; returns ``(sent, unsent)``. Unsent ones carry the reason as ``error``."""
    successful, failed = [], []
    counter = sentence_counter or SentenceCounter()
    unreachable = ""
    missing: dict[str, str] = {}  # language -> what its deck or note type lacks
    for entry in entries:
        language = entry.get("language", "")
        if not_ready := unreachable or missing.get(language, ""):  # nothing is wrong with the card itself, so it keeps waiting
            failed.append({**entry, "error": not_ready})
            continue
        sentence = counter(entry["sentence"])
        try:
            add_anki_card(sentence, entry["word"], entry["translation"], **_card_options(entry))
            successful.append(entry)
        except Exception as exc:
            logger.warning("Queued card failed for %r: %s", entry.get("word"), exc)
            if isinstance(exc, ConnectionError) or is_setup_error(str(exc)):
                counter.release(entry["sentence"])
                if isinstance(exc, ConnectionError):
                    unreachable = str(exc)
                else:
                    missing[language] = str(exc)
                failed.append({**entry, "error": str(exc)})
            else:
                # Anki refused this card: don't offer it again until the user has looked at it.
                failed.append({**entry, "error": str(exc), "auto_send": False})
    return successful, failed


def process_saved_queue(sentence_counter=None, wanted=None):
    """Process one snapshot and remove only successes, preserving concurrent additions.

    ``wanted(entry)`` picks the entries to send; by default all of them.
    """
    with queue_lock(processing=True):
        with queue_lock():
            entries = load_queue_entries()
            if entries:
                # Materialize legacy records so their generated timestamps stay stable.
                save_queue_entries(entries)
        if wanted is not None:
            entries = [entry for entry in entries if wanted(entry)]
        successful, failed = process_entries(entries, sentence_counter)
        with queue_lock():
            remaining = load_queue_entries()
            for entry in successful:
                if entry in remaining:
                    remaining.remove(entry)
            for entry in failed:
                index = next((i for i, other in enumerate(remaining) if same_card(entry, other)), None)
                if index is not None:
                    remaining[index] = entry
            if successful or failed:
                save_queue_entries(remaining)
            if successful:
                append_processed_log(successful)
        return successful, failed


class QueueProcessTaskSignals(QObject):
    finished = Signal(list, list)
    failed = Signal(str)


class QueueProcessTask(QRunnable):
    def __init__(self, entries: list[dict] | None = None, sentence_counter=None, wanted=None):
        super().__init__()
        self.entries = entries
        self.wanted = wanted
        self.sentence_counter = sentence_counter
        self.signals = QueueProcessTaskSignals()

    def run(self):
        try:
            if self.entries is None:
                successful, failed = process_saved_queue(self.sentence_counter, self.wanted)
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
    queue_processing_started = Signal()
    card_removed = Signal(object)  # payload of the card that was undone
    card_remove_failed = Signal(object, str)
    deck_create_failed = Signal(str)

    def __init__(self, thread_pool: QThreadPool | None = None, parent: QObject | None = None):
        super().__init__(parent)
        self._thread_pool = thread_pool or QThreadPool.globalInstance()
        self._request_id = 0
        self._is_connected = False
        self.setup_status: AnkiSetupStatus | None = None
        self._sentence_counter = SentenceCounter()
        self._processing_queue = False
        self._pending_adds = 0
        self.auto_send_queue = True
        self._quiet_check = False  # the check under way was not asked for by the user
        self._undo_id = 0
        self._undoing: dict[int, dict] = {}
        self._watch_timer = QTimer(self)
        self._watch_timer.setInterval(WATCH_INTERVAL_MS)
        self._watch_timer.timeout.connect(self._watch)

    def start_watching(self) -> None:
        """Keep looking for Anki while it isn't ready, so opening it is enough."""
        self._watch_timer.start()

    def stop_watching(self) -> None:
        self._watch_timer.stop()

    def _watch(self) -> None:
        if not self._is_connected and not self.busy:
            self.refresh_connection(quiet=True)

    @property
    def busy(self):
        return self._processing_queue or self._pending_adds > 0

    @property
    def processing_queue(self) -> bool:
        return self._processing_queue

    def _finish_add(self):
        self._pending_adds = max(0, self._pending_adds - 1)
        if not self.busy:
            self.idle.emit()

    @property
    def is_connected(self) -> bool:
        return self._is_connected

    def refresh_connection(self, quiet: bool = False) -> None:
        """Check Anki again. ``quiet`` checks only report when something has changed."""
        self._request_id += 1
        request_id = self._request_id
        self._quiet_check = quiet
        if not quiet:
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
        if language := get_anki_language():
            queue_payload["language"] = language  # it keeps its deck if the user switches language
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
            self._mark_unreachable(reason)
        elif payload.get("setup_changed"):
            self.refresh_connection()  # find out what is missing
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
            self._mark_unreachable(message)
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

    def _mark_unreachable(self, message: str) -> None:
        self._set_status(AnkiSetupStatus(connected=False, message=message))

    # ---- undo and deck -------------------------------------------------
    def undo_card_async(self, payload: dict) -> None:
        """Take back a card: delete its note, or drop it from the queue if it never reached Anki."""
        self._undo_id += 1
        self._undoing[self._undo_id] = payload
        note_id = payload.get("note_id")
        if note_id is None and self._processing_queue:
            self._on_undo_failed(self._undo_id, "the queue is being sent to Anki right now")
            return

        def undo():
            if note_id is not None:
                delete_note(note_id)
            elif not remove_queue_entry(payload):
                raise RuntimeError("the card was already sent or changed")

        task = LookupTask(self._undo_id, undo)
        task.signals.finished.connect(self._on_undone)
        task.signals.failed.connect(self._on_undo_failed)
        self._thread_pool.start(task)

    def _on_undone(self, undo_id: int, _result) -> None:
        payload = self._undoing.pop(undo_id)
        if payload.get("note_id") is not None:
            self._sentence_counter.release((payload.get("queue_payload") or payload)["sentence"])
        self.card_removed.emit(payload)

    def _on_undo_failed(self, undo_id: int, message: str) -> None:
        self.card_remove_failed.emit(self._undoing.pop(undo_id), message)

    def create_deck_async(self) -> None:
        """Create the deck chosen in Settings, then check Anki again."""
        settings = get_anki_settings()
        task = LookupTask(0, lambda: create_deck(settings.deck_name, settings.connect_url))
        task.signals.finished.connect(self._on_deck_created)
        task.signals.failed.connect(self._on_deck_create_failed)
        self._thread_pool.start(task)

    def _on_deck_created(self, _task_id: int, _result) -> None:
        self.refresh_connection()

    def _on_deck_create_failed(self, _task_id: int, message: str) -> None:
        self.deck_create_failed.emit(message)
        self.refresh_connection()

    # ---- queue ---------------------------------------------------------
    def send_waiting_cards(self) -> None:
        """Send the cards that are only queued because Anki wasn't ready."""
        if self.auto_send_queue and any(entry.get("auto_send") for entry in load_queue_entries()):
            self.process_queue_async(lambda entry: bool(entry.get("auto_send")))

    def process_queue_async(self, wanted=None):
        if self._processing_queue:
            return
        self._processing_queue = True
        self.queue_processing_started.emit()
        task = QueueProcessTask(sentence_counter=self._sentence_counter, wanted=wanted)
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
        if not isinstance(status, AnkiSetupStatus):
            status = AnkiSetupStatus(
                connected=connected, deck_exists=connected, note_type_exists=connected,
                message="Ready" if connected else "",
            )
        became_ready = connected and not self._is_connected
        self._set_status(status, only_changes=self._quiet_check)
        if words is not None:
            self.vocabulary_loaded.emit(words)
        if became_ready:
            self.send_waiting_cards()

    def _set_status(self, status: AnkiSetupStatus, *, only_changes: bool = False) -> None:
        if only_changes and status == self.setup_status and status.ok == self._is_connected:
            return
        if status != self.setup_status:
            logger.info("Anki: %s", "ready" if status.ok else f"not ready ({status.message})")
        self._is_connected = status.ok
        self.setup_status = status
        self.setup_status_changed.emit(status)
        self.connection_changed.emit(status.ok)

    def _on_status_failed(self, request_id: int, error_message: str) -> None:
        if request_id != self._request_id:
            return
        logger.warning("Anki status refresh failed (request_id=%s): %s", request_id, error_message)
        self._set_status(AnkiSetupStatus(connected=False, message=error_message), only_changes=self._quiet_check)

    def _on_queue_processed(self, successful_entries: list[dict], failed_entries: list[dict]):
        self._processing_queue = False
        self.queue_entries_processed.emit(successful_entries, failed_entries)
        self.queue_processed.emit(len(successful_entries), len(failed_entries), str(PROCESSED_LOG_PATH))
        if not self.busy:
            self.idle.emit()
