"""Shows a problem report before the user sends it."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout

from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.screen_fit import resize_to_fit


class ReportDialog(QDialog):
    send_requested = Signal(str)  # the report, as shown

    def __init__(self, report: str, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setWindowTitle("Report a problem")
        resize_to_fit(self, Theme.HELP_WIDTH, Theme.HELP_HEIGHT)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*[Theme.DIALOG_MARGIN] * 4)
        layout.setSpacing(Theme.DIALOG_SPACING)
        intro = QLabel("This is everything the report contains. It says where in the app something went wrong, not "
                       "what you were reading. Nothing is sent until you post it on GitHub, where anyone can read it.")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.report_edit = QPlainTextEdit(report)
        self.report_edit.setAccessibleName("Report")
        self.report_edit.setTabChangesFocus(True)
        layout.addWidget(self.report_edit, 1)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.close_button = QPushButton("Close")
        self.close_button.clicked.connect(self.reject)
        self.send_button = QPushButton("Copy and open GitHub")
        self.send_button.setDefault(True)
        self.send_button.clicked.connect(lambda: self.send_requested.emit(self.report_edit.toPlainText()))
        buttons.addWidget(self.close_button)
        buttons.addWidget(self.send_button)
        layout.addLayout(buttons)
        self.setStyleSheet(Theme.get_dialog_style())
        intro.setStyleSheet(Theme.get_label_style("keys"))
        self.report_edit.setStyleSheet(Theme.get_text_edit_style() + Theme.get_scrollbar_style())
        self.close_button.setStyleSheet(Theme.get_button_style("secondary"))
        self.send_button.setStyleSheet(Theme.get_button_style("primary"))
