from __future__ import annotations

import logging
import time as _time
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

from PySide6.QtCore import QTimer, Qt, QUrl
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import QMessageBox

from immersion_app.core import word_steps
from immersion_app.core.mode import WorkspaceMode
from immersion_app.core.recent_files import add_recent_file
from immersion_app.core.user_data import save_user_data
from immersion_app.media.subtitle_matching import find_best_srt_for_video


class VideoController:
    def __init__(self, window, video_service, mining_controller, content_browser_manager=None):
        self.window = window
        self.video_service = video_service
        self.mining_controller = mining_controller
        self.content_browser_manager = content_browser_manager
        self.current_video_path = ""
        self.current_subtitle = None
        self._last_playback_activity_time: datetime | None = None
        self._last_position_changed_time: float | None = None  # perf_counter timestamp
        self._position_save_timer = QTimer()
        self._position_save_timer.setInterval(30_000)
        self._position_save_timer.timeout.connect(self._save_position_periodically)
        self._pending_restore_ms = 0
        self._restore_connected = False
        self._resume_after_edit = False
        self._resume_after_lookup = False
        self._preferences_save_timer = QTimer()  # the volume slider reports every step
        self._preferences_save_timer.setSingleShot(True)
        self._preferences_save_timer.setInterval(1000)
        self._preferences_save_timer.timeout.connect(lambda: save_user_data(self.window.user_data))

    def load_video(self, path: str, restore_position_ms: int = 0):
        video_path = Path(path)
        if not video_path.exists():
            QMessageBox.critical(self.window, "File Not Found", f"Video file does not exist:\n{path}")
            return False
        if video_path.stat().st_size < 1024:
            QMessageBox.warning(self.window, "Invalid File", f"Video file appears to be empty or corrupted:\n{video_path.name}")
            return False
        self.current_video_path = path
        self.window.current_srt_path = ""
        self.window.current_video_path = path
        self.window.current_source_name = video_path.name
        self.window.current_source_location = "00:00"
        if hasattr(self.window, "usage_tracker"):
            self.window.usage_tracker.on_video_loaded(path)
            self.window.usage_tracker.set_video_position_ms(restore_position_ms)
        if self._restore_connected:
            self.window.media_player.mediaStatusChanged.disconnect(self._on_restore_status_changed)
            self._restore_connected = False
        self._pending_restore_ms = restore_position_ms
        self._resume_after_lookup = False
        self.window._ensure_media_player()
        # Setting the source a player already holds is a no-op, so no "loaded" status
        # would arrive to restore the position when the same video is reopened.
        self.window.media_player.setSource(QUrl())
        if restore_position_ms > 0:
            self.window.media_player.mediaStatusChanged.connect(self._on_restore_status_changed)
            self._restore_connected = True
        self.window.media_player.setSource(QUrl.fromLocalFile(path))
        auto_srt = find_best_srt_for_video(path)
        if auto_srt:
            self.load_subtitles(auto_srt)
        else:
            self.video_service.clear_subtitles()
            self.current_subtitle = None
            self.window.subtitle_label.set_subtitle(None)
        self.window._update_source_summary()
        self.window._persist_session()
        self.window.command_bar.set_title(video_path.name, "Video")
        self.window.command_bar.set_file_loaded(True)
        self.window._update_command_bar_stats()
        self.window.mode_manager.set_video_loaded(True)
        self.window.mode_manager.set_mode(WorkspaceMode.VIDEO, force=True)
        position = self.position_snapshot()
        add_recent_file(self.window.user_data, str(path), "video", position)

        # Add to content browser
        if self.content_browser_manager:
            duration_ms = self.window.media_player.duration() if self.window.media_player else 0
            self.content_browser_manager.add_content(
                file_path=str(path),
                content_type="video",
                duration_ms=duration_ms if duration_ms > 0 else None,
                last_position=position
            )

        save_user_data(self.window.user_data)
        self._position_save_timer.start()
        return True

    def reset_playback_state(self):
        self._position_save_timer.stop()
        if self._restore_connected and self.window.media_player:
            self.window.media_player.mediaStatusChanged.disconnect(self._on_restore_status_changed)
        self._restore_connected = False
        self._pending_restore_ms = 0

    def load_subtitles(self, srt_path: str):
        try:
            parser = self.video_service.load_subtitles(srt_path)
        except Exception as exc:
            QMessageBox.critical(self.window, "Subtitle Error", f"Failed to parse subtitles:\n{exc}")
            return
        self.window.current_srt_path = srt_path
        self.window._persist_session()
        if parser.subtitles:
            self.window._set_status(f"Loaded subtitles: {Path(srt_path).name}")
            self.current_subtitle = None
        else:
            self.window._set_status(f"No subtitles were found in {Path(srt_path).name}.", "warning")

    def on_subtitle_click(self, token_index: int, modifiers):
        if not self.current_subtitle:
            return
        words = self.current_subtitle.words
        selected_indices, anchor = self.video_service.resolve_selection_range(
            token_index,
            bool(modifiers & Qt.KeyboardModifier.ShiftModifier),
            self.window.selection.video.anchor,
            self.current_subtitle.index,
            len(words),
        )
        cleaned_words = [self.window._clean_word(words[idx].word) for idx in selected_indices if self.window._clean_word(words[idx].word)]
        if not cleaned_words:
            return
        raw = self.current_subtitle.text[words[selected_indices[0]].start:words[selected_indices[-1]].end].strip()
        display_word = raw if self.current_subtitle.split_for else " ".join(cleaned_words)
        # For phrases, extract the span from the raw subtitle text so punctuation is preserved.
        # Single-word lookups use the cleaned form (no trailing comma/period).
        if len(selected_indices) == 1:
            translation_text = display_word
        else:
            translation_text = raw
        # Changing the selection closes the open translation, which must not start the video in between.
        paused_here, self._resume_after_lookup = self._resume_after_lookup, False
        if self._pause_on_click and self._is_playing():
            self.window.media_player.pause()
            paused_here = True
        self.window.selection.set_video_selection(
            word=display_word,
            sentence=self.current_subtitle.text,
            selected_indices=list(selected_indices),
            anchor=anchor,
            word_span=(words[selected_indices[0]].start, words[selected_indices[-1]].end),
        )
        self.window.current_source_location = self.window._fmt_ms(self.window.media_player.position())
        self.window.subtitle_label.highlight_word_range(selected_indices[0], selected_indices[-1])
        self.mining_controller.request_translation(translation_text)
        self._resume_after_lookup = paused_here

    def step_word(self, delta: int, *, extend: bool = False):
        """Select the next word of the subtitle with the keyboard."""
        if not self.current_subtitle:
            return
        words, video = self.current_subtitle.words, self.window.selection.video
        same_subtitle = video.anchor is not None and video.anchor[0] == self.current_subtitle.index
        current = word_steps.caret(video.selected_indices, video.anchor[1]) if same_subtitle else None
        if current is None:
            current = -1 if delta > 0 else len(words)
        target = word_steps.step(current, delta, len(words), lambda index: bool(self.window._clean_word(words[index].word)))
        if target is not None:
            shift, none = Qt.KeyboardModifier.ShiftModifier, Qt.KeyboardModifier.NoModifier
            self.on_subtitle_click(target, shift if extend else none)

    def set_language(self, language: str):
        self.video_service.set_language(language)
        if self.current_subtitle is not None and self.window.media_player is not None:
            self.current_subtitle = None
            self.refresh_subtitle_for_position(self.window.media_player.position())

    def on_position_changed(self, position: int):
        # A paused video in the background must not overwrite another mode's source location.
        in_foreground = self.window.mode_manager.current_mode == WorkspaceMode.VIDEO
        now = _time.perf_counter()
        is_playing = (
            self.window.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        )
        if is_playing:
            if self._last_position_changed_time is not None:
                gap_ms = (now - self._last_position_changed_time) * 1000
                if gap_ms >= 1000:
                    logger.error("[VIDEO] positionChanged gap %.0fms — media player stalled", gap_ms)
                elif gap_ms >= 300:
                    logger.warning("[VIDEO] positionChanged gap %.0fms", gap_ms)
            self._last_position_changed_time = now
        else:
            self._last_position_changed_time = None

        if not self.window._is_slider_dragging:
            self.window.transport_bar.set_position(position)
        duration = self.window.media_player.duration()
        self.window.transport_bar.set_time(position, duration)
        if in_foreground:
            self.window.current_source_location = self.window._fmt_ms(position)
        if in_foreground and hasattr(self.window, "usage_tracker"):
            self.window.usage_tracker.set_video_position_ms(position)
            if self.window.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
                now = datetime.now()
                if (self._last_playback_activity_time is None or
                        (now - self._last_playback_activity_time).total_seconds() >= 60):
                    self.window.usage_tracker.record_activity()
                    self._last_playback_activity_time = now
        offset_text = self.window._fmt_offset(self.video_service.subtitle_offset_ms)
        self.window.subtitle_offset_label.setText(offset_text)
        self.refresh_subtitle_for_position(position)
        self.window._update_source_summary()

    def refresh_subtitle_for_position(self, position: int):
        subtitle = self.video_service.subtitle_at_position(position)
        if subtitle is None:
            self.current_subtitle = None
            self.window.selection.video.anchor = None
            self.window.selection.video.selected_indices = []
            self.window.subtitle_label.set_subtitle(None)
            self.window._close_popover()
            return
        if self.current_subtitle is None or subtitle.index != self.current_subtitle.index:
            self.current_subtitle = subtitle
            self.window.selection.video.anchor = None
            self.window.selection.video.selected_indices = []
            self.window.subtitle_label.set_subtitle(subtitle)
            words = list(self.window._iter_unique_clean_words(word.word for word in subtitle.words))
            self.mining_controller.prefetch_translations(words)
            self.window._close_popover()

    def go_to_subtitle(self, step: int):
        """Jump to the start of the next (1) or previous (-1) line."""
        player = self.window.media_player
        start = self.video_service.neighbour_start(player.position(), step) if player is not None else None
        if start is not None:
            player.setPosition(start)

    # ---- speed and volume ------------------------------------------------
    @property
    def _preferences(self) -> dict:
        return self.window.user_data.setdefault("preferences", {})

    def apply_playback_preferences(self):
        """Put the remembered speed and volume on the player and its controls."""
        speed = float(self._preferences.get("video_playback_speed", 1.0))
        volume = int(self._preferences.get("video_volume", 100))
        self.window.transport_bar.set_speed(speed)
        self.window.transport_bar.set_volume(volume / 100)
        if self.window.media_player is not None:
            self.window.media_player.setPlaybackRate(speed)
            self.window.audio_output.setVolume(volume / 100)

    def set_speed(self, speed: float):
        self._remember("video_playback_speed", speed)

    def set_volume(self, volume: int):
        self._remember("video_volume", volume)

    def _remember(self, name: str, value):
        self._preferences[name] = value
        self.apply_playback_preferences()
        self._preferences_save_timer.start()

    # ---- pausing ---------------------------------------------------------
    @property
    def _pause_on_click(self) -> bool:
        return bool(getattr(self.window, "user_data", {}).get("preferences", {}).get("pause_on_click", True))

    def _is_playing(self) -> bool:
        player = self.window.media_player
        return player is not None and player.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    def resume_after_lookup(self):
        """The translation was closed: go on if clicking the word paused the video."""
        if not self._resume_after_lookup:
            return
        self._resume_after_lookup = False
        if self.mining_controller.edit_dialog is not None:
            self._resume_after_edit = True  # closed to edit the card
        elif self.window.mode_manager.current_mode == WorkspaceMode.VIDEO:
            self.window.media_player.play()

    def replay_subtitle(self):
        if self.current_subtitle:
            self.window.media_player.setPosition(self.current_subtitle.start_ms)

    def pause(self):
        if self._is_playing():
            self.window.media_player.pause()

    def pause_for_editing(self):
        self._resume_after_edit = self._resume_after_edit or self._is_playing()
        self.pause()

    def resume_after_editing(self):
        resume, self._resume_after_edit = self._resume_after_edit, False
        if not resume or self.window.mode_manager.current_mode != WorkspaceMode.VIDEO:
            return
        if self._pause_on_click and self.window.translation_popover.isVisible():
            self._resume_after_lookup = True  # editing was cancelled and the translation is back
        else:
            self.window.media_player.play()

    def toggle_play_pause(self):
        self._resume_after_lookup = False
        if self.window.media_player.playbackState() == self.window.media_player.PlaybackState.PlayingState:
            self.window.media_player.pause()
        else:
            self.window.media_player.play()

    def _on_restore_status_changed(self, status):
        if status in (
            QMediaPlayer.MediaStatus.LoadedMedia,
            QMediaPlayer.MediaStatus.BufferedMedia,
        ):
            self.window.media_player.setPosition(self._pending_restore_ms)
            self._pending_restore_ms = 0
            self.window.media_player.mediaStatusChanged.disconnect(self._on_restore_status_changed)
            self._restore_connected = False

    def position_snapshot(self):
        player = self.window.media_player
        return {
            "video_position_ms": self._pending_restore_ms or (player.position() if player else 0),
            "srt_path": self.window.current_srt_path,
            "subtitle_offset_ms": self.video_service.subtitle_offset_ms,
        }

    def _save_position_periodically(self):
        if not self.current_video_path:
            return
        t0 = _time.perf_counter()
        self.window._persist_session()
        persist_ms = (_time.perf_counter() - t0) * 1000
        update_ms = 0.0
        if self.content_browser_manager:
            t1 = _time.perf_counter()
            self.content_browser_manager.update_last_position(self.current_video_path, self.position_snapshot())
            update_ms = (_time.perf_counter() - t1) * 1000
        total_ms = persist_ms + update_ms
        if total_ms >= 20:
            logger.warning(
                "[PERIODIC-SAVE] persist=%.1fms update_pos=%.1fms total=%.1fms",
                persist_ms, update_ms, total_ms,
            )
        else:
            logger.debug(
                "[PERIODIC-SAVE] persist=%.1fms update_pos=%.1fms total=%.1fms",
                persist_ms, update_ms, total_ms,
            )
