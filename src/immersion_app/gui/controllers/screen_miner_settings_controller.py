"""Settings for Screen Miner: the app's settings file, written without touching anything else."""

from __future__ import annotations

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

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

    def current_values(self) -> dict:
        return {**super().current_values(), "hotkey": self.settings.hotkey, "invisible": self.settings.invisible}

    def show_dialog(self) -> None:
        if self._dialog is not None:
            return
        languages = [(code, get_language_label(code)) for code in list_language_codes()]
        dialog = ScreenMinerSettingsDialog(self.window, languages=languages, data_folder=str(DATA_ROOT))
        dialog.set_values(self.current_values())
        dialog.refresh_anki_requested.connect(lambda url: self._load_options(dialog, url))
        dialog.create_deck_requested.connect(lambda url, name: self._load_options(dialog, url, create_deck_name=name))
        dialog.open_data_folder_requested.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(DATA_ROOT)))
        )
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
        self.shared_controller.apply(values)
        self.window.apply_theme()
        invisible = values.get("invisible", self.settings.invisible)
        if invisible != self.settings.invisible:
            self.settings.invisible = invisible
            self.settings.save()
        self.window.set_invisible(invisible)
        hotkey = values.get("hotkey")
        if hotkey and hotkey != self.settings.hotkey:
            try:
                parse_hotkey(hotkey)
            except ValueError as exc:
                self.state.set_status(str(exc), "error")
                return
            else:
                self.settings.hotkey = hotkey
                self.settings.save()
        self.settings_applied.emit()
