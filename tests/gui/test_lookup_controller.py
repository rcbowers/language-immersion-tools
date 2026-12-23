"""LookupController: source loading, lookups and add/queue flows with fakes (no Qt event loop)."""

from __future__ import annotations

from dataclasses import dataclass

import pytest
from PySide6.QtCore import QObject, Signal

from immersion_app.core.anki_service import AnkiService
from immersion_app.core.lookup_state import LookupState, LookupStatus
from immersion_app.core.mode import WorkspaceMode
from immersion_app.gui.controllers import lookup_controller as lookup_controller_module
from immersion_app.gui.controllers.lookup_controller import LookupController


@dataclass
class Ctx:
    text: str
    source_name: str = "book.pdf"
    location: str = "Page 1"


class InlinePool:
    """Runs QRunnables immediately on the calling thread."""

    def start(self, task):
        task.run()


class FakeAnkiService(AnkiService):
    card_added = Signal(object)
    card_add_failed = Signal(object, str, bool)

    def __init__(self, connected=True):
        super().__init__()
        self._is_connected = connected
        self.add_calls = []
        self.queued = []

    def _start_add_task(self, task):
        if task.queue_only:
            self.report_queued(task.payload, task.queue_reason)
        else:
            self.add_calls.append(task.payload)

    def report_queued(self, payload, reason):
        self.queued.append(payload["queue_payload"])
        self._on_card_queued(payload, reason)


class FakeToast:
    def __init__(self):
        self.messages = []

    def show_message(self, title, body, variant="added", timeout_ms=0):
        self.messages.append((title, body, variant))


class FakeModeManager:
    def __init__(self):
        self.modes = []

    def set_mode(self, mode, force=False):
        self.modes.append(mode)
        return True


class FakeAnalytics:
    vocabulary_seen = {"perro"}


class FakeWindow:
    def __init__(self):
        self.user_data = {"lookup": {"recent_sources": []}}
        self.learning_language = "es"
        self.native_language = "en"
        self.translation_mode = "online"
        self.anki_analytics = FakeAnalytics()
        self.sentence_counts = {}
        self.mode_manager = FakeModeManager()
        self.card_feedback_toast = FakeToast()
        self.status = []
        self.recorded = []
        self.queue_refreshes = 0

    def _set_status(self, message, timeout_ms=4000):
        self.status.append(message)

    def _record_successful_card_add(self, word):
        self.recorded.append(word)

    def _refresh_queue_summary(self):
        self.queue_refreshes += 1

    def _position_card_feedback_toast(self):
        pass


CONTEXTS = [Ctx("El gato duerme.", location="Page 1"), Ctx("Otro gato come.", location="Page 4")]


@pytest.fixture
def setup(qapp, monkeypatch):
    monkeypatch.setattr(lookup_controller_module, "save_user_data", lambda data: None)

    def _make(connected=True, contexts=CONTEXTS):
        window = FakeWindow()
        state = LookupState()
        anki = FakeAnkiService(connected=connected)
        controller = LookupController(window, state, anki, thread_pool=InlinePool())
        controller.service._translate = lambda word: f"<{word}>"
        controller.service._context_loader = lambda path: list(contexts)
        return controller, window, state, anki

    return _make


def test_load_source_updates_state_and_recent_list(setup):
    controller, window, state, _ = setup()
    changed = []
    controller.sources_changed.connect(lambda: changed.append(1))
    controller.load_source('"C:/books/book.pdf"')
    assert state.source.label == "book.pdf" and state.status == LookupStatus.IDLE
    assert controller.recent_sources() == ["C:/books/book.pdf"]
    assert changed == [1]


def test_load_source_failure_sets_error_and_clears_source(setup):
    controller, _, state, _ = setup()

    def boom(path):
        raise FileNotFoundError("Source document does not exist: x")

    controller.service._context_loader = boom
    controller.load_source("x.pdf")
    assert state.status == LookupStatus.ERROR and "does not exist" in state.message
    assert state.source is None and not controller.service.has_source


def test_blank_source_is_an_error_not_a_load(setup):
    controller, _, state, _ = setup()
    controller.load_source("   ")
    assert state.status == LookupStatus.ERROR


def test_enter_opens_mode_and_reloads_last_source(setup):
    controller, window, state, _ = setup()
    window.user_data["lookup"]["recent_sources"] = ["C:/books/book.pdf"]
    controller.enter()
    assert window.mode_manager.modes == [WorkspaceMode.LOOKUP]
    assert state.source is not None and state.source.path == "C:/books/book.pdf"


def test_leave_returns_to_welcome(setup):
    controller, window, _, _ = setup()
    controller.leave()
    assert window.mode_manager.modes == [WorkspaceMode.WELCOME]


def test_submit_word_populates_state_and_flags_duplicates(setup):
    controller, _, state, _ = setup()
    controller.load_source("book.pdf")
    controller.submit_word("  gato ")
    assert state.status == LookupStatus.READY
    assert state.word == "gato" and state.translation == "<gato>"
    assert len(state.candidates) == 2 and not state.duplicate
    controller.submit_word("perro")
    assert state.duplicate and not state.candidates


def test_submit_blank_word_clears(setup):
    controller, _, state, _ = setup()
    controller.submit_word("gato")
    controller.submit_word("  ")
    assert not state.has_word


def test_lookup_failure_reports_error(setup):
    controller, _, state, _ = setup()

    def boom(word):
        raise RuntimeError("offline")

    controller.service._translate = boom
    controller.submit_word("gato")
    assert state.status == LookupStatus.ERROR and "offline" in state.message


def test_stale_lookup_results_are_ignored(setup):
    controller, _, state, _ = setup()
    controller.load_source("book.pdf")
    controller.submit_word("gato")
    stale = controller.service.lookup("perro")
    controller._on_lookup_finished(controller._lookup_request - 1, stale)
    assert state.word == "gato"


def test_step_and_adjust_window(setup):
    controller, _, state, _ = setup()
    controller.load_source("book.pdf")
    controller.submit_word("gato")
    original = state.selected_bounds
    controller.adjust_window("end_backward")
    assert state.selected_bounds != original
    controller.adjust_window("bogus")  # ignored
    controller.step_candidate(1)
    assert state.selected_index == 1
    assert state.selected_bounds == controller.service.initial_bounds(state.selected_candidate)
    controller.step_candidate(-1)
    assert state.selected_bounds != original  # the first occurrence kept its own adjusted window


def test_add_sends_card_with_context_tag_and_queue_payload(setup):
    controller, window, state, anki = setup()
    controller.load_source("C:/books/Mi Libro.pdf")
    controller.submit_word("gato")
    controller.add(" cat ", "")
    call = anki.add_calls[0]
    assert call["sentence"] == "El gato duerme."
    assert call["word"] == "gato" and call["translation"] == "cat"
    assert call["tags"] == ["source:Mi_Libro.pdf"] and call["origin"] == "lookup"
    assert call["queue_payload"]["source_type"] == "pdf"
    assert call["queue_payload"]["location"] == "Page 1"
    assert call["queue_payload"]["tags"] == ["source:Mi_Libro.pdf"]


def test_add_uses_sentence_override_and_suffixes_repeats(setup):
    controller, window, state, anki = setup()
    controller.load_source("book.pdf")
    controller.submit_word("gato")
    controller.add("cat", "Mi frase con gato.")
    controller._add_in_flight = False
    controller.add("cat", "Mi frase con gato.")
    assert [c["sentence"] for c in anki.add_calls] == ["Mi frase con gato.", "Mi frase con gato. (2)"]


def test_add_without_match_makes_bare_word_card(setup):
    controller, _, state, anki = setup()
    controller.submit_word("zzz")
    controller.add("?", "")
    assert anki.add_calls[0]["sentence"] == "zzz"
    assert anki.add_calls[0].get("tags", []) == []


def test_add_ignored_without_word_translation_or_while_in_flight(setup):
    controller, _, state, anki = setup()
    controller.add("cat", "")
    controller.submit_word("gato")
    controller.add("   ", "")
    controller.add("cat", "")
    controller.add("cat", "")  # second click while the first is in flight
    assert len(anki.add_calls) == 1


def test_add_while_disconnected_queues_with_toast(setup):
    controller, window, state, anki = setup(connected=False)
    resets = []
    controller.card_added.connect(lambda: resets.append(1))
    controller.load_source("book.pdf")
    controller.submit_word("gato")
    controller.add("cat", "")
    anki.report_queued(anki.add_calls[0], "Failed to connect to AnkiConnect")
    assert anki.queued[0]["word"] == "gato"
    assert resets == [1]
    assert window.card_feedback_toast.messages[0][0] == "Queued for later"


def test_card_added_records_analytics_toasts_and_resets(setup):
    controller, window, state, anki = setup()
    resets = []
    controller.card_added.connect(lambda: resets.append(1))
    controller.submit_word("gato")
    controller.add("cat", "")
    anki.card_added.emit({**anki.add_calls[0], "note_id": 7})
    assert resets == [1]
    title, body, variant = window.card_feedback_toast.messages[-1]
    assert title == "Added to Anki" and "Note ID: 7" in body and variant == "added"
    controller.submit_word("again")
    controller.add("x", "")  # in-flight flag was released
    assert len(anki.add_calls) == 2


def test_other_modes_card_events_are_ignored(setup):
    controller, window, _, anki = setup()
    anki.card_added.emit({"word": "hola", "sentence": "hola", "translation": "hi"})
    anki.card_add_failed.emit({"word": "hola"}, "boom", False)
    assert window.recorded == [] and window.card_feedback_toast.messages == []


def test_connection_error_queues_the_card(setup):
    controller, window, state, anki = setup()
    controller.submit_word("gato")
    controller.add("cat", "")
    anki.report_queued(anki.add_calls[0], "no connection")
    assert anki.queued[0]["word"] == "gato"
    assert window.card_feedback_toast.messages[-1][0] == "Queued for later"


def test_anki_rejection_is_a_toast_not_a_modal(setup):
    controller, window, state, anki = setup()
    controller.submit_word("gato")
    controller.add("cat", "")
    anki.card_add_failed.emit(anki.add_calls[0], "cannot create note because it is a duplicate", False)
    title, body, _ = window.card_feedback_toast.messages[-1]
    assert title == "Card save failed" and "duplicate" in body
    controller.add("cat", "")  # can retry: in-flight released
    assert len(anki.add_calls) == 2


def test_lookup_reference_and_nearest_match_survive_source_reload(setup):
    controller, window, state, anki = setup()
    controller.load_source("book.pdf")
    controller.submit_word("gato")
    controller.step_candidate(1)
    controller.translate_context()
    assert "Otro gato come." in state.reference
    assert state.translation == "<gato>"
    controller.translate_page()
    assert "<Otro gato come.>" in state.reference
    controller.add("cat", "")
    anki.card_added.emit({**anki.add_calls[0], "note_id": 1})
    controller.load_source("book.pdf")
    controller.submit_word("gato")
    assert state.selected_index == 1
    controller.browse_context(-1)
    assert "El gato duerme." in state.reference
    controller.submit_word("gato")
    assert state.selected_index == 0


def test_lookup_exposes_spelling_suggestions(setup):
    controller, _, state, _ = setup()
    controller.load_source("book.pdf")
    controller.submit_word("gtao")
    assert "gato" in state.suggestions
