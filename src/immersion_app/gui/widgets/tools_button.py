"""Dropdown button for things that don't belong to one mode."""

from PySide6.QtCore import QPoint, Signal
from PySide6.QtWidgets import QMenu, QPushButton

from immersion_app.gui.theme import Theme


class ToolsButton(QPushButton):
    space_sentences_requested = Signal()
    words_requested = Signal()
    log_requested = Signal()
    queue_requested = Signal()
    theme_toggle_requested = Signal()
    report_requested = Signal()
    update_requested = Signal()

    def __init__(self, parent=None):
        super().__init__("Tools ▾", parent)
        self.menu_widget = QMenu(self)
        self.menu_widget.setToolTipsVisible(True)
        self.words_action = self.menu_widget.addAction("Words in a book or show…")
        self.words_action.setToolTip("How many of its words you know, and which ones are new")
        self.words_action.triggered.connect(lambda _checked=False: self.words_requested.emit())
        self.space_action = self.menu_widget.addAction("Space out sentences…")
        self.space_action.setToolTip(
            "Make a copy of a PDF or EPUB with space between the sentences, to read dense text one sentence at a time")
        self.space_action.triggered.connect(lambda _checked=False: self.space_sentences_requested.emit())
        self.log_action = self.menu_widget.addAction("Log immersion…")
        self.log_action.setToolTip("Write what you read, watched and learned into a note, such as one in Obsidian")
        self.log_action.triggered.connect(lambda _checked=False: self.log_requested.emit())
        self.queue_action = self.menu_widget.addAction("")
        self.queue_action.triggered.connect(lambda _checked=False: self.queue_requested.emit())
        self.set_queue_count(0)
        self.menu_widget.addSeparator()
        self.theme_action = self.menu_widget.addAction("Switch between light and dark")
        self.theme_action.triggered.connect(lambda _checked=False: self.theme_toggle_requested.emit())
        self.menu_widget.addSeparator()
        self.report_action = self.menu_widget.addAction("Report a problem…")
        self.report_action.triggered.connect(lambda _checked=False: self.report_requested.emit())
        self.update_action = self.menu_widget.addAction("")
        self.update_action.triggered.connect(lambda _checked=False: self.update_requested.emit())
        self.update_action.setVisible(False)
        self.clicked.connect(lambda: self.menu_widget.popup(self.mapToGlobal(QPoint(0, self.height()))))
        self.refresh_theme()

    def set_queue_count(self, count: int) -> None:
        self.queue_action.setText(f"Cards waiting for Anki ({count})…" if count else "Cards waiting for Anki…")

    def set_update(self, version: str) -> None:
        self.update_action.setText(f"Get version {version}…")
        self.update_action.setVisible(True)

    def refresh_theme(self) -> None:
        self.setStyleSheet(Theme.get_button_style("secondary"))
        self.menu_widget.setStyleSheet(Theme.get_menu_style())
