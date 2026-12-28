import pymupdf
import pytest
from PySide6.QtCore import QPoint, Qt

from immersion_app.core.find_state import FindState
from immersion_app.core.mode import WorkspaceMode


def test_find_state_starts_at_current_page_and_wraps():
    state = FindState()
    state.start("casa")
    state.set_matches([(0, (0, 0, 1, 1)), (2, (0, 0, 1, 1))], from_page=1)
    assert state.index == 1
    state.step(1)
    assert state.index == 0
    state.step(-1)
    assert state.index == 1
    state.set_matches([])
    assert state.current is None


@pytest.fixture
def window(qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    from immersion_app.gui.main_window import UnifiedSentenceMinerWindow

    path = tmp_path / "book.pdf"
    doc = pymupdf.open()
    for text in ("hola mundo", "nada", "otra casa y Casa"):
        doc.new_page().insert_text((72, 72), text)
    doc.save(path)
    doc.close()

    win = UnifiedSentenceMinerWindow()
    qtbot.addWidget(win)
    win.mining_controller.prefetch_translations = lambda words: None
    win.resize(1600, 900)
    win.show()
    win.pdf_controller.load_pdf(str(path))
    qtbot.waitUntil(lambda: bool(win.pdf_controller.page_words) and not win.pdf_controller.render_pending)
    qtbot.wait(100)
    return win


def test_find_jumps_across_pages_and_escape_closes(window, qtbot):
    window.shortcuts.actions["find"].trigger()
    assert window.find_bar.isVisible()
    qtbot.keyClicks(window.find_bar.input, "casa")
    qtbot.waitUntil(lambda: window.find_bar.count_label.text() == "1 of 2")
    assert window.pdf_controller.current_page_index == 2
    qtbot.waitUntil(lambda: len(window.pdf_label._find_items) == 2)
    qtbot.keyClick(window.find_bar.input, Qt.Key.Key_Return)
    assert window.find_bar.count_label.text() == "2 of 2"
    window._on_escape()
    assert not window.find_bar.isVisible()
    assert window.pdf_label._find_items == []


def test_click_beside_page_clears_selection(window, qtbot):
    def select():
        window.selection.set_pdf_selection(
            word="hola", sentence="hola mundo", selected_words=[window.pdf_controller.page_word_order[0]],
            highlight_bboxes=[],
        )

    viewport = window.scroll_area.viewport()
    assert window.pdf_label.geometry().left() > 5, "page should be centred with margins"
    for target, point in ((viewport, QPoint(3, 50)), (window.pdf_page.reading_column, QPoint(2, 50))):
        select()
        qtbot.mouseClick(target, Qt.MouseButton.LeftButton, pos=point)
        assert window.selection.word == ""

    # A click on a word reaches the viewport by propagation and must keep its selection.
    window.mining_controller.request_translation = lambda text: None
    word = window.pdf_controller.page_word_order[0]
    zoom = window.pdf_controller.zoom_factor
    qtbot.mouseClick(
        window.pdf_label, Qt.MouseButton.LeftButton,
        pos=QPoint(int((word[0] + word[2]) / 2 * zoom), int((word[1] + word[3]) / 2 * zoom)),
    )
    assert window.selection.word.lower() == "hola"
