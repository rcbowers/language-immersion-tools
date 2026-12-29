"""What was done since the last log, to be corrected and saved to a note."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from immersion_app.core.immersion_log.open_log import LogDraft
from immersion_app.core.immersion_log.target import NOTE
from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.no_scroll_combo import NoScrollComboBox
from immersion_app.gui.widgets.screen_fit import resize_to_fit
from immersion_app.gui.widgets.touch_gestures import enable_touch_scrolling
from immersion_app.gui.widgets.wrapped_label import WrappedLabel


class ImmersionLogDialog(QDialog):
    draft_chosen = Signal(int)
    save_requested = Signal()
    settings_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Log immersion")
        resize_to_fit(self, Theme.HELP_WIDTH, Theme.HELP_HEIGHT)
        self._edits: dict[str, QPlainTextEdit] = {}
        self._labels: list[tuple[QLabel, str]] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*[Theme.DIALOG_MARGIN] * 4)
        layout.setSpacing(Theme.DIALOG_SPACING)

        self.draft_combo = NoScrollComboBox()
        self.draft_combo.setAccessibleName("Day and language")
        self.draft_combo.activated.connect(self.draft_chosen.emit)
        self.draft_label = QLabel("")
        layout.addWidget(self.draft_combo)
        layout.addWidget(self.draft_label)

        self.problem_label = WrappedLabel()
        self.problem_label.hide()
        layout.addWidget(self.problem_label)

        self.empty_label = WrappedLabel("There is nothing new to log yet. Read a book, watch a video or use Screen Miner for a while, then come back.")
        layout.addWidget(self.empty_label)

        self._scroll = QScrollArea()
        enable_touch_scrolling(self._scroll)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(self._scroll, 1)

        buttons = QHBoxLayout()
        self.settings_button = QPushButton("Settings")
        self.settings_button.setToolTip("Choose the vault, the note and the text format")
        self.settings_button.clicked.connect(self.settings_requested.emit)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.reject)
        self.save_button = QPushButton("Save")
        self.save_button.clicked.connect(self.save_requested.emit)
        for button in (self.settings_button, self.cancel_button, self.save_button):
            button.setAutoDefault(False)
        buttons.addWidget(self.settings_button)
        buttons.addStretch(1)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.save_button)
        layout.addLayout(buttons)
        self.refresh_theme()

    def show_log(self, names: list[str], index: int, draft: LogDraft | None) -> None:
        """``names``: of all drafts; ``draft`` is number ``index``, or None if there is nothing to log."""
        self.draft_combo.clear()
        self.draft_combo.addItems(names)
        self.draft_combo.setCurrentIndex(index)
        self.draft_combo.setVisible(len(names) > 1)
        self.draft_label.setText(names[0] if names else "")
        self.draft_label.setVisible(len(names) == 1)
        self.empty_label.setVisible(draft is None)
        self._scroll.setVisible(draft is not None)
        self.save_button.setVisible(draft is not None)
        self.cancel_button.setText("Cancel" if draft else "Close")
        self.problem_label.hide()
        if draft:
            self.show_log_saved(draft)

    def show_log_saved(self, draft: LogDraft) -> None:
        """The boxes, and where those went that are saved."""
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(0, 0, Theme.DIALOG_SPACING, 0)
        column.setSpacing(Theme.DIALOG_SPACING)
        self._edits, self._labels = {}, []
        for box in draft.boxes:
            note = box.part == NOTE
            text = f"Added to {box.saved_to}" if box.saved_to else f"Goes to {box.goes_to}" if note else f"Rows for the table {box.goes_to}"
            label = WrappedLabel(text)
            self._labels.append((label, "ok" if box.saved_to else "muted"))
            column.addWidget(label)
            if box.saved_to:
                continue
            edit = QPlainTextEdit(box.text)
            edit.setAccessibleName(text)
            edit.setTabChangesFocus(True)
            edit.textChanged.connect(lambda box=box, edit=edit: self._on_edited(box, edit))
            self._edits[box.part] = edit
            column.addWidget(edit, 3 if note else 1)
        if not self._edits:
            column.addStretch(1)
        self._draft = draft
        self._scroll.setWidget(page)
        page.setAutoFillBackground(False)  # setWidget() switches it on; it would be light over dark themes
        self._scroll.viewport().setAutoFillBackground(False)
        self._style_boxes()
        self._update_save_button()

    def _on_edited(self, box, edit: QPlainTextEdit) -> None:
        box.text = edit.toPlainText()
        self._update_save_button()

    def _update_save_button(self) -> None:
        self.save_button.setEnabled(any(edit.toPlainText().strip() for edit in self._edits.values()))

    def show_problem(self, text: str, *, settings: bool) -> None:
        """``settings``: whether it can be put right there."""
        self.problem_label.setText(text)
        self.problem_label.show()
        if settings:
            self.settings_button.setFocus()

    def set_saving(self, saving: bool) -> None:
        for widget in (self.draft_combo, self.settings_button, self.cancel_button, self.save_button):
            widget.setEnabled(not saving)
        for edit in self._edits.values():
            edit.setReadOnly(saving)
        self.save_button.setText("Saving…" if saving else "Save")
        if saving:
            self.problem_label.hide()

    def reject(self) -> None:
        if self.cancel_button.isEnabled():  # not while a note is being written
            super().reject()

    def refresh_theme(self) -> None:
        self.setStyleSheet(Theme.get_dialog_style())
        self.draft_combo.setStyleSheet(Theme.get_combo_style())
        self.draft_label.setStyleSheet(Theme.get_label_style("title"))
        self.empty_label.setStyleSheet(Theme.get_label_style("body"))
        self.problem_label.setStyleSheet(Theme.get_status_text_style("error"))
        self._scroll.setStyleSheet("QScrollArea { background: transparent; }" + Theme.get_scrollbar_style())
        self.settings_button.setStyleSheet(Theme.get_button_style("secondary"))
        self.cancel_button.setStyleSheet(Theme.get_button_style("secondary"))
        self.save_button.setStyleSheet(Theme.get_button_style("primary"))
        self._style_boxes()

    def _style_boxes(self) -> None:
        for label, state in self._labels:
            label.setStyleSheet(Theme.get_status_text_style(state))
        for edit in self._edits.values():
            edit.setStyleSheet(Theme.get_text_edit_style() + Theme.get_scrollbar_style())
