"""The media player: seeking, subtitle offset, size, and errors told once."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject
from PySide6.QtMultimedia import QMediaPlayer

from immersion_app.gui.controllers import player_controller as pc
from immersion_app.gui.widgets.video_page import VideoPage


@pytest.fixture
def setup(qtbot, monkeypatch):
    class Window(QObject):
        _set_status = MagicMock()
        _persist_session = MagicMock()

    window = Window()
    window.media_player = MagicMock()
    window.media_player.duration.return_value = 60_000
    window.media_player.position.return_value = 2_000
    page = VideoPage(set())
    qtbot.addWidget(page)
    video = MagicMock(current_video_path="/films/film.mkv")
    video.video_service = SimpleNamespace(subtitle_offset_ms=0)
    video.video_service.set_offset = lambda ms: setattr(video.video_service, "subtitle_offset_ms", ms)
    boxes = MagicMock()
    monkeypatch.setattr(pc, "QMessageBox", boxes)
    return SimpleNamespace(window=window, page=page, video=video, boxes=boxes, player=pc.PlayerController(window, page, video))


@pytest.mark.parametrize("delta, target", [(-5_000, 0), (5_000, 7_000), (90_000, 60_000)])
def test_seeking_stays_inside_the_video(setup, delta, target):
    setup.player.seek_relative(delta)
    setup.window.media_player.setPosition.assert_called_once_with(target)


def test_subtitle_offset_is_applied_shown_and_saved(setup):
    setup.player.adjust_subtitle_offset(-500)
    assert setup.video.video_service.subtitle_offset_ms == -500
    assert not setup.page.offset_label.isHidden() and "0.50s behind" in setup.page.offset_label.text()
    setup.video.refresh_subtitle_for_position.assert_called_once_with(2_000)
    setup.window._persist_session.assert_called_once()


def test_size_has_limits(setup):
    for _ in range(30):
        setup.player.change_scale(0.1)
    assert setup.player.scale == pc.LARGEST_SCALE and setup.page.subtitle_label.height() == 160
    for _ in range(30):
        setup.player.change_scale(-0.1)
    assert setup.player.scale == pc.SMALLEST_SCALE


def test_the_slider_seeks_when_released(setup):
    bar = setup.page.transport_bar
    bar.slider_pressed.emit()
    assert setup.video.slider_dragging is True
    bar.slider_moved.emit(30_000)
    assert bar.time_label.text() == "00:30 / 01:00"
    bar.slider_released.emit()
    assert setup.video.slider_dragging is False
    setup.window.media_player.setPosition.assert_called_once()


def test_a_repeated_error_is_shown_once_per_file(setup):
    error = QMediaPlayer.Error.FormatError
    setup.player._on_error(QMediaPlayer.Error.NoError, "")
    for _ in range(3):
        setup.player._on_error(error, "bad codec")
    assert setup.boxes.critical.call_count == 1 and "film.mkv" in setup.boxes.critical.call_args.args[2]
    setup.video.current_video_path = "/films/other.mkv"
    setup.player._on_error(error, "bad codec")
    assert setup.boxes.critical.call_count == 2


def test_a_file_that_is_no_video_is_reported_once(setup):
    for _ in range(2):
        setup.player._on_status_changed(QMediaPlayer.MediaStatus.InvalidMedia)
    assert setup.boxes.warning.call_count == 1
    setup.player._on_status_changed(QMediaPlayer.MediaStatus.LoadedMedia)
    setup.window._set_status.assert_called_with("Video ready: film.mkv")
