"""The floating Screen Miner window: presentation only, rendered from ``ScreenMinerState``."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtGui import QCursor, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QStyle,
    QStyleOption,
    QVBoxLayout,
    QWidget,
)

from immersion_app.core.screen_miner_service import pasted_line
from immersion_app.core.screen_miner_settings import PASTE_HOTKEY
from immersion_app.core.screen_miner_state import ScreenMinerState
from immersion_app.core.tokenizer import UNSPACED_LANGUAGES
from immersion_app.core.mode import WorkspaceMode
from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.line_icons import button_icon
from immersion_app.gui.widgets.mode_switch_button import MODE_CHOICES, ModeSwitchButton
from immersion_app.gui.widgets.resize_edges import ResizeEdges
from immersion_app.gui.widgets.ruby_line import RubyLine


class LineEditor(QPlainTextEdit):
    """Pasted text goes on one line; Shift+Enter still starts a new one."""

    def insertFromMimeData(self, source):  # noqa: N802
        if source.hasText():
            self.insertPlainText(pasted_line(source.text()))


class ScreenMinerWindow(QWidget):
    lasso_requested = Signal()
    paste_requested = Signal()
    line_clear_requested = Signal()
    add_requested = Signal()
    edit_requested = Signal()
    type_requested = Signal()
    collapse_requested = Signal()
    edit_confirmed = Signal(str)
    edit_cancelled = Signal()
    clear_requested = Signal()
    step_requested = Signal(int, bool)  # (delta, extend)
    token_clicked = Signal(int, bool)  # (index, extend)
    settings_requested = Signal()
    help_requested = Signal()
    quit_requested = Signal()
    mode_requested = Signal(object)  # WorkspaceMode
    closing = Signal()

    def __init__(self, state: ScreenMinerState, parent: QWidget | None = None):
        super().__init__(parent)
        self.state = state
        self._hotkey = ""
        self._capture_problem = ""
        self._invisible = False
        self._hovered = False
        self._was_concealed = False
        self.setWindowTitle("Screen Miner")
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        # Needed before the native window exists, so set even for the opaque themes.
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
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

        self._header = header = QHBoxLayout()
        self.lasso_button = self._button("Capture", "Drag over text on screen (L)", self.lasso_requested)
        self.paste_button = self._button(
            "Paste", f"Use the text on the clipboard (Ctrl+V, or {PASTE_HOTKEY} from any window)", self.paste_requested
        )
        self.type_button = self._button("Type", "Type text to translate (T)", self.type_requested)
        self.clear_button = self._button("Clear", "Clear the line (Delete)", self.line_clear_requested)
        self.edit_button = self._button("Edit", "Fix the recognised text (E)", self.edit_requested)
        self.add_button = self._button("Add card", "Add to Anki (Ctrl+Enter)", self.add_requested)
        self.settings_button = self._button("", "Settings (Ctrl+,)", self.settings_requested)
        self.settings_button.setAccessibleName("Settings")
        self.help_button = self._button("?", "Keyboard shortcuts (F1)", self.help_requested)
        self.collapse_button = self._button("⇥", "Hide to the screen edge (H)", self.collapse_requested)
        self.mode_button = ModeSwitchButton()
        self.mode_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mode_button.set_current_mode(WorkspaceMode.SCREEN)
        self.mode_button.mode_requested.connect(self.mode_requested)
        header.addWidget(self.mode_button)
        header.addWidget(self.lasso_button)
        header.addWidget(self.paste_button)
        header.addWidget(self.type_button)
        header.addStretch(1)
        self._header_buttons = (
            self.mode_button, self.lasso_button, self.paste_button, self.type_button,
            self.edit_button, self.clear_button, self.add_button, self.settings_button, self.help_button,
            self.collapse_button,
        )
        for button in (self.edit_button, self.clear_button, self.add_button, self.settings_button,
                       self.help_button, self.collapse_button):
            header.addWidget(button)
        layout.addLayout(header)

        self.placeholder = QLabel()
        self.placeholder.setWordWrap(True)
        layout.addWidget(self.placeholder)

        self.ruby_line = RubyLine()
        self.ruby_line.token_clicked.connect(self.token_clicked)
        layout.addWidget(self.ruby_line)

        self.editor = LineEditor()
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

        for widget in (self.ruby_line, self.translation_label, self.placeholder):
            shadow = QGraphicsDropShadowEffect(widget)
            shadow.setColor(Theme.to_qcolor(Theme.SCREEN_MINER_OVERLAY_SHADOW))
            shadow.setBlurRadius(Theme.SCREEN_MINER_OVERLAY_SHADOW_BLUR)
            shadow.setOffset(Theme.SCREEN_MINER_OVERLAY_SHADOW_OFFSET)
            shadow.setEnabled(False)
            widget.setGraphicsEffect(shadow)
        # Stand in for the resize border of a window with a title bar.
        self.resize_edges = ResizeEdges(self)
        self.resize_edges.finished.connect(self._on_resized_by_hand)

    def _bind_shortcuts(self) -> None:
        def bind(keys: str, slot) -> QShortcut:
            shortcut = QShortcut(QKeySequence(keys), self)
            shortcut.activated.connect(slot)
            return shortcut

        bind("Ctrl+,", self.settings_requested.emit)
        bind("F1", self.help_requested.emit)
        bind("Ctrl+Q", self.quit_requested.emit)
        for mode, _label, keys in MODE_CHOICES:
            if keys:
                bind(keys, lambda mode=mode: self.mode_requested.emit(mode))
        bind("Esc", self._on_escape)
        bind("Ctrl+Return", self._on_ctrl_enter)
        bind("Ctrl+Enter", self._on_ctrl_enter)  # keypad
        # Plain keys, switched off while editing so they reach the text box.
        self._browse_shortcuts = [
            bind("L", self.lasso_requested.emit),
            bind("Ctrl+V", self.paste_requested.emit),
            bind("Delete", self.line_clear_requested.emit),
            bind("E", self.edit_requested.emit),
            bind("T", self.type_requested.emit),
            bind("H", self.collapse_requested.emit),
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

    def set_capture_problem(self, problem: str) -> None:
        """Without screen capture, only pasting and typing are offered."""
        self._capture_problem = problem
        self.lasso_button.setEnabled(not problem)
        self.lasso_button.setToolTip(problem or "Drag over text on screen (L)")
        self.render_state()

    def set_invisible(self, invisible: bool) -> None:
        """Transparent, frameless window that shows only the text until the mouse is over it."""
        if invisible == self._invisible:
            return
        self._invisible = invisible
        self.resize_edges.set_enabled(invisible)
        was_visible, geometry = self.isVisible(), self.geometry()
        # Start over with a new native window: Cinnamon drops "always on top" for good if the
        # old one is hidden and shown again right away.
        self.hide()
        self.destroy()
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, invisible)
        if was_visible:
            self.setGeometry(geometry)
            self.show()
        self.render_state()

    @property
    def concealed(self) -> bool:
        """Only the original and translated lines are showing."""
        return self._invisible and not self._hovered and not self.state.editing

    def _set_shown(self, widget: QWidget, shown: bool) -> None:
        """Show or hide ``widget``; a concealed one keeps its space so the lines don't move."""
        policy = widget.sizePolicy()
        policy.setRetainSizeWhenHidden(shown and self.concealed)
        widget.setSizePolicy(policy)
        widget.setVisible(shown and not self.concealed)

    def _apply_frame(self) -> None:
        """Lavender border while the window has focus; same width otherwise, so nothing shifts."""
        if self.concealed:
            background = border = "transparent"
        else:
            background = Theme.BG
            border = Theme.SCREEN_MINER_FOCUS_BORDER if self.isActiveWindow() else Theme.BG
        self.setStyleSheet(
            f"ScreenMinerWindow {{ background-color: {background};"
            f" border: {Theme.SCREEN_MINER_BORDER_WIDTH}px solid {border}; }}"
        )

    def _apply_line_colors(self) -> None:
        concealed = self.concealed
        style = Theme.get_label_style("body")
        if concealed:
            style += f" QLabel {{ color: {Theme.SCREEN_MINER_OVERLAY_TEXT}; }}"
        self.translation_label.setStyleSheet(style)
        self.placeholder.setStyleSheet(style)
        self.ruby_line.set_overlay(concealed)
        for widget in (self.ruby_line, self.translation_label, self.placeholder):
            widget.graphicsEffect().setEnabled(concealed)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange:
            self._apply_frame()

    def _set_hovered(self, hovered: bool) -> None:
        if hovered != self._hovered:
            self._hovered = hovered
            if self._invisible:
                self.render_state()

    def enterEvent(self, event):
        super().enterEvent(event)
        self._set_hovered(True)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        if not self.resize_edges.dragging:  # concealing would resize the window under the drag
            self._set_hovered(False)

    def _on_resized_by_hand(self) -> None:
        self._grow_to_fit()  # a narrower window wraps its lines
        self._set_hovered(self.isVisible() and self.geometry().contains(QCursor.pos()))

    def hideEvent(self, event):
        super().hideEvent(event)
        self._hovered = False  # no leave event arrives for a hidden window

    def paintEvent(self, _event):
        # A translucent window gets no automatic background: draw the stylesheet's.
        option = QStyleOption()
        option.initFrom(self)
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, option, QPainter(self), self)

    def mousePressEvent(self, event):
        # Without a title bar, dragging the background moves the window.
        if self._invisible and event.button() == Qt.MouseButton.LeftButton and self.windowHandle():
            self.windowHandle().startSystemMove()
            return
        super().mousePressEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.resize_edges.place()

    def apply_theme(self) -> None:
        self.lasso_button.setStyleSheet(Theme.get_button_style("primary"))
        for button in (
            self.paste_button, self.type_button, self.edit_button,
            self.clear_button, self.add_button, self.settings_button, self.help_button,
            self.collapse_button,
        ):
            button.setStyleSheet(Theme.get_button_style("ghost"))
        self.mode_button.refresh_theme("ghost")
        self.settings_button.setIcon(button_icon("settings", Theme.TEXT_SOFT, Theme.SCREEN_MINER_ICON_SIZE))
        self.settings_button.setIconSize(QSize(Theme.SCREEN_MINER_ICON_SIZE, Theme.SCREEN_MINER_ICON_SIZE))
        # Fonts are wider on some systems: never narrower than the buttons.
        needed = 2 * Theme.DIALOG_MARGIN + len(self._header_buttons) * self._header.spacing()
        for button in self._header_buttons:
            button.ensurePolished()
            needed += button.sizeHint().width()
        self.setMinimumWidth(max(Theme.SCREEN_MINER_MIN_WIDTH, needed))
        for separator in (self.top_separator, self.bottom_separator):
            separator.setStyleSheet(f"background-color: {Theme.BORDER_STRONG}; border: none;")
        self.editor.setStyleSheet(
            f"QPlainTextEdit {{ background-color: {Theme.SURFACE_ALT}; color: {Theme.TEXT};"
            f" font-size: {Theme.FONT_SIZE_HEADING}; }}"
        )
        self.render_state()

    def render_state(self) -> None:
        state = self.state
        has_line = bool(state.line) and not state.typing  # typing hides the old line
        hotkey = f" ({self._hotkey})" if self._hotkey else ""
        self.placeholder.setText(
            "Waiting for text to translate"
            if self.concealed
            else f"{self._capture_problem} Paste (Ctrl+V) or type (T) text instead." if self._capture_problem
            else f"Press Capture{hotkey}, then drag over a subtitle. Or paste (Ctrl+V) or type (T) text."
        )
        self.placeholder.setVisible(not has_line and not state.editing)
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
            self.editor.setPlaceholderText("Type text, then press Enter to translate" if state.typing else "")
            self.editor.setPlainText("" if state.typing else state.line)
            self.editor.setFocus()
        elif was_editing and not state.editing:
            self.setFocus()
        for shortcut in self._browse_shortcuts:
            shortcut.setEnabled(not state.editing)
        self.translation_label.setText("Translating…" if state.translating else state.translation)
        self.translation_label.setVisible(has_line)
        for widget in (self.top_separator, self.bottom_separator):
            self._set_shown(widget, has_line)
        for button in self._header_buttons:
            self._set_shown(button, True)
        self.edit_button.setEnabled(has_line)
        self.clear_button.setEnabled(has_line or bool(state.status))
        self.add_button.setEnabled(has_line and not state.editing)
        self.status_label.setText(state.status)
        self.status_label.setStyleSheet(Theme.get_status_text_style(state.status_kind))
        self._set_shown(self.status_label, bool(state.status))
        self._apply_frame()
        self._apply_line_colors()
        self._grow_to_fit()
        if self.concealed and not self._was_concealed:
            self._snap_to_logical_size()
        self._was_concealed = self.concealed

    def _snap_to_logical_size(self) -> None:
        """Make the native window exactly as big as what Qt paints.

        On a scaled display the window manager can leave a spare pixel row outside the
        widget. Qt never repaints it, so it keeps the frame color under a transparent
        window. Resizing away and back makes Qt set the native size again.
        """
        size = self.size()
        self.resize(size.width(), size.height() + 1)
        self.resize(size)

    def _grow_to_fit(self) -> None:
        layout = self.layout()
        layout.activate()
        needed = layout.totalHeightForWidth(self.width()) if layout.hasHeightForWidth() else layout.sizeHint().height()
        if needed > self.height():
            self.resize(self.width(), needed)

    def closeEvent(self, event):
        self.closing.emit()
        super().closeEvent(event)
