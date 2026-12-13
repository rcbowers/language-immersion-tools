"""Orchestrates Lookup mode: source loading, word lookups and adding cards."""

from __future__ import annotations

import logging

from PySide6.QtCore import QObject, QThreadPool, Signal

from immersion_app.core.fallback_translator import build_fallback_translator
from immersion_app.core.lookup_recent import add_recent_source, get_recent_sources, remove_recent_source
from immersion_app.core.lookup_service import LookupService
from immersion_app.core.lookup_state import LookupState
from immersion_app.core.lookup_tasks import LookupTask
from immersion_app.core.mode import WorkspaceMode
from immersion_app.core.user_data import save_user_data
from immersion_app.integrations.translation_backends import MarianMTTranslationBackend
from immersion_app.core.language_config import get_marian_language_code

logger = logging.getLogger(__name__)

# Directions understood by ``adjust_context_window``.
WINDOW_DIRECTIONS = ("start_backward", "start_forward", "end_backward", "end_forward")


class _OfflineTranslator:
    """Offline-only translator used when the app's translation mode is offline."""

    def __init__(self, source_lang: str, target_lang: str):
        self._backend = MarianMTTranslationBackend()
        self._source = get_marian_language_code(source_lang)
        self._target = get_marian_language_code(target_lang)

    def translate(self, text: str) -> str:
        return self._backend.translate(text, self._source, self._target)


class LookupController(QObject):
    """Glue between ``LookupState``/``LookupService`` and the window's services.

    The panel widget only emits signals; everything with side effects lives here.
    """

    card_added = Signal()  # after a card was added or queued, so the panel can reset
    sources_changed = Signal()  # the recent-sources list changed

    def __init__(self, window, state: LookupState, anki_service, *, thread_pool: QThreadPool | None = None, parent=None):
        super().__init__(parent)
        self.window = window
        self.state = state
        self.anki_service = anki_service
        self._thread_pool = thread_pool or QThreadPool.globalInstance()
        self._translator_key: tuple | None = None
        self._translator = None
        self._source_request = 0
        self._lookup_request = 0
        self._add_in_flight = False
        self.service = LookupService(self._translate, self._known_words)

        self.anki_service.card_added.connect(self._on_card_added)
        self.anki_service.card_add_failed.connect(self._on_card_add_failed)

    # ---- services used by LookupService (called on worker threads) --------
    def _known_words(self):
        analytics = getattr(self.window, "anki_analytics", None)
        return analytics.vocabulary_seen if analytics is not None else ()

    def _translate(self, text: str) -> str:
        learning = self.window.learning_language
        native = self.window.native_language
        online = getattr(self.window, "translation_mode", "online") != "offline"
        key = (online, learning, native)
        if key != self._translator_key:
            self._translator = (
                build_fallback_translator(learning, native, notify=logger.warning)
                if online
                else _OfflineTranslator(learning, native)
            )
            self._translator_key = key
        return self._translator.translate(text)

    # ---- mode entry -------------------------------------------------------
    def enter(self):
        """Open Lookup mode, reloading the last source if there is none loaded."""
        self.window.mode_manager.set_mode(WorkspaceMode.LOOKUP)
        recent = self.recent_sources()
        if self.state.source is None and recent:
            self.load_source(recent[0])

    def leave(self):
        self.window.mode_manager.set_mode(WorkspaceMode.WELCOME, force=True)

    def recent_sources(self) -> list[str]:
        return get_recent_sources(self.window.user_data)

    # ---- source -----------------------------------------------------------
    def load_source(self, path: str):
        path = path.strip().strip('"')
        if not path:
            self.state.set_error("Enter or browse to a source file first.")
            return
        self._source_request += 1
        request_id = self._source_request
        self.state.begin_source_load()
        task = LookupTask(request_id, lambda: self._load_source_blocking(path))
        task.signals.finished.connect(self._on_source_loaded)
        task.signals.failed.connect(self._on_source_failed)
        self._thread_pool.start(task)

    def _load_source_blocking(self, path: str):
        return self.service.load_source(path)

    def _on_source_loaded(self, request_id: int, source):
        if request_id != self._source_request:
            return
        add_recent_source(self.window.user_data, source.path)
        save_user_data(self.window.user_data)
        self.state.set_source(source)
        self.sources_changed.emit()

    def _on_source_failed(self, request_id: int, message: str):
        if request_id != self._source_request:
            return
        self.service.clear_source()
        self.state.set_source(None)
        self.state.set_error(message)

    def forget_recent_source(self, path: str):
        remove_recent_source(self.window.user_data, path)
        save_user_data(self.window.user_data)
        self.sources_changed.emit()

    # ---- lookup -----------------------------------------------------------
    def submit_word(self, word: str):
        word = " ".join(word.split())
        if not word:
            self.state.clear_lookup()
            return
        self._lookup_request += 1
        request_id = self._lookup_request
        self.state.begin_lookup(word)
        task = LookupTask(request_id, lambda: self.service.lookup(word))
        task.signals.finished.connect(self._on_lookup_finished)
        task.signals.failed.connect(self._on_lookup_failed)
        self._thread_pool.start(task)

    def _on_lookup_finished(self, request_id: int, result):
        if request_id != self._lookup_request:
            return
        self.state.set_result(result, self.service.initial_bounds)

    def _on_lookup_failed(self, request_id: int, message: str):
        if request_id != self._lookup_request:
            return
        self.state.set_error(f"Translation failed: {message}")

    # ---- occurrence / window ---------------------------------------------
    def step_candidate(self, delta: int):
        self.state.step_candidate(delta)

    def adjust_window(self, direction: str):
        candidate = self.state.selected_candidate
        bounds = self.state.selected_bounds
        if candidate is None or bounds is None or direction not in WINDOW_DIRECTIONS:
            return
        self.state.set_bounds(self.service.adjust(candidate, bounds, direction))

    # ---- adding -----------------------------------------------------------
    def add(self, translation: str, sentence_override: str = ""):
        """Add the current lookup to Anki (or the offline queue when Anki is down)."""
        state = self.state
        translation = translation.strip()
        if not state.has_word or not translation or self._add_in_flight:
            return
        card = self.service.build_card(
            state.word,
            translation,
            candidate=state.selected_candidate,
            bounds=state.selected_bounds,
            sentence_override=sentence_override,
        )
        queue_payload = self.anki_service.build_queue_payload(
            word=card.word,
            sentence=card.sentence,
            translation=card.translation,
            source_name=card.source_name,
            source_type=card.source_type,
            location=card.location,
            tags=card.tags,
        )
        if not self.anki_service.is_connected:
            self._queue(queue_payload, "AnkiConnect is not available")
            return
        self._add_in_flight = True
        self.window._set_status("Adding to Anki…")
        self.anki_service.add_card_async(
            self._note_sentence(card.sentence),
            card.word,
            card.translation,
            queue_payload=queue_payload,
            tags=card.tags,
            lookup=True,
        )

    def _note_sentence(self, sentence: str) -> str:
        """Same repeated-sentence suffixing the other modes use."""
        counts = self.window.sentence_counts
        if sentence in counts:
            counts[sentence] += 1
            return f"{sentence} ({counts[sentence]})"
        counts[sentence] = 1
        return sentence

    def _queue(self, payload: dict, reason: str):
        try:
            self.anki_service.queue_card(payload)
        except Exception as exc:
            self._toast("Queue write failed", payload, str(exc), "queued")
            return
        self.window._refresh_queue_summary()
        self._toast("Queued for later", payload, reason, "queued")
        self.card_added.emit()

    def _on_card_added(self, result: dict):
        if not result.get("lookup"):
            return
        self._add_in_flight = False
        self.window._record_successful_card_add(result["word"])
        payload = result.get("queue_payload") or {}
        self._toast("Added to Anki", payload or result, "", "added", note_id=result.get("note_id"))
        self.card_added.emit()

    def _on_card_add_failed(self, payload: dict, message: str, is_connection_error: bool):
        if not payload.get("lookup"):
            return
        self._add_in_flight = False
        if is_connection_error:
            queue_payload = payload.get("queue_payload")
            if queue_payload:
                self._queue(queue_payload, message)
            return
        # Non-blocking (toast, not a modal): AnkiConnect rejected the note, e.g. a duplicate.
        self._toast("Anki rejected the card", payload.get("queue_payload") or payload, message, "queued")

    def _toast(self, title: str, payload: dict, reason: str, variant: str, note_id=None):
        lines = [
            f"Word: {payload.get('word', '')}",
            f"Translation: {payload.get('translation', '')}",
            f"Card text: {payload.get('sentence', '')}",
        ]
        if payload.get("source_name"):
            lines.append(f"Source: {payload['source_name']}")
        if payload.get("location"):
            lines.append(f"Location: {payload['location']}")
        if note_id is not None:
            lines.append(f"Note ID: {note_id}")
        if reason:
            lines.append(f"Reason: {reason}")
        self.window._set_status(title)
        self.window.card_feedback_toast.show_message(title=title, body="\n".join(lines), variant=variant)
        self.window._position_card_feedback_toast()
