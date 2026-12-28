"""Windows, bars and controls on a small or strongly scaled screen (1280 x 720 at 150 %), and on Windows."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QMimeData, QRect, Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QWidget

from immersion_app.gui import theme as theme_module
from immersion_app.gui import title_bars
from immersion_app.gui.controllers.feedback_controller import FeedbackController
from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.command_bar import CommandBar
from immersion_app.gui.widgets.line_icons import _SHAPES, button_icon
from immersion_app.gui.widgets.screen_fit import fitting_size
from immersion_app.gui.widgets.transport_bar import TransportBar
from immersion_app.gui.widgets.words_dialog import WordsDialog
from immersion_app.core.screen_miner_state import ScreenMinerState
from immersion_app.gui.widgets.screen_miner_window import ScreenMinerWindow

LAPTOP = QRect(0, 0, 1280, 672)  # 1920 x 1080 at 150 %, without the taskbar


@pytest.fixture
def bar(qtbot):
    window = QWidget()  # a window of its own could not get narrower than its layout
    qtbot.addWidget(window)
    window.resize(1900, 200)
    bar = CommandBar({}, window)
    bar.set_title("Cien años de soledad, edición conmemorativa.epub", "471 pages")
    bar.set_file_loaded(True)
    bar.set_page_info(12, 471)
    bar.set_task("Counting words… 45%")
    bar.resize(1280, bar.height())
    window.show()
    yield bar


def test_the_top_bar_fits_a_small_screen_with_everything_open(bar, qtbot):
    assert bar.minimumSizeHint().width() < 1200
    qtbot.waitUntil(lambda: bar.help_button.geometry().right() < bar.width())
    assert bar.settings_button.width() >= bar.settings_button.sizeHint().width()


def test_the_less_important_parts_of_the_bar_come_and_go_with_the_width(bar, qtbot):
    title = bar.title_widget.title_label
    bar.resize(bar.minimumSizeHint().width(), bar.height())
    qtbot.waitUntil(bar.stats_chip.isHidden)
    assert title.shown_text().endswith("…") and title.text().endswith(".epub")
    bar.resize(1900, bar.height())
    qtbot.waitUntil(bar.stats_chip.isVisible)
    qtbot.waitUntil(lambda: title.shown_text() == title.text())
    assert bar.translation_label.isHidden()  # the reading page shows it
    bar.set_page_info(0, 0)
    assert bar.translation_label.isVisible()


def test_windows_are_not_taller_than_the_screen(qtbot):
    width, height = fitting_size(Theme.WORDS_DIALOG_WIDTH, Theme.WORDS_DIALOG_HEIGHT, LAPTOP)
    assert (width, height) == (Theme.WORDS_DIALOG_WIDTH, LAPTOP.height() - Theme.WINDOW_FRAME_HEIGHT)
    dialog = WordsDialog()
    qtbot.addWidget(dialog)
    assert dialog.minimumSizeHint().height() <= height
    assert fitting_size(400, 300, LAPTOP) == (400, 300)


def test_screen_miner_is_as_wide_as_its_buttons_need(qtbot):
    window = ScreenMinerWindow(ScreenMinerState())
    qtbot.addWidget(window)
    for button in window._header_buttons:
        button.setText("A much longer text")
    window.apply_theme()
    window.resize(1, 1)
    window.show()
    for button in window._header_buttons:
        assert button.width() >= button.sizeHint().width()


def test_text_pasted_into_the_type_box_goes_on_one_line(qtbot):
    window = ScreenMinerWindow(ScreenMinerState())
    qtbot.addWidget(window)
    text = QMimeData()
    text.setText("No creo que a nadie\nle importe.\n")
    window.editor.insertFromMimeData(text)
    assert window.editor.toPlainText() == "No creo que a nadie le importe."


def test_messages_stay_above_the_subtitle():
    page = SimpleNamespace(isVisible=lambda: True, height_below_picture=lambda: 118)
    controller = SimpleNamespace(window=SimpleNamespace(video_page=page))
    assert FeedbackController._bottom_margin(controller) == 118 + Theme.DIALOG_MARGIN
    page.isVisible = lambda: False
    assert FeedbackController._bottom_margin(controller) == Theme.STATUS_BAR_HEIGHT + Theme.DIALOG_MARGIN


def test_the_video_buttons_are_drawn_not_characters(qtbot):
    bar = TransportBar()
    qtbot.addWidget(bar)
    for button in (bar.play_pause_button, bar.previous_line_button, bar.next_line_button):
        assert not button.text() and not button.icon().isNull()
    before = bar.play_pause_button.icon().cacheKey()
    bar.set_play_state(True)
    assert bar.play_pause_button.icon().cacheKey() != before


@pytest.mark.parametrize("name", sorted(_SHAPES))
def test_every_icon_draws_something(qtbot, name):
    image = button_icon(name, "#ff0000", 16).pixmap(16, 16).toImage()
    assert any(image.pixelColor(x, y).alpha() for x in range(image.width()) for y in range(image.height()))


@pytest.mark.parametrize("mode", sorted(Theme._PALETTES))
def test_ticks_and_arrows_exist_in_every_theme(mode):
    before = Theme.current_mode()
    try:
        Theme.apply_mode(mode)
        for name, color in (("tick", Theme.ACCENT_TEXT), ("arrow", Theme.TEXT)):
            path = Theme.control_image(name, color).removeprefix('url("').removesuffix('")')
            image = QImage(path)
            assert not image.isNull()
            ink = max((image.pixelColor(x, y) for x in range(image.width()) for y in range(image.height())), key=lambda c: c.alpha())
            assert (ink.lightnessF() > 0.5) == (theme_module.QColor(color).lightnessF() > 0.5)
    finally:
        Theme.apply_mode(before)


def test_the_title_bar_follows_the_theme_on_windows_only(monkeypatch):
    asked = []
    hints = SimpleNamespace(setColorScheme=asked.append)
    monkeypatch.setattr(title_bars, "QGuiApplication", SimpleNamespace(styleHints=lambda: hints))
    monkeypatch.setattr(title_bars.Theme, "is_dark", classmethod(lambda cls: True))
    monkeypatch.setattr(title_bars.sys, "platform", "linux")
    title_bars.match_title_bars()
    assert not asked
    monkeypatch.setattr(title_bars.sys, "platform", "win32")
    title_bars.match_title_bars()
    assert asked == [Qt.ColorScheme.Dark]
