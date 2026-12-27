"""Choices for generating subtitles, and the progress while it runs."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QDialog, QFormLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout

from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.no_scroll_combo import NoScrollComboBox

_QUALITIES = (
    ("Fastest, many mistakes", "tiny"),
    ("Fast", "base"),
    ("Better, slow", "small"),
    ("Best, very slow", "medium"),
)


class SubtitleGeneratorDialog(QDialog):
    """Closing it while subtitles are being made only hides it; *Cancel* stops the work."""

    start_requested = Signal()
    cancel_requested = Signal()
    hidden_while_running = Signal()

    def __init__(self, parent=None, *, languages: list[tuple[str, str]], default_language: str = "es"):
        """``languages``: (Whisper code, label) pairs."""
        super().__init__(parent)
        self.setWindowTitle("Generate subtitles")
        self.setMinimumWidth(Theme.SUBTITLE_DIALOG_WIDTH)
        self._running = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*[Theme.DIALOG_MARGIN] * 4)
        layout.setSpacing(Theme.DIALOG_SPACING)

        form = QFormLayout()
        self.model_combo = NoScrollComboBox()
        for label, model in _QUALITIES:
            self.model_combo.addItem(label, model)
        self.model_combo.setCurrentIndex(self.model_combo.findData("base"))
        self.language_combo = NoScrollComboBox()
        self.language_combo.addItem("Detect it", None)
        for code, label in languages:
            self.language_combo.addItem(label, code)
        self.language_combo.setCurrentIndex(max(0, self.language_combo.findData(default_language)))
        form.addRow("Quality", self.model_combo)
        form.addRow("Spoken language", self.language_combo)
        layout.addLayout(form)

        self.status_label = QLabel("Whisper listens to the video on this computer. The first time, it downloads its model.")
        self.status_label.setWordWrap(True)
        self.status_label.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status_label)
        self.progress_bar = QProgressBar()
        self.progress_bar.hide()
        layout.addWidget(self.progress_bar)

        row = QHBoxLayout()
        row.addStretch()
        self.start_button = QPushButton("Generate")
        self.start_button.clicked.connect(self.start_requested.emit)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setAutoDefault(False)
        self.cancel_button.clicked.connect(self._on_cancel)
        row.addWidget(self.start_button)
        row.addWidget(self.cancel_button)
        layout.addLayout(row)
        self.refresh_theme()

    def selected_model(self) -> str:
        return self.model_combo.currentData()

    def selected_language(self) -> str | None:
        return self.language_combo.currentData()

    def set_running(self, running: bool) -> None:
        self._running = running
        self.model_combo.setEnabled(not running)
        self.language_combo.setEnabled(not running)
        self.start_button.setVisible(not running)
        self.progress_bar.setVisible(running)
        self.cancel_button.setEnabled(True)

    def set_progress(self, message: str, share: float) -> None:
        """``share`` 0-1, or negative while it is unknown."""
        self.status_label.setText(message)
        self.progress_bar.setRange(0, 0 if share < 0 else 100)
        if share >= 0:
            self.progress_bar.setValue(round(share * 100))

    def _on_cancel(self) -> None:
        if self._running:
            self.cancel_button.setEnabled(False)
            self.cancel_requested.emit()
        else:
            self.reject()

    def reject(self) -> None:  # Esc and the window's close button
        super().reject()
        if self._running:
            self.hidden_while_running.emit()

    def refresh_theme(self) -> None:
        self.setStyleSheet(Theme.get_dialog_style())
        self.status_label.setStyleSheet(Theme.get_label_style("caption"))
        for combo in (self.model_combo, self.language_combo):
            combo.setStyleSheet(Theme.get_input_style())
        self.start_button.setStyleSheet(Theme.get_button_style("primary"))
        self.cancel_button.setStyleSheet(Theme.get_button_style("secondary"))
