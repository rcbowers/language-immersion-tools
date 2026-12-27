"""The start page's big buttons: continue the last file, or choose one of the four modes."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from immersion_app.core.mode import WorkspaceMode
from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.line_icons import line_icon
from immersion_app.gui.widgets.mode_switch_button import MODE_CHOICES

_MODE_NAMES = {mode: label for mode, label, _keys in MODE_CHOICES}


class CardButton(QPushButton):
    """An icon, a name and a line that says what it is for."""

    def __init__(self, icon: str, title: str, description: str = "", parent=None):
        super().__init__(parent)
        self._icon = icon
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(Theme.LAUNCHER_CARD_HEIGHT)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(*Theme.LAUNCHER_CARD_PADDING)
        layout.setSpacing(Theme.DIALOG_SPACING)
        self.icon_label = QLabel()
        self.title_label = QLabel()
        self.title_label.setTextFormat(Qt.TextFormat.PlainText)
        self.description_label = QLabel()
        self.description_label.setTextFormat(Qt.TextFormat.PlainText)
        self.description_label.setWordWrap(True)
        for label in (self.icon_label, self.title_label, self.description_label):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addStretch(1)
        text.addWidget(self.title_label)
        text.addWidget(self.description_label)
        text.addStretch(1)
        layout.addWidget(self.icon_label)
        layout.addLayout(text, 1)
        self.set_text(title, description)
        self.refresh_theme()

    def set_text(self, title: str, description: str) -> None:
        self.title_label.setText(title)
        self.description_label.setText(description)
        self.setAccessibleName(title)
        self.setAccessibleDescription(description)

    def refresh_theme(self) -> None:
        self.setStyleSheet(Theme.get_card_button_style())
        self.icon_label.setPixmap(line_icon(self._icon, Theme.ACCENT, Theme.LAUNCHER_ICON_SIZE, self.devicePixelRatioF()))
        self.icon_label.setStyleSheet("QLabel { background: transparent; }")
        self.title_label.setStyleSheet(Theme.get_card_label_style(title=True))
        self.description_label.setStyleSheet(Theme.get_card_label_style())


class ImmersionLauncher(QWidget):
    continue_requested = Signal()
    video_requested = Signal()
    screen_requested = Signal()
    document_requested = Signal()
    lookup_requested = Signal()
    queue_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QGridLayout(self)
        layout.setSpacing(Theme.DIALOG_SPACING)
        self.continue_button = CardButton("continue", "Continue")
        self.continue_button.hide()
        self.document_button = CardButton(
            "book", _MODE_NAMES[WorkspaceMode.PDF], "Open a PDF or EPUB and click the words you don't know.")
        self.video_button = CardButton(
            "film", _MODE_NAMES[WorkspaceMode.VIDEO], "Watch a video file with subtitles you can click.")
        self.screen_button = CardButton(
            "capture", _MODE_NAMES[WorkspaceMode.SCREEN], "Pick up words from another app, a website or a game.")
        self.lookup_button = CardButton(
            "search", _MODE_NAMES[WorkspaceMode.LOOKUP], "Reading on paper? Type a word and make a card.")
        self.cards = (self.continue_button, self.document_button, self.video_button, self.screen_button, self.lookup_button)
        for card in self.cards[1:]:
            card.setFixedWidth(Theme.LAUNCHER_CARD_WIDTH)
        layout.addWidget(self.continue_button, 0, 0, 1, 2)
        for button, signal, row, column in (
            (self.document_button, self.document_requested, 1, 0),
            (self.video_button, self.video_requested, 1, 1),
            (self.screen_button, self.screen_requested, 2, 0),
            (self.lookup_button, self.lookup_requested, 2, 1),
        ):
            button.clicked.connect(signal.emit)
            layout.addWidget(button, row, column)
        self.continue_button.clicked.connect(self.continue_requested.emit)
        self.queue_button = QPushButton()
        self.queue_button.hide()
        self.queue_button.clicked.connect(self.queue_requested.emit)
        layout.addWidget(self.queue_button, 3, 0, 1, 2)
        self.refresh_theme()

    def set_continue(self, name: str, position: str = "") -> None:
        """Offer to go on with ``name``; an empty name hides the button."""
        self.continue_button.set_text(f"Continue: {name}", position)
        self.continue_button.setVisible(bool(name))

    def set_capture_problem(self, problem: str) -> None:
        """Say on the Screen Miner card what won't work here."""
        if problem:
            self.screen_button.set_text(_MODE_NAMES[WorkspaceMode.SCREEN], f"Copy or type text from another app. {problem}")

    def set_queue_count(self, count: int):
        self.queue_button.setText(f"Cards waiting for Anki ({count})")
        self.queue_button.setVisible(count > 0)

    def refresh_theme(self):
        for card in self.cards:
            card.refresh_theme()
        self.queue_button.setStyleSheet(Theme.get_button_style("secondary"))
