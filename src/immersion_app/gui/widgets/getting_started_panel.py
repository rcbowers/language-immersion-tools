"""First-run checklist shown on the welcome screen.

Pure presentation: shows the state of each setup step and emits signals for
the actions. ``WelcomeController`` decides when to show it and feeds it state.
"""

from __future__ import annotations

import html

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.wrapped_label import WrappedLabel

_STATE_GLYPHS = {"ok": "✓", "warning": "!", "error": "✕", "pending": "○", "checking": "…"}
_STATE_STYLES = {"ok": "ok", "warning": "warning", "error": "error", "pending": "muted", "checking": "muted"}


class _StepRow(QWidget):
    """One checklist line: status glyph, title + detail (one rich-text label), action button."""

    def __init__(self, title: str, button_text: str, parent: QWidget | None = None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(10)
        self.glyph = QLabel(_STATE_GLYPHS["pending"])
        self.glyph.setFixedWidth(18)
        self.glyph.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._title = title
        self._detail = ""
        self.text = WrappedLabel(text_format=Qt.TextFormat.RichText)
        self.button = QPushButton(button_text)
        self.button.setFixedSize(104, 32)
        layout.addWidget(self.glyph, alignment=Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.text, 1)
        layout.addWidget(self.button, alignment=Qt.AlignmentFlag.AlignVCenter)
        self.state = "pending"

    @property
    def detail_text(self) -> str:
        return self._detail

    def set_state(self, state: str, detail: str = "", button_text: str | None = None) -> None:
        self.state = state
        self._detail = detail
        self.glyph.setText(_STATE_GLYPHS.get(state, "○"))
        if button_text is not None:
            self.button.setText(button_text)
        self.refresh_theme()

    def refresh_theme(self) -> None:
        self.glyph.setStyleSheet(Theme.get_status_text_style(_STATE_STYLES.get(self.state, "muted")))
        self.text.setStyleSheet(f"QLabel {{ font-family: {Theme.FONT_FAMILY}, {Theme.FONT_FALLBACK}; }}")
        detail = html.escape(self._detail)
        detail_html = (
            f'<br><span style="color:{Theme.TEXT_SOFT}; font-size:12px;">{detail}</span>' if detail else ""
        )
        self.text.setText(
            f'<span style="color:{Theme.TEXT}; font-size:14px; font-weight:{Theme.FONT_WEIGHT_MEDIUM};">'
            f"{html.escape(self._title)}</span>{detail_html}"
        )
        self.button.setStyleSheet(Theme.get_button_style("secondary"))


class GettingStartedPanel(QFrame):
    anki_fix_requested = Signal()  # do what the Anki step's button says
    sample_requested = Signal()
    dismissed = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("GettingStartedPanel")
        self.setMinimumWidth(520)
        self.setMaximumWidth(640)
        # Never squash the rows when the welcome page is short on space.
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(10)

        header = QHBoxLayout()
        self.heading = QLabel("Getting started")
        self.hide_button = QPushButton("Hide")
        self.hide_button.setFixedHeight(32)
        self.hide_button.clicked.connect(self.dismissed.emit)
        header.addWidget(self.heading, 1)
        header.addWidget(self.hide_button)
        layout.addLayout(header)

        self.anki_step = _StepRow("Connect Anki", "Settings…")
        self.anki_step.button.clicked.connect(self.anki_fix_requested.emit)
        self.card_step = _StepRow("Make your first card", "Open story")
        self.card_step.button.clicked.connect(self.sample_requested.emit)
        for step in (self.anki_step, self.card_step):
            layout.addWidget(step)

        self.refresh_theme()

    # ---- state ---------------------------------------------------------
    def set_anki_state(self, state: str, detail: str = "", button: str = "") -> None:
        """``state``: ok / warning / error / checking. ``button``: the step that fixes it, if any."""
        self.anki_step.set_state(state, detail, button)
        self.anki_step.button.setVisible(bool(button))

    def set_has_made_card(self, made: bool) -> None:
        self.card_step.set_state(
            "ok" if made else "pending",
            "" if made else "Open a book, a video or our short story, click a word you don't know, then press Add.")
        self.card_step.button.setVisible(not made)

    def is_complete(self) -> bool:
        return self.anki_step.state == "ok" and self.card_step.state == "ok"

    def refresh_theme(self) -> None:
        self.setStyleSheet(Theme.get_panel_style("GettingStartedPanel"))
        self.heading.setStyleSheet(Theme.get_label_style("heading"))
        self.hide_button.setStyleSheet(Theme.get_button_style("ghost"))
        for step in (self.anki_step, self.card_step):
            step.refresh_theme()
