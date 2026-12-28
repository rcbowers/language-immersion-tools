"""The video mode's page: the picture, the subtitle line, and the transport bar."""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import QLabel, QSizePolicy, QVBoxLayout, QWidget

from immersion_app.gui.widgets.subtitle_widget import ClickableSubtitleLabel
from immersion_app.gui.widgets.transport_bar import TransportBar

OFFSET_SHOWN_MS = 5000
SUBTITLE_HEIGHT = 80
SUBTITLE_POINT_SIZE = 20.0
OFFSET_FONT_PX = 17


class VideoPage(QWidget):
    picture_pressed = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.video_widget = QVideoWidget(self)
        self.video_widget.setMinimumHeight(480)
        self.video_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.video_widget.installEventFilter(self)
        layout.addWidget(self.video_widget, stretch=1)

        self.subtitle_label = ClickableSubtitleLabel(self)
        self.subtitle_label.setFixedHeight(SUBTITLE_HEIGHT)
        self.subtitle_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout.addWidget(self.subtitle_label, stretch=0)

        self.offset_label = QLabel()
        self.offset_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.offset_label, stretch=0)
        self.offset_label.hide()
        self._offset_hide_timer = QTimer(self)
        self._offset_hide_timer.setSingleShot(True)
        self._offset_hide_timer.timeout.connect(self.offset_label.hide)

        self.transport_bar = TransportBar()
        layout.addWidget(self.transport_bar, stretch=0)
        self._style_offset(1.0)
        self._apply_styles()

    def _apply_styles(self):
        self.setStyleSheet("QWidget { background-color: black; }")
        self.subtitle_label.setStyleSheet("ClickableSubtitleLabel { background-color: transparent; }")

    def _style_offset(self, scale: float):
        self.offset_label.setStyleSheet(
            f"QLabel {{ color: rgba(255,255,255,160); font-size: {int(OFFSET_FONT_PX * scale)}px;"
            " background: transparent; padding: 2px 0; }"
        )

    def refresh_theme(self):
        self._apply_styles()
        self.transport_bar.refresh_theme()

    def show_offset(self, text: str):
        """Show the subtitle offset for a few seconds."""
        self.offset_label.setText(text)
        self.offset_label.show()
        self._offset_hide_timer.start(OFFSET_SHOWN_MS)

    def height_below_picture(self) -> int:
        """The subtitle and the controls."""
        return sum(part.height() for part in (self.subtitle_label, self.offset_label, self.transport_bar) if part.isVisible())

    def set_scale(self, scale: float):
        self.transport_bar.set_scale(scale)
        self.subtitle_label.set_preferred_point_size(SUBTITLE_POINT_SIZE * scale)
        self.subtitle_label.setFixedHeight(int(SUBTITLE_HEIGHT * scale))
        self._style_offset(scale)

    def eventFilter(self, obj, event):
        if obj is self.video_widget and event.type() == QEvent.Type.MouseButtonPress:
            self.picture_pressed.emit()
        return super().eventFilter(obj, event)
