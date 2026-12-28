"""One line of text that ends in "…" where there is no room for all of it."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QLabel, QStyle, QStyleOption

from immersion_app.gui.theme import Theme


class ElidedLabel(QLabel):
    """``text()`` stays whole; the tooltip shows it while it is cut."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setTextFormat(Qt.TextFormat.PlainText)

    def shown_text(self) -> str:
        return self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, self.contentsRect().width())

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        full = super().sizeHint()
        return QSize(min(full.width(), Theme.ELIDED_LABEL_MIN_WIDTH), full.height())

    def sizeHint(self) -> QSize:  # noqa: N802
        # Two pixels more than measured: at a fractional scale the text can be that much wider.
        full = super().sizeHint()
        return QSize(full.width() + 2, full.height())

    def paintEvent(self, _event):  # noqa: N802
        shown = self.shown_text()
        self.setToolTip(self.text() if shown != self.text() else "")
        painter = QPainter(self)
        option = QStyleOption()
        option.initFrom(self)
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, option, painter, self)
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.drawText(self.contentsRect(), int(self.alignment()), shown)
