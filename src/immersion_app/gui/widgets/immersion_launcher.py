"""Four immersion choices and the content generators on the welcome page."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QGridLayout, QLabel, QPushButton, QWidget

from immersion_app.gui.theme import Theme


class ImmersionLauncher(QWidget):
    video_requested = Signal()
    screen_requested = Signal()
    document_requested = Signal()
    lookup_requested = Signal()
    queue_requested = Signal()
    space_sentences_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QGridLayout(self)
        layout.setSpacing(Theme.DIALOG_SPACING)
        self.headings = [QLabel("Video content"), QLabel("Text content")]
        for column, heading in enumerate(self.headings):
            layout.addWidget(heading, 0, column)
        self.video_button = QPushButton("Watch a local video")
        self.screen_button = QPushButton("Watch in another application")
        self.document_button = QPushButton("Read a PDF or EPUB")
        self.lookup_button = QPushButton("Read outside the app")
        self.queue_button = QPushButton("Cards waiting for Anki")
        self.video_button.setToolTip("Open a video and its interactive subtitles")
        self.screen_button.setToolTip("Capture subtitles or paste text using Screen Miner")
        self.document_button.setToolTip("Open a document in the reader")
        self.lookup_button.setToolTip("Type unfamiliar words and optionally find context in a source")
        self.buttons = (
            self.video_button, self.screen_button, self.document_button, self.lookup_button,
        )
        for button, signal, row, column in (
            (self.video_button, self.video_requested, 1, 0),
            (self.screen_button, self.screen_requested, 2, 0),
            (self.document_button, self.document_requested, 1, 1),
            (self.lookup_button, self.lookup_requested, 2, 1),
        ):
            button.setMinimumHeight(Theme.COMMAND_BAR_HEIGHT)
            button.setMinimumWidth(Theme.LAUNCHER_BUTTON_WIDTH)
            button.clicked.connect(signal.emit)
            layout.addWidget(button, row, column)
        generate_heading = QLabel("Generate content")
        self.headings.append(generate_heading)
        layout.addWidget(generate_heading, 3, 0, 1, 2)
        self.space_sentences_button = QPushButton("(Text) Space out sentences")
        self.space_sentences_button.setToolTip(
            "Make a copy of a PDF or EPUB with space between sentences, to read dense text one sentence at a time")
        self.space_sentences_button.setMinimumHeight(Theme.COMMAND_BAR_HEIGHT)
        self.space_sentences_button.clicked.connect(self.space_sentences_requested.emit)
        layout.addWidget(self.space_sentences_button, 4, 0, 1, 2)
        self.buttons += (self.space_sentences_button,)
        self.queue_button.clicked.connect(self.queue_requested.emit)
        layout.addWidget(self.queue_button, 5, 0, 1, 2)
        self.refresh_theme()

    def set_queue_count(self, count: int):
        self.queue_button.setText(f"Cards waiting for Anki ({count})" if count else "Cards waiting for Anki")

    def refresh_theme(self):
        for heading in self.headings:
            heading.setStyleSheet(Theme.get_label_style("heading"))
        for button in self.buttons:
            button.setStyleSheet(Theme.get_button_style("primary"))
        self.queue_button.setStyleSheet(Theme.get_button_style("secondary"))
