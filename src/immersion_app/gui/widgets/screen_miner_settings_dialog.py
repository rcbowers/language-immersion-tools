"""The app's Settings dialog as opened from Screen Miner's own window."""

from __future__ import annotations

from PySide6.QtWidgets import QWidget

from immersion_app.gui.widgets.settings_dialog import SettingsDialog


class ScreenMinerSettingsDialog(SettingsDialog):
    def __init__(self, parent: QWidget | None = None, *, languages, data_folder: str):
        super().__init__(parent, languages=languages, data_folder=data_folder)
        self.setWindowTitle("Screen Miner settings")
        # These are about the main window, and restoring a backup restarts the app.
        for name in ("reading", "video", "log", "shortcuts", "data"):
            self.hide_page(name)
        self.show_page("screen-miner")
