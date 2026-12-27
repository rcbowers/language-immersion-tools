"""Text size, font, line spacing and width of EPUB books; in Settings and behind the reader's *Aa* button."""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import QFormLayout, QFrame, QVBoxLayout, QWidget

from immersion_app.core.reading_layout import TEXT_SIZES, ReadingLayout
from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.no_scroll_combo import NoScrollComboBox


class TextOptions(QWidget):
    changed = Signal(object)  # ReadingLayout, chosen by the user

    def __init__(self, parent=None):
        super().__init__(parent)
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self._combos = {}
        for name, label, choices in (
            ("text_size", "Text size", [(f"{size}%", size) for size in TEXT_SIZES]),
            ("font", "Font", [("As in the book", "book"), ("With serifs", "serif"), ("Without serifs", "sans")]),
            ("spacing", "Line spacing", [("As in the book", "book"), ("Normal", "normal"), ("Wide", "wide"),
                                         ("Extra wide", "extra-wide")]),
            ("width", "Page width", [("Wide", "wide"), ("Medium", "medium"), ("Narrow", "narrow")]),
        ):
            combo = NoScrollComboBox()
            combo.setAccessibleName(label)
            for text, value in choices:
                combo.addItem(text, value)
            combo.activated.connect(lambda _index: self.changed.emit(self.layout_choice()))
            form.addRow(label, combo)
            self._combos[name] = combo
        self.refresh_theme()

    def set_layout_choice(self, layout: ReadingLayout) -> None:
        for name, combo in self._combos.items():
            combo.setCurrentIndex(combo.findData(getattr(layout, name)))

    def layout_choice(self) -> ReadingLayout:
        return ReadingLayout(**{name: combo.currentData() for name, combo in self._combos.items()})

    def refresh_theme(self) -> None:
        for combo in self._combos.values():
            combo.setStyleSheet(Theme.get_combo_style())


class TextOptionsPopup(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("TextOptionsPopup")
        self.options = TextOptions()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*[Theme.DIALOG_SPACING] * 4)
        layout.addWidget(self.options)
        self.refresh_theme()

    def show_above(self, button: QWidget) -> None:
        self.adjustSize()
        self.move(button.mapToGlobal(QPoint(0, -self.height() - Theme.POPUP_GAP)))
        self.show()

    def refresh_theme(self) -> None:
        self.setStyleSheet(Theme.get_popup_style("TextOptionsPopup"))
        self.options.refresh_theme()
