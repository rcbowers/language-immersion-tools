"""Using the app without a mouse, on the real window."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QAbstractSlider, QComboBox, QDialog, QHBoxLayout, QLineEdit, QPushButton, QWidget

from epub_fixtures import make_epub  # noqa: F401 (fixture)

from immersion_app.core.word_text import clean_word
from immersion_app.core.mode import WorkspaceMode
from immersion_app.gui.widgets.activity_analytics_dialog import ActivityAnalyticsDialog
from immersion_app.gui.widgets.keyboard_focus import KeyboardFocus
from immersion_app.gui.widgets.shortcut_tip import set_tip
from tests.gui.test_main_window_smoke import window  # noqa: F401 (fixture)


@pytest.fixture
def reader(window, qtbot, make_epub):  # noqa: F811
    window.pdf_controller.load_pdf(str(make_epub(chapters=3)))
    qtbot.waitUntil(lambda: bool(window.pdf_controller.page_words))
    return window


def _run(window, name):
    window.shortcuts.actions[name].trigger()


def test_words_are_picked_with_the_keyboard(reader):
    words = [clean_word(word[4]) for word in reader.pdf_controller.page_word_order]
    words = [word for word in words if word]
    _run(reader, "next-word")
    assert reader.selection.word == words[0]
    _run(reader, "next-word")
    assert reader.selection.word == words[1]
    _run(reader, "extend-right")
    assert reader.selection.word == " ".join(words[1:3])
    _run(reader, "extend-left")
    assert reader.selection.word == words[1]
    _run(reader, "previous-word")
    _run(reader, "previous-word")  # stays at the first word
    assert reader.selection.word == words[0]


def test_the_word_below_is_in_another_line(reader):
    _run(reader, "next-word")
    first = reader.selection.pdf.selected_words[0]
    _run(reader, "word-below")
    below = reader.selection.pdf.selected_words[0]
    assert below[1] > first[1]
    _run(reader, "word-above")
    assert reader.selection.pdf.selected_words[0][1] == first[1]


def test_help_lists_the_current_mode_and_filters(reader, qtbot):
    _run(reader, "help")
    dialog = reader.help_controller.dialog
    assert "Reading" in dialog.windowTitle()
    assert ("Ctrl+D", "Bookmark this page") in dialog.rows()
    dialog.search_edit.setText("bookmark")
    assert dialog.rows() and all("bookmark" in " ".join(row).casefold() for row in dialog.rows())
    dialog.reject()
    qtbot.waitUntil(lambda: reader.help_controller.dialog is None)


def test_changed_keys_show_up_in_the_tips(reader):
    try:
        reader.shortcuts.apply({"bookmark": "Ctrl+J"})
        assert "Ctrl+J" in reader.pdf_status_bar.bookmark_button.toolTip()
    finally:
        reader.shortcuts.apply({})
    assert "Ctrl+D" in reader.pdf_status_bar.bookmark_button.toolTip()


@pytest.mark.parametrize("mode", [WorkspaceMode.WELCOME, WorkspaceMode.PDF, WorkspaceMode.VIDEO, WorkspaceMode.LOOKUP])
def test_every_control_has_a_name(window, mode):  # noqa: F811
    window.mode_manager.set_mode(mode, force=True)
    nameless = []
    for widget in window.findChildren(QWidget):
        if not isinstance(widget, (QAbstractButton, QAbstractSlider, QComboBox, QLineEdit)) or not widget.isVisibleTo(window):
            continue
        if isinstance(widget.parentWidget(), QLineEdit) or widget.objectName().startswith("qt_"):
            continue  # parts of Qt's own controls
        text = widget.text() if isinstance(widget, QAbstractButton) else ""
        if widget.metaObject().className() == "QScrollBar" or any(character.isalpha() for character in text):
            continue
        if not widget.accessibleName():
            nameless.append(f"{type(widget).__name__} {text!r} {widget.toolTip()!r}")
    assert nameless == []


@pytest.fixture
def two_buttons(qtbot):
    host = QWidget()
    layout = QHBoxLayout(host)
    host.one, host.two = QPushButton("One"), QPushButton("Two")
    layout.addWidget(host.one)
    layout.addWidget(host.two)
    host.focus = KeyboardFocus(host)
    qtbot.addWidget(host)
    host.show()
    host.activateWindow()
    qtbot.waitUntil(host.isActiveWindow)
    host.one.setFocus()
    qtbot.waitUntil(host.one.hasFocus)
    return host


def test_tab_shows_a_ring_and_a_click_removes_it(two_buttons):
    assert two_buttons.focus.ring is None
    QTest.keyClick(two_buttons.one, Qt.Key.Key_Tab)
    assert two_buttons.two.hasFocus()
    assert two_buttons.focus.ring.geometry().contains(two_buttons.two.geometry().center())
    QTest.mouseClick(two_buttons.two, Qt.MouseButton.LeftButton, pos=QPoint(3, 3))
    assert two_buttons.focus.ring is None


def test_enter_presses_the_focused_button_once(two_buttons):
    clicks = []
    two_buttons.one.clicked.connect(lambda: clicks.append(1))
    QTest.keyClick(two_buttons.one, Qt.Key.Key_Return)
    QTest.keyClick(two_buttons.one, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    assert clicks == [1]


def test_the_ring_survives_a_closed_window(two_buttons, qtbot):
    dialog = QDialog(two_buttons)
    button = QPushButton("Close", dialog)
    dialog.show()
    button.setFocus()
    QTest.keyClick(button, Qt.Key.Key_Tab)
    dialog.close()
    dialog.deleteLater()
    qtbot.wait(20)
    two_buttons.activateWindow()
    two_buttons.two.setFocus()
    two_buttons.one.setFocus()


def test_a_symbol_button_is_named_by_its_tip(qtbot):
    button = QPushButton("★")
    qtbot.addWidget(button)
    set_tip(button, "Bookmark this page ({bookmark})")
    assert button.accessibleName() == "Bookmark this page"


def test_activity_shows_numbers_only_once_there_are_some(qtbot):
    dialog = ActivityAnalyticsDialog()
    qtbot.addWidget(dialog)
    dialog.render_snapshot({})
    assert not dialog.empty_label.isHidden() and all(card.isHidden() for card in dialog.summary_cards)
    day = {"date": "2026-12-01", "active_seconds": 600, "pages_advanced": 4,
           "sources": [{"source_name": "Libro.epub", "file_type": "epub", "active_seconds": 600, "pages_advanced": 4}]}
    dialog.render_snapshot({"summary": {"today_active_seconds": 600}, "trend": [day], "daily_activity": [day]})
    assert dialog.empty_label.isHidden() and not dialog.summary_cards[0].isHidden()


def test_subtitle_words_are_picked_with_the_keyboard(window):  # noqa: F811
    controller = window.video_controller
    calls = []

    class Word:
        def __init__(self, word):
            self.word = word

    class Subtitle:
        index = 3
        words = [Word("Hola"), Word("—"), Word("mundo")]

    controller.current_subtitle = Subtitle()
    controller.on_subtitle_click = lambda index, modifiers: calls.append((index, modifiers == Qt.KeyboardModifier.ShiftModifier))
    controller.step_word(1)
    window.selection.set_video_selection(word="Hola", sentence="", selected_indices=[0], anchor=(3, 0))
    controller.step_word(1, extend=True)
    window.selection.set_video_selection(word="x", sentence="", selected_indices=[2], anchor=(2, 2))  # another subtitle
    controller.step_word(-1)
    controller.current_subtitle = None
    assert calls == [(0, False), (2, True), (2, False)]
