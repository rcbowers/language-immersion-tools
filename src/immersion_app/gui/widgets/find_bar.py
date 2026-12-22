"""Find-in-document bar."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QWidget

from immersion_app.gui.theme import Theme


class FindBar(QWidget):
    query_changed = Signal(str)
    next_requested = Signal()
    previous_requested = Signal()
    close_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.setSpacing(6)
        layout.addStretch(1)

        self.input = QLineEdit()
        self.input.setPlaceholderText("Find in document")
        self.input.setFixedWidth(260)
        self.input.textChanged.connect(self.query_changed.emit)
        layout.addWidget(self.input)

        self.count_label = QLabel("")
        self.count_label.setMinimumWidth(90)
        layout.addWidget(self.count_label)

        self.previous_button = QPushButton("Prev")
        self.next_button = QPushButton("Next")
        self.close_button = QPushButton("Close")
        for button, signal in (
            (self.previous_button, self.previous_requested),
            (self.next_button, self.next_requested),
            (self.close_button, self.close_requested),
        ):
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(lambda _checked=False, s=signal: s.emit())
            layout.addWidget(button)
        layout.addStretch(1)
        self.refresh_theme()
        self.hide()

    def keyPressEvent(self, event):
        # The line edit leaves Return unhandled, so it lands here.
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self.previous_requested.emit()
            else:
                self.next_requested.emit()
            return
        super().keyPressEvent(event)

    def refresh_theme(self):
        self.input.setStyleSheet(Theme.get_input_style())
        self.count_label.setStyleSheet(Theme.get_label_style("caption"))
        for button in (self.previous_button, self.next_button, self.close_button):
            button.setStyleSheet(Theme.get_button_style("secondary"))

    def query(self) -> str:
        return self.input.text()

    def set_count_text(self, text: str):
        self.count_label.setText(text)

    def focus_input(self):
        self.input.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.input.selectAll()
