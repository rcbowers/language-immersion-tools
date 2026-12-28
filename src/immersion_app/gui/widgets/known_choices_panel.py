"""*Count as known*: which words the user wants to count."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QInputDialog, QLabel, QListWidget, QListWidgetItem,
    QPushButton, QVBoxLayout,
)

from immersion_app.core.known_words import COMMON_LIMITS, LARGEST_LIMIT, CardLevel, KnownChoices
from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.no_scroll_combo import NoScrollComboBox
from immersion_app.gui.widgets.wrapped_label import WrappedLabel

LEVELS = ((CardLevel.ANY, "All cards"), (CardLevel.REVIEWED, "Cards reviewed at least once"),
          (CardLevel.MATURE, "Mature cards (21 days or more)"))
_OTHER = -1


class LimitCombo(NoScrollComboBox):
    """The most used words of the language, up to a rank."""

    limit_chosen = Signal(int)

    def __init__(self, none_text: str, limit_text: str, parent=None):
        super().__init__(parent)
        self._limit_text = limit_text
        self._limit = 0
        for limit in COMMON_LIMITS:
            self.addItem(limit_text.format(limit) if limit else none_text, limit)
        self.addItem("Another number…", _OTHER)
        self.activated.connect(self._on_activated)

    def set_limit(self, limit: int) -> None:
        self._limit = limit
        index = self.findData(limit)
        if index < 0:
            index = next(i for i in range(self.count()) if self.itemData(i) == _OTHER or self.itemData(i) > limit)
            self.insertItem(index, self._limit_text.format(limit), limit)
        self.setCurrentIndex(index)

    def _on_activated(self, index: int) -> None:
        limit = self.itemData(index)
        if limit == _OTHER:
            limit, ok = QInputDialog.getInt(self, "Most common words", "Up to this many of the most common words:",
                                            self._limit or 1000, 1, LARGEST_LIMIT, 100)
            if not ok:
                limit = self._limit
        self.set_limit(limit)
        self.limit_chosen.emit(limit)


class KnownChoicesPanel(QFrame):
    choices_changed = Signal(object)  # KnownChoices
    sources_requested = Signal()  # choose decks and field
    import_requested = Signal()
    export_requested = Signal()
    retry_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("KnownChoices")
        self.setFixedWidth(Theme.WORDS_CHOICES_WIDTH)
        self._choices = KnownChoices()
        self.title = QLabel("Count as known")
        self.card_box = QCheckBox("Words I made a card for")
        self.sentence_box = QCheckBox("All words in my cards' sentences")
        self.level_combo = NoScrollComboBox()
        self.level_combo.setAccessibleName("Which cards count")
        for level, name in LEVELS:
            self.level_combo.addItem(name, level)
        self.sources_button = QPushButton("")
        self.sources_button.setToolTip("Choose the decks and the field that holds the sentence")
        self.common_label = QLabel("The most common words")
        self.limit_combo = LimitCombo("Don't count them", "Top {:,}")
        self.common_label.setBuddy(self.limit_combo)
        self.limit_combo.setAccessibleName("The most common words of the language")
        self.import_button = QPushButton("Add words from a file…")
        self.import_button.setToolTip("Mark the words of a text or CSV file as known: one word per line.\nMarks saved here or in the Android app come back as they were")
        self.export_button = QPushButton("Save my marks…")
        self.export_button.setToolTip("Save the words you marked as a file, for the Android app or another computer")
        self.note = WrappedLabel("")
        self.retry_button = QPushButton("Try again")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)
        for part in (self.title, self.card_box, self.sentence_box, self.level_combo, self.sources_button):
            layout.addWidget(part)
        layout.addSpacing(8)
        for part in (self.common_label, self.limit_combo, self.import_button, self.export_button):
            layout.addWidget(part)
        layout.addStretch(1)
        layout.addWidget(self.note)
        layout.addWidget(self.retry_button)
        for box in (self.card_box, self.sentence_box):
            box.clicked.connect(self._on_changed)
        self.level_combo.activated.connect(self._on_changed)
        self.limit_combo.limit_chosen.connect(self._on_changed)
        self.sources_button.clicked.connect(lambda: self.sources_requested.emit())
        self.import_button.clicked.connect(lambda: self.import_requested.emit())
        self.export_button.clicked.connect(lambda: self.export_requested.emit())
        self.retry_button.clicked.connect(lambda: self.retry_requested.emit())
        self.set_note("")
        self.refresh_theme()

    def set_choices(self, choices: KnownChoices, language: str, decks: tuple[str, ...]) -> None:
        self._choices = choices
        self.card_box.setChecked(choices.card_words)
        self.sentence_box.setChecked(choices.sentence_words)
        self.level_combo.setCurrentIndex(self.level_combo.findData(choices.cards))
        self.level_combo.setEnabled(choices.card_words or choices.sentence_words)
        self.limit_combo.set_limit(choices.common_limit)
        self.common_label.setText(f"The most common words of {language}")
        name = f"Decks: {decks[0].split('::')[-1]}" if len(decks) == 1 else f"{len(decks)} decks"
        room = Theme.WORDS_CHOICES_WIDTH - 80
        self.sources_button.setText(self.sources_button.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, room) + " …")

    def set_note(self, text: str, retry: bool = False, warning: bool = False) -> None:
        """How current the cards are."""
        self.note.setText(text)
        self.note.setVisible(bool(text))
        self.note.setStyleSheet(Theme.get_status_text_style("warning" if warning else "muted"))
        self.retry_button.setVisible(retry)

    def _on_changed(self, *_args) -> None:
        self._choices = replace(
            self._choices, card_words=self.card_box.isChecked(), sentence_words=self.sentence_box.isChecked(),
            cards=CardLevel(self.level_combo.currentData()), common_limit=self.limit_combo.currentData())
        self.choices_changed.emit(self._choices)

    def refresh_theme(self) -> None:
        self.setStyleSheet(Theme.get_panel_style("KnownChoices"))
        self.title.setStyleSheet(Theme.get_label_style("subhead"))
        self.common_label.setStyleSheet(Theme.get_label_style("caption"))
        for box in (self.card_box, self.sentence_box):
            box.setStyleSheet(Theme.get_checkbox_style())
        for combo in (self.level_combo, self.limit_combo):
            combo.setStyleSheet(Theme.get_combo_style())
        for button in (self.sources_button, self.import_button, self.export_button, self.retry_button):
            button.setStyleSheet(Theme.get_button_style("secondary"))


class CardSourcesDialog(QDialog):
    """Which decks to read, and which of their fields holds the sentence."""

    def __init__(self, decks: list[str], fields: list[str], chosen: tuple[str, ...], field: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Cards to read")
        self.resize(Theme.SUBTITLE_DIALOG_WIDTH, Theme.QUEUE_DIALOG_HEIGHT)
        self.deck_list = QListWidget()
        self.deck_list.setAccessibleName("Decks")
        for deck in decks:
            item = QListWidgetItem(deck)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if deck in chosen else Qt.CheckState.Unchecked)
            self.deck_list.addItem(item)
        self.field_combo = NoScrollComboBox()
        self.field_combo.setAccessibleName("Field with the sentence")
        self.field_combo.addItems(fields if field in fields else [field, *fields])
        self.field_combo.setCurrentText(field)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.deck_list.itemChanged.connect(self._update)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*[Theme.DIALOG_MARGIN] * 4)
        layout.setSpacing(Theme.DIALOG_SPACING)
        layout.addWidget(QLabel("Read the words of these decks. Their subdecks are included."))
        layout.addWidget(self.deck_list, 1)
        row = QHBoxLayout()
        row.addWidget(QLabel("Field with the sentence"))
        row.addWidget(self.field_combo, 1)
        layout.addLayout(row)
        layout.addWidget(self.buttons)
        self.setStyleSheet(Theme.get_dialog_style())
        self.deck_list.setStyleSheet(Theme.get_list_style())
        self.field_combo.setStyleSheet(Theme.get_combo_style())
        self.buttons.setStyleSheet(Theme.get_button_style("secondary"))
        self._update()

    def decks(self) -> tuple[str, ...]:
        items = (self.deck_list.item(row) for row in range(self.deck_list.count()))
        return tuple(item.text() for item in items if item.checkState() == Qt.CheckState.Checked)

    def _update(self, *_args) -> None:
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(bool(self.decks()))
