"""Small line icons, drawn in a colour of the current theme."""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_SHAPES = {
    "book": '<path d="M12 6C10 4.5 7 4 3 4v14c4 0 7 .5 9 2 2-1.5 5-2 9-2V4c-4 0-7 .5-9 2z"/><path d="M12 6v14"/>',
    "film": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M10 9l5 3-5 3z"/>',
    "capture": '<path d="M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M20 16v3a1 1 0 0 1-1 1h-3M8 20H5a1 1 0 0 1-1-1v-3"/>'
               '<path d="M8 10h8M8 14h5"/>',
    "search": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5L21 21"/>',
    # For buttons. As characters, Windows shows them as coloured emoji.
    "play": '<path fill="COLOR" d="M7 4.5v15L19 12z"/>',
    "pause": '<path fill="COLOR" d="M7 5h2.5v14H7zM14.5 5H17v14h-2.5z"/>',
    "previous": '<path fill="COLOR" d="M19 5.5v13L9 12z"/><path d="M5.5 5.5v13"/>',
    "next": '<path fill="COLOR" d="M5 5.5v13L15 12z"/><path d="M18.5 5.5v13"/>',
    "settings": '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
    "continue": '<circle cx="12" cy="12" r="9"/><path d="M10 8l6 4-6 4z"/>',
}


def line_icon(name: str, color: str, size: int, ratio: float = 1.0) -> QPixmap:
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
           f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{_SHAPES[name].replace("COLOR", color)}</svg>')
    pixmap = QPixmap(round(size * ratio), round(size * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(QByteArray(svg.encode())).render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pixmap


def button_icon(name: str, color: str, size: int) -> QIcon:
    """Sharp on scaled screens too."""
    icon = QIcon()
    for ratio in (1.0, 2.0, 3.0):
        icon.addPixmap(line_icon(name, color, size, ratio))
    return icon
