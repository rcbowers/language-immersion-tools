"""Highlighting and marking words while reading, and the known share on the start page."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint, Qt

from immersion_app.core import word_count_job as job
from immersion_app.core.known_words import CardWords, WordState
from immersion_app.core.word_text import clean_word
from immersion_app.gui.theme import Theme
from immersion_app.media.subtitle_parser import SRTParser
from tests.book_files import write_epub
from tests.core.test_word_count_job import _book
from tests.gui.test_main_window_smoke import window  # noqa: F401 (fixture)


@pytest.fixture
def reading(window, qtbot, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(job, "WORD_COUNT_DIR", tmp_path / "counts")
    window.known_words.marks._path = tmp_path / "marks.json"
    qtbot.waitUntil(lambda: window.word_highlights._forms is not None, timeout=20_000)
    window.pdf_controller.load_pdf(write_epub(tmp_path / "b.epub", "<p>Las casas grandes tienen perros viejos.</p>"))
    qtbot.waitUntil(lambda: bool(window.pdf_controller.page_words), timeout=20_000)
    return window


def _highlighted(window) -> set[str]:  # noqa: F811
    marked = Theme.to_qcolor(Theme.HL_SEEN)
    words = [word for _rect, word in window.pdf_controller._word_geometry]
    return {word for word, (_rect, colour) in zip(words, window.pdf_label._word_highlights) if colour == marked}


def _select(window, text: str):  # noqa: F811
    controller = window.pdf_controller
    word = next(word for word in controller.page_word_order if clean_word(word[4]) == text)
    zoom = controller.zoom_factor
    controller.click_at(QPoint(int((word[0] + word[2]) / 2 * zoom), int((word[1] + word[3]) / 2 * zoom)), Qt.KeyboardModifier.NoModifier)


def _choose(window, **values):  # noqa: F811
    window.settings_controller.apply({**window.settings_controller.current_values(), **values})


def test_every_form_of_a_cards_word_is_highlighted_at_once(reading):
    assert _highlighted(reading) == set()
    reading._record_successful_card_add("casa")
    assert _highlighted(reading) == {"casas"}


def test_the_choice_and_the_filter_come_from_settings(reading):
    request = reading.known_words.request("es")
    job.write_json(request.cards_file, {"key": request.cards_key, "cards": CardWords(
        targets={"casa": 1}, sentences={"casa": 1, "el": 1, "viejo": 1}, fetched_at="2099-01-01T00:00:00").to_dict()})
    reading.known_words.reload_cards("es")
    assert _highlighted(reading) == {"casas"}
    _choose(reading, highlight_words="cards")
    assert _highlighted(reading) == {"Las", "casas", "viejos"}
    _choose(reading, highlight_skip_common=50)
    assert _highlighted(reading) == {"casas", "viejos"}
    _choose(reading, highlight_words="nothing")
    assert _highlighted(reading) == set()
    assert reading.user_data["preferences"]["highlight_skip_common"] == 50


def test_the_settings_dialog_keeps_the_choices(reading):
    from immersion_app.gui.widgets.settings_dialog import SettingsDialog

    dialog = SettingsDialog(reading, languages=[("es", "Spanish"), ("en", "English")], data_folder="x")
    dialog.set_values({**reading.settings_controller.current_values(), "highlight_words": "new", "highlight_skip_common": 1234})
    values = dialog.values()
    assert (values["highlight_words"], values["highlight_skip_common"]) == ("new", 1234)


def test_marking_from_the_popover_and_with_keys(reading):
    _choose(reading, highlight_words="marked")
    _select(reading, "perros")
    reading.selection.set_translation("dogs")
    reading._show_translation_popover()
    button, marks = reading.translation_popover.known_button, reading.known_words.marks
    assert button.isVisibleTo(reading.translation_popover) and button.text() == "Known"
    button.click()
    assert marks.of("es") == {"perro": "known"} and button.text() == "Known ✓" and _highlighted(reading) == {"perros"}
    reading.shortcuts.actions["mark-learning"].trigger()
    assert marks.of("es") == {"perro": "learning"} and button.text() == "Learning ✓"
    reading.shortcuts.actions["undo-mark"].trigger()
    assert marks.of("es") == {"perro": "known"}
    button.click()  # again: not marked any more
    assert marks.of("es") == {} and _highlighted(reading) == set()


def test_a_phrase_cannot_be_marked(reading):
    reading.selection.word = "casas grandes"
    assert reading.word_highlights.mark_of_selection() is None
    reading.word_highlights.mark(WordState.KNOWN)
    assert reading.known_words.marks.of("es") == {} and "one word" in reading.status_state.message


def test_subtitles_use_the_same_words(reading, tmp_path):
    reading._record_successful_card_add("perro")
    path = tmp_path / "x.srt"
    path.write_text("1\n00:00:00,000 --> 00:00:09,000\nTengo dos perros.\n", encoding="utf-8")
    label = reading.subtitle_label
    subtitle = SRTParser.from_file(path).subtitles[0]
    label.set_subtitle(subtitle)
    marked = Theme.to_qcolor(Theme.HL_SEEN)
    shown = {subtitle.text[item.start:item.start + item.length] for item in label._build_format_ranges()
             if item.format.background().color() == marked}
    assert len(shown) == 1 and "perros" in shown.pop()


def test_the_legend_names_what_is_highlighted(reading):
    label = reading.pdf_status_bar._legend_labels[0]
    assert label.text() == "On a card"
    _choose(reading, highlight_words="nothing")
    assert not label.isVisibleTo(reading.pdf_status_bar.legend)


def test_sentences_are_read_again_only_when_they_are_shown(reading, monkeypatch):
    read = []
    monkeypatch.setattr(reading.words_controller, "read_cards", lambda language="": read.append(language))
    monkeypatch.setattr(type(reading.anki_service), "is_connected", property(lambda _self: True))
    reading.anki_service.vocabulary_loaded.emit({"casa"})
    reading._record_successful_card_add("casa")
    assert read == [] and not reading.word_highlights._card_timer.isActive()
    _choose(reading, highlight_words="cards")
    assert read == ["es"]
    reading._record_successful_card_add("perro")
    assert reading.word_highlights._card_timer.isActive()


def test_counted_books_show_their_share_on_the_start_page(window, qtbot, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(job, "WORD_COUNT_DIR", tmp_path / "counts")
    window.known_words.marks._path = tmp_path / "marks.json"
    paths = [str(_book(tmp_path / "A.epub", ["Casa perro."])), str(_book(tmp_path / "B.epub", ["Gato."]))]
    counted, other = (window.content_browser_manager.add_content(path, "epub")["path"] for path in paths)
    job.run(job.CountRequest("es", paths[0]))  # as opened: the library's spelling is another one on Windows
    grid = window.welcome_page.library_grid
    window.welcome_controller.refresh()
    assert grid._known == {}  # nothing is known yet, so "0%" would say nothing
    window.known_words.mark("es", ["casa"], WordState.KNOWN)
    qtbot.waitUntil(lambda: grid._known == {counted: 50}, timeout=10_000)
    texts = {grid.grid_layout.itemAt(i).widget().file_path: grid.grid_layout.itemAt(i).widget().metadata_label.text()
             for i in range(grid.grid_layout.count())}
    assert "50% known" in texts[counted] and "known" not in texts[other]
