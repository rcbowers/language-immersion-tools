"""The start page: setup for new users, the launcher, the checklist, recent files and the library."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QScrollArea, QVBoxLayout, QWidget

from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.content_browser_grid import ContentBrowserGrid
from immersion_app.gui.widgets.getting_started_panel import GettingStartedPanel
from immersion_app.gui.widgets.immersion_launcher import ImmersionLauncher
from immersion_app.gui.widgets.setup_panel import SetupPanel
from immersion_app.gui.widgets.touch_gestures import enable_touch_scrolling
from immersion_app.gui.widgets.welcome_recent_files import WelcomeRecentFilesList


class WelcomePage(QScrollArea):
    """Scrolls rather than squashes its sections when the window is short."""

    def __init__(self, user_data: dict, languages: list[tuple[str, str]], library, previews, parent=None):
        super().__init__(parent)
        enable_touch_scrolling(self)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(*Theme.WELCOME_MARGINS)
        center = Qt.AlignmentFlag.AlignHCenter

        self.setup_panel = SetupPanel(languages)
        self.setup_panel.hide()
        layout.addWidget(self.setup_panel, alignment=center)

        self.home = QWidget()
        home = QVBoxLayout(self.home)
        home.setContentsMargins(0, 0, 0, 0)
        home.setSpacing(Theme.DIALOG_SPACING)
        self.title_label = QLabel("How do you want to immerse?")
        self.hint_label = QLabel("Drop a book, video or subtitle file anywhere in this window to open it · Ctrl+O to choose one")
        self.launcher = ImmersionLauncher()
        self.getting_started_panel = GettingStartedPanel()
        self.recent_heading = QLabel("Recent")
        self.recent_files = WelcomeRecentFilesList(user_data)
        self.library_heading = QLabel("Library")
        self.library_grid = ContentBrowserGrid(library, previews)
        for label in (self.title_label, self.hint_label, self.recent_heading, self.library_heading):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        home.addWidget(self.title_label)
        home.addWidget(self.launcher, alignment=center)
        home.addWidget(self.hint_label)
        home.addWidget(self.getting_started_panel, alignment=center)
        home.addWidget(self.recent_heading)
        home.addWidget(self.recent_files)
        home.addWidget(self.library_heading)
        home.addWidget(self.library_grid, stretch=2)
        layout.addWidget(self.home, stretch=2)
        # Leftover height goes to the bottom, not between the sections.
        layout.addStretch(1)
        self.setWidget(page)

    def show_setup(self, visible: bool) -> None:
        self.setup_panel.setVisible(visible)
        self.home.setVisible(not visible)

    def refresh_recent(self) -> None:
        self.recent_files.refresh()
        has_more = self.recent_files.count > 0
        self.recent_heading.setVisible(has_more)
        self.recent_files.setVisible(has_more)

    def refresh_theme(self) -> None:
        self.setStyleSheet(f"QWidget {{ background-color: {Theme.BG}; }}{Theme.get_scrollbar_style()}")
        self.title_label.setStyleSheet(Theme.get_label_style("title"))
        self.hint_label.setStyleSheet(Theme.get_label_style("muted"))
        for heading in (self.recent_heading, self.library_heading):
            heading.setStyleSheet(Theme.get_label_style("section"))
        self.refresh_recent()
        for widget in (self.setup_panel, self.launcher, self.getting_started_panel, self.recent_files, self.library_grid):
            widget.refresh_theme()
