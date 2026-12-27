"""Opens the help window for the mode you are in."""

from __future__ import annotations

from PySide6.QtCore import QObject

from immersion_app.core.help_topics import MODE_NAMES, help_sections
from immersion_app.gui.widgets.help_dialog import HelpDialog


class HelpController(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.dialog: HelpDialog | None = None

    def show(self, *, parent=None, hotkey: str = "") -> None:
        if self.dialog is not None:
            return
        mode = self.window.mode_manager.current_mode
        self.dialog = HelpDialog(MODE_NAMES[mode], help_sections(mode, hotkey=hotkey), parent or self.window)
        self.dialog.destroyed.connect(self._forget)
        self.dialog.open()

    def _forget(self) -> None:
        self.dialog = None
