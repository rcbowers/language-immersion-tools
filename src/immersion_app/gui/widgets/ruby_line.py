"""A clickable subtitle line with a furigana-style gloss above the selected word(s)."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QFont, QFontMetricsF, QPainter
from PySide6.QtWidgets import QSizePolicy, QWidget

from immersion_app.gui.theme import Theme


@dataclass(frozen=True)
class _Piece:
    start: int
    end: int
    token: int | None
    rect: QRectF


class RubyLine(QWidget):
    token_clicked = Signal(int, bool)  # (token index, extend the selection)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._line = ""
        self._tokens = ()
        self._selection = None
        self._gloss = ""
        self._unspaced = False
        self._overlay = False
        self._pieces: list[_Piece] = []
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_content(self, line: str, tokens, selection, gloss: str, *, unspaced: bool) -> None:
        self._line, self._tokens, self._selection = line, tokens, selection
        self._gloss, self._unspaced = gloss, unspaced
        self._relayout()

    def set_overlay(self, overlay: bool) -> None:
        """Use the colors meant for drawing over a transparent window."""
        self._overlay = overlay
        self.update()

    def _color(self, selected: bool):
        if self._overlay:
            return Theme.to_qcolor(Theme.SCREEN_MINER_OVERLAY_SELECTED if selected else Theme.SCREEN_MINER_OVERLAY_TEXT)
        return Theme.to_qcolor(Theme.DANGER if selected else Theme.TEXT)

    # ---- layout -------------------------------------------------------------
    @staticmethod
    def _font(pixels: int) -> QFont:
        font = QFont(Theme.FONT_FAMILY)
        font.setPixelSize(pixels)
        return font

    def _token_at(self, offset: int) -> int | None:
        for index, token in enumerate(self._tokens):
            if token.start <= offset < token.end:
                return index
        return None

    def _clusters(self, start: int, end: int):
        """Unbreakable runs of ``[start, end)``: each is a list of (start, end) pieces."""
        cuts = {start, end}
        for token in self._tokens:
            if start <= token.start < end:
                cuts.update((token.start, min(token.end, end)))
        cluster: list[tuple[int, int]] = []
        ordered = sorted(cuts)
        for piece_start, piece_end in zip(ordered, ordered[1:]):
            text = self._line[piece_start:piece_end]
            if self._unspaced:
                # Break before each word, so punctuation stays with the word before it.
                if cluster and self._token_at(piece_start) is not None:
                    yield cluster
                    cluster = []
                cluster.append((piece_start, piece_end))
                continue
            offset = piece_start
            for part in text.split(" "):
                if part:
                    cluster.append((offset, offset + len(part)))
                offset += len(part)
                if offset < piece_end:  # a space follows: the run can break here
                    if cluster:
                        yield cluster
                    cluster = []
                    offset += 1
        if cluster:
            yield cluster

    def _relayout(self) -> None:
        metrics = QFontMetricsF(self._font(Theme.SCREEN_MINER_LINE_FONT_PX))
        gloss_height = QFontMetricsF(self._font(Theme.SCREEN_MINER_GLOSS_FONT_PX)).height()
        row_height = metrics.height() + gloss_height
        space = 0.0 if self._unspaced else metrics.horizontalAdvance(" ")
        width = max(self.width(), 1)
        self._pieces = []
        y = 0.0
        line_start = 0
        for text_line in self._line.split("\n"):
            x = 0.0
            for cluster in self._clusters(line_start, line_start + len(text_line)):
                widths = [metrics.horizontalAdvance(self._line[a:b]) for a, b in cluster]
                if x and x + space + sum(widths) > width:
                    x, y = 0.0, y + row_height
                elif x:
                    x += space
                for (a, b), piece_width in zip(cluster, widths):
                    rect = QRectF(x, y + gloss_height, piece_width, metrics.height())
                    self._pieces.append(_Piece(a, b, self._token_at(a), rect))
                    x += piece_width
            y += row_height
            line_start += len(text_line) + 1
        self.setFixedHeight(int(y) + 1 if self._line else 0)
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self._relayout()

    # ---- painting / input ---------------------------------------------------
    def _selected_range(self) -> tuple[int, int]:
        if self._selection is None:
            return (0, 0)
        first, last = self._selection
        return self._tokens[first].start, self._tokens[last].end

    def token_rect(self, index: int) -> QRectF | None:
        for piece in self._pieces:
            if piece.token == index:
                return piece.rect
        return None

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.setFont(self._font(Theme.SCREEN_MINER_LINE_FONT_PX))
        start, end = self._selected_range()
        selected: list[_Piece] = []
        for piece in self._pieces:
            inside = start <= piece.start and piece.end <= end
            if inside:
                selected.append(piece)
            painter.setPen(self._color(inside))
            painter.drawText(piece.rect.bottomLeft() - QPointF(0, painter.fontMetrics().descent()), self._line[piece.start:piece.end])
        if selected and self._gloss:
            self._paint_gloss(painter, selected)

    def _paint_gloss(self, painter: QPainter, selected: list[_Piece]) -> None:
        font = self._font(Theme.SCREEN_MINER_GLOSS_FONT_PX)
        painter.setFont(font)
        painter.setPen(self._color(True))
        metrics = QFontMetricsF(font)
        first_row = [p.rect for p in selected if p.rect.top() == selected[0].rect.top()]
        left, right = first_row[0].left(), first_row[-1].right()
        text = metrics.elidedText(self._gloss, Qt.TextElideMode.ElideRight, self.width())
        text_width = metrics.horizontalAdvance(text)
        x = min(max((left + right - text_width) / 2, 0.0), max(self.width() - text_width, 0.0))
        box = QRectF(x, first_row[0].top() - metrics.height(), text_width + 1, metrics.height())
        painter.drawText(box, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        for piece in self._pieces:
            if piece.token is not None and piece.rect.contains(event.position()):
                extend = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                self.token_clicked.emit(piece.token, extend)
                return
        event.ignore()  # not on a word: the window may use it to move itself
