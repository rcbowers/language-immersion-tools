"""Inline translation overlay widget."""

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton

from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.shortcut_tip import set_tip


class TranslationPopover(QWidget):
    """Compact overlay beside the page (reading) or above the selected word (video)."""

    GAP = 10  # space between the overlay and the word or page

    add_requested = Signal()
    edit_requested = Signal()
    closed = Signal()
    alternative_chosen = Signal(str)
    retry_requested = Signal()
    known_clicked = Signal()

    def __init__(self, parent=None):
        # Make this a frameless tool window that floats above native widgets
        super().__init__(parent, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)

        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)

        # Don't steal focus from the main window
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.hide()
        self._build_ui()

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 8, 10, 8)
        outer.setSpacing(6)
        layout = QHBoxLayout()
        layout.setSpacing(8)
        outer.addLayout(layout)

        self.translation_label = QLabel("")
        self.translation_label.setWordWrap(True)
        self.translation_label.setMaximumWidth(300)
        layout.addWidget(self.translation_label)

        self.add_button = QPushButton("+")
        set_tip(self.add_button, "Add the card to Anki ({add-card})\nKeep it for later: {queue-card}")
        self.add_button.setFixedSize(26, 26)
        self.add_button.setStyleSheet(Theme.get_button_style("compact_accent"))
        self.add_button.clicked.connect(self.add_requested.emit)
        layout.addWidget(self.add_button)

        self.edit_button = QPushButton("Edit")
        set_tip(self.edit_button, "Change the translation or sentence before adding ({edit-card})")
        self.edit_button.setFixedHeight(26)
        self.edit_button.clicked.connect(self.edit_requested.emit)
        layout.addWidget(self.edit_button)

        self.known_button = QPushButton("Known")
        set_tip(self.known_button, "I know this word ({mark-known})\nClick again to remove the mark")
        self.known_button.setFixedHeight(26)
        self.known_button.clicked.connect(lambda: self.known_clicked.emit())
        self.known_button.hide()
        layout.addWidget(self.known_button)

        self.retry_button = QPushButton("Retry")
        self.retry_button.setToolTip("Try to translate this again")
        self.retry_button.setFixedHeight(26)
        self.retry_button.clicked.connect(self.retry_requested.emit)
        self.retry_button.hide()
        layout.addWidget(self.retry_button)

        self._failed = False
        self.alternative_buttons: list[QPushButton] = []
        self.alternatives_layout = QVBoxLayout()
        self.alternatives_layout.setSpacing(4)
        outer.addLayout(self.alternatives_layout)
        self.refresh_theme()

    def set_alternatives(self, alternatives: list[str]):
        """Show one button per alternative translation (none hides the section)."""
        if alternatives == [button.property("translation") for button in self.alternative_buttons]:
            return
        for button in self.alternative_buttons:
            self.alternatives_layout.removeWidget(button)
            button.hide()
            button.deleteLater()
        self.alternative_buttons = []
        for text in alternatives:
            button = QPushButton(text.replace("&", "&&"))  # a lone & would become a mnemonic
            button.setProperty("translation", text)
            button.setStyleSheet(Theme.get_button_style("secondary"))
            button.clicked.connect(lambda _checked=False, value=text: self.alternative_chosen.emit(value))
            self.alternatives_layout.addWidget(button)
            self.alternative_buttons.append(button)

    def refresh_theme(self):
        self.setStyleSheet(f"""
            TranslationPopover {{
                background-color: {Theme.SURFACE};
                border: 1px solid {Theme.BORDER_STRONG};
                border-radius: 10px;
            }}
        """)
        self.translation_label.setStyleSheet(f"""
            QLabel {{
                color: {Theme.DANGER if self._failed else Theme.ACCENT_DARK};
                background: transparent;
                font-family: {Theme.FONT_FAMILY}, {Theme.FONT_FALLBACK};
                font-size: 13px;
                font-weight: {Theme.FONT_WEIGHT_MEDIUM};
            }}
        """)
        self.add_button.setStyleSheet(Theme.get_button_style("compact_accent"))
        self.edit_button.setStyleSheet(Theme.get_button_style("secondary"))
        self.retry_button.setStyleSheet(Theme.get_button_style("secondary"))
        self.known_button.setStyleSheet(Theme.get_button_style("secondary"))
        for button in getattr(self, "alternative_buttons", []):
            button.setStyleSheet(Theme.get_button_style("secondary"))

    def set_content(
        self,
        word: str,
        meaning: str,
        sentence: str = "",
        sentence_translation: str = "",
        metadata: str = "",
        alternatives: list[str] | None = None,
        pending: bool = False,
    ):
        """Update the inline overlay text. ``pending``: the translation has not arrived yet."""
        self._show_state(meaning, word, failed=False, alternatives=alternatives)
        self.add_button.setEnabled(not pending)
        self.edit_button.setEnabled(not pending)

    def set_mark(self, mark: str | None) -> None:
        """How the word is marked: a state, "" for not at all, None when it can't be marked (a phrase)."""
        self.known_button.setVisible(mark is not None)
        self.known_button.setText({"known": "Known ✓", "learning": "Learning ✓", "ignored": "Ignored ✓"}.get(mark, "Known"))
        self.layout().activate()
        self.adjustSize()

    def set_error(self, reason: str, details: str = ""):
        """Say why there is no translation and offer to try again."""
        self._show_state(reason, details, failed=True)
        self.edit_button.setEnabled(True)

    def _show_state(self, text: str, tooltip: str, *, failed: bool, alternatives: list[str] | None = None):
        if failed != self._failed:
            self._failed = failed
            self.refresh_theme()
        self.translation_label.setText(text)
        self.translation_label.setToolTip(tooltip)
        self.add_button.setVisible(not failed)
        self.retry_button.setVisible(failed)
        self.set_alternatives(alternatives or [])
        self.layout().activate()
        self.adjustSize()

    def position_beside_page(self, word_rect: QRect, page_rect: QRect, bounds: QRect):
        """Place the overlay in the margin on the word's side of the page, level with the word.

        All rects are global. With too little margin it sits at the edge of ``bounds``, over the
        page; if it would hide the word there, the other side and then above/below are used.
        """
        size = self.sizeHint()
        page = page_rect.intersected(bounds)
        last_x = bounds.x() + bounds.width() - size.width()
        left_x = max(bounds.x(), page.x() - self.GAP - size.width())
        right_x = min(last_x, page.x() + page.width() + self.GAP)
        center = word_rect.center()
        left_is_closer = center.x() - page.left() <= page.right() - center.x()
        last_y = bounds.y() + bounds.height() - size.height()
        y = max(bounds.y(), min(center.y() - size.height() // 2, last_y))
        for x in (left_x, right_x) if left_is_closer else (right_x, left_x):
            rect = QRect(QPoint(x, y), size)
            if not rect.intersects(word_rect):
                self.setGeometry(rect)
                return
        self.position_near_word(word_rect)

    def position_near_word(self, word_rect_global: QRect):
        """Place the overlay above the given anchor rect in global screen coordinates."""
        overlay_size = self.sizeHint()
        gap = self.GAP

        # Try to position above the word
        x = word_rect_global.left()
        y = word_rect_global.top() - overlay_size.height() - gap

        # Get screen geometry for bounds checking
        from PySide6.QtWidgets import QApplication
        screen = QApplication.screenAt(word_rect_global.center())
        if screen:
            screen_rect = screen.availableGeometry()

            # Clamp x to screen bounds
            max_x = screen_rect.right() - overlay_size.width()
            x = max(screen_rect.left(), min(x, max_x))

            # If no room above, position below
            if y < screen_rect.top():
                y = word_rect_global.bottom() + gap

            # Ensure y is within screen bounds
            y = max(screen_rect.top(), min(y, screen_rect.bottom() - overlay_size.height()))

        self.setGeometry(x, y, overlay_size.width(), overlay_size.height())

    def show_animated(self):
        """Show the overlay."""
        self.show()
        self.raise_()

    def close(self):
        was_visible = self.isVisible()
        super().close()
        if was_visible:
            self.closed.emit()
