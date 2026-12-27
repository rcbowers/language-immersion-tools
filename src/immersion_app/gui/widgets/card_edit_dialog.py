"""Edit a card's sentence and translation before it goes to Anki."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout

from immersion_app.gui.theme import Theme


class CardEditDialog(QDialog):
    """Pure presentation: emits the edited text, the controller makes the card."""

    save_requested = Signal(str, str)  # (sentence, translation)

    def __init__(self, parent=None, *, word: str, sentence: str, translation: str, save_text: str = "Add to Anki"):
        super().__init__(parent)
        self.setWindowTitle("Edit card")
        self.setMinimumWidth(Theme.CARD_EDIT_DIALOG_WIDTH)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*[Theme.DIALOG_MARGIN] * 4)
        layout.setSpacing(Theme.DIALOG_SPACING)

        self.word_label = QLabel(word)
        self.word_label.setTextFormat(Qt.TextFormat.PlainText)
        self.word_label.setWordWrap(True)
        self.word_label.setVisible(bool(word))
        layout.addWidget(self.word_label)

        self.translation_caption, self.translation_edit = self._field("Translation", translation, 2)
        self.sentence_caption, self.sentence_edit = self._field("Sentence", sentence, 4)
        for widget in (self.translation_caption, self.translation_edit, self.sentence_caption, self.sentence_edit):
            layout.addWidget(widget)

        buttons = QHBoxLayout()
        buttons.addStretch()
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setAutoDefault(False)
        self.cancel_button.clicked.connect(self.reject)
        self.save_button = QPushButton(save_text)
        self.save_button.setToolTip(f"{save_text} (Ctrl+Enter)")
        self.save_button.setDefault(True)
        self.save_button.clicked.connect(self._save)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.save_button)
        layout.addLayout(buttons)
        for keys in ("Ctrl+Return", "Ctrl+Enter"):
            QShortcut(QKeySequence(keys), self, activated=self._save)

        for edit in (self.translation_edit, self.sentence_edit):
            edit.textChanged.connect(self._update_save_button)
        self._update_save_button()
        self.refresh_theme()
        self.translation_edit.setFocus()
        self.translation_edit.selectAll()

    def _field(self, caption: str, text: str, lines: int):
        label = QLabel(caption)
        edit = QPlainTextEdit(text)
        edit.setTabChangesFocus(True)
        edit.setFixedHeight(edit.fontMetrics().lineSpacing() * lines + Theme.TEXT_EDIT_PADDING)
        label.setBuddy(edit)
        return label, edit

    def _update_save_button(self):
        self.save_button.setEnabled(all(self._values()))

    def _values(self) -> tuple[str, str]:
        return self.sentence_edit.toPlainText().strip(), self.translation_edit.toPlainText().strip()

    def _save(self):
        if self.save_button.isEnabled():
            sentence, translation = self._values()
            self.save_requested.emit(sentence, translation)
            self.accept()

    def refresh_theme(self):
        self.setStyleSheet(Theme.get_dialog_style())
        self.word_label.setStyleSheet(Theme.get_label_style("heading"))
        for caption in (self.translation_caption, self.sentence_caption):
            caption.setStyleSheet(Theme.get_label_style("caption"))
        for edit in (self.translation_edit, self.sentence_edit):
            edit.setStyleSheet(Theme.get_text_edit_style())
        self.cancel_button.setStyleSheet(Theme.get_button_style("secondary"))
        self.save_button.setStyleSheet(Theme.get_button_style("primary"))
