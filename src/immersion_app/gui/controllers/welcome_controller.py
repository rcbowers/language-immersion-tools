"""What the start page offers: setup for a new user, the last file, the checklist and the sample story."""

from __future__ import annotations

from PySide6.QtCore import QObject

from immersion_app.core.capture_support import capture_problem
from immersion_app.core.recent_files import describe_recent_file, get_recent_files
from immersion_app.core.samples import sample_path, sample_title
from immersion_app.core.user_data import save_user_data

FIRST_WORD_HINT = "Click a word you don't know. Its translation opens with an Add button."
FIRST_WORD_HINT_MS = 30_000


class WelcomeController(QObject):
    def __init__(self, window, page):
        super().__init__(window)
        self.window = window
        self.page = page
        launcher, checklist, setup = page.launcher, page.getting_started_panel, page.setup_panel
        launcher.set_capture_problem(capture_problem())
        launcher.continue_requested.connect(self.continue_last)
        launcher.video_requested.connect(lambda: window.workspace_controller.open_content_dialog("video"))
        launcher.document_requested.connect(lambda: window.workspace_controller.open_content_dialog("document"))
        launcher.screen_requested.connect(window.screen_workspace_controller.enter)
        launcher.lookup_requested.connect(window.lookup_controller.enter)
        launcher.queue_requested.connect(window.queue_controller.show)
        page.recent_files.file_selected.connect(window.workspace_controller.on_recent_file_selected)
        page.library_grid.content_selected.connect(window.workspace_controller.open_library_item)
        page.library_grid.words_requested.connect(window.words_controller.open_library_item)
        checklist.anki_fix_requested.connect(window.anki_setup_controller.fix)
        checklist.sample_requested.connect(self.open_sample)
        checklist.dismissed.connect(self._dismiss_checklist)
        setup.languages_chosen.connect(self._set_languages)
        setup.translation_explained.connect(window.translation_setup_controller.google_was_explained)
        setup.anki_fix_requested.connect(window.anki_setup_controller.fix)
        setup.settings_requested.connect(lambda: window._open_settings("anki"))
        setup.finished.connect(self._finish_setup)
        setup.sample_requested.connect(self.open_sample)
        window.anki_setup_controller.guide_changed.connect(lambda _guide: self._refresh_steps())
        if self.needs_setup:
            setup.set_languages(window.learning_language, window.native_language)
            window.translation_setup_controller.bind(setup)

    @property
    def _onboarding(self) -> dict:
        return self.window.user_data.setdefault("onboarding", {})

    @property
    def needs_setup(self) -> bool:
        """Someone who has already opened something found their own way."""
        return not (self._onboarding.get("setup_done", True) or self._onboarding.get("started_immersion"))

    def refresh(self) -> None:
        window, page = self.window, self.page
        page.show_setup(self.needs_setup)
        page.setup_panel.set_sample_title(sample_title(window.learning_language))
        recent = get_recent_files(window.user_data)
        page.launcher.set_continue(*(describe_recent_file(recent[0]) if recent else ("",)))
        page.refresh_recent()
        window.words_controller.show_library_percents()
        self._refresh_steps()

    def _refresh_steps(self) -> None:
        window, checklist = self.window, self.page.getting_started_panel
        guide = window.anki_setup_controller.guide
        self.page.setup_panel.set_anki_state(guide.level, guide.detail, guide.button)
        checklist.set_anki_state(guide.level, guide.detail, guide.button)
        checklist.set_has_made_card(window.anki_analytics.total_cards_added() > 0)
        checklist.setVisible(not self._onboarding.get("dismissed") and not checklist.is_complete())

    def continue_last(self) -> None:
        recent = get_recent_files(self.window.user_data)
        if recent:
            self.window.workspace_controller.on_recent_file_selected(recent[0]["path"], recent[0]["type"])

    def open_sample(self) -> None:
        try:
            path = sample_path(self.window.learning_language)
        except OSError as exc:
            self.window._set_status(f"The story couldn't be saved to the data folder: {exc.strerror or exc}", "error")
            return
        self.window.workspace_controller.open_path(str(path))
        if not self.window.anki_analytics.total_cards_added():
            self.window._set_status(FIRST_WORD_HINT, timeout_ms=FIRST_WORD_HINT_MS)

    def _set_languages(self, learning: str, native: str) -> None:
        window = self.window
        if learning != window.learning_language:
            window.language_controller.set_learning(learning)
        if native != window.native_language:
            window.language_controller.set_native(native)
        self.refresh()

    def _finish_setup(self, _result: int) -> None:
        self._onboarding["setup_done"] = True
        save_user_data(self.window.user_data)
        self.refresh()

    def _dismiss_checklist(self) -> None:
        self._onboarding["dismissed"] = True
        save_user_data(self.window.user_data)
        self.refresh()
