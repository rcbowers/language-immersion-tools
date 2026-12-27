"""First-run checklist shown on the welcome screen.

Pure presentation: shows the state of each setup step and emits signals for
the actions. The main window decides when to show it and feeds it state.
"""

from __future__ import annotations

import html

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from immersion_app.gui.theme import Theme

_STATE_GLYPHS = {"ok": "✓", "warning": "!", "error": "✕", "pending": "○", "checking": "…"}
_STATE_STYLES = {"ok": "ok", "warning": "warning", "error": "error", "pending": "muted", "checking": "muted"}


class _WrappedLabel(QLabel):
    """Asks for the height its text needs at the width it has, also in a layout that centres its parent."""

    def __init__(self):
        super().__init__()
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setWordWrap(True)

    def fit(self) -> None:
        self.setMinimumHeight(self.heightForWidth(self.width()))

    def setText(self, text: str) -> None:
        super().setText(text)
        self.fit()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.fit()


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
        self.text = _WrappedLabel()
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
    settings_requested = Signal()
    anki_fix_requested = Signal()  # do what the Anki step's button says
    open_requested = Signal()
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
        self.language_step = _StepRow("Choose your languages", "Change…")
        self.language_step.button.clicked.connect(self.settings_requested.emit)
        self.open_step = _StepRow("Choose an immersion mode", "Open…")
        self.open_step.button.hide()
        self.open_step.button.clicked.connect(self.open_requested.emit)
        for step in (self.anki_step, self.language_step, self.open_step):
            layout.addWidget(step)

        self.refresh_theme()

    # ---- state ---------------------------------------------------------
    def set_anki_state(self, state: str, detail: str = "", button: str = "") -> None:
        """``state``: ok / warning / error / checking. ``button``: the step that fixes it, if any."""
        self.anki_step.set_state(state, detail, button)
        self.anki_step.button.setVisible(bool(button))

    def set_languages(self, summary: str) -> None:
        self.language_step.set_state("ok", summary)

    def set_has_opened_content(self, opened: bool) -> None:
        self.open_step.set_state(
            "ok" if opened else "pending",
            "" if opened else "Choose one of the four options above",
        )

    def is_complete(self) -> bool:
        return all(step.state == "ok" for step in (self.anki_step, self.language_step, self.open_step))

    def refresh_theme(self) -> None:
        self.setStyleSheet(f"""
            #GettingStartedPanel {{
                background-color: {Theme.SURFACE};
                border: 1px solid {Theme.BORDER_STRONG};
                border-radius: 10px;
            }}
            #GettingStartedPanel QWidget {{
                background-color: transparent;
            }}
        """)
        self.heading.setStyleSheet(Theme.get_label_style("heading"))
        self.hide_button.setStyleSheet(Theme.get_button_style("ghost"))
        for step in (self.anki_step, self.language_step, self.open_step):
            step.refresh_theme()
