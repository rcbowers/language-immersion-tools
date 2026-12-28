"""Following the counting process: its real run, cancelling, crashes, and what is known of a book's words."""

from __future__ import annotations

import sys

import pytest

from immersion_app.core import known_words_state, word_count_job as job, word_count_service as service_module
from immersion_app.core.book_words import ALL, NAMES, BookWords, write_csv
from immersion_app.core.known_words import CardLevel, CardWords, KnownChoices, WordState
from immersion_app.core.known_words_state import KnownWordsState
from immersion_app.core.word_count_job import CountRequest, CountResult
from immersion_app.core.word_count_service import CountStatus, WordCountService
from immersion_app.core.word_import import read_word_file
from immersion_app.core.word_marks import WordMarks
from tests.core.test_word_count_job import _book


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(job, "WORD_COUNT_DIR", tmp_path / "counts")
    monkeypatch.setattr(known_words_state, "save_user_data", lambda _data: None)
    return tmp_path


@pytest.fixture
def service(qtbot):
    made = WordCountService()
    yield made
    made.cancel()


def _finish(qtbot, service, request) -> CountStatus:
    with qtbot.waitSignal(service.finished, timeout=60_000) as signal:
        service.start(request)
    return signal.args[1]


def test_a_book_is_counted_in_its_own_process(qtbot, service, tmp_path):
    request = CountRequest("es", str(_book(tmp_path / "Año.epub", ["La casa."])))
    steps = []
    service.progress.connect(lambda status: steps.append(status.step))
    status = _finish(qtbot, service, request)
    assert (status.step, status.error, status.crashed) == ("done", "", False) and steps[0] == "prepare"
    assert not service.running and len(job.load_result(request).words) == 2


def test_an_explained_problem_is_no_crash(qtbot, service, tmp_path):
    status = _finish(qtbot, service, CountRequest("es", str(tmp_path / "gone.epub")))
    assert "isn't there" in status.error and not status.crashed


def _script(tmp_path, monkeypatch, body: str) -> None:
    path = tmp_path / "job.py"
    path.write_text(body)

    def command(request):
        job.command(request)
        return [sys.executable, str(path), str(request.folder / "progress.json")]

    monkeypatch.setattr(service_module, "command", command)


def test_cancelling_stops_the_process_at_once_and_says_nothing(qtbot, service, tmp_path, monkeypatch):
    _script(tmp_path, monkeypatch, "import time; time.sleep(60)")
    finished = []
    service.finished.connect(lambda *_: finished.append(1))
    service.start(CountRequest("es", "x"))
    process = service._process
    qtbot.waitUntil(lambda: process.state() == process.ProcessState.Running)
    service.cancel()
    assert not service.running and process.state() == process.ProcessState.NotRunning and not finished


def test_a_chapter_that_crashes_the_process_is_left_out(qtbot, service, tmp_path, monkeypatch):
    """The first run dies while reading chapter 2; the second one is the real job."""
    request = CountRequest("es", str(_book(tmp_path / "b.epub", ["Casa.", "Perro.", "Gato."])))
    real, runs = service_module.command, []

    def command(asked):
        runs.append(1)
        started = real(asked)
        if len(runs) > 1:
            return started
        job.write_json(asked.folder / "progress.json", {"step": "read", "done": 1, "total": 3, "detail": "Chapter 2"})
        return [sys.executable, "-c", "import os; os._exit(139)"]

    monkeypatch.setattr(service_module, "command", command)
    status = _finish(qtbot, service, request)
    result = job.load_result(request)
    assert not status.crashed and result.skipped == ["Chapter 2"] and {word[0] for word in result.words} == {"casa", "gato"}


def test_a_process_that_keeps_crashing_is_reported(qtbot, service, tmp_path, monkeypatch):
    _script(tmp_path, monkeypatch, "raise SystemExit(3)")
    assert _finish(qtbot, service, CountRequest("es", "x")).crashed
    monkeypatch.setattr(service_module, "command", lambda _request: [str(tmp_path / "no such program")])
    assert _finish(qtbot, service, CountRequest("es", "x")).crashed


def test_time_left_only_once_measured_and_a_standstill_is_noticed(qtbot, tmp_path, monkeypatch):
    now = [0.0]
    service = WordCountService(clock=lambda: now[0])
    _script(tmp_path, monkeypatch, "import time; time.sleep(60)")
    service.start(CountRequest("es", "x"))
    path = service.request.folder / "progress.json"

    def look(at, done):
        now[0] = at
        job.write_json(path, {"step": "read", "done": done, "total": 40, "detail": f"Chapter {done + 1}"})
        service._look()
        return service.status

    assert look(1, 0).seconds_left is None
    assert look(2, 5).seconds_left is None  # too early to say
    assert look(11, 10).seconds_left == 30
    assert not look(40, 10).slow and look(42, 10).slow and not look(43, 11).slow
    service.cancel()


# --- what is known ------------------------------------------------------------------
def _user_data(**extra):
    return {"preferences": {"learning_language": "es"}, "anki": {"deck_name": "Mining"},
            "anki_by_language": {"ja": {"deck_name": "Mining::Japanese"}}, **extra}


RESULT = CountResult(words=[["casa", "casas", 120, "Las casas.", False], ["quilombo", "quilombo", None, "Un quilombo.", False],
                            ["marta", "Marta", 4000, "Vi a Marta.", True], ["perro", "perro", 900, "El perro.", False]])


@pytest.fixture
def known(qtbot, tmp_path):
    return KnownWordsState(_user_data(), WordMarks(tmp_path / "marks.json"))


def test_choices_are_kept_per_language_and_only_some_need_other_cards(known):
    assert not known.set_choices("es", KnownChoices(common_limit=1000))
    assert not known.set_choices("es", KnownChoices(common_limit=1000, cards=CardLevel.MATURE))
    assert known.set_choices("es", KnownChoices(decks=("Other",)))
    assert known.choices("es").decks == ("Other",) and known.choices("ja") == KnownChoices()


def test_the_cards_of_the_other_languages_are_left_out(known):
    request = known.request("es")
    assert request.decks == ("Mining",) and request.other_decks == ("Mining::Japanese",)
    assert known.request("ja").decks == ("Mining::Japanese",)


def test_a_books_words_follow_choices_marks_and_cards(known):
    book, changes = BookWords(known), []
    book.show("b.epub", "B", "es", RESULT)
    book.changed.connect(lambda: changes.append(book.summary.percent))
    assert [word.base for word in book.words] == ["casa", "perro", "marta", "quilombo"]
    assert (book.summary.known, book.summary.total) == (0, 3)
    known.set_choices("es", KnownChoices(common_limit=500))
    request = known.request("es")
    job.write_json(request.cards_file, {"key": request.cards_key, "cards": CardWords(targets={"perro": 1}).to_dict()})
    known.reload_cards("es")
    known.mark("es", ["quilombo"], WordState.IGNORED)
    known.mark("ja", ["x"], WordState.KNOWN)
    assert changes == [33, 66, 100]  # and nothing for Japanese


def test_a_marked_name_counts_as_a_word(known):
    book = BookWords(known)
    book.show("b.epub", "B", "es", RESULT)
    assert [word.form for word in book.listed(NAMES)] == ["Marta"]
    known.mark("es", ["marta"], WordState.KNOWN)
    assert book.listed(NAMES) == [] and book.summary.total == 4


def test_lists_can_be_narrowed_and_exported(known, tmp_path):
    book = BookWords(known)
    book.show("b.epub", "B", "es", RESULT)
    assert [word.base for word in book.listed(band=0)] == ["casa", "perro"]
    assert [word.base for word in book.listed(band=5)] == ["quilombo"]
    assert [word.base for word in book.listed(ALL, search="CASAS")] == ["casa"]
    assert len(book.listed(ALL)) == 4 and book.listed(WordState.KNOWN.value) == []
    write_csv(tmp_path / "out.csv", book.listed(ALL))
    lines = (tmp_path / "out.csv").read_text(encoding="utf-8-sig").splitlines()
    assert lines[1] == "casa,casas,120,new,Las casas." and lines[3].split(",")[3] == "name"


def test_words_from_a_file(tmp_path):
    path = tmp_path / "words.csv"
    path.write_text("casas;houses\nhablaron\tthey spoke\n\n123\ncasa", encoding="utf-8")
    assert list(read_word_file(path, "es")) == ["casa", "hablar"]
    path.write_bytes("corazón".encode("cp1252"))
    assert list(read_word_file(path, "es")) == ["corazón"]
    path.write_bytes("corazón".encode("utf-16"))
    assert list(read_word_file(path, "es")) == ["corazón"]
    for content in (b"PK\0\0", b"12\n34"):
        path.write_bytes(content)
        with pytest.raises(ValueError):
            read_word_file(path, "es")
