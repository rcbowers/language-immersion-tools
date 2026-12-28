"""The bar below a book, on the real window."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pymupdf
import pytest
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QInputDialog, QMessageBox

from epub_fixtures import make_epub  # noqa: F401 (fixture)

import immersion_app
from immersion_app.core.reading_layout import ReadingLayout, set_current_layout
from immersion_app.gui.widgets.pdf_status_bar import PDFStatusBar
from tests.gui.test_main_window_smoke import window  # noqa: F401 (fixture)


@pytest.fixture(autouse=True)
def standard_layout():
    yield
    set_current_layout(ReadingLayout())
    ReadingLayout().use_style()


@pytest.fixture
def reader(window, qtbot, make_epub):  # noqa: F811
    window.pdf_controller.load_pdf(str(make_epub(chapters=3)))
    qtbot.waitUntil(lambda: bool(window.pdf_controller.page_words))
    return window


def _goto(window, qtbot, page):
    window.pdf_controller.jump_to_page(page + 1)
    qtbot.waitUntil(lambda: not window.pdf_controller.render_pending)


def test_trying_every_text_size_ends_where_it_began(reader, qtbot):
    controller, pages = reader.pdf_controller, reader.pdf_service.page_count()
    _goto(reader, qtbot, 5)
    size = reader.pdf_label.width()
    for text_size in (110, 150, 200, 80, 100):
        reader.reading_controller.set_layout(ReadingLayout(text_size=text_size))
    qtbot.waitUntil(lambda: not controller.render_pending)
    assert controller.current_page_index == 5 and reader.pdf_service.page_count() == pages
    assert abs(reader.pdf_label.width() - size) <= 2
    assert reader.user_data["preferences"]["reading_text_size"] == 100


def test_a_changed_book_reopens_at_the_same_words(reader, qtbot):
    _goto(reader, qtbot, 7)
    words = reader.pdf_service.first_words(7, 4)
    path = reader.pdf_controller.current_pdf_path
    reader._close_current_file()
    reader.reading_controller.set_layout(ReadingLayout(text_size=150))  # changed while no book is open
    reader.workspace_controller.open_path(path)
    page = reader.pdf_controller.current_page_index
    assert page > 7
    assert words in " ".join(reader.pdf_service.doc[page].get_text("text").split())


def test_contents_and_bookmarks_lead_to_their_page(reader, qtbot):
    reading, controller = reader.reading_controller, reader.pdf_controller
    _goto(reader, qtbot, 2)
    reader.shortcuts.actions["bookmark"].trigger()
    assert reader.pdf_status_bar.bookmark_button.text() == "★"
    reading.show_contents()
    assert [reading.contents.contents_list.item(i).text() for i in range(3)] == ["Capitulo 1", "Capitulo 2", "Capitulo 3"]
    reading.contents.contents_list.itemClicked.emit(reading.contents.contents_list.item(2))
    assert controller.current_page_index == reader.pdf_service.get_toc()[2][2] and not reading.contents.isVisible()
    reading.show_contents()
    reading.contents.bookmarks_button.click()
    marks = reading.contents.bookmark_list
    marks.itemActivated.emit(marks.item(0))
    assert controller.current_page_index == 2
    reading.show_contents()
    marks.setCurrentRow(0)
    reading.contents.remove_button.click()
    assert marks.count() == 0 and not reading.contents.empty_label.isHidden()
    assert reader.pdf_status_bar.bookmark_button.text() == "☆"


def test_the_checkbox_marks_pages_complete(reader, qtbot):
    _goto(reader, qtbot, 2)
    box = reader.pdf_status_bar.complete_checkbox
    assert not box.isChecked()
    box.click()
    path = reader.pdf_controller.current_pdf_path
    assert reader.completion_tracker.get_completed_pages(path) == [0, 1, 2]
    _goto(reader, qtbot, 3)
    assert not box.isChecked()
    _goto(reader, qtbot, 1)
    assert box.isChecked()


def test_a_password_is_asked_for_until_it_fits(window, qtbot, tmp_path, monkeypatch):  # noqa: F811
    path = tmp_path / "secreto.pdf"
    doc = pymupdf.open()
    doc.new_page()
    doc.save(str(path), encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="abc", owner_pw="def")
    answers, questions = iter([("wrong", True), ("abc", True), ("", False)]), []
    monkeypatch.setattr(QInputDialog, "getText", lambda *args: questions.append(args[2]) or next(answers))
    window.pdf_controller.load_pdf(str(path))
    assert window.pdf_service.page_count() == 1 and "Try again" in questions[1]
    qtbot.waitUntil(lambda: window.pdf_status_bar.text_button.isHidden())  # a PDF has no text options
    window._close_current_file()
    window.pdf_controller.load_pdf(str(path))
    assert window.pdf_service.doc is None and "needs a password" in window.status_state.message


def test_copy_protected_and_damaged_files_are_explained(window, tmp_path, monkeypatch):  # noqa: F811
    shown = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: shown.append(args[2]))
    drm, bad = tmp_path / "tienda.epub", tmp_path / "roto.pdf"
    with zipfile.ZipFile(drm, "w") as book:
        book.writestr("META-INF/rights.xml", "x")
    bad.write_bytes(b"nothing")
    window.pdf_controller.load_pdf(str(drm))
    window.pdf_controller.load_pdf(str(bad))
    assert "DRM" in shown[0] and "can't be read" in shown[1]


@pytest.fixture
def app_font(qapp):
    """The font ``app.main`` loads. Windows has none offscreen and measures boxes twice as wide."""
    fonts = [QFontDatabase.addApplicationFont(str(path))
             for path in (Path(immersion_app.__file__).parent / "gui" / "fonts").glob("Inter-*.ttf")]
    yield
    for font in fonts:
        QFontDatabase.removeApplicationFont(font)


@pytest.mark.parametrize("width", [900, 1100, 1366, 1900])
def test_nothing_in_the_bar_is_cut_off(app_font, qtbot, width):
    bar = PDFStatusBar()
    qtbot.addWidget(bar)
    bar.resize(width, bar.height())
    bar.show()
    qtbot.waitUntil(lambda: bar.width() == width)
    controls = (bar.contents_button, bar.bookmark_button, bar.text_button, bar.complete_checkbox, bar.legend,
                bar.instruction_label, bar.translation_mode_label, bar.anki_status_label)

    def all_fit():
        shown = [widget for widget in controls if widget.isVisible()]
        return len(shown) >= 6 and all(widget.width() >= widget.sizeHint().width() for widget in shown)

    qtbot.waitUntil(all_fit)
    assert bar.instruction_label.isVisible() or width < 1366
