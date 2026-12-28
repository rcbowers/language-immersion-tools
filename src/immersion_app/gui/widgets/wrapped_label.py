"""A label for text that wraps."""

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QLabel


class WrappedLabel(QLabel):
    """Asks for the height its text needs at the width it has, also in a layout that centres its parent."""

    def __init__(self, text: str = "", text_format: Qt.TextFormat = Qt.TextFormat.PlainText):
        super().__init__(text)
        self.setTextFormat(text_format)
        self.setWordWrap(True)

    def fit(self) -> None:
        self.setMinimumHeight(max(0, self.heightForWidth(self.width())))  # -1 without text

    def setText(self, text: str) -> None:
        super().setText(text)
        self.fit()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.fit()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() in (QEvent.Type.StyleChange, QEvent.Type.FontChange):
            self.fit()
