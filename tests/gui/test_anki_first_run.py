"""Setup button, queue window and Undo, wired to a service that never reaches Anki."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox, QWidget

from immersion_app.core import queue_store
from immersion_app.core.anki import AnkiSetupStatus
from immersion_app.core.anki_guide import AnkiState
from immersion_app.core.anki_service import AnkiService
from immersion_app.core.status_state import StatusState
from immersion_app.gui.controllers import anki_setup_controller as asc
from immersion_app.gui.controllers import queue_controller as qc
from immersion_app.gui.controllers.feedback_controller import FeedbackController

READY = AnkiSetupStatus(connected=True, deck_exists=True, note_type_exists=True)
CLOSED = AnkiSetupStatus(connected=False, message="refused")
NO_DECK = AnkiSetupStatus(connected=True, note_type_exists=True)


class _Pool:
    def __init__(self):
        self.tasks = []

    def start(self, task):
        self.tasks.append(task)

    def run_all(self):
        tasks, self.tasks = self.tasks, []
        for task in tasks:
            task.run()


class _Service(AnkiService):
    def __init__(self):
        super().__init__(thread_pool=_Pool())
        self.checks = self.decks = 0
        self.process_calls = []

    def refresh_connection(self, quiet=False):
        self.checks += 1

    def create_deck_async(self):
        self.decks += 1

    def process_queue_async(self, wanted=None):
        self.process_calls.append(wanted)


class _Window(QWidget):
    def __init__(self):
        super().__init__()
        self.status = []
        self.recorded = []
        self.command_bar = QWidget(self)

    def _set_status(self, message, level="info", timeout_ms=None):
        self.status.append((message, level))

    def _record_successful_card_add(self, word):
        self.recorded.append(word)


@pytest.fixture
def env(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(queue_store, "QUEUE_JSON_PATH", tmp_path / "queue.json")
    monkeypatch.setattr(queue_store, "LEGACY_QUEUE_PATH", tmp_path / "none.txt")
    monkeypatch.setattr(asc, "find_anki_executable", lambda: "/usr/bin/anki")

    class Env:
        window = _Window()
        service = _Service()
        pool = _Pool()

    qtbot.addWidget(Env.window)
    Env.setup = asc.AnkiSetupController(Env.window, Env.service, Env.pool)
    Env.queue = qc.QueueController(Env.window, Env.service, Env.setup)
    return Env


def _entry(word, **extra):
    return {"word": word, "sentence": f"El {word}.", "translation": "t", **extra}


# --- setup ---------------------------------------------------------------


def test_create_deck_button(env):
    env.service._set_status(NO_DECK)
    assert env.setup.guide.state == AnkiState.DECK_MISSING
    env.setup.fix()
    assert env.service.decks == 1


def test_starting_anki_ignores_checks_until_it_answers(env, monkeypatch):
    monkeypatch.setattr(asc, "start_anki_if_needed", lambda: True)
    env.service._set_status(CLOSED)
    env.setup.fix()
    env.setup.fix()  # a second click does not start a second Anki
    assert len(env.pool.tasks) == 1
    env.service._set_status(CLOSED)
    assert env.setup.guide.state == AnkiState.STARTING
    env.pool.run_all()
    assert env.service.checks == 1
    env.service._set_status(READY)
    assert env.setup.guide.state == AnkiState.READY


def test_failed_start_leads_to_a_new_check_not_a_dead_end(env, monkeypatch):
    def fail():
        raise ConnectionError("did not answer in time")

    monkeypatch.setattr(asc, "start_anki_if_needed", fail)
    env.service._set_status(CLOSED)
    env.setup.fix()
    env.pool.run_all()
    env.service._set_status(AnkiSetupStatus(connected=False, anki_running=True))
    assert env.service.checks == 1 and env.setup.guide.state == AnkiState.ADDON_MISSING


def test_addon_button_copies_the_code(env, qapp):
    env.service._set_status(AnkiSetupStatus(connected=False, anki_running=True))
    env.setup.fix()
    assert qapp.clipboard().text() == "2055492159"
    box = env.window.findChild(QMessageBox)
    assert "2055492159" in box.informativeText()
    box.close()


# --- queue ---------------------------------------------------------------


def test_queue_window_follows_the_queue_and_anki(env):
    counts = []
    env.queue.count_changed.connect(counts.append)
    env.queue.show()
    assert env.queue.dialog.empty_label.isVisible()
    queue_store.save_queue_entries([_entry("gato")])
    env.service.queue_entry_added.emit(_entry("gato"))
    assert counts == [0, 1] and env.queue.dialog.entries() == [_entry("gato")]
    env.service._set_status(CLOSED)
    assert not env.queue.dialog.send_all_button.isEnabled()
    env.service._set_status(READY)
    assert env.queue.dialog.send_all_button.isEnabled()


def test_send_selected_only_sends_those(env):
    queue_store.save_queue_entries([_entry("a"), _entry("b")])
    env.service._set_status(READY)
    env.queue.send([_entry("b")])
    wanted = env.service.process_calls[0]
    assert wanted(_entry("b")) and not wanted(_entry("a"))


def test_result_of_sending_is_reported_and_counted(env):
    env.queue.show()
    env.service.queue_entries_processed.emit([_entry("a"), _entry("b")], [_entry("c")])
    assert env.window.recorded == ["a", "b"]
    assert env.queue.dialog.message_label.text().startswith("2 cards added to Anki. 1 card could not be added.")
    env.queue.dialog.close()
    env.service.queue_entries_processed.emit([], [])
    assert env.window.status == []  # nothing happened, nothing said


def test_editing_a_queued_card_saves_it_and_clears_the_error(env):
    entry = _entry("gato", error="duplicate", word_span=[3, 7])
    queue_store.save_queue_entries([entry, _entry("b")])
    env.queue.show()
    env.queue.edit(entry)
    dialog = env.queue.edit_dialog
    dialog.sentence_edit.setPlainText("Un gato.")
    dialog.save_button.click()
    assert queue_store.load_queue_entries() == [
        {"word": "gato", "sentence": "Un gato.", "translation": "t"}, _entry("b"),
    ]
    assert env.queue.edit_dialog is None


@pytest.mark.parametrize("answer, left", [(QMessageBox.StandardButton.Yes, ["b"]), (QMessageBox.StandardButton.No, ["a", "b"])])
def test_deleting_asks_first(env, monkeypatch, answer, left):
    queue_store.save_queue_entries([_entry("a"), _entry("b")])
    env.queue.show()
    monkeypatch.setattr(qc.QMessageBox, "question", lambda *args: answer)
    env.queue.delete([_entry("a")])
    assert [entry["word"] for entry in queue_store.load_queue_entries()] == left


def test_queue_cannot_be_changed_while_it_is_being_sent(env):
    queue_store.save_queue_entries([_entry("a")])
    env.service._set_status(READY)
    env.queue.show()
    env.service._processing_queue = True
    env.service.queue_processing_started.emit()
    assert not env.queue.dialog.send_all_button.isEnabled()
    env.queue._save(_entry("a"), "Changed.", "t")
    assert queue_store.load_queue_entries() == [_entry("a")]
    env.service._processing_queue = False
    env.service.queue_entries_processed.emit([], [])
    assert env.queue.dialog.send_all_button.isEnabled()


# --- undo ----------------------------------------------------------------


def test_undo_button_asks_once_for_the_card_in_the_toast(env, qtbot):
    env.window.show()
    feedback = FeedbackController(env.window, StatusState())
    undone = []
    feedback.undo_requested.connect(undone.append)
    payload = {**_entry("gato"), "note_id": 5}
    feedback.show_card("Added to Anki", payload, "added", undo=True)
    assert feedback.toast.undo_button.isVisible()
    qtbot.mouseClick(feedback.toast.undo_button, Qt.MouseButton.LeftButton)
    feedback._on_undo()
    assert undone == [payload] and not feedback.toast.isVisible()
    feedback.show_card("Card removed", payload, "queued")
    assert not feedback.toast.undo_button.isVisible()
