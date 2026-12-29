"""Changes the language being learned, or the one it is translated into, everywhere at once."""

from __future__ import annotations

from PySide6.QtCore import QObject

from immersion_app.core.language_config import (
    DEFAULT_LEARNING_LANGUAGE, DEFAULT_NATIVE_LANGUAGE, get_language_label, normalize_language_code,
)
from immersion_app.core.language_profiles import activate_profiles, switch_language
from immersion_app.core.user_data import save_user_data


class LanguageController(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        window.command_bar.language_button.language_requested.connect(self.set_learning)
        self._show()

    def set_learning(self, code: str) -> None:
        window = self.window
        code = normalize_language_code(code, DEFAULT_LEARNING_LANGUAGE)
        if code == window.learning_language:
            return
        switch_language(window.user_data, code)
        activate_profiles(window.user_data)
        window.learning_language = code
        self._languages_changed()
        window.word_highlights.load_forms()
        window.video_controller.set_language(code)
        window.pdf_controller.render_current_page()  # its words depend on the language
        # The other deck may be missing, and its words are the ones to highlight.
        window.anki_service.refresh_connection()
        deck = window.user_data["anki"]["deck_name"]
        window._set_status(f"Learning {get_language_label(code)}. Cards go to “{deck}”.")
        window.welcome_controller.refresh()

    def set_native(self, code: str) -> None:
        window = self.window
        window.native_language = normalize_language_code(code, DEFAULT_NATIVE_LANGUAGE)
        window.user_data["preferences"]["native_language"] = window.native_language
        self._languages_changed()
        window._set_status(f"Translating into {get_language_label(window.native_language)}.")
        window.welcome_controller.refresh()

    def _languages_changed(self) -> None:
        window = self.window
        window.lookup_controller.invalidate_translations()
        window.mining_controller.clear_selection()
        window.screen_workspace_controller.controller.clear_line()
        window.mining_controller.set_languages(window.learning_language, window.native_language)
        window.usage_tracker.set_language(window.learning_language)
        save_user_data(window.user_data)
        self._show()

    def _show(self) -> None:
        self.window.command_bar.language_button.set_languages(self.window.learning_language, self.window.native_language)
