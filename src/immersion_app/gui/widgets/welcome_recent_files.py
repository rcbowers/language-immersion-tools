"""Welcome screen recent files list widget."""

from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QScrollArea
from PySide6.QtCore import Signal, Qt
from PySide6.QtGui import QCursor

from ...core.recent_files import describe_recent_file, get_recent_files
from ..theme import Theme
from .touch_gestures import enable_touch_scrolling, is_click


class WelcomeRecentFileItem(QWidget):
    """Single recent file row for welcome screen."""
    clicked = Signal(str, str)  # (file_path, file_type)

    def __init__(self, file_data: dict):
        super().__init__()
        self._press_pos = None
        self.file_data = file_data
        self.file_path = file_data.get("path", "")
        self.file_type = file_data.get("type", "")
        self._setup_ui()

    def _setup_ui(self):
        """Set up the item UI."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(6)

        # Icon + Filename row
        icon = "🎬" if self.file_type == "video" else ("📖" if self.file_type == "epub" else "📄")
        filename = self.file_data.get("name", "Unknown")

        self.filename_label = QLabel(f"{icon}  {filename}")
        self.filename_label.setWordWrap(False)
        self.filename_label.setTextFormat(Qt.PlainText)

        self.metadata_label = QLabel(describe_recent_file(self.file_data)[1])

        layout.addWidget(self.filename_label)
        layout.addWidget(self.metadata_label)

        self.setFixedHeight(64)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName(f"Open {self.file_data.get('name', '')}")

        # Set base style
        self.refresh_theme()

    def activate(self):
        """Enter or Space on the focused item."""
        self.clicked.emit(self.file_path, self.file_type)

    def mousePressEvent(self, event):
        """Remember the press; the item opens on release so a finger can scroll the list."""
        self._press_pos = event.position() if event.button() == Qt.LeftButton else None

    def mouseReleaseEvent(self, event):
        press_pos, self._press_pos = self._press_pos, None
        if is_click(self, press_pos, event):
            self.clicked.emit(self.file_path, self.file_type)

    def refresh_theme(self):
        self.filename_label.setStyleSheet(f"""
            QLabel {{
                color: {Theme.TEXT};
                font-family: {Theme.FONT_FAMILY}, {Theme.FONT_FALLBACK};
                font-size: 15px;
                font-weight: {Theme.FONT_WEIGHT_SEMIBOLD};
            }}
        """)
        self.metadata_label.setStyleSheet(f"""
            QLabel {{
                color: {Theme.TEXT_MUTED};
                font-family: {Theme.FONT_FAMILY}, {Theme.FONT_FALLBACK};
                font-size: 12px;
            }}
        """)
        self.setStyleSheet(f"""
            WelcomeRecentFileItem {{
                background-color: {Theme.SURFACE};
                border: 1px solid {Theme.BORDER};
                border-radius: 8px;
            }}
            WelcomeRecentFileItem:hover {{
                background-color: {Theme.SURFACE_ALT};
                border-color: {Theme.ACCENT};
            }}
        """)


class WelcomeRecentFilesList(QWidget):
    """The files opened before the last one."""
    file_selected = Signal(str, str)  # (file_path, file_type)

    def __init__(self, user_data: dict):
        super().__init__()
        self.user_data = user_data
        self.count = 0
        self._setup_ui()

    def _setup_ui(self):
        """Set up the list UI."""
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Create scroll area for list
        self.scroll_area = QScrollArea()
        enable_touch_scrolling(self.scroll_area)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.scroll_area.setMinimumHeight(150)
        self.scroll_area.setMaximumHeight(350)

        # Container for list items
        self.list_container = QWidget()
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(8)

        self.scroll_area.setWidget(self.list_container)
        main_layout.addWidget(self.scroll_area)

        # Populate list
        self.refresh()
        self.refresh_theme()

    def refresh(self):
        """Refresh the list of recent files."""
        # Clear existing items
        while self.list_layout.count():
            child = self.list_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        # The first one is the launcher's Continue button.
        files = get_recent_files(self.user_data, validate_exists=True)[1:]
        self.count = len(files)
        for file_data in files:
            item = WelcomeRecentFileItem(file_data)
            item.clicked.connect(self.file_selected.emit)
            self.list_layout.addWidget(item)
        self.list_layout.addStretch()

    def refresh_theme(self):
        self.scroll_area.setStyleSheet(f"""
            QScrollArea {{
                background-color: transparent;
                border: none;
            }}
            {Theme.get_scrollbar_style()}
        """)
        for index in range(self.list_layout.count()):
            widget = self.list_layout.itemAt(index).widget()
            if widget and hasattr(widget, "refresh_theme"):
                widget.refresh_theme()
