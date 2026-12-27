"""Anki states and their fixes, watching for Anki, undo, and changing queued cards."""

from __future__ import annotations

from datetime import date

import pytest

from immersion_app.core import anki, anki_analytics, anki_service as svc, queue_store
from immersion_app.core.anki import AnkiSettings, AnkiSetupStatus
from immersion_app.core.anki_guide import AnkiAction, AnkiState, anki_guide

READY = AnkiSetupStatus(connected=True, deck_exists=True, note_type_exists=True)
SETTINGS = AnkiSettings(deck_name="Spanish")


@pytest.mark.parametrize("status, can_start, state, action", [
    (None, True, AnkiState.CHECKING, None),
    (AnkiSetupStatus(connected=False), True, AnkiState.CLOSED, AnkiAction.START),
    (AnkiSetupStatus(connected=False), False, AnkiState.NOT_FOUND, AnkiAction.GET_ANKI),
    (AnkiSetupStatus(connected=False, anki_running=True), True, AnkiState.ADDON_MISSING, AnkiAction.GET_ADDON),
    (AnkiSetupStatus(connected=True, note_type_exists=True), True, AnkiState.DECK_MISSING, AnkiAction.CREATE_DECK),
    (AnkiSetupStatus(connected=True, deck_exists=True), True, AnkiState.CARD_FORMAT, AnkiAction.SETTINGS),
    (AnkiSetupStatus(connected=True, deck_exists=True, note_type_exists=True, missing_fields=("Back",)), True,
     AnkiState.CARD_FORMAT, AnkiAction.SETTINGS),
    (READY, True, AnkiState.READY, None),
])
def test_each_state_has_one_fix(status, can_start, state, action):
    guide = anki_guide(status, SETTINGS, can_start=can_start)
    assert (guide.state, guide.action) == (state, action)
    assert bool(guide.button) is (action is not None)


def test_missing_deck_is_not_called_disconnected():
    guide = anki_guide(AnkiSetupStatus(connected=True, note_type_exists=True), SETTINGS, can_start=True)
    assert "Anki is open" in guide.detail and "Spanish" in guide.detail
    assert "connected" not in (guide.label + guide.detail).lower()


@pytest.mark.parametrize("url, running, expected", [
    ("http://localhost:8765", True, True),
    ("http://localhost:8765", False, False),
    ("http://192.168.1.9:8765", True, False),  # says nothing about Anki on the other computer
])
def test_open_anki_without_the_addon_is_recognised(monkeypatch, url, running, expected):
    def refuse(*args, **kwargs):
        raise ConnectionError("refused")

    monkeypatch.setattr(anki, "anki_connect_invoke", refuse)
    monkeypatch.setattr(anki, "_anki_process_is_running", lambda: running)
    assert anki.check_anki_setup(AnkiSettings(connect_url=url)).anki_running is expected


# --- service -------------------------------------------------------------


class _Pool:
    def __init__(self):
        self.tasks = []

    def start(self, task):
        self.tasks.append(task)

    def run_all(self):
        tasks, self.tasks = self.tasks, []
        for task in tasks:
            task.run()


@pytest.fixture
def queue(tmp_path, monkeypatch):
    """The real queue store in a throwaway folder."""
    monkeypatch.setattr(queue_store, "QUEUE_JSON_PATH", tmp_path / "queue.json")
    monkeypatch.setattr(queue_store, "PROCESSED_LOG_PATH", tmp_path / "log.txt")
    monkeypatch.setattr(queue_store, "LEGACY_QUEUE_PATH", tmp_path / "none.txt")
    monkeypatch.setattr(queue_store, "LEGACY_PROCESSED_PATH", tmp_path / "none2.txt")
    return queue_store


@pytest.fixture
def service(qapp, queue):
    return svc.AnkiService(thread_pool=_Pool())


def _entry(word, **extra):
    return {"word": word, "sentence": f"{word}.", "translation": "t", **extra}


def test_quiet_checks_only_report_changes(service):
    started, statuses = [], []
    service.status_check_started.connect(started.append)
    service.setup_status_changed.connect(statuses.append)
    closed = AnkiSetupStatus(connected=False, message="refused")
    for status in (closed, closed, READY):
        service._watch()
        service._on_status_finished(service._request_id, status.ok, None, status)
    assert started == [] and statuses == [closed, READY]
    service._thread_pool.tasks.clear()
    service._watch()  # Anki is there: nothing to look for
    assert service._thread_pool.tasks == []


def test_only_waiting_cards_are_sent_when_anki_opens(service, queue, monkeypatch):
    queue.save_queue_entries([_entry("old"), _entry("waiting", auto_send=True), _entry("refused", auto_send=False)])
    sent = []
    monkeypatch.setattr(svc, "add_anki_card", lambda sentence, word, translation: sent.append(word))
    service.refresh_connection(quiet=True)
    service._thread_pool.tasks.clear()
    service._on_status_finished(service._request_id, True, None, READY)
    service._thread_pool.run_all()
    assert sent == ["waiting"]
    assert [entry["word"] for entry in queue.load_queue_entries()] == ["old", "refused"]


def test_automatic_sending_can_be_turned_off(service, queue):
    queue.save_queue_entries([_entry("waiting", auto_send=True)])
    service.auto_send_queue = False
    service._on_status_finished(0, True, None, READY)
    assert service._thread_pool.tasks == []


def test_refused_card_is_not_retried_by_itself_but_an_unreachable_anki_is(queue, monkeypatch):
    queue.save_queue_entries([_entry("bad", auto_send=True), _entry("late", auto_send=True), _entry("last", auto_send=True)])
    tried = []

    def add(sentence, word, translation):
        tried.append(word)
        raise RuntimeError("duplicate") if word == "bad" else ConnectionError("closed")

    monkeypatch.setattr(svc, "add_anki_card", add)
    successful, failed = svc.process_saved_queue()
    assert tried == ["bad", "late"]  # no point in trying the rest
    assert successful == [] and len(failed) == 3
    assert [(e["auto_send"], e["error"]) for e in queue.load_queue_entries()] == [
        (False, "duplicate"), (True, "closed"), (True, "closed"),
    ]


def test_undo_deletes_exactly_the_added_note(service, monkeypatch):
    deleted, removed = [], []
    monkeypatch.setattr(svc, "delete_note", deleted.append)
    service.card_removed.connect(removed.append)
    service._sentence_counter("hola.")
    payload = {**_entry("hola"), "note_id": 42, "queue_payload": _entry("hola")}
    service.undo_card_async(payload)
    assert deleted == []  # off the UI thread
    service._thread_pool.run_all()
    assert deleted == [42] and removed == [payload]
    assert service._sentence_counter("hola.") == "hola."  # the number is free again


def test_undo_of_a_waiting_card_takes_it_out_of_the_queue(service, queue, monkeypatch):
    monkeypatch.setattr(svc, "delete_note", lambda note_id: pytest.fail("nothing is in Anki"))
    entry = _entry("hola", auto_send=True)
    queue.save_queue_entries([entry, _entry("gato")])
    failed = []
    service.card_remove_failed.connect(lambda *args: failed.append(args))
    service.undo_card_async(entry)
    service._thread_pool.run_all()
    assert [e["word"] for e in queue.load_queue_entries()] == ["gato"] and failed == []
    service.undo_card_async(entry)  # already gone
    service._thread_pool.run_all()
    assert len(failed) == 1


def test_undo_finds_a_waiting_card_that_failed_again_but_not_while_sending(service, queue):
    queue.save_queue_entries([_entry("hola", auto_send=False, error="duplicate")])
    removed, failed = [], []
    service.card_removed.connect(removed.append)
    service.card_remove_failed.connect(lambda *args: failed.append(args))
    service._processing_queue = True
    service.undo_card_async(_entry("hola", auto_send=True))
    assert len(failed) == 1 and len(queue.load_queue_entries()) == 1
    service._processing_queue = False
    service.undo_card_async(_entry("hola", auto_send=True))
    service._thread_pool.run_all()
    assert len(removed) == 1 and queue.load_queue_entries() == []


def test_create_deck_then_checks_again(service, monkeypatch):
    created, started, failed = [], [], []
    monkeypatch.setattr(svc, "create_deck", lambda name, url: created.append(name))
    monkeypatch.setattr(svc, "get_anki_settings", lambda: SETTINGS)
    service.status_check_started.connect(started.append)
    service.deck_create_failed.connect(failed.append)
    service.create_deck_async()
    service._thread_pool.run_all()
    assert created == ["Spanish"] and len(started) == 1 and failed == []


def test_replacing_a_queued_card_keeps_its_place(queue):
    queue.save_queue_entries([_entry("a"), _entry("b"), _entry("c")])
    assert queue.replace_queue_entry(_entry("b"), _entry("B"))
    assert queue.remove_queue_entry(_entry("a"))
    assert not queue.remove_queue_entry(_entry("a"))
    assert [e["word"] for e in queue.load_queue_entries()] == ["B", "c"]


def test_undoing_a_card_restores_the_statistics(qapp, monkeypatch):
    monkeypatch.setattr(anki_analytics, "save_user_data", lambda data: None)
    data = {"analytics": {"vocabulary_seen": ["casa"], "cards_added_total": 3}}
    manager = anki_analytics.AnkiAnalyticsManager(data, today=date.today)
    manager.record_successful_card_add("casa blanca")
    assert manager.vocabulary_seen == {"casa", "blanca"} and manager.today_count() == 1
    manager.undo_card_add("casa blanca")
    assert manager.vocabulary_seen == {"casa"}  # known before, so it stays
    assert manager.today_count() == 0 and manager.total_cards_added() == 3
