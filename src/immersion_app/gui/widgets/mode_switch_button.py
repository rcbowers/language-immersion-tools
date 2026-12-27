"""Dropdown button for switching between the immersion modes."""

from PySide6.QtCore import QPoint, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QMenu, QPushButton

from immersion_app.core.mode import WorkspaceMode
from immersion_app.gui.theme import Theme

# (mode, label, shortcut); an empty shortcut means menu only.
MODE_CHOICES = (
    (WorkspaceMode.PDF, "Reading", "Ctrl+1"),
    (WorkspaceMode.VIDEO, "Video", "Ctrl+2"),
    (WorkspaceMode.SCREEN, "Screen Miner", "Ctrl+3"),
    (WorkspaceMode.LOOKUP, "Lookup", "Ctrl+4"),
    (WorkspaceMode.WELCOME, "Start page", ""),
)


class ModeSwitchButton(QPushButton):
    """Emits ``mode_requested``; whoever owns the mode decides what happens."""

    mode_requested = Signal(object)  # WorkspaceMode

    def __init__(self, parent=None):
        super().__init__("Mode ▾", parent)
        self.setToolTip("Switch mode (Ctrl+1 to Ctrl+4)")
        self.menu_widget = QMenu(self)
        self.mode_actions = {}
        for mode, label, keys in MODE_CHOICES:
            if mode == WorkspaceMode.WELCOME:
                self.menu_widget.addSeparator()
            # The key is shown as text only: the windows own the actual shortcuts.
            native = QKeySequence(keys).toString(QKeySequence.SequenceFormat.NativeText)
            action = self.menu_widget.addAction(f"{label}\t{native}" if native else label)
            action.setCheckable(True)
            action.triggered.connect(lambda _checked=False, mode=mode: self._on_triggered(mode))
            self.mode_actions[mode] = action
        self.clicked.connect(self._show_menu)
        self.refresh_theme()

    def _on_triggered(self, mode: WorkspaceMode):
        # A click toggles the check mark; only a real mode change may move it.
        self.mode_actions[mode].toggle()
        self.mode_requested.emit(mode)

    def set_current_mode(self, mode: WorkspaceMode):
        for action_mode, action in self.mode_actions.items():
            action.setChecked(action_mode == mode)

    def refresh_theme(self, variant: str = "secondary"):
        self.setStyleSheet(Theme.get_button_style(variant))
        self.menu_widget.setStyleSheet(Theme.get_menu_style())

    def _show_menu(self):
        self.menu_widget.popup(self.mapToGlobal(QPoint(0, self.height())))
