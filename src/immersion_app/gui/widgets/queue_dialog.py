"""The cards waiting for Anki: why they wait, and what can be done with them."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from immersion_app.core.anki_guide import CHECKING, AnkiGuide, AnkiState
from immersion_app.core.user_messages import explain_card_problem
from immersion_app.gui.theme import Theme

EMPTY_TEXT = (
    "No cards are waiting.\n\n"
    "When Anki is closed, new cards are kept here and sent once it opens. "
    "Press Ctrl+Shift+Enter on a word to keep a card here on purpose."
)


class QueueDialog(QDialog):
    send_requested = Signal(object)  # list of entries, or None for all
    edit_requested = Signal(object)
    delete_requested = Signal(object)  # list of entries
    fix_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Cards waiting for Anki")
        self.resize(Theme.QUEUE_DIALOG_WIDTH, Theme.QUEUE_DIALOG_HEIGHT)
        self._busy = False
        self._guide = CHECKING
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*[Theme.DIALOG_MARGIN] * 4)
        layout.setSpacing(Theme.DIALOG_SPACING)

        guide_row = QHBoxLayout()
        self.guide_label = QLabel("")
        self.guide_label.setWordWrap(True)
        self.guide_label.setTextFormat(Qt.TextFormat.PlainText)
        self.fix_button = QPushButton("")
        self.fix_button.setAutoDefault(False)
        self.fix_button.clicked.connect(self.fix_requested.emit)
        guide_row.addWidget(self.guide_label, 1)
        guide_row.addWidget(self.fix_button)
        layout.addLayout(guide_row)

        self.empty_label = QLabel(EMPTY_TEXT)
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setWordWrap(True)
        layout.addWidget(self.empty_label, stretch=1)

        self.list_widget = QListWidget()
        self.list_widget.setWordWrap(True)
        self.list_widget.setSpacing(2)
        self.list_widget.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list_widget.itemSelectionChanged.connect(self._update_buttons)
        self.list_widget.itemDoubleClicked.connect(lambda _item: self._edit())
        layout.addWidget(self.list_widget, stretch=1)

        self.message_label = QLabel("")
        self.message_label.setWordWrap(True)
        self.message_label.setTextFormat(Qt.TextFormat.PlainText)
        self.message_label.hide()
        layout.addWidget(self.message_label)

        row = QHBoxLayout()
        self.edit_button = QPushButton("Edit…")
        self.edit_button.clicked.connect(self._edit)
        self.delete_button = QPushButton("Delete")
        self.delete_button.clicked.connect(self._delete)
        self.send_button = QPushButton("Send selected")
        self.send_button.clicked.connect(lambda: self.send_requested.emit(self.selected_entries()))
        self.send_all_button = QPushButton("Send all")
        self.send_all_button.clicked.connect(lambda: self.send_requested.emit(None))
        self.close_button = QPushButton("Close")
        self.close_button.clicked.connect(self.close)
        for button in (self.edit_button, self.delete_button, self.send_button):
            row.addWidget(button)
        row.addStretch()
        row.addWidget(self.send_all_button)
        row.addWidget(self.close_button)
        for button in (self.edit_button, self.delete_button, self.send_button, self.send_all_button, self.close_button):
            button.setAutoDefault(False)
        layout.addLayout(row)
        QShortcut(QKeySequence(Qt.Key.Key_Delete), self.list_widget, activated=self._delete,
                  context=Qt.ShortcutContext.WidgetShortcut)
        self.set_guide(CHECKING)
        self.refresh([])
        self.refresh_theme()

    # ---- content -------------------------------------------------------
    def refresh(self, entries) -> None:
        """Show ``entries``, keeping the selection where the cards still exist."""
        selected = self.selected_entries()
        self.list_widget.clear()
        for entry in entries:
            item = QListWidgetItem(self._describe(entry))
            item.setData(Qt.ItemDataRole.UserRole, entry)
            self.list_widget.addItem(item)
            item.setSelected(entry in selected)
        self.list_widget.setVisible(bool(entries))
        self.empty_label.setVisible(not entries)
        self._update_buttons()

    @staticmethod
    def _describe(entry: dict) -> str:
        word = entry.get("word") or "Whole sentence"
        lines = [f"{word} → {entry.get('translation', '')}", entry.get("sentence", "")]
        if entry.get("error"):
            lines.append(f"Not sent: {explain_card_problem(entry['error'])}")
        return "\n".join(lines)

    def entries(self) -> list[dict]:
        return [self.list_widget.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list_widget.count())]

    def selected_entries(self) -> list[dict]:
        rows = sorted(index.row() for index in self.list_widget.selectedIndexes())
        return [self.list_widget.item(row).data(Qt.ItemDataRole.UserRole) for row in rows]

    def set_guide(self, guide: AnkiGuide) -> None:
        """Whether Anki can take cards, and the button that fixes it if not."""
        self._guide = guide
        self.guide_label.setText("Anki is open and ready." if guide.state == AnkiState.READY else guide.detail)
        self.fix_button.setText(guide.button)
        self.fix_button.setVisible(guide.action is not None)
        self._style_labels()
        self._update_buttons()

    def set_busy(self, busy: bool) -> None:
        """While cards are being sent they can't be changed."""
        self._busy = busy
        self._update_buttons()

    def set_message(self, message: str, level: str = "muted") -> None:
        self._message_level = level
        self.message_label.setText(message)
        self.message_label.setVisible(bool(message))
        self._style_labels()

    def _update_buttons(self) -> None:
        count = len(self.list_widget.selectedIndexes())
        ready = self._guide.state == AnkiState.READY
        self.edit_button.setEnabled(count == 1 and not self._busy)
        self.delete_button.setEnabled(count > 0 and not self._busy)
        self.send_button.setEnabled(count > 0 and ready and not self._busy)
        self.send_all_button.setEnabled(self.list_widget.count() > 0 and ready and not self._busy)

    def _edit(self) -> None:
        if self.edit_button.isEnabled():
            self.edit_requested.emit(self.selected_entries()[0])

    def _delete(self) -> None:
        if self.delete_button.isEnabled():
            self.delete_requested.emit(self.selected_entries())

    # ---- look ------------------------------------------------------------
    _message_level = "muted"

    def _style_labels(self) -> None:
        level = self._guide.level
        self.guide_label.setStyleSheet(Theme.get_status_text_style("muted" if level == "checking" else level))
        self.message_label.setStyleSheet(Theme.get_status_text_style(self._message_level))

    def refresh_theme(self) -> None:
        self.setStyleSheet(f"QDialog {{ background-color: {Theme.BG}; }}")
        self.list_widget.setStyleSheet(Theme.get_list_style())
        self.empty_label.setStyleSheet(Theme.get_label_style("body"))
        self._style_labels()
        self.send_all_button.setStyleSheet(Theme.get_button_style("primary"))
        for button in (self.edit_button, self.delete_button, self.send_button, self.close_button, self.fix_button):
            button.setStyleSheet(Theme.get_button_style("secondary"))
