"""The media player behind the video mode: creating it, its errors, seeking, and the size of the controls."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from PySide6.QtCore import QObject
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import QMessageBox

from immersion_app.core.word_text import format_ms, format_offset

logger = logging.getLogger(__name__)

SMALLEST_SCALE, LARGEST_SCALE = 0.7, 2.0
ERRORS = {
    QMediaPlayer.Error.ResourceError: "Could not access the video file. Check the file path and permissions.",
    QMediaPlayer.Error.FormatError: "Video format or codec not supported.",
    QMediaPlayer.Error.NetworkError: "Network error occurred while loading the video.",
    QMediaPlayer.Error.AccessDeniedError: "Permission denied. Cannot access this video file.",
}


class PlayerController(QObject):
    """The player itself is ``window.media_player``; it is None until a video is opened."""

    def __init__(self, window, page, video_controller):
        super().__init__(window)
        self.window = window
        self.page = page
        self.bar = page.transport_bar
        self.video_controller = video_controller
        self.scale = 1.0
        self._last_error_shown = None
        self._last_invalid_shown = None
        self.bar.slider_pressed.connect(self._on_slider_pressed)
        self.bar.slider_released.connect(self._on_slider_released)
        self.bar.slider_moved.connect(self._on_slider_moved)

    def ensure_player(self) -> None:
        """Create the player the first time a video is loaded."""
        if self.window.media_player is not None:
            return
        logger.info("Creating QMediaPlayer (QT_MEDIA_BACKEND=%s)", os.environ.get("QT_MEDIA_BACKEND", "not set"))
        player = QMediaPlayer(self.window)
        self.window.media_player = player
        self.window.audio_output = QAudioOutput(self.window)
        player.setAudioOutput(self.window.audio_output)
        player.setVideoOutput(self.page.video_widget)
        player.positionChanged.connect(self.video_controller.on_position_changed)
        player.durationChanged.connect(self._on_duration_changed)
        player.playbackStateChanged.connect(self._on_playback_state_changed)
        player.errorOccurred.connect(self._on_error)
        player.mediaStatusChanged.connect(self._on_status_changed)
        self.video_controller.apply_playback_preferences()

    # ---- seeking and size ------------------------------------------------
    def seek_relative(self, delta_ms: int) -> None:
        player = self.window.media_player
        player.setPosition(max(0, min(player.duration(), player.position() + delta_ms)))

    def adjust_subtitle_offset(self, delta_ms: int) -> None:
        service = self.video_controller.video_service
        service.set_offset(service.subtitle_offset_ms + delta_ms)
        self.page.show_offset(format_offset(service.subtitle_offset_ms))
        self.video_controller.refresh_subtitle_for_position(self.window.media_player.position())
        self.window._persist_session()

    def change_scale(self, delta: float) -> None:
        """Make subtitles and controls larger or smaller."""
        self.scale = max(SMALLEST_SCALE, min(LARGEST_SCALE, self.scale + delta))
        self.page.set_scale(self.scale)

    def _on_slider_pressed(self):
        self.video_controller.slider_dragging = True

    def _on_slider_released(self):
        self.video_controller.slider_dragging = False
        self.window.media_player.setPosition(self.bar.position_slider.value())

    def _on_slider_moved(self, value: int):
        self.bar.time_label.setText(f"{format_ms(value)} / {format_ms(self.window.media_player.duration())}")

    # ---- what the player reports -----------------------------------------
    def _on_duration_changed(self, duration: int):
        self.bar.set_duration(max(0, duration))
        self.bar.set_time(0, duration)

    def _on_playback_state_changed(self, _state):
        self.bar.set_play_state(self.window.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState)

    def _on_error(self, error, error_string: str):
        if error == QMediaPlayer.Error.NoError:
            return
        path = self.video_controller.current_video_path
        if (path, error) == self._last_error_shown:  # the player can report one failure many times
            return
        self._last_error_shown = (path, error)
        logger.error("Media player error: %s, error_string='%s', file='%s'", error, error_string, path)
        problem = ERRORS.get(error, "Unknown video playback error")
        message = f"{problem}\n\nFile: {Path(path).name if path else 'Unknown'}"
        if error == QMediaPlayer.Error.FormatError:
            message += "\n\nThe video codec may not be supported by this system."
        QMessageBox.critical(self.window, "Video Playback Error", message)
        self.window._set_status(f"Failed to load video: {problem}", "error")

    def _on_status_changed(self, status):
        logger.debug("Media status changed: %s", status)
        path = self.video_controller.current_video_path
        if status == QMediaPlayer.MediaStatus.InvalidMedia:
            logger.error("Invalid media detected: %s", path)
            if path == self._last_invalid_shown:
                return
            self._last_invalid_shown = path
            QMessageBox.warning(
                self.window,
                "Invalid Video",
                f"The video file could not be loaded: {Path(path).name if path else 'Unknown'}\n\n"
                "This may be due to:\n"
                "• Corrupted or incomplete file\n"
                "• Unsupported codec on this system",
            )
            self.window._set_status("Invalid video file", "error")
        elif status == QMediaPlayer.MediaStatus.LoadedMedia:
            self.window._set_status(f"Video ready: {Path(path).name}")
