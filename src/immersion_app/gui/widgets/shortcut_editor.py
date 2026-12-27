"""The Shortcuts page of Settings: change keys, with a warning when two actions share them."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QGridLayout, QKeySequenceEdit, QLabel, QPushButton, QVBoxLayout, QWidget

from immersion_app.core.shortcut_specs import CONTEXT_LABELS, SHORTCUTS, all_keys, clean_overrides, conflicts
from immersion_app.gui.theme import Theme

_PORTABLE = QKeySequence.SequenceFormat.PortableText


class ShortcutEditor(QWidget):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.has_conflicts = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(Theme.DIALOG_SPACING)
        self.hint_label = QLabel("Click a field and press the new keys. Clear it to switch the shortcut off.")
        self.hint_label.setWordWrap(True)
        self.conflict_label = QLabel()
        self.conflict_label.setWordWrap(True)
        layout.addWidget(self.hint_label)
        layout.addWidget(self.conflict_label)
        grid = QGridLayout()
        grid.setColumnStretch(0, 1)
        layout.addLayout(grid)
        self.headings: list[QLabel] = []
        self.edits: dict[str, QKeySequenceEdit] = {}
        context = None
        for spec in SHORTCUTS:
            if spec.fixed:
                continue
            row = grid.rowCount()
            if spec.context != context:
                context = spec.context
                self.headings.append(QLabel(CONTEXT_LABELS[context]))
                grid.addWidget(self.headings[-1], row, 0, 1, 2)
                row += 1
            label, edit = QLabel(spec.label), QKeySequenceEdit()
            edit.setMaximumSequenceLength(1)
            edit.setClearButtonEnabled(True)
            edit.setFixedWidth(Theme.SHORTCUT_EDIT_WIDTH)
            edit.setAccessibleName(spec.label)
            edit.keySequenceChanged.connect(self._on_changed)
            grid.addWidget(label, row, 0)
            grid.addWidget(edit, row, 1)
            self.edits[spec.id] = edit
        self.reset_button = QPushButton("Reset all")
        self.reset_button.setAutoDefault(False)
        self.reset_button.clicked.connect(lambda: self.set_overrides({}))
        layout.addWidget(self.reset_button, alignment=Qt.AlignmentFlag.AlignLeft)
        self.set_overrides({})
        self.refresh_theme()

    def set_overrides(self, overrides: dict[str, str]) -> None:
        keys = all_keys(overrides)
        for name, edit in self.edits.items():
            edit.setKeySequence(QKeySequence(keys[name], _PORTABLE))
        self._on_changed()

    def overrides(self) -> dict[str, str]:
        return clean_overrides({name: edit.keySequence().toString(_PORTABLE) for name, edit in self.edits.items()})

    def _on_changed(self) -> None:
        problems = [f"“{one.label}” and “{other.label}” use the same keys, so neither will work."
                    for one, other in conflicts(self.overrides())]
        self.conflict_label.setText("\n".join(problems))
        self.conflict_label.setVisible(bool(problems))
        self.has_conflicts = bool(problems)
        self.changed.emit()

    def refresh_theme(self) -> None:
        self.hint_label.setStyleSheet(Theme.get_label_style("caption"))
        self.conflict_label.setStyleSheet(Theme.get_status_text_style("error"))
        for heading in self.headings:
            heading.setStyleSheet(Theme.get_label_style("section"))
        for edit in self.edits.values():
            edit.setStyleSheet(Theme.get_input_style())
        self.reset_button.setStyleSheet(Theme.get_button_style("secondary"))
