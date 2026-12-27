"""Floating one-line status message at the bottom of the window."""

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from immersion_app.gui.theme import Theme


class StatusMessage(QWidget):
    """Shows what it is told to. A tool window, because a video would cover a child widget."""

    def __init__(self, parent=None):
        super().__init__(
            parent,
            Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(*Theme.STATUS_MESSAGE_PADDING)
        self.label = QLabel("")
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setWordWrap(True)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.label)
        self._level = "info"
        self.refresh_theme()
        self.hide()

    def show_message(self, message: str, level: str, window_rect: QRect, bottom_margin: int) -> None:
        """Show ``message`` centred near the bottom of ``window_rect`` (global coordinates)."""
        self._level = level
        self.label.setText(message)
        self.refresh_theme()
        self.place(window_rect, bottom_margin)
        self.show()
        self.raise_()

    def place(self, window_rect: QRect, bottom_margin: int) -> None:
        horizontal_padding = Theme.STATUS_MESSAGE_PADDING[0] + Theme.STATUS_MESSAGE_PADDING[2]
        available = min(Theme.STATUS_MESSAGE_MAX_WIDTH, window_rect.width() - 2 * Theme.DIALOG_MARGIN)
        one_line = self.label.fontMetrics().horizontalAdvance(self.label.text()) + horizontal_padding + 8
        width = max(1, min(available, one_line))
        height = self.layout().heightForWidth(width)
        x = window_rect.x() + (window_rect.width() - width) // 2
        y = window_rect.y() + window_rect.height() - bottom_margin - height
        self.setGeometry(QRect(QPoint(x, y), self.size().scaled(width, height, Qt.AspectRatioMode.IgnoreAspectRatio)))

    def refresh_theme(self) -> None:
        colour = {"warning": Theme.WARNING, "error": Theme.DANGER}.get(self._level, Theme.TEXT)
        border = Theme.BORDER_STRONG if self._level == "info" else colour
        self.setStyleSheet(f"""
            StatusMessage {{
                background-color: {Theme.SURFACE};
                border: 1px solid {border};
            }}
            StatusMessage QLabel {{
                color: {colour};
                background: transparent;
                font-family: {Theme.FONT_FAMILY}, {Theme.FONT_FALLBACK};
                font-size: 13px;
                font-weight: {Theme.FONT_WEIGHT_MEDIUM};
            }}
        """)
        self.label.ensurePolished()
