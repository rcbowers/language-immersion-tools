"""Lookup mode screen: type a word, see translation + source context, add to Anki.

Pure presentation. All state is read from ``LookupState``; user actions are
emitted as signals and handled by ``LookupController``.
"""

from __future__ import annotations

from html import escape

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from immersion_app.core.auto_mining import render_context_neighbor_words, render_context_window
from immersion_app.core.lookup_state import LookupState, LookupStatus
from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.no_scroll_combo import NoScrollComboBox
from immersion_app.gui.widgets.shortcut_tip import set_tip
from immersion_app.gui.widgets.touch_gestures import enable_touch_scrolling

SOURCE_FILE_FILTER = "Books and subtitles (*.pdf *.epub *.srt *.vtt *.ass *.ssa);;All files (*)"


class LookupPanel(QWidget):
    """The Lookup mode page."""

    source_submitted = Signal(str)
    word_submitted = Signal(str)
    add_requested = Signal(str, str)  # (translation, sentence override or "")
    step_requested = Signal(int)
    window_adjust_requested = Signal(str)
    back_requested = Signal()
    cancel_requested = Signal()
    clear_source_requested = Signal()
    context_translation_requested = Signal()
    page_translation_requested = Signal()
    browse_context_requested = Signal(int)

    def __init__(self, state: LookupState, parent=None):
        super().__init__(parent)
        self.state = state
        self._recent_sources: list[str] = []
        self._shown_word_key: tuple | None = None
        self._translation_edited = False
        self._sentence_edited = False
        self._sentence_programmatic = False
        self._build_ui()
        self.refresh_theme()
        self.state.changed.connect(self.refresh)
        self.refresh()

    # ---- construction -----------------------------------------------------
    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        enable_touch_scrolling(self.scroll_area)
        outer.addWidget(self.scroll_area)
        page = QWidget()
        self.scroll_area.setWidget(page)
        sides = QHBoxLayout(page)
        column = QWidget()
        column.setMaximumWidth(Theme.LOOKUP_WIDTH)
        sides.addStretch(1)
        sides.addWidget(column, 100)
        sides.addStretch(1)
        layout = QVBoxLayout(column)
        layout.setContentsMargins(Theme.DIALOG_MARGIN, Theme.DIALOG_MARGIN, Theme.DIALOG_MARGIN, Theme.DIALOG_MARGIN)
        layout.setSpacing(Theme.DIALOG_SPACING)

        header = QHBoxLayout()
        self.title_label = QLabel("Look up a word")
        header.addWidget(self.title_label)
        header.addStretch(1)
        self.back_button = QPushButton("Back")
        self.back_button.clicked.connect(self.back_requested.emit)
        header.addWidget(self.back_button)
        layout.addLayout(header)

        self.word_edit = QLineEdit()
        self.word_edit.setPlaceholderText("Type a word and press Enter")
        self.word_edit.setAccessibleName("Word to look up")
        self.word_edit.returnPressed.connect(self._submit_word)
        layout.addWidget(self.word_edit)
        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        self.suggestions_combo = NoScrollComboBox()
        self.suggestions_combo.setAccessibleName("Similar words")
        self.suggestions_combo.activated.connect(self._suggestion_selected)
        layout.addWidget(self.suggestions_combo)

        self._build_source(layout)
        self._build_card(layout)
        layout.addStretch(1)

    def _build_source(self, layout):
        """Where example sentences come from: one line, which opens to a file box."""
        line = QHBoxLayout()
        self.source_status_label = QLabel("")
        self.source_status_label.setWordWrap(True)
        line.addWidget(self.source_status_label, 1)
        self.source_button = QPushButton("")
        self.source_button.clicked.connect(self._toggle_source_box)
        line.addWidget(self.source_button)
        self.clear_source_button = QPushButton("Remove")
        self.clear_source_button.setToolTip("Stop using this book or these subtitles")
        self.clear_source_button.clicked.connect(self._clear_source)
        line.addWidget(self.clear_source_button)
        layout.addLayout(line)

        self.source_box = QWidget()
        box = QVBoxLayout(self.source_box)
        box.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.source_edit = QLineEdit()
        self.source_edit.setPlaceholderText("A PDF, EPUB or subtitle file, or the address of a web page")
        self.source_edit.setAccessibleName("Book, subtitles or web page")
        self.source_edit.returnPressed.connect(self._submit_source)
        row.addWidget(self.source_edit, stretch=1)
        self.browse_button = QPushButton("Browse…")
        self.browse_button.clicked.connect(self._browse)
        row.addWidget(self.browse_button)
        self.load_button = QPushButton("Use")
        self.load_button.clicked.connect(self._submit_source)
        row.addWidget(self.load_button)
        box.addLayout(row)
        self.recent_combo = NoScrollComboBox()
        self.recent_combo.setAccessibleName("Used before")
        self.recent_combo.activated.connect(self._on_recent_activated)
        box.addWidget(self.recent_combo)
        self.source_box.hide()
        layout.addWidget(self.source_box)

    def _build_card(self, layout):
        """The translation, then the example sentence once there is one."""
        self.result_box = QWidget()
        box = QVBoxLayout(self.result_box)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(Theme.DIALOG_SPACING)
        self.translation_caption = QLabel("Translation")
        box.addWidget(self.translation_caption)
        self.translation_edit = QLineEdit()
        self.translation_edit.setAccessibleName("Translation")
        self.translation_edit.textEdited.connect(self._on_translation_edited)
        box.addWidget(self.translation_edit)
        self.duplicate_label = QLabel("")
        box.addWidget(self.duplicate_label)
        self._build_context(box)
        add_row = QHBoxLayout()
        add_row.addStretch(1)
        self.skip_button = QPushButton("Skip this word")
        self.skip_button.clicked.connect(self.cancel_requested.emit)
        add_row.addWidget(self.skip_button)
        self.add_button = QPushButton("Add to Anki")
        set_tip(self.add_button, "Add the card ({add-card})")
        self.add_button.clicked.connect(self.request_add)
        add_row.addWidget(self.add_button)
        box.addLayout(add_row)
        layout.addWidget(self.result_box)

    def _build_context(self, layout):
        self.context_box = QWidget()
        box = QVBoxLayout(self.context_box)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(Theme.DIALOG_SPACING)
        nav = QHBoxLayout()
        self.context_caption = QLabel("Example sentence")
        nav.addWidget(self.context_caption)
        self.occurrence_label = QLabel("")
        nav.addWidget(self.occurrence_label)
        nav.addStretch(1)
        self.prev_button = QPushButton("Previous")
        set_tip(self.prev_button, "Previous example ({previous-match})")
        self.prev_button.clicked.connect(lambda: self.step_requested.emit(-1))
        self.next_button = QPushButton("Next")
        set_tip(self.next_button, "Next example ({next-match})")
        self.next_button.clicked.connect(lambda: self.step_requested.emit(1))
        nav.addWidget(self.prev_button)
        nav.addWidget(self.next_button)
        box.addLayout(nav)
        self.context_label = QLabel("")
        self.context_label.setWordWrap(True)
        self.context_label.setTextFormat(Qt.TextFormat.RichText)
        box.addWidget(self.context_label)

        trim = QHBoxLayout()
        self.window_buttons: dict[str, QPushButton] = {}
        self.trim_captions = []
        for caption, buttons in (
            ("Start", (("start_backward", "+", "One more word at the start ({start-earlier})"),
                       ("start_forward", "−", "One word less at the start ({start-later})"))),
            ("End", (("end_forward", "+", "One more word at the end ({end-later})"),
                     ("end_backward", "−", "One word less at the end ({end-earlier})"))),
        ):
            label = QLabel(caption)
            self.trim_captions.append(label)
            trim.addWidget(label)
            for direction, text, tip in buttons:
                button = QPushButton(text)
                set_tip(button, tip)
                button.clicked.connect(lambda _checked=False, d=direction: self.window_adjust_requested.emit(d))
                self.window_buttons[direction] = button
                trim.addWidget(button)
        trim.addStretch(1)
        box.addLayout(trim)

        self.sentence_caption = QLabel("Sentence on the card")
        box.addWidget(self.sentence_caption)
        self.sentence_edit = QPlainTextEdit()
        self.sentence_edit.setAccessibleName("Sentence on the card")
        self.sentence_edit.setTabChangesFocus(True)
        self.sentence_edit.setFixedHeight(Theme.SCREEN_MINER_EDITOR_HEIGHT)
        self.sentence_edit.textChanged.connect(self._on_sentence_text_changed)
        box.addWidget(self.sentence_edit)

        reference_row = QHBoxLayout()
        self.context_translate_button = QPushButton("Translate sentence")
        self.page_translate_button = QPushButton("Translate page")
        self.previous_sentence_button = QPushButton("Sentence before")
        self.previous_sentence_button.setToolTip("Read the sentence before this one, with its translation")
        self.next_sentence_button = QPushButton("Sentence after")
        self.next_sentence_button.setToolTip("Read the sentence after this one, with its translation")
        self.context_translate_button.clicked.connect(self.context_translation_requested.emit)
        self.page_translate_button.clicked.connect(self.page_translation_requested.emit)
        self.previous_sentence_button.clicked.connect(lambda: self.browse_context_requested.emit(-1))
        self.next_sentence_button.clicked.connect(lambda: self.browse_context_requested.emit(1))
        for button in (self.context_translate_button, self.page_translate_button,
                       self.previous_sentence_button, self.next_sentence_button):
            reference_row.addWidget(button)
        reference_row.addStretch(1)
        box.addLayout(reference_row)
        self.reference_edit = QPlainTextEdit()
        self.reference_edit.setReadOnly(True)
        self.reference_edit.setTabChangesFocus(True)
        self.reference_edit.setAccessibleName("Translation to read, not on the card")
        self.reference_edit.setMaximumHeight(Theme.LOOKUP_REFERENCE_HEIGHT)
        box.addWidget(self.reference_edit)
        layout.addWidget(self.context_box)


    # ---- theme ------------------------------------------------------------
    def refresh_theme(self):
        self.setStyleSheet(f"QWidget {{ background-color: {Theme.BG}; }}")
        self.scroll_area.setStyleSheet("QScrollArea { border: none; }" + Theme.get_scrollbar_style())
        self.title_label.setStyleSheet(Theme.get_label_style("heading"))
        self.source_status_label.setStyleSheet(Theme.get_label_style("muted"))
        for label in (self.translation_caption, self.context_caption, self.sentence_caption, self.occurrence_label,
                      *self.trim_captions):
            label.setStyleSheet(Theme.get_label_style("caption"))
        self.context_label.setStyleSheet(Theme.get_label_style("body"))
        for edit in (self.source_edit, self.word_edit, self.translation_edit):
            edit.setStyleSheet(Theme.get_input_style())
        self.sentence_edit.setStyleSheet(
            f"QPlainTextEdit {{ background-color: {Theme.SURFACE_ALT}; color: {Theme.TEXT};"
            f" border: 1px solid {Theme.BORDER}; border-radius: 6px; padding: 6px 12px;"
            f" font-family: {Theme.FONT_FAMILY}, {Theme.FONT_FALLBACK}; font-size: 13px; }}"
        )
        self.recent_combo.setStyleSheet(Theme.get_combo_style())
        self.suggestions_combo.setStyleSheet(Theme.get_combo_style())
        self.reference_edit.setStyleSheet(Theme.get_input_style())
        self.add_button.setStyleSheet(Theme.get_button_style("primary"))
        for button in (self.browse_button, self.load_button, self.back_button, self.prev_button, self.next_button,
                       self.skip_button, self.context_translate_button, self.page_translate_button,
                       self.previous_sentence_button, self.next_sentence_button):
            button.setStyleSheet(Theme.get_button_style("secondary"))
        for button in (self.source_button, self.clear_source_button, *self.window_buttons.values()):
            button.setStyleSheet(Theme.get_button_style("ghost"))
        self.refresh()

    # ---- public API -------------------------------------------------------
    def set_recent_sources(self, sources: list[str]):
        self._recent_sources = list(sources)
        self.recent_combo.blockSignals(True)
        self.recent_combo.clear()
        self.recent_combo.addItem("Used before…")
        for source in self._recent_sources:
            self.recent_combo.addItem(source)
        self.recent_combo.setVisible(bool(self._recent_sources))
        self.recent_combo.blockSignals(False)

    def focus_word(self):
        self.word_edit.setFocus()
        self.word_edit.selectAll()

    def request_add(self):
        """Emit ``add_requested`` with the (possibly edited) translation and sentence."""
        override = self.sentence_edit.toPlainText().strip() if self._sentence_edited else ""
        self.add_requested.emit(self.translation_edit.text(), override)

    def reset_for_next_word(self):
        """After a card was added: clear the lookup and get ready for the next word."""
        self.word_edit.clear()
        self.state.clear_lookup()
        self.focus_word()

    # ---- user actions -----------------------------------------------------
    def _toggle_source_box(self):
        self.source_box.setVisible(self.source_box.isHidden())
        if not self.source_box.isHidden():
            self.source_edit.setFocus()
            self.source_edit.selectAll()

    def _clear_source(self):
        self.source_edit.clear()
        self.clear_source_requested.emit()

    def _submit_source(self):
        self.source_submitted.emit(self.source_edit.text())

    def _submit_word(self):
        self.word_submitted.emit(self.word_edit.text())

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a book or subtitles", self.source_edit.text(), SOURCE_FILE_FILTER)
        if path:
            self.source_edit.setText(path)
            self.source_submitted.emit(path)

    def _on_recent_activated(self, index: int):
        if index <= 0 or index > len(self._recent_sources):
            return
        path = self._recent_sources[index - 1]
        self.source_edit.setText(path)
        self.source_submitted.emit(path)

    def _suggestion_selected(self, index):
        if index > 0:
            word = self.suggestions_combo.itemText(index)
            self.word_edit.setText(word)
            self.word_submitted.emit(word)

    def _on_translation_edited(self, _text: str):
        self._translation_edited = True
        self.refresh()

    def _on_sentence_text_changed(self):
        if not self._sentence_programmatic:
            self._sentence_edited = True

    # ---- rendering from state --------------------------------------------
    def refresh(self):
        state = self.state
        busy = state.status in (LookupStatus.LOADING_SOURCE, LookupStatus.TRANSLATING)

        source = state.source
        if source is not None:
            if self.source_edit.text().strip() != source.path:
                self.source_edit.setText(source.path)
            self.source_status_label.setText(f"Example sentences come from {source.label}.")
        elif state.status == LookupStatus.LOADING_SOURCE:
            self.source_status_label.setText(state.message)
        else:
            self.source_status_label.setText("Cards get no example sentence until you choose a book or subtitles.")

        self.suggestions_combo.blockSignals(True)
        self.suggestions_combo.clear()
        self.suggestions_combo.addItem("Did you mean…")
        self.suggestions_combo.addItems(list(state.suggestions))
        self.suggestions_combo.setVisible(bool(state.suggestions))
        self.suggestions_combo.blockSignals(False)
        if self.reference_edit.toPlainText() != state.reference:
            self.reference_edit.setPlainText(state.reference)
        self.reference_edit.setVisible(bool(state.reference))
        self.clear_source_button.setVisible(source is not None)
        self.source_button.setText("Change…" if source is not None else "Find example sentences in a book…")
        self.result_box.setVisible(state.has_result)
        self.context_box.setVisible(state.selected_candidate is not None)
        self.previous_sentence_button.setEnabled(source is not None and state.status != LookupStatus.LOADING_SOURCE)
        self.next_sentence_button.setEnabled(self.previous_sentence_button.isEnabled())

        # A new lookup (different word/result) resets the manual-edit flags.
        key = (state.word, state.candidates)
        if key != self._shown_word_key:
            self._shown_word_key = key
            self._translation_edited = False
            self._sentence_edited = False

        if not self._translation_edited and self.translation_edit.text() != state.translation:
            self.translation_edit.setText(state.translation)

        candidate = state.selected_candidate
        bounds = state.selected_bounds
        if candidate is not None and bounds is not None:
            before, after = render_context_neighbor_words(candidate, bounds)
            context = render_context_window(candidate, bounds)
            self.context_label.setText(self._context_html(candidate.matched_text, before, context, after))
            self.occurrence_label.setText(
                f"{state.selected_index + 1} of {len(state.candidates)}  ·  {candidate.location}"
            )
        else:
            self.context_label.setText("")
            self.occurrence_label.setText("")

        if not self._sentence_edited:
            self._sentence_programmatic = True
            self.sentence_edit.setPlainText(render_context_window(candidate, bounds) if candidate and bounds else "")
            self._sentence_programmatic = False

        has_matches = candidate is not None
        self.context_translate_button.setEnabled(has_matches or state.reference_index is not None)
        self.page_translate_button.setEnabled(bool(source and source.source_type in ("pdf", "epub") and (has_matches or state.reference_index is not None)))
        many = len(state.candidates) > 1
        self.prev_button.setEnabled(many)
        self.next_button.setEnabled(many)
        for button in self.window_buttons.values():
            button.setEnabled(has_matches)

        self._refresh_status(state, busy)
        can_add = state.status in (LookupStatus.READY, LookupStatus.ERROR, LookupStatus.TRANSLATING) and state.has_result and state.has_word and bool(self.translation_edit.text().strip())
        self.add_button.setEnabled(can_add)
        self.load_button.setEnabled(state.status != LookupStatus.LOADING_SOURCE)
        self.word_edit.setEnabled(state.status != LookupStatus.LOADING_SOURCE)

    def _refresh_status(self, state: LookupState, busy: bool):
        if state.status == LookupStatus.ERROR:
            self.status_label.setText(state.message)
            self.status_label.setStyleSheet(Theme.get_status_text_style("error"))
        elif busy:
            self.status_label.setText(state.message)
            self.status_label.setStyleSheet(Theme.get_status_text_style("muted"))
        elif state.status == LookupStatus.READY and not state.candidates:
            # Without a book the line about example sentences already says it.
            self.status_label.setText(
                f"“{state.word}” isn't in {state.source.label}. The card gets no example sentence." if state.source else "")
            self.status_label.setStyleSheet(Theme.get_status_text_style("warning"))
        else:
            self.status_label.setText("")
        self.status_label.setVisible(bool(self.status_label.text()))
        if state.status == LookupStatus.READY and state.duplicate:
            self.duplicate_label.setText(f"“{state.word}” is already in your deck. You can still add it.")
            self.duplicate_label.setStyleSheet(Theme.get_status_text_style("warning"))
        else:
            self.duplicate_label.setText("")
        self.duplicate_label.setVisible(bool(self.duplicate_label.text()))

    @staticmethod
    def _context_html(matched: str, before: str, context: str, after: str) -> str:
        def dim(text: str) -> str:
            return f'<span style="color: {Theme.TEXT_MUTED};">{escape(text)}</span>' if text else ""

        body = escape(context)
        needle = escape(matched)
        body = body.replace(needle, f'<span style="color: {Theme.DANGER};"><b>[{needle}]</b></span>', 1)
        return " ".join(part for part in (dim(before), body, dim(after)) if part)
