"""Settings for Screen Miner: the app's settings file, written without touching anything else."""

from __future__ import annotations

from immersion_app.core.anki import start_anki_if_needed
from immersion_app.core.language_config import get_language_label, list_language_codes
from immersion_app.core.lookup_tasks import LookupTask
from immersion_app.core.paths import DATA_ROOT
from immersion_app.core.screen_miner_settings import ScreenMinerSettings, parse_hotkey
from immersion_app.gui.controllers.settings_controller import SettingsController
from immersion_app.gui.widgets.screen_miner_settings_dialog import ScreenMinerSettingsDialog


class ScreenMinerSettingsController(SettingsController):
    """``settings_applied`` tells the app to re-read the hotkey and translation mode."""

    def __init__(self, window, user_data: dict, anki_service, settings: ScreenMinerSettings, *, shared_controller, **kwargs):
        super().__init__(window, user_data, anki_service, watch_external=False, **kwargs)
        self.shared_controller = shared_controller
        self.settings = settings
        self.state = window.state

    def _screen_miner_values(self) -> dict:
        return {"hotkey": self.settings.hotkey, "invisible": self.settings.invisible, "screen_title": self.settings.title}

    def show_dialog(self, _page: str = "", _parent=None) -> None:
        if self._dialog is not None:
            return
        languages = [(code, get_language_label(code)) for code in list_language_codes()]
        dialog = ScreenMinerSettingsDialog(self.window, languages=languages, data_folder=str(DATA_ROOT))
        dialog.set_values(self.current_values())
        dialog.refresh_anki_requested.connect(lambda url: self._load_options(dialog, url))
        dialog.create_deck_requested.connect(lambda url, name: self._load_options(dialog, url, create_deck_name=name))
        dialog.start_anki_requested.connect(self.start_anki)
        dialog.accepted.connect(lambda: self.apply(dialog.values()))
        dialog.apply_requested.connect(lambda: self._apply_open_dialog(dialog))
        dialog.finished.connect(lambda _result: self._forget(dialog))
        self.shared_controller.window.translation_setup_controller.bind(dialog)
        self._dialog = dialog
        self._load_options(dialog, dialog.connect_url())
        dialog.open()

    def start_anki(self) -> None:
        task = LookupTask(0, start_anki_if_needed)
        task.signals.failed.connect(self._on_start_anki_failed)
        self._thread_pool.start(task)

    def _on_start_anki_failed(self, _request_id: int, message: str) -> None:
        self.state.set_status(message, "error")

    def apply(self, values: dict) -> None:
        own = {name: values[name] for name in ("hotkey", "invisible", "screen_title") if name in values}
        self.shared_controller.apply({name: value for name, value in values.items() if name not in own})
        self.window.apply_theme()
        if problem := self.apply_own(own):
            self.state.set_status(problem, "error")

    def apply_own(self, values: dict) -> str:
        """Save the shortcut, the window style and the title; returns what is wrong with the shortcut, or ""."""
        hotkey = values.get("hotkey") or self.settings.hotkey
        invisible = bool(values.get("invisible", self.settings.invisible))
        title = str(values.get("screen_title", self.settings.title)).strip()
        problem = ""
        if hotkey != self.settings.hotkey:
            try:
                parse_hotkey(hotkey)
            except ValueError as exc:
                hotkey, problem = self.settings.hotkey, str(exc)
        own = self.settings
        if (hotkey, invisible, title) != (own.hotkey, own.invisible, own.title):
            own.hotkey, own.invisible, own.title = hotkey, invisible, title
            self.settings.save()
        if not problem:
            self.settings_applied.emit()
        return problem
