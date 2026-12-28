"""Reading and watching in Japanese in the real window."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPointF, Qt

from immersion_app.media.subtitle_parser import SRTParser
from tests.book_files import write_epub
from tests.gui.test_main_window_smoke import window  # noqa: F401 (fixture)

NONE, SHIFT = Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier


@pytest.fixture
def japanese(qtbot, window, tmp_path, monkeypatch):  # noqa: F811
    backend = SimpleNamespace(offline_available=False, translate=lambda *args: "EN", alternatives=lambda *args: [])
    monkeypatch.setattr(window.translation_service, "_get_translation_backend", lambda: backend)
    # The window fixture moves only one of the two paths this compares.
    monkeypatch.setattr(window.settings_controller, "reload_from_disk", lambda: False)
    window.language_controller.set_learning("ja")
    window.pdf_controller.load_pdf(write_epub(tmp_path / "book.epub", "<p>母は花が好きだ。今日は雨です、寒いです。</p>"))
    qtbot.waitUntil(lambda: bool(window.pdf_controller.page_words) and not window.pdf_controller.render_pending)
    return window


def _click(window, text, modifiers=NONE, nth=0):
    pdf = window.pdf_controller
    word = [w for w in pdf.page_word_order if w[4] == text][nth]
    pdf.click_at(QPointF((word[0] + word[2]) / 2 * pdf.zoom_factor, (word[1] + word[3]) / 2 * pdf.zoom_factor), modifiers)


def test_clicking_words_and_phrases_in_a_book(japanese):
    window = japanese
    _click(window, "は")
    assert (window.selection.word, window.selection.sentence) == ("は", "母は花が好きだ。")
    assert window.mining_controller.card().word_span == (1, 2)
    _click(window, "雨")
    _click(window, "寒い", SHIFT)
    assert window.selection.word == "雨です、寒い"
    assert window.mining_controller.card().word_span == (3, 9)
    assert len(window.selection.pdf.highlight_bboxes) == 1


def test_changing_the_language_splits_the_open_page_again(qtbot, japanese):
    japanese.language_controller.set_learning("es")
    qtbot.waitUntil(lambda: any("母は花" in w[4] for w in japanese.pdf_controller.page_word_order))
    japanese.language_controller.set_learning("ja")
    qtbot.waitUntil(lambda: any(w[4] == "母" for w in japanese.pdf_controller.page_word_order))


def test_subtitles_are_split_when_shown(japanese):
    service = japanese.video_service
    service.subtitle_parser = SRTParser.from_text("1\n00:00:01,000 --> 00:00:02,000\n<i>今日は暑い、ですね。</i>\n")
    line = service.subtitle_at_position(1500)
    assert [w.word for w in line.words] == ["今日", "は", "暑い", "です", "ね"]
    assert all(line.text[w.start:w.end] == w.word for w in line.words)
    service.set_language("es")
    assert [w.word for w in service.subtitle_at_position(1500).words] == ["今日は暑い", "ですね"]
