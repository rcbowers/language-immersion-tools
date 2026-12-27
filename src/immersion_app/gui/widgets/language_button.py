"""Shows the language being learned and switches to another one."""

from PySide6.QtCore import QPoint, Signal
from PySide6.QtWidgets import QMenu, QPushButton

from immersion_app.core.language_config import get_language_label, list_language_codes
from immersion_app.gui.theme import Theme


class LanguageButton(QPushButton):
    language_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setToolTip("The language you are learning. Each one has its own Anki deck.")
        self.menu_widget = QMenu(self)
        self.language_actions = {}
        for code in list_language_codes():
            action = self.menu_widget.addAction(get_language_label(code))
            action.setCheckable(True)
            action.triggered.connect(lambda _checked=False, code=code: self._on_triggered(code))
            self.language_actions[code] = action
        self.clicked.connect(lambda: self.menu_widget.popup(self.mapToGlobal(QPoint(0, self.height()))))
        self.refresh_theme()

    def _on_triggered(self, code: str) -> None:
        self.language_actions[code].toggle()  # only a real change may move the check mark
        self.language_requested.emit(code)

    def set_languages(self, learning: str, native: str) -> None:
        self.setText(f"{get_language_label(learning)} ▾")
        for code, action in self.language_actions.items():
            action.setChecked(code == learning)
            action.setVisible(code != native or code == learning)

    def refresh_theme(self) -> None:
        self.setStyleSheet(Theme.get_button_style("secondary"))
        self.menu_widget.setStyleSheet(Theme.get_menu_style())
