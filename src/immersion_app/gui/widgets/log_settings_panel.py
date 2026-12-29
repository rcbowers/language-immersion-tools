"""The *Immersion log* page of the Settings dialog."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget,
)

from immersion_app.core.immersion_log.draft import CELL_VALUES, DEFAULT_TEMPLATE, PLACEHOLDERS, TEXT, Cell
from immersion_app.core.immersion_log.notes import HEADING, PLACES
from immersion_app.core.immersion_log.tables import NoteTable
from immersion_app.core.immersion_log.target import NOTE, TABLE, VIDEO_TABLE, LogTarget, TableTarget
from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.no_scroll_combo import NoScrollComboBox
from immersion_app.gui.widgets.wrapped_label import WrappedLabel


class _Styled(QWidget):
    """Styles its widgets again on every ``refresh_theme``."""

    def __init__(self):
        super().__init__()
        self._styled: list[tuple[QWidget, Callable[[], str]]] = []

    def _style(self, widget: QWidget, get_style: Callable[[], str]) -> QWidget:
        self._styled.append((widget, get_style))
        widget.setStyleSheet(get_style())
        return widget

    def _combo(self, name: str, options=()) -> QComboBox:
        combo = NoScrollComboBox()
        combo.setAccessibleName(name)
        for data, label in options:
            combo.addItem(label, data)
        return self._style(combo, Theme.get_combo_style)

    def _button(self, text: str, variant: str = "secondary") -> QPushButton:
        button = QPushButton(text)
        button.setAutoDefault(False)
        return self._style(button, lambda: Theme.get_button_style(variant))

    def _note(self, text: str) -> QLabel:
        return self._style(WrappedLabel(text), lambda: Theme.get_label_style("caption"))

    @staticmethod
    def _form(parent: QWidget | None = None) -> QFormLayout:
        form = QFormLayout(parent) if parent else QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setVerticalSpacing(Theme.DIALOG_SPACING)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        return form

    def refresh_theme(self) -> None:
        for widget, get_style in self._styled:
            widget.setStyleSheet(get_style())


class TableForm(_Styled):
    """Which table, and what goes in its columns."""

    browse_requested = Signal()

    def __init__(self, title: str):
        super().__init__()
        self._target: TableTarget | None = None
        self._tables: list[NoteTable] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(Theme.DIALOG_SPACING)
        form = self._form()
        self.note_label = self._note("Not chosen")
        self.browse_button = self._button("Choose note…")
        self.browse_button.clicked.connect(self.browse_requested.emit)
        row = QHBoxLayout()
        row.addWidget(self.note_label, 1)
        row.addWidget(self.browse_button)
        form.addRow(title, row)
        self.table_combo = self._combo(title)
        self.table_combo.activated.connect(self._choose)
        form.addRow("Under", self.table_combo)
        self.top_combo = self._combo("New rows go", ((False, "At the bottom"), (True, "At the top")))
        form.addRow("New rows go", self.top_combo)
        self._form_above = form
        layout.addLayout(form)
        self._columns = QWidget()
        layout.addWidget(self._columns)
        self._cells: list[tuple[QComboBox, QLineEdit]] = []
        self.set_target(None)

    def set_target(self, target: TableTarget | None) -> None:
        self._show([target.table] if target else [], target)

    def set_tables(self, note: str, tables: list[NoteTable]) -> None:
        """Those of a note that was just chosen. Tables that look the same can't be told apart when writing."""
        single = [table for table in tables if tables.count(table) == 1]
        self._show(single, TableTarget.of(note, single[0]) if single else None)
        if not single:
            self.note_label.setText("Its tables have the same label and columns. Give each a label of its own first.")

    def _show(self, tables: list[NoteTable], target: TableTarget | None) -> None:
        self._tables, self._target = tables, target
        self.note_label.setText(target.note if target else "Not chosen")
        self.table_combo.clear()
        self.table_combo.addItems([table.name for table in tables])
        if target:
            self.table_combo.setCurrentIndex(tables.index(target.table))
            self.top_combo.setCurrentIndex(self.top_combo.findData(target.top))
        for widget in (self.table_combo, self.top_combo):
            self._form_above.setRowVisible(widget, target is not None)
        self._show_columns()

    def _choose(self, index: int) -> None:
        self._target = replace(TableTarget.of(self._target.note, self._tables[index]), top=self.top_combo.currentData())
        self._show_columns()

    def _show_columns(self) -> None:
        old, self._columns = self._columns, QWidget()
        self.layout().replaceWidget(old, self._columns)
        gone = {widget for pair in self._cells for widget in pair}
        self._styled = [entry for entry in self._styled if entry[0] not in gone]
        old.hide()
        old.deleteLater()
        form = self._form(self._columns)
        self._cells = []
        for index, name in enumerate(self._target.table.columns if self._target else ()):
            name = name or f"Column {index + 1}"
            cell = self._target.cells[index]
            combo = self._combo(name, [(value, label) for value, label, _fill in CELL_VALUES])
            edit = self._style(QLineEdit(cell.text), Theme.get_input_style)
            edit.setAccessibleName(f"Text for {name}")
            combo.currentIndexChanged.connect(lambda _index, combo=combo, edit=edit: edit.setVisible(combo.currentData() == TEXT))
            combo.setCurrentIndex(combo.findData(cell.value))
            edit.setVisible(cell.value == TEXT)
            row = QHBoxLayout()
            row.addWidget(combo, 1)
            row.addWidget(edit, 1)
            label = QLabel(name)
            label.setTextFormat(Qt.TextFormat.PlainText)
            form.addRow(label, row)
            self._cells.append((combo, edit))

    def target(self) -> TableTarget | None:
        if self._target is None:
            return None
        cells = tuple(Cell(combo.currentData(), edit.text() if combo.currentData() == TEXT else "") for combo, edit in self._cells)
        return replace(self._target, cells=cells, top=self.top_combo.currentData())


class LogSettingsPanel(_Styled):
    browse_vault_requested = Signal()
    browse_note_requested = Signal(str)  # NOTE, TABLE or VIDEO_TABLE

    def __init__(self):
        super().__init__()
        self._targets: dict[str, dict] = {}  # as they were saved
        self._saved_vault = ""
        self._edited: dict[str, LogTarget] = {}
        self._language = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(Theme.DIALOG_SPACING)
        self.enabled_checkbox = QCheckBox("Keep an immersion log")
        layout.addWidget(self.enabled_checkbox)
        layout.addWidget(self._note(
            "Notes how long you studied, with what, and your new words. Tools → Log immersion shows it to you and "
            "adds it to a note in your Obsidian vault, or in any other folder with Markdown notes."))
        self._body = QWidget()
        layout.addWidget(self._body)
        layout.addStretch(1)
        self.enabled_checkbox.toggled.connect(self._body.setVisible)
        self._body.hide()

        body = QVBoxLayout(self._body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(Theme.DIALOG_SPACING)
        form = self._target_form = self._form()
        body.addLayout(form)

        self.vault_combo = self._combo("Vault folder")
        self.vault_combo.setEditable(True)
        self.vault_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.vault_combo.lineEdit().setPlaceholderText("The folder of your vault")
        self.vault_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        browse = self._button("Browse…")
        browse.clicked.connect(self.browse_vault_requested.emit)
        form.addRow("Vault folder", self._row(self.vault_combo, browse))
        self.problem_label = self._style(WrappedLabel(), lambda: Theme.get_status_text_style("error"))
        self.problem_label.hide()
        form.addRow(self.problem_label)
        self.language_label = self._style(QLabel(""), lambda: Theme.get_label_style("body"))
        form.addRow(self.language_label)

        self.note_edit = self._style(QLineEdit(), Theme.get_input_style)
        find = self._button("Find…")
        find.clicked.connect(lambda: self.browse_note_requested.emit(NOTE))
        form.addRow("Note", self._row(self.note_edit, find))
        form.addRow("", self._note("It is made if it doesn't exist. The name can have the date in it, such as Daily/{date:yyyy-MM-dd}.md"))
        self.place_combo = self._combo("Where in the note", PLACES)
        form.addRow("Where in the note", self.place_combo)
        self.heading_edit = self._style(QLineEdit(), Theme.get_input_style)
        self.heading_edit.setToolTip("Logs are added at the end of its section. Headings in the text below should be smaller than this one")
        form.addRow("Heading", self.heading_edit)
        self.place_combo.currentIndexChanged.connect(self._update_heading)
        self.template_edit = self._style(QPlainTextEdit(), Theme.get_text_edit_style)
        self.template_edit.setAccessibleName("Text format")
        self.template_edit.setTabChangesFocus(True)
        self.template_edit.setMinimumHeight(Theme.LOG_TEMPLATE_HEIGHT)
        form.addRow("Text format", self.template_edit)
        self.placeholders_button = self._button("Placeholders ▸", "ghost")
        self.placeholders_button.setCheckable(True)
        reset = self._button("Reset", "ghost")
        reset.setToolTip("Back to the usual text format")
        reset.clicked.connect(lambda: self.template_edit.setPlainText(DEFAULT_TEMPLATE))
        row = QHBoxLayout()
        row.addWidget(self.placeholders_button)
        row.addWidget(reset)
        row.addStretch(1)
        form.addRow("", row)
        placeholders = self._note("\n".join([
            "A line is left out when its placeholders have nothing to say. Lines about a book, video or Screen Miner are repeated for each one.",
            "{date}: the day. {date:d MMMM yyyy} writes it in another way",
            *(f"{{{it.key}}}: {it.meaning[0].lower()}{it.meaning[1:]}" for it in PLACEHOLDERS)]))
        placeholders.hide()
        self.placeholders_button.toggled.connect(lambda opened: (
            placeholders.setVisible(opened), self.placeholders_button.setText(f"Placeholders {'▾' if opened else '▸'}")))
        form.addRow("", placeholders)

        self.table_checkbox = QCheckBox("Also add rows to a table")
        body.addWidget(self.table_checkbox)
        self.tables = {TABLE: TableForm("Table"), VIDEO_TABLE: TableForm("Table for videos")}
        body.addWidget(self.tables[TABLE])
        self.video_checkbox = QCheckBox("Another table for videos")
        body.addWidget(self.video_checkbox)
        body.addWidget(self.tables[VIDEO_TABLE])
        for part, table in self.tables.items():
            table.browse_requested.connect(lambda part=part: self.browse_note_requested.emit(part))
        self.table_checkbox.toggled.connect(self._update_tables)
        self.video_checkbox.toggled.connect(self._update_tables)
        self._show(LogTarget())

    @staticmethod
    def _row(field: QWidget, button: QPushButton) -> QHBoxLayout:
        row = QHBoxLayout()
        row.addWidget(field, 1)
        row.addWidget(button)
        return row

    def _update_heading(self) -> None:
        self._target_form.setRowVisible(self.heading_edit, self.place_combo.currentData() == HEADING)

    def _update_tables(self) -> None:
        on = self.table_checkbox.isChecked()
        self.tables[TABLE].setVisible(on)
        self.video_checkbox.setVisible(on)
        self.tables[VIDEO_TABLE].setVisible(on and self.video_checkbox.isChecked())

    # ---- values -----------------------------------------------------------
    def set_values(self, values: dict, language: str, language_name: str) -> None:
        self.enabled_checkbox.setChecked(bool(values.get("log_enabled")))
        self._saved_vault = values.get("log_vault", "")
        self.set_vault_folder(self._saved_vault)
        self._targets = dict(values.get("log_targets", {}))
        self._edited = {}
        self._language = ""
        self.set_language(language, language_name)

    def set_language(self, language: str, name: str) -> None:
        """Show the settings of ``language`` and keep what was changed for the other."""
        if self._language:
            self._edited[self._language] = self._target()
        self._language = language
        self.language_label.setText(f"For {name}. Each language you learn has its own note, format and tables.")
        self._show(self._edited.get(language) or LogTarget.from_dict(self._targets.get(language)))

    def _show(self, target: LogTarget) -> None:
        self.note_edit.setText(target.note)
        self.place_combo.setCurrentIndex(self.place_combo.findData(target.place))
        self.heading_edit.setText(target.heading)
        self.template_edit.setPlainText(target.template)
        self.table_checkbox.setChecked(target.to_table)
        self.video_checkbox.setChecked(target.video_apart)
        self.tables[TABLE].set_target(target.table)
        self.tables[VIDEO_TABLE].set_target(target.video_table)
        self._update_heading()
        self._update_tables()

    def _target(self) -> LogTarget:
        return LogTarget(
            self.note_edit.text().strip(), self.place_combo.currentData(), self.heading_edit.text().strip(),
            self.template_edit.toPlainText(), self.table_checkbox.isChecked(), self.tables[TABLE].target(),
            self.video_checkbox.isChecked(), self.tables[VIDEO_TABLE].target())

    def values(self) -> dict:
        targets = dict(self._targets)
        for language, target in {**self._edited, self._language: self._target()}.items():
            if language and target != LogTarget.from_dict(targets.get(language)):  # only looking changes nothing
                targets[language] = target.to_dict()
        enabled = self.enabled_checkbox.isChecked()
        vault = self.vault_folder() if enabled else self._saved_vault  # not one that was only suggested
        return {"log_enabled": enabled, "log_vault": vault, "log_targets": targets}

    # ---- what the controller finds ------------------------------------------
    def vault_folder(self) -> str:
        return self.vault_combo.currentText().strip()

    def set_vault_folder(self, folder: str) -> None:
        self.vault_combo.setEditText(folder)
        self.show_problem("")

    def set_known_vaults(self, vaults: list[str]) -> None:
        """Offer the vaults of this computer; the first one if none was chosen."""
        folder = self.vault_folder()
        self.vault_combo.clear()
        self.vault_combo.addItems(vaults)
        self.vault_combo.setEditText(folder or (vaults[0] if vaults else ""))

    def set_note(self, note: str) -> None:
        self.note_edit.setText(note)

    def set_tables(self, part: str, note: str, tables: list[NoteTable]) -> None:
        self.tables[part].set_tables(note, tables)

    def show_problem(self, text: str) -> None:
        self.problem_label.setText(text)
        self.problem_label.setVisible(bool(text))

    def refresh_theme(self) -> None:
        super().refresh_theme()
        for table in self.tables.values():
            table.refresh_theme()
