"""The help window: a searchable list of shortcuts and gestures."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QGridLayout, QLabel, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from immersion_app.core.help_topics import Section, matching
from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.screen_fit import resize_to_fit
from immersion_app.gui.widgets.touch_gestures import enable_touch_scrolling


class HelpDialog(QDialog):
    def __init__(self, mode_name: str, sections: list[Section], parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setWindowTitle(f"Help: {mode_name}")
        resize_to_fit(self, Theme.HELP_WIDTH, Theme.HELP_HEIGHT)
        self._sections = sections
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*[Theme.DIALOG_MARGIN] * 4)
        layout.setSpacing(Theme.DIALOG_SPACING)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search, for example “bookmark”")
        self.search_edit.setAccessibleName("Search the help")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._show)
        layout.addWidget(self.search_edit)
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setAccessibleName("Shortcuts and gestures")
        enable_touch_scrolling(self.scroll_area)
        layout.addWidget(self.scroll_area, 1)
        self.hint_label = QLabel("You can change the keys in Settings, Shortcuts.")
        layout.addWidget(self.hint_label)
        self.setStyleSheet(Theme.get_dialog_style())
        self.search_edit.setStyleSheet(Theme.get_input_style())
        self.scroll_area.setStyleSheet(
            f"QScrollArea {{ border: none; background-color: {Theme.BG}; }}" + Theme.get_scrollbar_style())
        self.hint_label.setStyleSheet(Theme.get_label_style("caption"))
        self._show("")

    def rows(self) -> list[tuple[str, str]]:
        """What is listed now."""
        return [row for _title, rows in self._shown for row in rows]

    def _show(self, query: str) -> None:
        self._shown = matching(self._sections, query)
        body = QWidget()
        body.setObjectName("HelpBody")
        body.setStyleSheet(f"#HelpBody {{ background-color: {Theme.BG}; }}")
        grid = QGridLayout(body)
        grid.setContentsMargins(0, 0, Theme.DIALOG_SPACING, 0)
        grid.setHorizontalSpacing(Theme.DIALOG_MARGIN)
        grid.setColumnStretch(1, 1)
        for title, rows in self._shown:
            self._add(grid, title, "subhead", 0, 2)
            for how, what in rows:
                self._add(grid, how, "keys", 0)
                self._add(grid, what, "keys", 1)
        if not self._shown:
            self._add(grid, "Nothing found. Try another word.", "muted", 0, 2)
        grid.setRowStretch(grid.rowCount(), 1)
        self.scroll_area.setWidget(body)

    @staticmethod
    def _add(grid: QGridLayout, text: str, style: str, column: int, span: int = 1) -> None:
        label = QLabel(text)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        label.setStyleSheet(Theme.get_label_style(style))
        if column == 0 and span == 1:
            label.setFixedWidth(Theme.HELP_KEYS_WIDTH)
        row = grid.rowCount() - (1 if column else 0)
        grid.addWidget(label, row, column, 1, span, Qt.AlignmentFlag.AlignTop)
