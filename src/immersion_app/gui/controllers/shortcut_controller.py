"""The main window's keyboard shortcuts: which key runs what."""

from __future__ import annotations

from PySide6.QtCore import QObject
from PySide6.QtGui import QAction, QKeySequence

from immersion_app.core.known_words import WordState
from immersion_app.core.mode import WorkspaceMode
from immersion_app.core.shortcut_specs import SHORTCUTS, all_keys, set_current
from immersion_app.gui.widgets.shortcut_tip import refresh_tips


class ShortcutController(QObject):
    def __init__(self, window, manager, overrides: dict[str, str]):
        """``manager`` (``ShortcutManager``) switches the shortcuts of a mode on and off."""
        super().__init__(window)
        self.window = window
        handlers = self._handlers(window)
        self.actions: dict[str, QAction] = {}
        for spec in SHORTCUTS:
            action = QAction(spec.label, window)
            action.triggered.connect(lambda _checked=False, run=handlers[spec.id]: run())
            window.addAction(action)
            manager.add_shortcut(spec.context, action)
            self.actions[spec.id] = action
        self.apply(overrides)

    def apply(self, overrides: dict[str, str]) -> None:
        for name, keys in all_keys(overrides).items():
            self.actions[name].setShortcut(QKeySequence(keys, QKeySequence.SequenceFormat.PortableText))
        set_current(overrides)
        refresh_tips(self.window)

    @staticmethod
    def _handlers(window) -> dict:
        def switch(mode):
            return lambda: window.mode_switch_controller.switch_to(mode)

        return {
            "mode-reading": switch(WorkspaceMode.PDF),
            "mode-video": switch(WorkspaceMode.VIDEO),
            "mode-screen": switch(WorkspaceMode.SCREEN),
            "mode-lookup": switch(WorkspaceMode.LOOKUP),
            "close": window._on_escape,
            "help": lambda: window.help_controller.show(),
            "add-card": window._add_now,
            "queue-card": window.mining_controller.add_to_queue,
            "edit-card": window._edit_card,
            "open": window._open_content_dialog,
            "load-subtitles": window._open_subtitle_dialog,
            "settings": window._open_settings,
            "fullscreen": window._toggle_fullscreen,
            "fullscreen-2": window._toggle_fullscreen,
            "quick-add": window._add_now,
            "next-word": lambda: window.pdf_controller.step_word(1),
            "previous-word": lambda: window.pdf_controller.step_word(-1),
            "word-below": lambda: window.pdf_controller.step_word(1, by_line=True),
            "word-above": lambda: window.pdf_controller.step_word(-1, by_line=True),
            "extend-right": lambda: window.pdf_controller.step_word(1, extend=True),
            "extend-left": lambda: window.pdf_controller.step_word(-1, extend=True),
            "previous-page": window.pdf_controller.prev_page,
            "next-page": window.pdf_controller.next_page,
            "contents": lambda: window.reading_controller.show_contents(),
            "bookmark": lambda: window.reading_controller.toggle_bookmark(),
            "complete-page": lambda: window.reading_controller.toggle_complete(),
            "mark-known": lambda: window.word_highlights.mark(WordState.KNOWN),
            "mark-learning": lambda: window.word_highlights.mark(WordState.LEARNING),
            "mark-ignored": lambda: window.word_highlights.mark(WordState.IGNORED),
            "undo-mark": window.word_highlights.undo_mark,
            "video-mark-known": lambda: window.word_highlights.mark(WordState.KNOWN),
            "video-mark-learning": lambda: window.word_highlights.mark(WordState.LEARNING),
            "video-mark-ignored": lambda: window.word_highlights.mark(WordState.IGNORED),
            "video-undo-mark": window.word_highlights.undo_mark,
            "find": lambda: window.find_controller.open(),
            "zoom-in": window.pdf_controller.zoom_in,
            "zoom-out": window.pdf_controller.zoom_out,
            "fit-width": window.pdf_controller.fit_width,
            "video-next-word": lambda: window.video_controller.step_word(1),
            "video-previous-word": lambda: window.video_controller.step_word(-1),
            "video-extend-right": lambda: window.video_controller.step_word(1, extend=True),
            "video-extend-left": lambda: window.video_controller.step_word(-1, extend=True),
            "play-pause": window.video_controller.toggle_play_pause,
            "back": lambda: window.player_controller.seek_relative(-5000),
            "forward": lambda: window.player_controller.seek_relative(5000),
            "previous-subtitle": lambda: window.video_controller.go_to_subtitle(-1),
            "next-subtitle": lambda: window.video_controller.go_to_subtitle(1),
            "replay-subtitle": window.video_controller.replay_subtitle,
            "subtitles-earlier": lambda: window.player_controller.adjust_subtitle_offset(-500),
            "subtitles-later": lambda: window.player_controller.adjust_subtitle_offset(500),
            "larger": lambda: window.player_controller.change_scale(0.1),
            "smaller": lambda: window.player_controller.change_scale(-0.1),
            "previous-match": lambda: window.lookup_controller.step_candidate(-1),
            "next-match": lambda: window.lookup_controller.step_candidate(1),
            "start-earlier": lambda: window.lookup_controller.adjust_window("start_backward"),
            "start-later": lambda: window.lookup_controller.adjust_window("start_forward"),
            "end-earlier": lambda: window.lookup_controller.adjust_window("end_backward"),
            "end-later": lambda: window.lookup_controller.adjust_window("end_forward"),
        }
