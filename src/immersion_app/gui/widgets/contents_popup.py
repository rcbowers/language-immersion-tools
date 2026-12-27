"""The contents list and the bookmarks of a book."""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget

from immersion_app.gui.theme import Theme

_PAGE = Qt.ItemDataRole.UserRole


class ContentsPopup(QFrame):
    page_requested = Signal(int)  # 0-based
    remove_bookmark_requested = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("ContentsPopup")
        self.setFixedSize(Theme.CONTENTS_POPUP_WIDTH, Theme.CONTENTS_POPUP_HEIGHT)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*[Theme.DIALOG_SPACING] * 4)
        tabs = QHBoxLayout()
        self.contents_button = QPushButton("Contents")
        self.bookmarks_button = QPushButton("Bookmarks")
        for button, shows_bookmarks in ((self.contents_button, False), (self.bookmarks_button, True)):
            button.clicked.connect(lambda _checked=False, shown=shows_bookmarks: self.show_tab(shown))
            tabs.addWidget(button)
        layout.addLayout(tabs)
        self.contents_list = QListWidget()
        self.contents_list.setAccessibleName("Contents")
        self.bookmark_list = QListWidget()
        self.bookmark_list.setAccessibleName("Bookmarks")
        for entries in (self.contents_list, self.bookmark_list):
            entries.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            entries.itemClicked.connect(self._open)  # emitted when the button is released
            entries.itemActivated.connect(self._open)
            layout.addWidget(entries, 1)
        self.empty_label = QLabel()
        self.empty_label.setWordWrap(True)
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.empty_label, 1)
        self.remove_button = QPushButton("Remove bookmark")
        self.remove_button.clicked.connect(self._remove)
        self.bookmark_list.currentRowChanged.connect(lambda row: self.remove_button.setEnabled(row >= 0))
        layout.addWidget(self.remove_button)
        self._shows_bookmarks = False
        self.refresh_theme()

    def set_contents(self, entries: list[tuple[int, str, int]], current_page: int) -> None:
        """``entries``: (level from 1, title, 0-based page)."""
        self.contents_list.clear()
        current = None
        for level, title, page in entries:
            item = QListWidgetItem("    " * (level - 1) + title)
            item.setToolTip(f"{title} · page {page + 1}")
            item.setData(_PAGE, page)
            self.contents_list.addItem(item)
            if page <= current_page:
                current = item
        if current is not None:
            self.contents_list.setCurrentItem(current)
            self.contents_list.scrollToItem(current, QListWidget.ScrollHint.PositionAtCenter)
        self.show_tab(self._shows_bookmarks)

    def set_bookmarks(self, entries: list[dict]) -> None:
        self.bookmark_list.clear()
        for entry in entries:
            item = QListWidgetItem(f"Page {entry['page'] + 1}\n{entry.get('text', '')}")
            item.setData(_PAGE, entry["page"])
            self.bookmark_list.addItem(item)
        self.remove_button.setEnabled(False)
        self.show_tab(self._shows_bookmarks)

    def show_tab(self, bookmarks: bool) -> None:
        self._shows_bookmarks = bookmarks
        shown = self.bookmark_list if bookmarks else self.contents_list
        for entries in (self.contents_list, self.bookmark_list):
            entries.setVisible(entries is shown and entries.count() > 0)
        self.empty_label.setVisible(shown.count() == 0)
        self.empty_label.setText("No bookmarks yet. Click ☆ below the page to add one." if bookmarks
                                 else "This file has no contents list.")
        self.remove_button.setVisible(bookmarks and shown.count() > 0)
        self._style_tabs()
        shown.setFocus()

    def show_above(self, button: QWidget) -> None:
        self.move(button.mapToGlobal(QPoint(0, -self.height() - Theme.POPUP_GAP)))
        self.show()

    def _open(self, item: QListWidgetItem) -> None:
        if self.isVisible():  # a double click both clicks and activates
            self.hide()
            self.page_requested.emit(item.data(_PAGE))

    def _remove(self) -> None:
        if (item := self.bookmark_list.currentItem()) is not None:
            self.remove_bookmark_requested.emit(item.data(_PAGE))

    def _style_tabs(self) -> None:
        self.contents_button.setStyleSheet(Theme.get_button_style("ghost" if self._shows_bookmarks else "secondary"))
        self.bookmarks_button.setStyleSheet(Theme.get_button_style("secondary" if self._shows_bookmarks else "ghost"))

    def refresh_theme(self) -> None:
        self.setStyleSheet(Theme.get_popup_style("ContentsPopup"))
        for entries in (self.contents_list, self.bookmark_list):
            entries.setStyleSheet(Theme.get_list_style() + Theme.get_scrollbar_style())
        self.empty_label.setStyleSheet(Theme.get_label_style("muted"))
        self.remove_button.setStyleSheet(Theme.get_button_style("ghost"))
        self._style_tabs()
