"""Switching between modes from the command bar, Screen Miner window and shortcuts."""

from __future__ import annotations

import fitz
import pytest
from PySide6.QtCore import Qt
from PySide6.QtMultimedia import QMediaPlayer

from immersion_app.core.mode import WorkspaceMode
from immersion_app.gui.controllers import workspace_controller as wc
from immersion_app.gui.widgets.mode_switch_button import ModeSwitchButton
from tests.gui.test_main_window_smoke import _wait_for_startup, window  # noqa: F401  (fixture)


class _Player:
    """Stands in for QMediaPlayer: playing, at 65 s."""

    def __init__(self):
        self.state = QMediaPlayer.PlaybackState.PlayingState

    def playbackState(self):
        return self.state

    def pause(self):
        self.state = QMediaPlayer.PlaybackState.PausedState

    def stop(self):
        self.state = QMediaPlayer.PlaybackState.StoppedState

    def position(self):
        return 65_000

    def duration(self):
        return 100_000


@pytest.fixture
def app(qtbot, window, monkeypatch):  # noqa: F811
    screen = window.screen_workspace_controller
    for hotkey in (screen.hotkey, screen.paste_hotkey):
        monkeypatch.setattr(hotkey, "start", lambda key: "")
        monkeypatch.setattr(hotkey, "stop", lambda: None)
    monkeypatch.setattr(type(screen.settings), "save", lambda self: None)
    window.show()
    _wait_for_startup(qtbot, window)
    return window


@pytest.fixture
def book(tmp_path):
    path = tmp_path / "book.pdf"
    doc = fitz.open()
    for number in range(3):
        doc.new_page().insert_text((72, 72), f"palabra numero {number}")
    doc.save(path)
    return str(path)


def _open_book(qtbot, app, book, page=1):
    app.pdf_controller.load_pdf(book, initial_page_index=page)
    qtbot.waitUntil(lambda: bool(app.pdf_controller.page_words), timeout=5000)


def _open_fake_video(app):
    app.media_player = _Player()
    app.video_controller.current_video_path = app.current_video_path = "/v/clip.mp4"
    app.mode_manager.set_video_loaded(True)


def test_reading_to_screen_miner_and_back_resumes_the_page(qtbot, app, book):
    _open_book(qtbot, app, book)
    screen = app.screen_workspace_controller.window
    app.command_bar.mode_requested.emit(WorkspaceMode.SCREEN)
    assert screen.isVisible() and not app.isVisible()
    assert app.usage_tracker._current_file_path == ""  # not counted as reading time

    screen.mode_requested.emit(WorkspaceMode.PDF)
    assert app.isVisible() and not screen.isVisible()
    assert app.mode_manager.current_mode == WorkspaceMode.PDF
    assert app.workspace_stack.currentWidget() is app.pdf_page
    assert app.current_page_index == 1
    assert (app.current_source_name, app.current_source_location) == ("book.pdf", "Page 2")
    assert app.command_bar.title_widget.title_label.text() == "book.pdf"
    assert app.command_bar.page_current_input.text() == "2"
    assert app.usage_tracker._current_file_path.endswith("book.pdf")


def test_opening_a_file_from_screen_miner_restores_the_main_window(app, book, monkeypatch):
    screen = app.screen_workspace_controller.window
    app.mode_switch_controller.switch_to(WorkspaceMode.SCREEN)
    parents = []
    answer = [""]
    monkeypatch.setattr(
        wc.QFileDialog, "getOpenFileName", lambda parent, *a: parents.append(parent) or (answer[0], "")
    )
    screen.mode_requested.emit(WorkspaceMode.PDF)  # cancelled
    assert app.mode_manager.current_mode == WorkspaceMode.SCREEN and screen.isVisible()
    answer[0] = book
    screen.mode_requested.emit(WorkspaceMode.PDF)
    assert app.mode_manager.current_mode == WorkspaceMode.PDF
    assert app.isVisible() and not screen.isVisible()
    assert parents == [screen, screen]


def test_leaving_video_pauses_it_and_returning_restores_its_source(qtbot, app, book):
    _open_book(qtbot, app, book)
    _open_fake_video(app)
    app.mode_switch_controller.switch_to(WorkspaceMode.VIDEO)
    assert (app.current_source_name, app.current_source_location) == ("clip.mp4", app._fmt_ms(65_000))
    assert app.command_bar.page_current_input.isHidden()
    app.media_player.state = QMediaPlayer.PlaybackState.PlayingState

    app.mode_switch_controller.switch_to(WorkspaceMode.PDF)
    assert app.media_player.state == QMediaPlayer.PlaybackState.PausedState
    app.video_controller.on_position_changed(66_000)  # late update from the paused player
    assert app.current_source_location == "Page 2"


def test_background_page_render_leaves_video_mode_alone(qtbot, app, book):
    _open_book(qtbot, app, book)
    _open_fake_video(app)
    app.mode_switch_controller.switch_to(WorkspaceMode.VIDEO)
    app.pdf_controller.render_current_page()
    qtbot.waitUntil(lambda: not app.pdf_controller.render_pending, timeout=5000)
    assert app.current_source_name == "clip.mp4"
    assert app.current_source_location == app._fmt_ms(65_000)
    assert app.command_bar.page_current_input.isHidden()


def test_selected_word_does_not_follow_into_another_mode(qtbot, app, book):
    _open_book(qtbot, app, book)
    app.selection.set_manual_word("palabra")
    app.mode_switch_controller.switch_to(WorkspaceMode.LOOKUP)
    assert app.selection.word == ""
    assert app.command_bar.close_button.isHidden()


def test_launcher_choice_keeps_the_document_open(qtbot, app, book):
    _open_book(qtbot, app, book)
    app.mode_switch_controller.switch_to(WorkspaceMode.WELCOME)
    assert app.workspace_stack.currentWidget() is app.welcome_page
    assert app.command_bar.page_current_input.isHidden()
    assert app.pdf_service.doc is not None
    app.mode_switch_controller.switch_to(WorkspaceMode.PDF)
    assert app.command_bar.title_widget.title_label.text() == "book.pdf"


def test_shortcuts_switch_modes_in_both_windows(qtbot, app):
    app.activateWindow()
    qtbot.waitUntil(app.isActiveWindow)
    qtbot.keyClick(app, Qt.Key.Key_3, Qt.KeyboardModifier.ControlModifier)
    screen = app.screen_workspace_controller.window
    assert app.mode_manager.current_mode == WorkspaceMode.SCREEN
    screen.activateWindow()
    qtbot.waitUntil(screen.isActiveWindow)
    qtbot.keyClick(screen, Qt.Key.Key_4, Qt.KeyboardModifier.ControlModifier)
    assert app.mode_manager.current_mode == WorkspaceMode.LOOKUP
    assert app.isVisible() and not screen.isVisible()


def test_mode_button_marks_the_mode_and_only_emits(qtbot):
    button = ModeSwitchButton()
    qtbot.addWidget(button)
    button.set_current_mode(WorkspaceMode.PDF)
    with qtbot.waitSignal(button.mode_requested) as caught:
        button.mode_actions[WorkspaceMode.SCREEN].trigger()
    assert caught.args == [WorkspaceMode.SCREEN]
    checked = [mode for mode, action in button.mode_actions.items() if action.isChecked()]
    assert checked == [WorkspaceMode.PDF]
