"""How common a text's words are in the language, split by what the user knows of them."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from immersion_app.core.known_words import Summary, WordState, band_name
from immersion_app.gui.theme import Theme

# From the bottom up.
STATES = ((WordState.KNOWN, "Known"), (WordState.LEARNING, "Learning"), (WordState.NEW, "New"))
_LEGEND, _VALUE, _AXIS, _GAP, _ROUND = 24, 18, 20, 2, 4


class WordHistogram(QWidget):
    band_chosen = Signal(object)  # index of the bar, or None for all words

    def __init__(self, parent=None):
        super().__init__(parent)
        self._summary: Summary | None = None
        self.band: int | None = None
        self._cursor = 0  # the bar the arrow keys are on
        self._hovered: int | None = None
        self.setMinimumHeight(Theme.HISTOGRAM_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("How common the words are. Choose a bar with the arrow keys and Enter to list its words")

    def set_summary(self, summary: Summary) -> None:
        self._summary = summary
        self.setAccessibleDescription(". ".join(self.describe(index) for index in range(len(summary.bands))))
        self.update()

    def set_band(self, band: int | None) -> None:
        self.band = band
        self.update()

    def describe(self, index: int) -> str:
        counts = self._summary.bands[index]
        parts = ", ".join(f"{counts[state]:,} {name.lower()}" for state, name in STATES)
        return f"{band_name(index)}: {sum(counts.values()):,} words ({parts})"

    # ---- geometry --------------------------------------------------------
    def column(self, index: int) -> QRectF:
        """The whole clickable column of a bar."""
        width = self.width() / len(self._summary.bands)
        return QRectF(index * width, _LEGEND, width, self.height() - _LEGEND)

    def _index_at(self, position: QPointF) -> int | None:
        if self._summary is None or position.y() < _LEGEND:
            return None
        index = int(position.x() / (self.width() / len(self._summary.bands)))
        return index if 0 <= index < len(self._summary.bands) else None

    # ---- drawing ---------------------------------------------------------
    def paintEvent(self, _event):  # noqa: N802
        if self._summary is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = self.font()
        font.setPixelSize(int(Theme.FONT_SIZE_CAPTION.removesuffix("px")))
        painter.setFont(font)
        self._draw_legend(painter)
        totals = [sum(band.values()) for band in self._summary.bands]
        base = self.height() - _AXIS
        scale = (base - _LEGEND - _VALUE) / (max(totals) or 1)
        for index, band in enumerate(self._summary.bands):
            column = self.column(index)
            if index in (self.band, self._hovered) or (self.hasFocus() and index == self._cursor):
                painter.setPen(QPen(QColor(Theme.ACCENT), 1) if self.hasFocus() and index == self._cursor else Qt.PenStyle.NoPen)
                painter.setBrush(Theme.to_qcolor(Theme.ACCENT_SOFT))
                painter.drawRoundedRect(column.adjusted(2, 1, -2, -1), 6, 6)
            width = min(Theme.HISTOGRAM_BAR_WIDTH, column.width() * 0.6)
            self._draw_bar(painter, band, QRectF(column.center().x() - width / 2, base, width, 0), scale)
            painter.setPen(QColor(Theme.TEXT))
            top = base - totals[index] * scale
            painter.drawText(QRectF(column.left(), top - _VALUE, column.width(), _VALUE),
                             Qt.AlignmentFlag.AlignCenter, f"{totals[index]:,}")
            painter.setPen(QColor(Theme.TEXT if index == self.band else Theme.TEXT_SOFT))
            painter.drawText(QRectF(column.left(), base, column.width(), _AXIS), Qt.AlignmentFlag.AlignCenter, band_name(index))
        painter.setPen(QPen(Theme.to_qcolor(Theme.BORDER_STRONG), 1))
        painter.drawLine(QPointF(0, base), QPointF(self.width(), base))

    def _draw_bar(self, painter, band, foot: QRectF, scale: float) -> None:
        bottom = foot.top()
        shown = [state for state, _name in STATES if band[state]]
        for state in shown:
            height = max(band[state] * scale, 1)
            gap = _GAP if state is not shown[-1] and height > 2 * _GAP else 0
            box = QRectF(foot.left(), bottom - height + gap, foot.width(), height - gap)
            path = QPainterPath()
            if state is shown[-1] and height > 2 * _ROUND:  # only the end of the bar is round
                square = QPainterPath()
                square.addRect(box.adjusted(0, _ROUND, 0, 0))
                path.addRoundedRect(box, _ROUND, _ROUND)
                path = path.united(square)
            else:
                path.addRect(box)
            self._set_fill(painter, state)
            painter.drawPath(path)
            bottom -= height

    @staticmethod
    def _set_fill(painter, state) -> None:
        painter.setBrush(Theme.word_state_color(state.value))
        painter.setPen(QPen(QColor(Theme.TEXT_MUTED), 0.6) if state == WordState.NEW else Qt.PenStyle.NoPen)

    def _draw_legend(self, painter) -> None:
        x = 2
        for state, name in STATES:
            self._set_fill(painter, state)
            painter.drawRoundedRect(QRectF(x, 5, 10, 10), 2, 2)
            painter.setPen(QColor(Theme.TEXT_SOFT))
            width = painter.fontMetrics().horizontalAdvance(name)
            painter.drawText(QRectF(x + 16, 0, width + 4, 20), Qt.AlignmentFlag.AlignVCenter, name)
            x += width + 34

    # ---- choosing a bar --------------------------------------------------
    def _choose(self, index: int) -> None:
        self._cursor = index
        self.set_band(None if index == self.band else index)
        self.band_chosen.emit(self.band)

    def mouseReleaseEvent(self, event):  # noqa: N802
        index = self._index_at(event.position())
        if event.button() == Qt.MouseButton.LeftButton and index is not None:
            self._choose(index)

    def mouseMoveEvent(self, event):  # noqa: N802
        index = self._index_at(event.position())
        self.setCursor(Qt.CursorShape.ArrowCursor if index is None else Qt.CursorShape.PointingHandCursor)
        if index != self._hovered:
            self._hovered = index
            self.update()

    def leaveEvent(self, _event):  # noqa: N802
        self._hovered = None
        self.update()

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip:
            index = self._index_at(QPointF(event.pos()))
            if index is None:
                QToolTip.hideText()
            else:
                QToolTip.showText(event.globalPos(), self.describe(index) + "\nClick to list them", self)
            return True
        return super().event(event)

    def keyPressEvent(self, event):  # noqa: N802
        step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(event.key())
        if self._summary is None:
            return super().keyPressEvent(event)
        if step:
            self._cursor = min(len(self._summary.bands) - 1, max(0, self._cursor + step))
            self.update()
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.activate()
        else:
            super().keyPressEvent(event)

    def activate(self) -> None:
        """Enter or Space."""
        if self._summary is not None:
            self._choose(self._cursor)

    def focusInEvent(self, event):  # noqa: N802
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event):  # noqa: N802
        super().focusOutEvent(event)
        self.update()
