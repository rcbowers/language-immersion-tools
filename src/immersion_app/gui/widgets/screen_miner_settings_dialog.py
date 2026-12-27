"""The app's Settings dialog plus Screen Miner's hotkey and window colors."""

from __future__ import annotations

from PySide6.QtWidgets import QFormLayout, QGroupBox, QLineEdit, QWidget

from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.settings_dialog import SettingsDialog


class ScreenMinerSettingsDialog(SettingsDialog):
    def __init__(self, parent: QWidget | None = None, *, languages, data_folder: str):
        super().__init__(parent, languages=languages, data_folder=data_folder)
        self.setWindowTitle("Screen Miner settings")
        self.pause_checkbox.hide()
        self.prefetch_checkbox.hide()  # only the main app pre-translates pages
        self._general_form.setRowVisible(self.backup_row, False)  # it restarts the app; offered in the main window

        group = QGroupBox("Screen Miner")
        form = QFormLayout(group)
        self.hotkey_edit = QLineEdit()
        self._style(self.hotkey_edit, Theme.get_input_style)
        form.addRow("Lasso hotkey", self.hotkey_edit)
        self.scheme_combo = self._combo()
        self.scheme_combo.addItem("App theme", False)
        self.scheme_combo.addItem("Invisible", True)
        self.scheme_combo.setToolTip(
            "Invisible: a transparent window showing only the original and translated lines. "
            "Mouse over it for the controls; drag it to move it."
        )
        form.addRow("Window colors", self.scheme_combo)

        self.groups_layout.insertWidget(0, group)
        self.fit_height()

    def set_values(self, values: dict) -> None:
        super().set_values(values)
        self.hotkey_edit.setText(values.get("hotkey", ""))
        self.scheme_combo.setCurrentIndex(self.scheme_combo.findData(bool(values.get("invisible"))))

    def values(self) -> dict:
        return {
            **super().values(),
            "hotkey": self.hotkey_edit.text().strip(),
            "invisible": self.scheme_combo.currentData(),
        }
