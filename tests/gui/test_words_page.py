"""*Words in this book*, on the real window with a real count."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QFileDialog, QMessageBox

from immersion_app.core import word_count_job as job
from immersion_app.core.known_words import CardWords, KnownChoices, WordState
from immersion_app.core.word_count_service import CountStatus
from tests.core.test_word_count_job import _book
from tests.gui.test_main_window_smoke import window  # noqa: F401 (fixture)


@pytest.fixture
def words(window, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(job, "WORD_COUNT_DIR", tmp_path / "counts")
    window.known_words.marks._path = tmp_path / "marks.json"
    window.user_data["anki"]["connect_url"] = "http://127.0.0.1:9"  # Anki is closed
    yield window.words_controller
    window.words_controller.shutdown()


@pytest.fixture
def book(tmp_path):
    return str(_book(tmp_path / "Libro.epub", ["La casa grande.", "Un perro come. Vi a Marta."]))


def _open(qtbot, words, source):
    words.open(source)
    qtbot.waitUntil(lambda: words.book.source == source and not words.counting.running, timeout=60_000)


def _give_cards(words, cards):
    request = words.known.request("es")
    job.write_json(request.cards_file, {"key": request.cards_key, "cards": cards.to_dict()})
    words.known.reload_cards("es")


def test_from_the_menu_to_the_result(qtbot, window, words, book, monkeypatch):  # noqa: F811
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (book, ""))
    window.command_bar.tools_button.words_action.trigger()
    dialog = words.dialog
    assert dialog.stack.currentWidget() is dialog.choose_page
    dialog.file_requested.emit()
    qtbot.waitUntil(lambda: dialog.stack.currentWidget() is dialog.results_page, timeout=60_000)
    assert dialog.headline.text() == "8 different words"  # nothing to compare with, so no "0%"
    assert "Anki is closed" in dialog.choices.note.text() and dialog.choices.retry_button.isVisibleTo(dialog)
    words._set_choices(KnownChoices(common_limit=60_000))
    assert dialog.headline.text() == "You know 100% of the words"
    assert dialog.table.words.rowCount() == 0 and "No new words" in dialog.empty_label.text()


def test_choices_marks_and_undo_update_the_page(qtbot, words, book):
    _open(qtbot, words, book)
    dialog = words.dialog
    _give_cards(words, CardWords(targets={"casa": 1, "perro": 0}, notes=2, fetched_at="2026-12-27T09:00:00"))
    assert dialog.subline.text().startswith("1 of 8")
    dialog.choices.level_combo.setCurrentIndex(0)
    dialog.choices.level_combo.activated.emit(0)
    assert dialog.subline.text().startswith("2 of 8")
    dialog.table.select_row(0)
    dialog.activateWindow()
    dialog.table.setFocus()
    qtbot.waitUntil(dialog.table.hasFocus)
    first, second = (word.base for word in dialog.table.words.words[:2])
    qtbot.keyClick(dialog.table, Qt.Key.Key_K)
    assert words.known.marks.of("es") == {first: "known"}
    assert [word.base for word in dialog.table.selected_words()] == [second]  # ready for the next one
    dialog.undo_button.click()
    assert words.known.marks.of("es") == {} and not dialog.undo_button.isEnabled()


def test_a_bar_lists_its_words(qtbot, words, book):
    _open(qtbot, words, book)
    dialog = words.dialog
    chart = dialog.histogram
    chart.resize(600, 190)
    assert "Top 1,000: " in chart.accessibleDescription()
    everything = dialog.table.words.rowCount()
    qtbot.mouseClick(chart, Qt.MouseButton.LeftButton, pos=QPoint(150, 100))
    assert chart.band == 1 and dialog.band_button.text().startswith("1,000–2,000")
    assert dialog.table.words.rowCount() < everything
    qtbot.keyClick(chart, Qt.Key.Key_Return)  # the same bar again
    assert chart.band is None and dialog.table.words.rowCount() == everything
    qtbot.keyClick(chart, Qt.Key.Key_Left)
    qtbot.keyClick(chart, Qt.Key.Key_Return)
    assert chart.band == 0


def test_reopening_does_not_count_again(qtbot, words, book, monkeypatch):
    _open(qtbot, words, book)
    words.book.show("", "", "", None)
    monkeypatch.setattr(words.counting, "start", lambda _request: pytest.fail("counted again"))
    _open(qtbot, words, book)
    assert words.dialog.stack.currentWidget() is words.dialog.results_page


def test_keep_reading_leaves_a_note_and_a_message(qtbot, window, words, book):  # noqa: F811
    words.open(book)
    qtbot.waitUntil(lambda: words.counting.running, timeout=10_000)
    dialog, note = words.dialog, window.command_bar.task_button
    dialog.keep_reading_button.click()
    assert not dialog.isVisible() and note.isVisibleTo(window) and "Counting" in note.text()
    qtbot.waitUntil(lambda: not words.counting.running, timeout=60_000)
    assert "Words counted" in note.text() and "8 different words" in window.status_state.message
    note.click()
    assert dialog.isVisible() and not note.isVisibleTo(window)


def test_cancelling_goes_back(qtbot, window, words, book):  # noqa: F811
    words.open(book)
    qtbot.waitUntil(lambda: words.counting.running, timeout=10_000)
    words.dialog.cancel_requested.emit()
    assert not words.counting.running and not window.command_bar.task_button.isVisibleTo(window)
    assert words.dialog.stack.currentWidget() is words.dialog.choose_page


def test_progress_is_named(qtbot, words):
    words.show()
    dialog = words.dialog
    dialog.show_progress("Libro", CountStatus("read", 11, 40, "Chapter 12", seconds_left=130))
    assert dialog.step_labels["prepare"].text().startswith("✓") and "(12 of 40)" in dialog.step_labels["read"].text()
    assert dialog.progress_detail.text() == "Chapter 12 · about 2 min left" and dialog.bar.value() == 11
    dialog.show_progress("Libro", CountStatus("read", 11, 40, "Chapter 12", slow=True))
    assert "longer than usual" in dialog.progress_detail.text()


def test_problems_are_explained_and_can_be_retried(qtbot, words, tmp_path):
    source = tmp_path / "Libro.epub"
    source.write_text("no book")
    words.open(str(source))
    dialog = words.dialog
    qtbot.waitUntil(lambda: dialog.stack.currentWidget() is dialog.problem_page, timeout=60_000)
    assert "valid EPUB" in dialog.problem_text.text()
    _book(source, ["Casa."])
    dialog.retry_button.click()
    qtbot.waitUntil(lambda: dialog.stack.currentWidget() is dialog.results_page, timeout=60_000)


def test_old_cards_are_used_and_dated_when_anki_is_closed(qtbot, words, book):
    _give_cards(words, CardWords(targets={"casa": 2}, notes=1, fetched_at="2026-11-05T09:00:00"))
    _open(qtbot, words, book)
    assert words.dialog.subline.text().startswith("1 of 8")
    assert "as of 5 November 2026" in words.dialog.choices.note.text()


def test_a_book_in_another_language_gets_a_warning(qtbot, words):
    words.show()
    words.book.show("b", "B", "es", job.CountResult(words=[["x", "x", None, "", False]], other_language=True, skipped=["Chapter 3"]))
    notice = words.dialog.notice.text()
    assert "aren't Spanish" in notice and "Chapter 3" in notice


def test_words_from_a_file_are_confirmed_first(qtbot, words, book, tmp_path, monkeypatch):
    _open(qtbot, words, book)
    path = tmp_path / "known.txt"
    path.write_text("casas\nperro\n", encoding="utf-8")
    asked = []
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(path), ""))
    monkeypatch.setattr(QMessageBox, "question", lambda *args: asked.append(args[2]) or QMessageBox.StandardButton.Yes)
    words.dialog.choices.import_button.click()
    qtbot.waitUntil(lambda: bool(asked), timeout=10_000)
    assert "2 words" in asked[0] and words.known.marks.of("es") == {"casa": "known", "perro": "known"}


def test_decks_can_be_chosen(qtbot, words, book, monkeypatch):
    _open(qtbot, words, book)
    read = []
    monkeypatch.setattr(words, "read_cards", lambda: read.append(1))
    words._show_card_sources((["A", "B", "Language Immersion Tools"], ["Front", "Text"]))
    dialog = words.sources_dialog
    assert dialog.decks() == ("Language Immersion Tools",)
    dialog.deck_list.item(0).setCheckState(Qt.CheckState.Checked)
    dialog.deck_list.item(2).setCheckState(Qt.CheckState.Unchecked)
    dialog.field_combo.setCurrentText("Text")
    dialog.accept()
    choices = words.known.choices("es")
    assert (choices.decks, choices.sentence_field, read) == (("A",), "Text", [1])


def test_the_library_offers_it_with_the_last_subtitles(window, words, tmp_path, monkeypatch):  # noqa: F811
    video, subtitles = tmp_path / "Film.mkv", tmp_path / "other.srt"
    video.write_text("x")
    subtitles.write_text("x")
    window.user_data["recent_files"] = [{"path": str(video), "type": "video", "srt_path": str(subtitles)}]
    opened = []
    monkeypatch.setattr(words, "open", lambda *args: opened.append(args))
    window.welcome_page.library_grid.words_requested.emit(str(video))
    assert opened == [(str(subtitles), "Film")]


def test_closing_the_app_stops_counting(qtbot, window, words, book):  # noqa: F811
    words.open(book)
    qtbot.waitUntil(lambda: words.counting.running, timeout=10_000)
    window.close()
    assert not words.counting.running


def test_every_control_has_a_name(words):
    from PySide6.QtWidgets import QAbstractButton, QComboBox, QLineEdit

    words.show()
    for kind in (QAbstractButton, QComboBox, QLineEdit):
        for control in words.dialog.findChildren(kind):
            if control.objectName().startswith("qt_") or control.parent().inherits("QTableView") or control.parent().inherits("QLineEdit"):
                continue
            assert control.accessibleName() or getattr(control, "text", str)() or not control.isVisibleTo(words.dialog), control
    assert WordState.NEW.value == words.dialog.wanted()[0]
