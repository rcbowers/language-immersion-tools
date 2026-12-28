"""The reading mode's page: find bar, the document in its scroll area, and the bar below."""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.find_bar import FindBar
from immersion_app.gui.widgets.pdf_clickable_label import ClickablePdfLabel
from immersion_app.gui.widgets.pdf_status_bar import PDFStatusBar
from immersion_app.gui.widgets.touch_gestures import TouchGestures, TouchScroller


class PdfPage(QWidget):
    margin_pressed = Signal()  # a click on the blank space around the page
    scrolled = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        expanding = QSizePolicy.Policy.Expanding

        self.label = ClickablePdfLabel()
        self.label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.label.setSizePolicy(expanding, expanding)
        self.label.setMinimumSize(400, 400)  # Prevent collapse

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(False)
        self.scroll_area.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.scroll_area.setSizePolicy(expanding, expanding)
        self.scroll_area.setFocusPolicy(Qt.FocusPolicy.WheelFocus)
        self.scroll_area.setWidget(self.label)
        for scroll_bar in (self.scroll_area.verticalScrollBar(), self.scroll_area.horizontalScrollBar()):
            scroll_bar.valueChanged.connect(lambda _value: self.scrolled.emit())

        # Finger input on the page and the blank margins around it.
        scroller = TouchScroller(self.scroll_area)
        self.page_touch = TouchGestures(self.label, stop_motion=scroller.stop)
        self.margin_touch = TouchGestures(self.scroll_area.viewport(), stop_motion=scroller.stop)
        for gestures in (self.page_touch, self.margin_touch):
            scroller.attach(gestures)

        self.find_bar = FindBar()
        self.reading_column = QWidget()
        self.reading_column.setSizePolicy(expanding, expanding)
        column_layout = QVBoxLayout(self.reading_column)
        column_layout.setContentsMargins(8, 4, 8, 4)
        column_layout.setSpacing(0)
        column_layout.addWidget(self.find_bar)
        column_layout.addWidget(self.scroll_area, stretch=1)

        main_layout = QHBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        main_layout.addWidget(self.reading_column, stretch=1)
        self.status_bar = PDFStatusBar()
        page_layout = QVBoxLayout(self)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.setSpacing(0)
        page_layout.addLayout(main_layout, stretch=1)
        page_layout.addWidget(self.status_bar)

        self._apply_styles()
        self.reading_column.installEventFilter(self)
        self.scroll_area.viewport().installEventFilter(self)

    def _apply_styles(self):
        self.setStyleSheet(f"QWidget {{ background-color: {Theme.BG}; }}")
        self.scroll_area.setStyleSheet(f"""
            QScrollArea {{
                border: none;
                background-color: {Theme.BG};
            }}
            {Theme.get_scrollbar_style()}
        """)

    def refresh_theme(self):
        self._apply_styles()
        self.status_bar.refresh_theme()
        self.find_bar.refresh_theme()

    def scroll_to_top(self):
        self.scroll_area.verticalScrollBar().setValue(0)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.MouseButtonPress and self._is_blank(obj, event.position().toPoint()):
            self.margin_pressed.emit()
        return super().eventFilter(obj, event)

    def _is_blank(self, obj, position) -> bool:
        """True for the margins around the page (presses on the page propagate here too)."""
        if obj is self.scroll_area.viewport():
            return not self.label.geometry().contains(position)
        if obj is self.reading_column:
            # A hidden widget keeps a stale geometry, so only a shown find bar counts.
            on_find_bar = not self.find_bar.isHidden() and self.find_bar.geometry().contains(position)
            return not (on_find_bar or self.scroll_area.geometry().contains(position))
        return False
