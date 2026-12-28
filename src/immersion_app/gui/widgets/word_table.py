"""A list of words with their rank, state and an example."""

from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QItemSelectionModel, QModelIndex, Qt
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableView

from immersion_app.core.book_words import BookWord
from immersion_app.gui.theme import Theme

COLUMNS = ("Word", "Rank", "Status", "Example")
RANK_TIP = "Its place among the most used words of the language. The lower, the more useful to learn."


class WordTableModel(QAbstractTableModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.words: list[BookWord] = []

    def set_words(self, words: list[BookWord]) -> None:
        self.beginResetModel()
        self.words = words
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:  # noqa: N802, B008
        return 0 if parent.isValid() else len(self.words)

    def columnCount(self, parent=QModelIndex()) -> int:  # noqa: N802, B008
        return 0 if parent.isValid() else len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):  # noqa: N802
        if orientation == Qt.Orientation.Horizontal:
            if role == Qt.ItemDataRole.DisplayRole:
                return COLUMNS[section]
            if role == Qt.ItemDataRole.ToolTipRole and COLUMNS[section] == "Rank":
                return RANK_TIP
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        word = self.words[index.row()]
        if role == Qt.ItemDataRole.ToolTipRole and index.column() == 3:
            return word.example
        if role == Qt.ItemDataRole.TextAlignmentRole and index.column() == 1:
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if index.column() == 0:
            # The dictionary doesn't say that "marta" is written with a capital; the text does.
            return word.form if word.is_name or word.form.lower() == word.base else f"{word.base}  ({word.form})"
        if index.column() == 1:
            return f"{word.rank:,}" if word.rank else "–"
        return ("Name" if word.is_name else word.state.value.capitalize()) if index.column() == 2 else word.example


class WordTable(QTableView):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.words = WordTableModel(self)
        self.setModel(self.words)
        self.setAccessibleName("Words")
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setTabKeyNavigation(False)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(30)
        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        for column, width in enumerate((210, 80, 90)):
            self.setColumnWidth(column, width)
        self.refresh_theme()

    def set_words(self, words: list[BookWord]) -> None:
        """Keeps the place: after marking a word, the next one is selected."""
        row, had_selection = self.currentIndex().row(), self.selectionModel().hasSelection()
        first = min((index.row() for index in self.selectionModel().selectedRows()), default=row)
        offset = self.verticalScrollBar().value()
        self.words.set_words(words)
        if had_selection and words:
            self.select_row(min(first, len(words) - 1))
        self.verticalScrollBar().setValue(offset)

    def select_row(self, row: int) -> None:
        flags = QItemSelectionModel.SelectionFlag
        self.selectionModel().setCurrentIndex(self.words.index(row, 0), flags.ClearAndSelect | flags.Rows)

    def selected_words(self) -> list[BookWord]:
        return [self.words.words[index.row()] for index in self.selectionModel().selectedRows()]

    def refresh_theme(self) -> None:
        self.setStyleSheet(Theme.get_table_style())
