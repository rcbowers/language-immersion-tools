"""
Command bar widget for the top of the application.

Provides recent files access, document title, stats, and settings access.
"""

from PySide6.QtCore import QEvent, QPoint, QSize, Qt, Signal
from PySide6.QtGui import QIntValidator
from PySide6.QtWidgets import (
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QPushButton,
    QLabel,
    QLineEdit,
    QSizePolicy,
)

from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.elided_label import ElidedLabel
from immersion_app.gui.widgets.language_button import LanguageButton
from immersion_app.gui.widgets.mode_switch_button import ModeSwitchButton
from immersion_app.gui.widgets.shortcut_tip import set_tip
from immersion_app.gui.widgets.tools_button import ToolsButton


class TitleWidget(QWidget):
    """Document title and subtitle display."""

    def __init__(self, parent=None):
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        # Title
        self.title_label = ElidedLabel("No document loaded")

        # Subtitle
        self.subtitle_label = ElidedLabel("")
        self.refresh_theme()

        layout.addWidget(self.title_label)
        layout.addWidget(self.subtitle_label)

    def set_title(self, title: str, subtitle: str = ""):
        """Update the title and optional subtitle."""
        self.title_label.setText(title)
        self.subtitle_label.setText(subtitle)
        self.subtitle_label.setVisible(bool(subtitle))

    def refresh_theme(self):
        self.title_label.setStyleSheet(f"""
            QLabel {{
                color: {Theme.TEXT};
                font-family: {Theme.FONT_FAMILY}, {Theme.FONT_FALLBACK};
                font-size: 12.5px;
                font-weight: {Theme.FONT_WEIGHT_SEMIBOLD};
            }}
        """)
        self.subtitle_label.setStyleSheet(f"""
            QLabel {{
                color: {Theme.TEXT_MUTED};
                font-family: {Theme.FONT_FAMILY}, {Theme.FONT_FALLBACK};
                font-size: 11px;
                font-weight: {Theme.FONT_WEIGHT_REGULAR};
            }}
        """)


class StatsChip(QLabel):
    """Stats display chip showing today/total counts."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.update_stats(0, 0)
        self.refresh_theme()

    def refresh_theme(self):
        """Apply chip styling."""
        self.setStyleSheet(f"""
            QLabel {{
                background-color: {Theme.ACCENT_SOFT};
                color: {Theme.TEXT};
                border-radius: 6px;
                padding: 4px 10px;
                font-family: {Theme.FONT_FAMILY}, {Theme.FONT_FALLBACK};
                font-size: 11px;
                font-weight: {Theme.FONT_WEIGHT_MEDIUM};
            }}
        """)

    def update_stats(self, today_count: int, total_count: int):
        """Update the stats display."""
        self.setText(f"✨ {today_count} today · {total_count} total")


class CommandBar(QWidget):
    """
    Top command bar with recent files, title, stats, and settings.

    In a narrow window the title is cut, and the translator's name and the card counts give way, so the bar never
    makes the window wider than the screen.
    """

    open_requested = Signal()
    close_requested = Signal()
    analytics_requested = Signal()
    settings_requested = Signal()
    help_requested = Signal()
    previous_page_requested = Signal()
    next_page_requested = Signal()
    page_jump_requested = Signal(int)  # 1-based page number
    mode_requested = Signal(object)  # WorkspaceMode
    recent_file_selected = Signal(str, str)  # (file_path, file_type)
    task_clicked = Signal()

    def __init__(self, user_data: dict, parent=None):
        super().__init__(parent)

        self.user_data = user_data
        self._total_pages = 0
        self._translation_wanted = True
        self.setFixedHeight(Theme.COMMAND_BAR_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 4, 16, 4)
        layout.setSpacing(12)
        layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        # Left: mode switcher (always visible)
        self.mode_button = ModeSwitchButton()
        self.mode_button.setFixedHeight(28)
        self.mode_button.mode_requested.connect(self.mode_requested)
        layout.addWidget(self.mode_button)

        self.language_button = LanguageButton()
        self.language_button.setFixedHeight(28)
        layout.addWidget(self.language_button)

        # Recent files button
        self.recent_button = QPushButton("Recent ▾")
        self.recent_button.setToolTip("Recently opened files")
        self.recent_button.setStyleSheet(Theme.get_button_style("secondary"))
        self.recent_button.setFixedHeight(28)
        self.recent_button.clicked.connect(self._show_recent_files_menu)
        layout.addWidget(self.recent_button)

        # Open button (always visible)
        self.open_button = QPushButton("Open...")
        set_tip(self.open_button, "Open a PDF, EPUB or video ({open})")
        self.open_button.setFixedHeight(28)
        self.open_button.setStyleSheet(Theme.get_button_style("secondary"))
        self.open_button.clicked.connect(self.open_requested.emit)
        layout.addWidget(self.open_button)

        self.tools_button = ToolsButton()
        self.tools_button.setFixedHeight(28)
        layout.addWidget(self.tools_button)

        layout.addSpacing(8)

        # Title and subtitle
        self.title_widget = TitleWidget()
        layout.addWidget(self.title_widget)

        # Close button (hidden until a file is loaded)
        self.close_button = QPushButton("×")
        set_tip(self.close_button, "Close this and return to the start page")
        self.close_button.setFixedSize(24, 24)
        self.close_button.setStyleSheet(Theme.get_button_style("ghost"))
        self.close_button.setVisible(False)
        self.close_button.clicked.connect(self.close_requested.emit)
        layout.addWidget(self.close_button)

        # Spacer
        layout.addStretch()

        # What is running in the background, to come back to it
        self.task_button = QPushButton("")
        self.task_button.setFixedHeight(28)
        self.task_button.clicked.connect(lambda: self.task_clicked.emit())
        self.task_button.setVisible(False)
        layout.addWidget(self.task_button)

        # Page navigation: [<] [current] [>]
        self.page_prev_button = QPushButton("<")
        set_tip(self.page_prev_button, "Previous page ({previous-page})")
        self.page_prev_button.setFixedSize(28, 28)
        self.page_prev_button.setStyleSheet(Theme.get_button_style("ghost"))
        self.page_prev_button.clicked.connect(self.previous_page_requested.emit)
        self.page_prev_button.setVisible(False)

        self.page_current_input = QLineEdit()
        self.page_current_input.setToolTip("Type a page number and press Enter")
        self.page_current_input.setAccessibleName("Page number")
        self.page_current_input.setFixedWidth(44)
        self.page_current_input.setFixedHeight(28)
        self.page_current_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.page_current_input.setStyleSheet(f"""
            QLineEdit {{
                background-color: {Theme.SURFACE_ALT};
                color: {Theme.TEXT};
                border: 1px solid {Theme.BORDER};
                border-radius: 5px;
                padding: 3px 6px;
                font-family: {Theme.FONT_MONO};
                font-size: 12px;
            }}
            QLineEdit:focus {{
                border: 1px solid {Theme.ACCENT_BORDER};
                background-color: {Theme.SURFACE};
            }}
        """)
        self.page_current_input.returnPressed.connect(self._on_page_input_committed)
        self.page_current_input.setVisible(False)

        self.page_next_button = QPushButton(">")
        set_tip(self.page_next_button, "Next page ({next-page})")
        self.page_next_button.setFixedSize(28, 28)
        self.page_next_button.setStyleSheet(Theme.get_button_style("ghost"))
        self.page_next_button.clicked.connect(self.next_page_requested.emit)
        self.page_next_button.setVisible(False)

        self.page_total_label = QLabel("")
        self.page_total_label.setVisible(False)

        layout.addWidget(self.page_prev_button)
        layout.addWidget(self.page_current_input)
        layout.addWidget(self.page_total_label)
        layout.addWidget(self.page_next_button)
        layout.addSpacing(8)

        self.translation_label = QLabel("Translation: Automatic")
        self.translation_label.setToolTip("Choose how to translate in Settings")
        layout.addWidget(self.translation_label)

        # Stats chip
        self.stats_chip = StatsChip()
        layout.addWidget(self.stats_chip)

        self.analytics_button = QPushButton("Activity")
        self.analytics_button.setToolTip("Study time and vocabulary statistics")
        self.analytics_button.setFixedHeight(28)
        self.analytics_button.setStyleSheet(Theme.get_button_style("secondary"))
        self.analytics_button.clicked.connect(self.analytics_requested.emit)
        layout.addWidget(self.analytics_button)

        # Settings button (text label: the gear glyph rendered as a faint emoji on Windows)
        self.settings_button = QPushButton("Settings")
        self.settings_button.setFixedHeight(28)
        set_tip(self.settings_button, "Settings ({settings})")
        self.settings_button.setStyleSheet(Theme.get_button_style("secondary"))
        self.settings_button.clicked.connect(self.settings_requested.emit)
        layout.addWidget(self.settings_button)

        self.help_button = QPushButton("?")
        self.help_button.setFixedSize(28, 28)
        set_tip(self.help_button, "Help: shortcuts and gestures ({help})")
        self.help_button.clicked.connect(lambda: self.help_requested.emit())
        layout.addWidget(self.help_button)
        self.refresh_theme()

    # ---- fitting a narrow window ---------------------------------------
    def _extras(self) -> tuple[tuple[QWidget, bool], ...]:
        """What gives way, the most useful first: (widget, whether it is wanted now)."""
        return (self.stats_chip, True), (self.translation_label, self._translation_wanted)

    def _room_for(self, widget: QWidget) -> int:
        return widget.minimumSizeHint().width() + self.layout().spacing()

    def _smallest_width(self) -> int:
        shown = sum(self._room_for(widget) for widget, _wanted in self._extras() if not widget.isHidden())
        return self.layout().minimumSize().width() - shown

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(self._smallest_width(), super().minimumSizeHint().height())

    def _fit(self) -> None:
        room = self.width() - self._smallest_width()
        for widget, wanted in self._extras():
            needed = self._room_for(widget)
            fits = wanted and needed <= room
            if fits:
                room -= needed
            if fits == widget.isHidden():
                widget.setVisible(fits)

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._fit()

    def event(self, event):
        handled = super().event(event)
        if event.type() == QEvent.Type.LayoutRequest:  # a text or a button changed
            self._fit()
        return handled

    def refresh_theme(self):
        """Reapply command bar styles for the active theme."""
        Theme.apply_command_bar_style(self)
        self.title_widget.refresh_theme()
        self.stats_chip.refresh_theme()
        self.mode_button.refresh_theme()
        self.tools_button.refresh_theme()
        self.language_button.refresh_theme()
        self.translation_label.setStyleSheet(Theme.get_label_style("caption"))
        self.task_button.setStyleSheet(Theme.get_button_style("secondary"))
        self.recent_button.setStyleSheet(Theme.get_button_style("secondary"))
        self.open_button.setStyleSheet(Theme.get_button_style("secondary"))
        self.analytics_button.setStyleSheet(Theme.get_button_style("secondary"))
        self.close_button.setStyleSheet(Theme.get_button_style("ghost"))
        self.help_button.setStyleSheet(Theme.get_button_style("secondary") + "QPushButton { padding: 0; }")
        self.page_prev_button.setStyleSheet(Theme.get_button_style("ghost"))
        self.page_current_input.setStyleSheet(f"""
            QLineEdit {{
                background-color: {Theme.SURFACE_ALT};
                color: {Theme.TEXT};
                border: 1px solid {Theme.BORDER};
                border-radius: 5px;
                padding: 3px 6px;
                font-family: {Theme.FONT_MONO};
                font-size: 12px;
            }}
            QLineEdit:focus {{
                border: 1px solid {Theme.ACCENT_BORDER};
                background-color: {Theme.SURFACE};
            }}
        """)
        self.page_next_button.setStyleSheet(Theme.get_button_style("ghost"))
        self.page_total_label.setStyleSheet(Theme.get_label_style("muted"))
        self.settings_button.setStyleSheet(Theme.get_button_style("secondary"))

    def set_title(self, title: str, subtitle: str = ""):
        """Update the document title."""
        self.title_widget.set_title(title, subtitle)

    def set_translation_backend(self, label: str):
        self.translation_label.setText(f"Translation: {label}")

    def set_task(self, text: str):
        """Name the work going on in the background; empty hides the button."""
        self.task_button.setText(text)
        self.task_button.setVisible(bool(text))

    def set_stats(self, today_count: int, total_count: int):
        """Update the stats chip."""
        self.stats_chip.update_stats(today_count, total_count)

    def set_file_loaded(self, loaded: bool):
        """Show or hide the close button based on whether a file is loaded."""
        self.close_button.setVisible(loaded)

    def set_current_mode(self, mode):
        """Mark the active mode in the mode menu."""
        self.mode_button.set_current_mode(mode)

    def set_welcome_mode(self, welcome: bool):
        """On the welcome screen the page itself offers Open and Recent, so hide the duplicates."""
        self.recent_button.setVisible(not welcome)
        self.open_button.setVisible(not welcome)
        self.title_widget.setVisible(not welcome)

    def set_page_info(self, current: int, total: int):
        """Show/update PDF page controls. Pass total=0 to hide."""
        visible = total > 0
        self._translation_wanted = not visible
        self._fit()
        self.page_prev_button.setVisible(visible)
        self.page_current_input.setVisible(visible)
        self.page_total_label.setVisible(visible)
        self.page_next_button.setVisible(visible)
        self._total_pages = total
        if visible:
            self.page_current_input.setValidator(QIntValidator(1, total, self))
            self.page_current_input.setText(str(current))
            self.page_total_label.setText(f"/ {total}")
            self.page_prev_button.setEnabled(current > 1)
            self.page_next_button.setEnabled(current < total)
        else:
            self.page_current_input.clear()

    def _on_page_input_committed(self):
        text = self.page_current_input.text().strip()
        if not text.isdigit() or self._total_pages <= 0:
            return
        page = max(1, min(int(text), self._total_pages))
        self.page_current_input.setText(str(page))
        self.page_current_input.clearFocus()
        self.page_jump_requested.emit(page)

    def _show_recent_files_menu(self):
        """Show recent files dropdown menu."""
        from .recent_files_menu import RecentFilesMenu

        menu = RecentFilesMenu(self.user_data, parent=self)
        menu.file_selected.connect(self.recent_file_selected.emit)
        menu.browse_requested.connect(self._trigger_open_dialog)

        # Position menu below the Recent button
        button_geometry = self.recent_button.geometry()
        menu_pos = self.recent_button.mapToGlobal(
            QPoint(0, button_geometry.height())
        )
        menu.exec(menu_pos)

    def _trigger_open_dialog(self):
        """Emit signal to trigger file browser dialog."""
        self.open_requested.emit()
