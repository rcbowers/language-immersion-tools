"""The floating Screen Miner window: presentation only, rendered from ``ScreenMinerState``."""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from immersion_app.core.screen_miner_state import ScreenMinerState
from immersion_app.core.tokenizer import UNSPACED_LANGUAGES
from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.ruby_line import RubyLine

SHORTCUT_HELP = (
    ("{hotkey}", "Lasso text on screen (works from any window)"),
    ("L", "Lasso text on screen"),
    ("Ctrl+V", "Paste text instead of capturing it"),
    ("Delete", "Clear the line"),
    ("Click / Left, Right", "Select a word"),
    ("Shift+Click / Shift+Left, Right", "Extend to a phrase"),
    ("Ctrl+Enter", "Add card (no word selected: the whole line)"),
    ("E, then Enter", "Fix the recognised text"),
    ("Esc", "Cancel editing / clear the selection / remove the line"),
    ("Ctrl+,", "Settings"),
    ("F1", "This help"),
    ("Ctrl+Q", "Return to launcher"),
)


class ScreenMinerWindow(QWidget):
    lasso_requested = Signal()
    paste_requested = Signal()
    line_clear_requested = Signal()
    add_requested = Signal()
    edit_requested = Signal()
    edit_confirmed = Signal(str)
    edit_cancelled = Signal()
    clear_requested = Signal()
    step_requested = Signal(int, bool)  # (delta, extend)
    token_clicked = Signal(int, bool)  # (index, extend)
    settings_requested = Signal()
    help_requested = Signal()
    quit_requested = Signal()
    closing = Signal()

    def __init__(self, state: ScreenMinerState, parent: QWidget | None = None):
        super().__init__(parent)
        self.state = state
        self._hotkey = ""
        self.setWindowTitle("Screen Miner")
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setMinimumWidth(Theme.SCREEN_MINER_MIN_WIDTH)
        self.resize(Theme.SCREEN_MINER_WIDTH, self.sizeHint().height())
        self._build()
        self._bind_shortcuts()
        self.apply_theme()
        state.changed.connect(self.render_state)

    # ---- construction ---------------------------------------------------------
    def _button(self, text: str, tooltip: str, signal) -> QPushButton:
        button = QPushButton(text)
        button.setToolTip(tooltip)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # arrow keys stay with word selection
        button.clicked.connect(lambda _checked=False: signal.emit())
        return button

    def _separator(self) -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFixedHeight(1)
        return line

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(Theme.DIALOG_MARGIN, Theme.DIALOG_MARGIN, Theme.DIALOG_MARGIN, Theme.DIALOG_MARGIN)
        layout.setSpacing(Theme.DIALOG_SPACING)

        header = QHBoxLayout()
        self.lasso_button = self._button("⛶ Lasso", "Drag over text on screen (L)", self.lasso_requested)
        self.paste_button = self._button("Paste", "Use the text on the clipboard (Ctrl+V)", self.paste_requested)
        self.clear_button = self._button("Clear", "Clear the line (Delete)", self.line_clear_requested)
        self.edit_button = self._button("Edit", "Fix the recognised text (E)", self.edit_requested)
        self.add_button = self._button("Add card", "Add to Anki (Ctrl+Enter)", self.add_requested)
        self.settings_button = self._button("⚙", "Settings (Ctrl+,)", self.settings_requested)
        self.help_button = self._button("?", "Keyboard shortcuts (F1)", self.help_requested)
        self.back_button = self._button("Back", "Return to launcher (Ctrl+Q)", self.quit_requested)
        header.addWidget(self.back_button)
        header.addWidget(self.lasso_button)
        header.addWidget(self.paste_button)
        header.addStretch(1)
        for button in (self.edit_button, self.clear_button, self.add_button, self.settings_button, self.help_button):
            header.addWidget(button)
        layout.addLayout(header)

        self.placeholder = QLabel()
        self.placeholder.setWordWrap(True)
        layout.addWidget(self.placeholder)

        self.ruby_line = RubyLine()
        self.ruby_line.token_clicked.connect(self.token_clicked)
        layout.addWidget(self.ruby_line)

        self.editor = QPlainTextEdit()
        self.editor.setFixedHeight(Theme.SCREEN_MINER_EDITOR_HEIGHT)
        self.editor.installEventFilter(self)
        layout.addWidget(self.editor)

        self.top_separator = self._separator()
        layout.addWidget(self.top_separator)
        self.translation_label = QLabel()
        self.translation_label.setWordWrap(True)
        self.translation_label.setTextFormat(Qt.TextFormat.PlainText)
        self.translation_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.translation_label)
        self.bottom_separator = self._separator()
        layout.addWidget(self.bottom_separator)

        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.status_label.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status_label)
        layout.addStretch(1)

    def _bind_shortcuts(self) -> None:
        def bind(keys: str, slot) -> QShortcut:
            shortcut = QShortcut(QKeySequence(keys), self)
            shortcut.activated.connect(slot)
            return shortcut

        bind("Ctrl+,", self.settings_requested.emit)
        bind("F1", self.help_requested.emit)
        bind("Ctrl+Q", self.quit_requested.emit)
        bind("Esc", self._on_escape)
        bind("Ctrl+Return", self._on_ctrl_enter)
        bind("Ctrl+Enter", self._on_ctrl_enter)  # keypad
        # Plain keys, switched off while editing so they reach the text box.
        self._browse_shortcuts = [
            bind("L", self.lasso_requested.emit),
            bind("Ctrl+V", self.paste_requested.emit),
            bind("Delete", self.line_clear_requested.emit),
            bind("E", self.edit_requested.emit),
            bind("Left", lambda: self.step_requested.emit(-1, False)),
            bind("Right", lambda: self.step_requested.emit(1, False)),
            bind("Shift+Left", lambda: self.step_requested.emit(-1, True)),
            bind("Shift+Right", lambda: self.step_requested.emit(1, True)),
        ]

    def _on_escape(self) -> None:
        if self.state.editing:
            self.edit_cancelled.emit()
        elif self.state.selection is not None:
            self.clear_requested.emit()
        else:
            self.line_clear_requested.emit()

    def _on_ctrl_enter(self) -> None:
        if not self.state.editing:
            self.add_requested.emit()

    def eventFilter(self, watched, event):
        if watched is self.editor and event.type() == QEvent.Type.KeyPress:
            enter = event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
            if enter and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self.edit_confirmed.emit(self.editor.toPlainText())
                return True
        return super().eventFilter(watched, event)

    # ---- display ----------------------------------------------------------------
    def set_hotkey(self, hotkey: str) -> None:
        self._hotkey = hotkey
        self.render_state()

    def _apply_frame(self) -> None:
        """Lavender border while the window has focus; same width otherwise, so nothing shifts."""
        border = Theme.SCREEN_MINER_FOCUS_BORDER if self.isActiveWindow() else Theme.BG
        self.setStyleSheet(
            f"ScreenMinerWindow {{ background-color: {Theme.BG};"
            f" border: {Theme.SCREEN_MINER_BORDER_WIDTH}px solid {border}; }}"
        )

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange:
            self._apply_frame()

    def apply_theme(self) -> None:
        self._apply_frame()
        self.lasso_button.setStyleSheet(Theme.get_button_style("primary"))
        for button in (
            self.paste_button, self.edit_button, self.clear_button,
            self.add_button, self.settings_button, self.help_button, self.back_button,
        ):
            button.setStyleSheet(Theme.get_button_style("ghost"))
        for separator in (self.top_separator, self.bottom_separator):
            separator.setStyleSheet(f"background-color: {Theme.BORDER_STRONG}; border: none;")
        self.translation_label.setStyleSheet(Theme.get_label_style("body"))
        self.placeholder.setStyleSheet(Theme.get_label_style("body"))
        self.editor.setStyleSheet(
            f"QPlainTextEdit {{ background-color: {Theme.SURFACE_ALT}; color: {Theme.TEXT};"
            f" font-size: {Theme.FONT_SIZE_HEADING}; }}"
        )
        self.render_state()

    def render_state(self) -> None:
        state = self.state
        has_line = bool(state.line)
        hotkey = f" ({self._hotkey})" if self._hotkey else ""
        self.placeholder.setText(f"Press Lasso{hotkey}, then drag over a subtitle. Or paste text (Ctrl+V).")
        self.placeholder.setVisible(not has_line)
        self.ruby_line.set_content(
            state.line,
            state.tokens,
            state.selection,
            "…" if state.glossing else state.gloss,
            unspaced=state.language in UNSPACED_LANGUAGES,
        )
        self.ruby_line.setVisible(has_line and not state.editing)
        was_editing = not self.editor.isHidden()
        self.editor.setVisible(state.editing)
        if state.editing and not was_editing:
            self.editor.setPlainText(state.line)
            self.editor.setFocus()
        elif was_editing and not state.editing:
            self.setFocus()
        for shortcut in self._browse_shortcuts:
            shortcut.setEnabled(not state.editing)
        self.translation_label.setText("Translating…" if state.translating else state.translation)
        for widget in (self.top_separator, self.translation_label, self.bottom_separator):
            widget.setVisible(has_line)
        self.edit_button.setEnabled(has_line)
        self.clear_button.setEnabled(has_line or bool(state.status))
        self.add_button.setEnabled(has_line and not state.editing)
        self.status_label.setText(state.status)
        self.status_label.setStyleSheet(Theme.get_status_text_style(state.status_kind))
        self.status_label.setVisible(bool(state.status))
        self._grow_to_fit()

    def _grow_to_fit(self) -> None:
        layout = self.layout()
        layout.activate()
        needed = layout.totalHeightForWidth(self.width()) if layout.hasHeightForWidth() else layout.sizeHint().height()
        if needed > self.height():
            self.resize(self.width(), needed)

    def closeEvent(self, event):
        self.closing.emit()
        super().closeEvent(event)
