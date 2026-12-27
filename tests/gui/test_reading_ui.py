"""Settings dialog buttons, dropdown wheel, subtitles menu and the popup's place beside the page."""

import pytest
from PySide6.QtCore import QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication, QDialogButtonBox

from immersion_app.gui.controllers.settings_controller import SettingsController
from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.command_bar import CommandBar
from immersion_app.gui.widgets.pdf_status_bar import PDFStatusBar
from immersion_app.gui.widgets.screen_miner_settings_dialog import ScreenMinerSettingsDialog
from immersion_app.gui.widgets.settings_dialog import SettingsDialog
from immersion_app.gui.widgets.translation_popover import TranslationPopover
from immersion_app.gui.widgets.transport_bar import TransportBar

LANGUAGES = [("es", "Spanish"), ("en", "English"), ("fr", "French")]


@pytest.fixture(params=[SettingsDialog, ScreenMinerSettingsDialog])
def dialog(request, qtbot):
    dialog = request.param(languages=LANGUAGES, data_folder="/tmp/data")
    qtbot.addWidget(dialog)
    dialog.show()
    return dialog


def test_wheel_does_not_change_dropdowns(dialog):
    combos = [dialog.learning_combo, dialog.theme_combo, getattr(dialog, "scheme_combo", dialog.native_combo)]
    for combo in combos:
        combo.setCurrentIndex(0)
        event = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(), QPoint(0, -120), Qt.MouseButton.NoButton,
                            Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
        QApplication.sendEvent(combo, event)
        assert combo.currentIndex() == 0


def test_dialog_buttons_have_no_icons_and_apply_keeps_it_open(dialog, qtbot):
    kinds = QDialogButtonBox.StandardButton
    assert all(button.icon().isNull() for button in dialog.button_box.buttons())
    with qtbot.waitSignal(dialog.apply_requested):
        dialog.button_box.button(kinds.Apply).click()
    assert dialog.isVisible()


def test_apply_saves_and_restyles_the_open_dialog(qtbot):
    dialog = SettingsDialog(languages=LANGUAGES, data_folder="/tmp/data")
    qtbot.addWidget(dialog)
    dialog.set_anki_status("Connected", "ok")
    controller = SettingsController.__new__(SettingsController)
    applied = []

    def apply(values):
        applied.append(values)
        Theme.apply_mode("dark")

    controller.apply = apply
    previous = Theme.current_mode()
    try:
        controller._apply_open_dialog(dialog)
        assert len(applied) == 1
        assert Theme.BG in dialog.styleSheet()
        assert Theme.SUCCESS in dialog.anki_status_label.styleSheet()
    finally:
        Theme.apply_mode(previous)


def test_subtitles_menu_emits_both_actions(qtbot):
    bar = TransportBar()
    qtbot.addWidget(bar)
    load, generate = bar.subtitles_menu.actions()
    with qtbot.waitSignal(bar.load_subtitles_requested):
        load.trigger()
    with qtbot.waitSignal(bar.generate_subtitles_requested):
        generate.trigger()


def test_buttons_have_tooltips_and_finger_sized_zoom(qtbot):
    status, command = PDFStatusBar(), CommandBar({})
    qtbot.addWidget(status)
    qtbot.addWidget(command)
    for button in (status.zoom_in_button, status.zoom_out_button, status.fit_width_button):
        assert button.toolTip()
        assert min(button.width(), button.height()) >= Theme.TOUCH_TARGET
    assert "▾" in command.recent_button.text()
    assert "Ctrl+O" in command.open_button.toolTip()


@pytest.fixture
def popover(qtbot):
    popover = TranslationPopover()
    qtbot.addWidget(popover)
    popover.set_content(word="casa", meaning="house")
    return popover


BOUNDS = QRect(0, 0, 1600, 800)
PAGE = QRect(500, 0, 600, 2000)


def test_popup_sits_in_the_margin_nearer_the_word(popover):
    word = QRect(560, 300, 40, 20)
    popover.position_beside_page(word, PAGE, BOUNDS)
    assert popover.geometry().right() < PAGE.left()
    assert abs(popover.geometry().center().y() - word.center().y()) <= 2

    popover.position_beside_page(QRect(1000, 300, 40, 20), PAGE, BOUNDS)
    assert popover.geometry().left() > PAGE.right()


def test_popup_stays_inside_the_bounds_vertically(popover):
    for y in (0, 780):
        popover.position_beside_page(QRect(560, y, 40, 20), PAGE, BOUNDS)
        assert BOUNDS.contains(popover.geometry())


def test_popup_with_no_margin_uses_the_edge_but_never_hides_the_word(popover):
    wide = QRect(-200, 0, 2000, 2000)
    popover.position_beside_page(QRect(600, 300, 40, 20), wide, BOUNDS)
    assert popover.geometry().left() == BOUNDS.left()

    at_edge = QRect(5, 300, 40, 20)
    popover.position_beside_page(at_edge, wide, BOUNDS)
    assert not popover.geometry().intersects(at_edge)


def test_popup_does_not_cover_the_shortcut_panel(popover):
    panel = QRect(1150, 250, 450, 200)
    word = QRect(900, 300, 40, 20)
    popover.position_beside_page(word, PAGE, BOUNDS, avoid=panel)
    assert not popover.geometry().intersects(panel)
    assert not popover.geometry().intersects(word)


def _open_book(window, qtbot, tmp_path):
    import pymupdf

    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "hola mundo")
    doc.save(tmp_path / "book.pdf")
    doc.close()
    window.mining_controller.prefetch_translations = lambda words: None
    window.resize(1600, 700)
    window.show()
    window.pdf_controller.load_pdf(str(tmp_path / "book.pdf"))
    qtbot.waitUntil(lambda: bool(window.pdf_controller.page_words) and not window.pdf_controller.render_pending)
    qtbot.wait(100)


@pytest.fixture
def window(qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    from immersion_app.gui.main_window import UnifiedSentenceMinerWindow

    win = UnifiedSentenceMinerWindow()
    qtbot.addWidget(win)
    return win


def test_settings_button_opens_the_dialog_directly(window):
    opened = []
    window.settings_controller.show_dialog = lambda page="": opened.append(True)
    window.command_bar.settings_button.click()
    assert opened == [True]


def test_popup_follows_its_word_and_hides_while_it_is_out_of_view(window, qtbot, tmp_path):
    _open_book(window, qtbot, tmp_path)
    word = window.pdf_controller.page_word_order[0]
    window.selection.set_pdf_selection(word="hola", sentence="hola mundo", selected_words=[word],
                                       highlight_bboxes=[word[:4]])
    window.selection.set_translation("hello")
    popover, bar = window.translation_popover, window.scroll_area.verticalScrollBar()
    assert popover.isVisible()
    bar.setValue(bar.maximum())
    assert not popover.isVisible()
    bar.setValue(0)
    assert popover.isVisible()
    window._on_escape()
    bar.setValue(5)
    assert not popover.isVisible()  # dismissed popups stay dismissed
