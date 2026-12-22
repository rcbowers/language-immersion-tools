"""Inline translation overlay widget."""

from PySide6.QtCore import Qt, Signal, QRect
from PySide6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton

from immersion_app.gui.theme import Theme


class TranslationPopover(QWidget):
    """Compact inline overlay anchored above a selected word or phrase."""

    add_requested = Signal()
    edit_requested = Signal()
    closed = Signal()
    alternative_chosen = Signal(str)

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
        self.add_button.setFixedSize(26, 26)
        self.add_button.setStyleSheet(Theme.get_button_style("compact_accent"))
        self.add_button.clicked.connect(self.add_requested.emit)
        layout.addWidget(self.add_button)

        self.edit_button = QPushButton("Edit")
        self.edit_button.setFixedHeight(26)
        self.edit_button.clicked.connect(self.edit_requested.emit)
        layout.addWidget(self.edit_button)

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
                color: {Theme.ACCENT_DARK};
                background: transparent;
                font-family: {Theme.FONT_FAMILY}, {Theme.FONT_FALLBACK};
                font-size: 13px;
                font-weight: {Theme.FONT_WEIGHT_MEDIUM};
            }}
        """)
        self.add_button.setStyleSheet(Theme.get_button_style("compact_accent"))
        self.edit_button.setStyleSheet(Theme.get_button_style("secondary"))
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
    ):
        """Update the inline overlay text."""
        self.translation_label.setText(meaning)
        self.translation_label.setToolTip(word)
        self.set_alternatives(alternatives or [])
        self.layout().activate()
        self.adjustSize()

    def set_anchor_rect(self, rect: QRect):
        """Store the anchor rect for later repositioning."""
        self._anchor_rect = rect

    def reposition_from_stored_anchor(self):
        """Reposition using stored anchor rect (for window resize)."""
        if hasattr(self, '_anchor_rect') and not self._anchor_rect.isNull():
            self.position_near_word(self._anchor_rect)

    def position_near_word(self, word_rect_global: QRect):
        """Place the overlay above the given anchor rect in global screen coordinates."""
        overlay_size = self.sizeHint()
        gap = 10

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
