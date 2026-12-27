"""The app's Settings dialog plus Screen Miner's hotkey and window colors."""

from __future__ import annotations

from PySide6.QtWidgets import QFormLayout, QGroupBox, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.touch_gestures import enable_touch_scrolling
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

        # The combined dialog is tall: scroll the groups, keep Save/Cancel visible.
        outer: QVBoxLayout = self.layout()
        body = QWidget()
        inner = QVBoxLayout(body)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.addWidget(group)
        while outer.count() > 1:
            inner.addWidget(outer.takeAt(0).widget())
        scroll = QScrollArea()
        enable_touch_scrolling(scroll)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(body)
        # Both would otherwise paint the platform's light background over dark themes.
        body.setAutoFillBackground(False)
        scroll.viewport().setAutoFillBackground(False)
        self._style(scroll, lambda: "QScrollArea { background: transparent; }" + Theme.get_scrollbar_style())
        outer.insertWidget(0, scroll, 1)
        if self.screen() is not None:
            self.resize(self.width(), int(self.screen().availableGeometry().height() * 0.85))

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
