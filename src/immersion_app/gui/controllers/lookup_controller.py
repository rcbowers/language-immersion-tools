"""Orchestrates Lookup mode: source loading, word lookups and adding cards."""

from __future__ import annotations

import logging

from PySide6.QtCore import QObject, QThreadPool, Signal

from immersion_app.core.lookup_recent import add_recent_source, get_recent_sources, remove_recent_source, reading_position, remember_position
from immersion_app.core.lookup_service import LookupService
from immersion_app.core.lookup_state import LookupState, LookupStatus
from immersion_app.core.lookup_tasks import LookupTask
from immersion_app.core.mode import WorkspaceMode
from immersion_app.core.user_data import save_user_data

logger = logging.getLogger(__name__)

# Directions understood by ``adjust_context_window``.
WINDOW_DIRECTIONS = ("start_backward", "start_forward", "end_backward", "end_forward")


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
        self._source_request = 0
        self._lookup_request = 0
        self._reference_request = 0
        self._submitted_position = None
        self._add_in_flight = False
        self.service = LookupService(self._translate, self._known_words)

        self.anki_service.card_added.connect(self._on_card_added)
        self.anki_service.card_add_failed.connect(self._on_card_add_failed)
        self.anki_service.card_queued.connect(self._on_card_queued)

    # ---- services used by LookupService (called on worker threads) --------
    def _known_words(self):
        analytics = getattr(self.window, "anki_analytics", None)
        return analytics.vocabulary_seen if analytics is not None else ()

    def _translate(self, text: str) -> str:
        return self.window.translation_service.translate(text)

    # ---- mode entry -------------------------------------------------------
    def enter(self):
        """Open Lookup mode, reloading the last source if there is none loaded."""
        self.window.mode_manager.set_mode(WorkspaceMode.LOOKUP)
        recent = self.recent_sources()
        if self.state.source is None and recent:
            self.load_source(recent[0])

    def leave(self):
        self._lookup_request += 1
        self._reference_request += 1
        self.state.clear_lookup()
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
        self._lookup_request += 1
        self._reference_request += 1
        request_id = self._source_request
        self.state.begin_source_load()
        service = self.service
        task = LookupTask(request_id, lambda: service.for_source(path))
        task.signals.finished.connect(self._on_source_loaded)
        task.signals.failed.connect(self._on_source_failed)
        self._thread_pool.start(task)

    def _on_source_loaded(self, request_id: int, service):
        if request_id != self._source_request:
            return
        self.service = service
        source = service.source
        add_recent_source(self.window.user_data, source.path)
        service.note_position(reading_position(self.window.user_data, source.path))
        save_user_data(self.window.user_data)
        self.state.set_source(source)
        self.sources_changed.emit()

    def clear_source(self):
        self._source_request += 1
        self._lookup_request += 1
        self._reference_request += 1
        self.service.clear_source()
        self.state.set_source(None)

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
        if self.state.status == LookupStatus.LOADING_SOURCE:
            return
        word = " ".join(word.split())
        self._lookup_request += 1
        self._reference_request += 1
        if not word:
            self.state.clear_lookup()
            return
        request_id = self._lookup_request
        self.state.begin_lookup(word)
        service = self.service
        task = LookupTask(request_id, lambda: service.find(word))
        task.signals.finished.connect(self._on_lookup_finished)
        task.signals.failed.connect(self._on_lookup_failed)
        self._thread_pool.start(task)

    def _translator(self):
        translation_service = getattr(self.window, "translation_service", None)
        return translation_service.translator() if translation_service else self.service.translate_text

    def _on_lookup_finished(self, request_id: int, result):
        if request_id != self._lookup_request:
            return
        self.state.set_result(result, self.service.initial_bounds, pending=True)
        translate = self._translator()
        task = LookupTask(request_id, lambda: translate(result.word))
        task.signals.finished.connect(self._on_word_translated)
        task.signals.failed.connect(self._on_lookup_failed)
        self._thread_pool.start(task)

    def _on_word_translated(self, request_id, translation):
        if request_id == self._lookup_request:
            self.state.set_translation(translation)

    def _on_lookup_failed(self, request_id: int, message: str):
        if request_id == self._lookup_request:
            self.state.set_error(f"Translation failed: {message}")

    # ---- occurrence / window ---------------------------------------------
    def step_candidate(self, delta: int):
        self.state.step_candidate(delta)
        self._clear_reference()

    def adjust_window(self, direction: str):
        candidate = self.state.selected_candidate
        bounds = self.state.selected_bounds
        if candidate is None or bounds is None or direction not in WINDOW_DIRECTIONS:
            return
        self.state.set_bounds(self.service.adjust(candidate, bounds, direction))
        self._clear_reference()

    def _clear_reference(self):
        self._reference_request += 1
        self.state.set_reference("")

    def _context_index(self):
        if self.state.reference_index is not None:
            return self.state.reference_index
        candidate = self.state.selected_candidate
        if candidate is not None:
            return candidate.context_index
        return self.service.anchor

    def translate_context(self):
        candidate, bounds = self.state.selected_candidate, self.state.selected_bounds
        if candidate is not None and bounds is not None:
            self._translate_reference([self.service.render(candidate, bounds)], candidate.context_index)
        elif self._context_index() is not None:
            index = self._context_index()
            self._translate_reference([self.service.context_at(index).text], index)

    def browse_context(self, delta):
        if not self.service.has_source:
            return
        index = self._context_index()
        target = 0 if index is None else index + delta
        if 0 <= target < self.service.context_count:
            self._remember_position(self.service, target)
            self._translate_reference([self.service.context_at(target).text], target)

    def translate_page(self):
        index = self._context_index()
        indices = self.service.page_range(index)
        if indices is not None:
            self._translate_reference([self.service.context_at(i).text for i in indices], index)

    def _translate_reference(self, texts, index):
        self._reference_request += 1
        self.state.set_reference("\n\n".join(texts) + "\n\nTranslating…", index, pending=True)
        translate = self._translator()

        def work():
            rows = []
            for text in texts:
                try:
                    translated = translate(text)
                except Exception as exc:
                    translated = f"Translation failed: {exc}"
                rows.append(f"{text}\n{translated}")
            return "\n\n".join(rows)

        task = LookupTask(self._reference_request, work)
        task.signals.finished.connect(self._on_reference_translated)
        task.signals.failed.connect(self._on_reference_failed)
        self._thread_pool.start(task)

    def _on_reference_translated(self, request_id, text):
        if request_id == self._reference_request:
            self.state.set_reference(text, self.state.reference_index)

    def _on_reference_failed(self, request_id, message):
        if request_id == self._reference_request:
            self.state.set_reference(f"Translation failed: {message}", self.state.reference_index)

    def cancel(self):
        if self.state.reference_pending:
            self._clear_reference()
            return
        if self.state.status == LookupStatus.LOADING_SOURCE:
            self._source_request += 1
            self.state.set_source(self.service.source)
        self._lookup_request += 1
        self._reference_request += 1
        if self.state.status == LookupStatus.TRANSLATING and self.state.has_result:
            self.state.set_translation("")
        else:
            self.state.clear_lookup()

    def _remember_position(self, service, index):
        service.note_position(index)
        if service.source and index is not None:
            remember_position(self.window.user_data, service.source.path, service.anchor)
            save_user_data(self.window.user_data)

    def invalidate_translations(self):
        self._lookup_request += 1
        self._reference_request += 1
        self.state.clear_lookup()

    # ---- adding -----------------------------------------------------------
    def add(self, translation: str, sentence_override: str = ""):
        """Add the current lookup to Anki (or the offline queue when Anki is down)."""
        state = self.state
        translation = translation.strip()
        if not state.has_result or not state.has_word or not translation or self._add_in_flight:
            return
        card = self.service.build_card(
            state.word,
            translation,
            candidate=state.selected_candidate,
            bounds=state.selected_bounds,
            sentence_override=sentence_override,
        )
        if not card.usable or state.status == LookupStatus.LOADING_SOURCE:
            return
        candidate = state.selected_candidate
        self._submitted_position = (self.service, self._lookup_request, candidate.context_index if candidate else None)
        self._add_in_flight = True
        self.window._set_status("Adding to Anki…")
        self.anki_service.submit_card_async(card, origin="lookup")

    def _on_card_added(self, result: dict):
        if result.get("origin") != "lookup":
            return
        self._add_in_flight = False
        self._toast("Added to Anki", result["queue_payload"], "", "added", note_id=result.get("note_id"))
        self._finish_submission()

    def _on_card_queued(self, result: dict, reason: str):
        if result.get("origin") != "lookup":
            return
        self._add_in_flight = False
        self._toast("Queued for later", result["queue_payload"], reason, "queued")
        self._finish_submission()

    def _finish_submission(self):
        service, request, index = self._submitted_position
        if service is self.service:
            self._remember_position(service, index)
        if request == self._lookup_request:
            self.card_added.emit()

    def _on_card_add_failed(self, payload: dict, message: str, is_connection_error: bool):
        if payload.get("origin") != "lookup":
            return
        self._add_in_flight = False
        self._toast("Card save failed", payload["queue_payload"], message, "queued")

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
