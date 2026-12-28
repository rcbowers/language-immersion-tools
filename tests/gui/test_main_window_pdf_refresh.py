"""Regression: theme and vocabulary changes must refresh an open PDF.

``window.doc`` used to be a plain attribute that was never assigned by the real load path, so
both refreshes were silently skipped.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject, Signal

from immersion_app.core.anki_analytics import AnkiAnalyticsManager
from immersion_app.core.known_words_state import KnownWordsState
from immersion_app.core.user_data import default_user_data
from immersion_app.core.word_marks import WordMarks
from immersion_app.gui.controllers import word_highlight_controller as whc
from immersion_app.gui.main_window import UnifiedSentenceMinerWindow


def test_doc_property_reflects_pdf_service():
    window = UnifiedSentenceMinerWindow.__new__(UnifiedSentenceMinerWindow)
    window.pdf_service = MagicMock(doc="book")
    assert window.doc == "book"
    window.pdf_service.doc = None
    assert window.doc is None


@pytest.mark.parametrize("doc", [None, "book"])
def test_theme_refresh_rerenders_only_an_open_pdf(doc):
    window = MagicMock(doc=doc)
    UnifiedSentenceMinerWindow._apply_theme(window, refresh_pdf=True)
    assert window.pdf_controller.render_current_page.called is bool(doc)
    window.pdf_page.refresh_theme.assert_called_once()


class _Window(QObject):
    def __init__(self, doc, folder):
        super().__init__()
        self.doc, self.current_pdf_path = doc, "book.pdf"
        self.pdf_controller, self.subtitle_label, self.command_bar = MagicMock(), MagicMock(), MagicMock()
        self.pdf_status_bar, self.thread_pool, self.words_controller = MagicMock(), MagicMock(), MagicMock()
        self.anki_service, self.learning_language = MagicMock(is_connected=True), "es"
        self.user_data = default_user_data()
        self.known_words = KnownWordsState(self.user_data, WordMarks(folder / "marks.json"), self)


@pytest.fixture
def highlights(qapp, monkeypatch, tmp_path):
    class Anki(QObject):
        vocabulary_loaded = Signal(object)

    saved = []
    monkeypatch.setattr(whc, "load_snapshot", lambda: {"Casa"})
    monkeypatch.setattr(whc, "save_snapshot", saved.append)
    monkeypatch.setattr("immersion_app.core.anki_analytics.save_user_data", lambda _data: None)
    window = _Window("book", tmp_path)
    controller = whc.WordHighlightController(window, AnkiAnalyticsManager(default_user_data()))
    anki = Anki(window)
    controller.start(anki)
    return SimpleNamespace(window=window, controller=controller, anki=anki, saved=saved)


def test_highlights_start_with_the_saved_words(highlights):
    assert highlights.controller.words == {"casa"}


def test_a_new_card_updates_page_subtitles_and_counts(highlights):
    window = highlights.window
    highlights.controller.record_card_added("Hola")
    assert highlights.controller.words == {"casa", "hola"}
    window.command_bar.set_stats.assert_called_once_with(1, 2)
    window.pdf_controller.refresh_word_highlights.assert_called_once()  # overlay only, no re-raster
    shows = window.subtitle_label.set_highlighted.call_args.args[0]
    assert shows("Hola") and not shows("perro")


def test_words_from_anki_replace_the_saved_ones(highlights):
    highlights.anki.vocabulary_loaded.emit({"perro"})
    assert highlights.saved == [{"perro"}] and highlights.controller.words == {"perro"}


def test_no_page_refresh_without_an_open_pdf(highlights):
    highlights.window.doc = None
    highlights.controller.refresh()
    highlights.window.pdf_controller.refresh_word_highlights.assert_not_called()
