"""Draws the small pictures the style sheets need (ticks and dropdown arrows) into ``gui/assets/controls``.

Style sheets take pictures only from files. Run it again after changing a shape: ``python tools/draw_control_images.py``
"""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen, QPolygonF  # noqa: E402

FOLDER = Path(__file__).resolve().parents[1] / "src" / "immersion_app" / "gui" / "assets" / "controls"
# name: (size, line width, points)
SHAPES = {"tick": (16, 2.2, ((3.5, 8.5), (6.7, 11.7), (12.5, 4.8))),
          "arrow": (12, 1.5, ((2.5, 4.5), (6, 8), (9.5, 4.5)))}
# "light" is drawn on dark colours, "dark" on light ones.
COLOURS = {"light": "#ffffff", "dark": "#24272e"}


def main() -> None:
    app = QGuiApplication([])  # noqa: F841
    FOLDER.mkdir(parents=True, exist_ok=True)
    for name, (size, width, points) in SHAPES.items():
        for tone, colour in COLOURS.items():
            for scale, suffix in ((1, ""), (2, "@2x")):
                image = QImage(size * scale, size * scale, QImage.Format.Format_ARGB32)
                image.fill(Qt.GlobalColor.transparent)
                painter = QPainter(image)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.scale(scale, scale)
                painter.setPen(QPen(QColor(colour), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                                    Qt.PenJoinStyle.RoundJoin))
                painter.drawPolyline(QPolygonF([QPointF(*point) for point in points]))
                painter.end()
                image.save(str(FOLDER / f"{name}-{tone}{suffix}.png"))


if __name__ == "__main__":
    main()
