"""The short setup a new user sees on the start page: languages, translation, Anki.

Pure presentation. It has the same pack signals and methods as ``SettingsDialog``, so
``TranslationSetupController.bind`` works with both.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFormLayout, QFrame, QHBoxLayout, QLabel, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.no_scroll_combo import NoScrollComboBox
from immersion_app.gui.widgets.wrapped_label import WrappedLabel

LANGUAGES, TRANSLATION, ANKI, READY = range(4)


class SetupPanel(QFrame):
    languages_edited = Signal()
    languages_chosen = Signal(str, str)  # (learning, translate into)
    pack_download_requested = Signal(str, str)
    pack_cancel_requested = Signal()
    translation_explained = Signal()
    anki_fix_requested = Signal()
    settings_requested = Signal()
    sample_requested = Signal()
    finished = Signal(int)  # setup is over; the number has no meaning

    def __init__(self, languages: list[tuple[str, str]], parent: QWidget | None = None):
        """``languages``: list of (code, label) pairs."""
        super().__init__(parent)
        self.setObjectName("SetupPanel")
        self.setFixedWidth(Theme.SETUP_PANEL_WIDTH)
        layout = QVBoxLayout(self)
        margin = Theme.SETUP_PANEL_MARGIN
        layout.setContentsMargins(margin, margin, margin, margin)
        layout.setSpacing(Theme.DIALOG_SPACING)
        self.step_label = QLabel()
        layout.addWidget(self.step_label)

        self._titles: list[QLabel] = []
        self._texts: list[QLabel] = []
        self._pack_action = ""
        self.pages = QStackedWidget()
        self.pages.addWidget(self._languages_page(languages))
        self.pages.addWidget(self._translation_page())
        self.pages.addWidget(self._anki_page())
        self.pages.addWidget(self._ready_page())
        layout.addWidget(self.pages)

        footer = QHBoxLayout()
        self.back_button = QPushButton("Back")
        self.back_button.clicked.connect(lambda: self.show_page(self.pages.currentIndex() - 1))
        self.skip_button = QPushButton("Skip setup")
        self.skip_button.clicked.connect(lambda: self.finished.emit(0))
        self.next_button = QPushButton("Next")
        self.next_button.clicked.connect(self._on_next)
        footer.addWidget(self.back_button)
        footer.addWidget(self.skip_button)
        footer.addStretch(1)
        footer.addWidget(self.next_button)
        layout.addLayout(footer)
        self.set_anki_state("checking")
        self.refresh_theme()
        self.show_page(LANGUAGES)

    # ---- pages -----------------------------------------------------------
    def _page(self, title: str, text: str) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(Theme.DIALOG_SPACING)
        heading = QLabel(title)
        self._titles.append(heading)
        layout.addWidget(heading)
        layout.addWidget(self._text(text))
        return page, layout

    def _text(self, text: str = "") -> QLabel:
        label = WrappedLabel(text)
        self._texts.append(label)
        return label

    def _languages_page(self, languages) -> QWidget:
        page, layout = self._page("Welcome! Which language are you learning?",
                                  "Click words you don't know in books and videos, see what they mean, "
                                  "and turn them into Anki flashcards.")
        form = QFormLayout()
        self.learning_combo, self.native_combo = NoScrollComboBox(), NoScrollComboBox()
        for combo in (self.learning_combo, self.native_combo):
            for code, label in languages:
                combo.addItem(label, code)
            combo.currentIndexChanged.connect(self._on_languages_edited)
        self._form_labels = [QLabel("I'm learning"), QLabel("Translate into")]
        form.addRow(self._form_labels[0], self.learning_combo)
        form.addRow(self._form_labels[1], self.native_combo)
        layout.addLayout(form)
        self.same_label = self._text("Choose two different languages.")
        layout.addWidget(self.same_label)
        layout.addStretch(1)
        return page

    def _translation_page(self) -> QWidget:
        page, layout = self._page("How should words be translated?",
                                  "With an offline pack everything stays on this computer, and it works without internet. "
                                  "You can go on while it downloads.")
        row = QHBoxLayout()
        self.pack_label = self._text()
        self.pack_button = QPushButton("Download")
        self.pack_button.clicked.connect(self._on_pack_button)
        row.addWidget(self.pack_label, 1)
        row.addWidget(self.pack_button)
        layout.addLayout(row)
        layout.addWidget(self._text(
            "Without a pack, Google Translate is used: the words and sentences you translate are sent to Google, "
            "and so are the new words of a page you open, so they are ready when you click them. "
            "You can change this at any time in Settings."))
        layout.addStretch(1)
        return page

    def _anki_page(self) -> QWidget:
        page, layout = self._page("Connect Anki",
                                  "Anki is a free flashcard program that shows you each card again just before you would "
                                  "forget it. Open it now if you have it.")
        row = QHBoxLayout()
        self.anki_label = self._text()
        self.anki_button = QPushButton()
        self.anki_button.clicked.connect(self.anki_fix_requested.emit)
        row.addWidget(self.anki_label, 1)
        row.addWidget(self.anki_button)
        layout.addLayout(row)
        self.deck_button = QPushButton("Use another deck…")
        self.deck_button.clicked.connect(self.settings_requested.emit)
        layout.addWidget(self.deck_button, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self._text("No Anki yet? Go on without it: your cards wait here until it is ready."))
        layout.addStretch(1)
        return page

    def _ready_page(self) -> QWidget:
        page, layout = self._page("Make your first card", "")
        self.ready_label = self._texts[-1]
        self.start_page_button = QPushButton("Go to the start page")
        self.start_page_button.clicked.connect(lambda: self.finished.emit(0))
        layout.addWidget(self.start_page_button, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addStretch(1)
        return page

    # ---- navigation --------------------------------------------------------
    def show_page(self, index: int) -> None:
        self.pages.setCurrentIndex(index)
        self.step_label.setText(f"Step {index + 1} of 3" if index < READY else "Ready")
        self.back_button.setVisible(index > LANGUAGES)
        self.skip_button.setVisible(index == LANGUAGES)
        self._refresh_next()

    def _refresh_next(self) -> None:
        index = self.pages.currentIndex()
        text = "Next"
        if index == READY:
            text = "Open the story"
        elif index == ANKI and self._anki_state != "ok":
            text = "Not now" if self._anki_state == "warning" else "Go on without Anki"
        self.next_button.setText(text)
        source, target = self.language_pair()
        self.same_label.setVisible(source == target)
        self.next_button.setEnabled(index != LANGUAGES or source != target)

    def _on_next(self) -> None:
        index = self.pages.currentIndex()
        if index == LANGUAGES:
            self.languages_chosen.emit(*self.language_pair())
        elif index == TRANSLATION:
            self.translation_explained.emit()
        elif index == READY:
            self.finished.emit(0)
            self.sample_requested.emit()
            return
        self.show_page(index + 1)

    def _on_languages_edited(self) -> None:
        if hasattr(self, "next_button"):
            self._refresh_next()
            self.languages_edited.emit()

    def _on_pack_button(self) -> None:
        if self._pack_action == "cancel":
            self.pack_cancel_requested.emit()
        else:
            self.pack_download_requested.emit(*self.language_pair())

    # ---- state shown ---------------------------------------------------------
    def set_languages(self, learning: str, native: str) -> None:
        self.learning_combo.setCurrentIndex(self.learning_combo.findData(learning))
        self.native_combo.setCurrentIndex(self.native_combo.findData(native))

    def language_pair(self) -> tuple[str, str]:
        return self.learning_combo.currentData(), self.native_combo.currentData()

    def set_pack_status(self, text: str, action: str) -> None:
        self.pack_label.setText(text)
        self._pack_action = action
        self.pack_button.setText("Cancel" if action == "cancel" else "Download")
        self.pack_button.setVisible(bool(action))

    def set_anki_state(self, state: str, detail: str = "", button: str = "") -> None:
        """``state``: ok / warning / error / checking. ``button``: the step that fixes it, if any."""
        self._anki_state = state
        self.anki_label.setText(f"✓ {detail}" if state == "ok" else detail)
        self.anki_button.setText(button)
        self.anki_button.setVisible(bool(button))
        # A deck can only be chosen while Anki answers.
        self.deck_button.setVisible(state in ("ok", "warning"))
        self._refresh_next()

    def set_sample_title(self, title: str) -> None:
        self.ready_label.setText(
            f"Open the story “{title}” to try it:\n\n"
            "1. Click a word you don't know. Its translation opens beside it.\n"
            "2. Press Add. The word and its sentence become a card.")

    def refresh_theme(self) -> None:
        self.setStyleSheet(Theme.get_panel_style("SetupPanel"))
        self.step_label.setStyleSheet(Theme.get_label_style("caption"))
        for title in self._titles:
            title.setStyleSheet(Theme.get_label_style("heading"))
        for text in (*self._texts, *self._form_labels):
            text.setStyleSheet(Theme.get_label_style("body"))
        for combo in (self.learning_combo, self.native_combo):
            combo.setStyleSheet(Theme.get_combo_style())
        self.next_button.setStyleSheet(Theme.get_button_style("primary"))
        for button in (self.pack_button, self.anki_button, self.back_button, self.start_page_button):
            button.setStyleSheet(Theme.get_button_style("secondary"))
        for button in (self.skip_button, self.deck_button):
            button.setStyleSheet(Theme.get_button_style("ghost"))
