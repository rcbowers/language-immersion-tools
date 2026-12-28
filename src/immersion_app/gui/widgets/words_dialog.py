"""*Words in this book*: choosing a source, following the count, and the result."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QLineEdit, QMenu, QProgressBar, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from immersion_app.core.book_words import ALL, NAMES, BookWord
from immersion_app.core.known_words import Summary, WordState, band_name
from immersion_app.core.word_count_service import CountStatus
from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.screen_fit import resize_to_fit
from immersion_app.gui.widgets.known_choices_panel import KnownChoicesPanel
from immersion_app.gui.widgets.no_scroll_combo import NoScrollComboBox
from immersion_app.gui.widgets.word_histogram import WordHistogram
from immersion_app.gui.widgets.word_table import WordTable
from immersion_app.gui.widgets.wrapped_label import WrappedLabel

STEPS = (("prepare", "Getting ready"), ("read", "Reading the text and finding base forms"),
         ("cards", "Getting your cards from Anki"), ("done", "Comparing"))
LISTS = ((WordState.NEW.value, "New words"), (WordState.LEARNING.value, "Words I'm learning"),
         (WordState.KNOWN.value, "Known words"), (WordState.IGNORED.value, "Ignored words"),
         (NAMES, "Names (not counted)"), (ALL, "All words"))
# (button text, key, state, tooltip)
MARKS = (("Known", "K", WordState.KNOWN, "I know this word (K)"),
         ("Learning", "L", WordState.LEARNING, "I'm learning this word (L)"),
         ("Ignore", "I", WordState.IGNORED, "Leave this word out, for example a name (I)"),
         ("Clear", "C", None, "Remove the mark, so your cards and choices decide again (C)"))
SEARCH_DELAY_MS = 150


def _time_left(seconds: int) -> str:
    return "less than a minute left" if seconds < 50 else f"about {max(1, round(seconds / 60))} min left"


class _Page(QWidget):
    """A few lines in the middle of the window."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.column = QWidget()
        self.column.setFixedWidth(Theme.WORDS_STEPS_WIDTH)
        self.lines = QVBoxLayout(self.column)
        self.lines.setSpacing(Theme.DIALOG_SPACING)
        self.title = WrappedLabel("")
        self.lines.addWidget(self.title)
        outer = QVBoxLayout(self)
        outer.addStretch(2)
        outer.addWidget(self.column, 0, Qt.AlignmentFlag.AlignHCenter)
        outer.addStretch(3)

    def add_buttons(self, *buttons: QPushButton) -> None:
        row = QHBoxLayout()
        for button in buttons:
            button.setAutoDefault(False)
            row.addWidget(button)
        row.addStretch(1)
        self.lines.addLayout(row)


class WordsDialog(QDialog):
    file_requested = Signal()
    folder_requested = Signal()
    cancel_requested = Signal()
    retry_requested = Signal()
    list_changed = Signal()  # another list, bar or search
    mark_requested = Signal(object, object)  # (base forms, WordState or None)
    undo_requested = Signal()
    export_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Words in a book or show")
        resize_to_fit(self, Theme.WORDS_DIALOG_WIDTH, Theme.WORDS_DIALOG_HEIGHT)
        self.stack = QStackedWidget()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*[Theme.DIALOG_MARGIN] * 4)
        layout.addWidget(self.stack)
        self._primary: list[QPushButton] = []
        self._secondary: list[QPushButton] = []
        self._build_choose()
        self._build_progress()
        self._build_problem()
        self._build_results()
        self.refresh_theme()

    def _button(self, text: str, signal=None, primary: bool = False, tip: str = "") -> QPushButton:
        button = QPushButton(text)
        button.setAutoDefault(False)
        button.setToolTip(tip)
        if signal is not None:
            button.clicked.connect(lambda: signal.emit())
        (self._primary if primary else self._secondary).append(button)
        return button

    # ---- choosing --------------------------------------------------------
    def _build_choose(self) -> None:
        self.choose_page = page = _Page()
        page.title.setText("How many of its words do you know?")
        self.choose_text = WrappedLabel(
            "Choose a book, a video with subtitles, or a folder with the subtitles of a whole show. "
            "The app counts its different words and compares them with what you know.")
        page.lines.addWidget(self.choose_text)
        page.add_buttons(self._button("Book, video or subtitles…", self.file_requested, primary=True),
                         self._button("Folder of episodes…", self.folder_requested))
        self.stack.addWidget(page)

    def show_choose(self) -> None:
        self.stack.setCurrentWidget(self.choose_page)

    # ---- counting --------------------------------------------------------
    def _build_progress(self) -> None:
        self.progress_page = page = _Page()
        self.step_labels = {step: QLabel("") for step, _text in STEPS}
        for label in self.step_labels.values():
            page.lines.addWidget(label)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setAccessibleName("Progress")
        self.progress_detail = WrappedLabel("")
        page.lines.addWidget(self.bar)
        page.lines.addWidget(self.progress_detail)
        self.keep_reading_button = self._button("Keep reading", primary=True, tip="Close this window. Counting goes on, and you get a message")
        self.keep_reading_button.clicked.connect(self.close)
        page.add_buttons(self.keep_reading_button, self._button("Cancel", self.cancel_requested))
        self.stack.addWidget(page)

    def show_progress(self, title: str, status: CountStatus) -> None:
        self.progress_page.title.setText(f"Counting the words of “{title}”")
        order = [step for step, _text in STEPS]
        now = order.index(status.step) if status.step in order else 0
        for index, (step, text) in enumerate(STEPS):
            label = self.step_labels[step]
            if index == now and status.total:
                text += f" ({min(status.done + (step == 'read'), status.total):,} of {status.total:,})"
            label.setText(f"{'✓' if index < now else '●' if index == now else '○'}  {text}")
            label.setStyleSheet(Theme.get_label_style("body" if index == now else "muted")
                                + f"QLabel {{ font-size: {Theme.FONT_SIZE_BODY}; }}")
        # Never backwards, and never still at zero: an empty total shows a moving bar.
        self.bar.setRange(0, status.total)
        self.bar.setValue(status.done)
        detail = status.detail if status.step == "read" else ""
        if status.slow:
            detail = f"{detail}\nThis part takes longer than usual. You can wait, or cancel and go on later from here.".strip()
        elif status.seconds_left is not None:
            detail = f"{detail} · {_time_left(status.seconds_left)}".lstrip(" ·")
        self.progress_detail.setText(detail)
        self.stack.setCurrentWidget(self.progress_page)

    # ---- problems --------------------------------------------------------
    def _build_problem(self) -> None:
        self.problem_page = page = _Page()
        self.problem_text = WrappedLabel("")
        page.lines.addWidget(self.problem_text)
        self.retry_button = self._button("Try again", self.retry_requested, primary=True)
        page.add_buttons(self.retry_button, self._button("Book, video or subtitles…", self.file_requested),
                         self._button("Folder of episodes…", self.folder_requested))
        self.stack.addWidget(page)

    def show_problem(self, title: str, text: str) -> None:
        self.problem_page.title.setText(title)
        self.problem_text.setText(text)
        self.stack.setCurrentWidget(self.problem_page)

    # ---- the result ------------------------------------------------------
    def _build_results(self) -> None:
        self.results_page = QWidget()
        layout = QVBoxLayout(self.results_page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(Theme.DIALOG_SPACING)

        top = QHBoxLayout()
        self.source_label = QLabel("")
        self.source_label.setTextFormat(Qt.TextFormat.PlainText)
        self.other_button = self._button("Another book or show ▾")
        self.other_menu = QMenu(self)
        self.other_menu.addAction("Book, video or subtitles…", self.file_requested.emit)
        self.other_menu.addAction("Folder of episodes…", self.folder_requested.emit)
        self.other_button.clicked.connect(
            lambda: self.other_menu.popup(self.other_button.mapToGlobal(self.other_button.rect().bottomLeft())))
        top.addWidget(self.source_label, 1)
        top.addWidget(self.other_button)
        layout.addLayout(top)

        middle = QHBoxLayout()
        middle.setSpacing(20)
        left = QVBoxLayout()
        self.headline = QLabel("")
        self.subline = QLabel("")
        self.notice = WrappedLabel("")
        self.histogram_title = QLabel("How common its words are in the language")
        self.histogram = WordHistogram()
        for part in (self.headline, self.subline, self.notice):
            left.addWidget(part)
        left.addStretch(1)
        left.addWidget(self.histogram_title)
        left.addWidget(self.histogram)
        self.choices = KnownChoicesPanel()
        middle.addLayout(left, 1)
        middle.addWidget(self.choices)
        layout.addLayout(middle)

        tools = QHBoxLayout()
        self.list_combo = NoScrollComboBox()
        self.list_combo.setAccessibleName("Which words to list")
        for key, name in LISTS:
            self.list_combo.addItem(name, key)
        self.band_button = self._button("", tip="Show words of any rank again")
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search")
        self.search.setAccessibleName("Search the words")
        self.search.setClearButtonEnabled(True)
        self.count_label = QLabel("")
        tools.addWidget(self.list_combo)
        tools.addWidget(self.band_button)
        tools.addWidget(self.search, 1)
        tools.addWidget(self.count_label)
        layout.addLayout(tools)

        self.table = WordTable()
        self.empty_label = WrappedLabel("")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.empty_label, 1)

        bottom = QHBoxLayout()
        self.mark_label = QLabel("Mark as")
        bottom.addWidget(self.mark_label)
        self.mark_buttons: dict[object, QPushButton] = {}
        for text, key, state, tip in MARKS:
            button = self._button(text, tip=tip)
            button.clicked.connect(lambda _checked=False, state=state: self._mark(state))
            QShortcut(QKeySequence(key), self.table, activated=lambda state=state: self._mark(state),
                      context=Qt.ShortcutContext.WidgetShortcut)
            self.mark_buttons[state] = button
            bottom.addWidget(button)
        self.undo_button = self._button("Undo", self.undo_requested)
        QShortcut(QKeySequence.StandardKey.Undo, self.results_page, activated=self.undo_requested.emit,
                  context=Qt.ShortcutContext.WidgetWithChildrenShortcut)
        bottom.addWidget(self.undo_button)
        bottom.addStretch(1)
        self.export_button = self._button("Export list…", self.export_requested, tip="Save the words listed here as a CSV file")
        bottom.addWidget(self.export_button)
        close = self._button("Close")
        close.clicked.connect(self.close)
        bottom.addWidget(close)
        layout.addLayout(bottom)
        self.stack.addWidget(self.results_page)

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(SEARCH_DELAY_MS)
        self._search_timer.timeout.connect(self.list_changed.emit)
        self.search.textChanged.connect(lambda _text: self._search_timer.start())
        self.list_combo.activated.connect(self._on_list_chosen)
        self.histogram.band_chosen.connect(self._on_band_chosen)
        self.band_button.clicked.connect(lambda: self._on_band_chosen(None))
        self.table.selectionModel().selectionChanged.connect(lambda *_: self._update_buttons())
        self._on_band_chosen(None)

    def wanted(self) -> tuple[str, int | None, str]:
        """The list to show: (which, bar, search)."""
        return self.list_combo.currentData(), self.histogram.band, self.search.text()

    def reset_list(self) -> None:
        """New words of any rank, for another book."""
        self.list_combo.setCurrentIndex(0)
        self.search.clear()
        self._on_band_chosen(None)

    def show_results(self, title: str, summary: Summary, *, show: bool, notice: str = "", other_language: bool = False,
                     nothing_known: bool = False) -> None:
        """``show=False`` updates the page without leaving another one. ``nothing_known``: there is nothing to compare with."""
        self.source_label.setText(title)
        if nothing_known:
            self.headline.setText(f"{summary.total:,} different words")
            self.subline.setText("To see how many of them you know, open Anki or choose on the right what counts as known.")
        else:
            self.headline.setText(f"You know {summary.percent}% of the words")
            self.subline.setText(f"{summary.known:,} of {summary.total:,} different words. "
                                 "All forms of a word count as one, and names aren't counted.")
        self.notice.setText(notice)
        self.notice.setVisible(bool(notice))
        self.notice.setStyleSheet(Theme.get_status_text_style("warning" if other_language else "muted"))
        self.histogram.set_summary(summary)
        if show:
            self.stack.setCurrentWidget(self.results_page)

    def show_words(self, words: list[BookWord]) -> None:
        self.table.set_words(words)
        self.table.setVisible(bool(words))
        self.empty_label.setVisible(not words)
        which, band, search = self.wanted()
        self.empty_label.setText("No words match." if search or band is not None else {
            WordState.NEW.value: "No new words. You know or are learning all of them.",
            WordState.LEARNING.value: "None of its words are on a card that doesn't count yet.",
            WordState.KNOWN.value: "None of its words count as known. Choose what to count at the top right.",
            WordState.IGNORED.value: "You haven't ignored any of its words.",
        }.get(which, "There are none."))
        self.count_label.setText("1 word" if len(words) == 1 else f"{len(words):,} words")
        self.export_button.setEnabled(bool(words))
        self._update_buttons()

    def set_can_undo(self, can_undo: bool) -> None:
        self.undo_button.setEnabled(can_undo)

    def _on_list_chosen(self, _index: int) -> None:
        self.list_changed.emit()

    def _on_band_chosen(self, band: int | None) -> None:
        self.histogram.set_band(band)
        self.band_button.setText("" if band is None else f"{band_name(band)}  ×")
        self.band_button.setVisible(band is not None)
        self.list_changed.emit()

    def _mark(self, state) -> None:
        if words := self.table.selected_words():
            self.mark_requested.emit([word.base for word in words], state)

    def _update_buttons(self) -> None:
        selected = self.table.selectionModel().hasSelection() and bool(self.table.words.words)
        for button in self.mark_buttons.values():
            button.setEnabled(selected)

    # ---- looks -----------------------------------------------------------
    def refresh_theme(self) -> None:
        self.setStyleSheet(Theme.get_dialog_style())
        for button in self._primary:
            button.setStyleSheet(Theme.get_button_style("primary"))
        for button in self._secondary:
            button.setStyleSheet(Theme.get_button_style("secondary"))
        for page in (self.choose_page, self.progress_page, self.problem_page):
            page.title.setStyleSheet(Theme.get_label_style("heading"))
        for label in (self.choose_text, self.problem_text):
            label.setStyleSheet(Theme.get_label_style("body"))
        self.progress_detail.setStyleSheet(Theme.get_status_text_style("muted"))
        self.bar.setStyleSheet(Theme.get_progress_style())
        self.source_label.setStyleSheet(Theme.get_label_style("subhead"))
        self.headline.setStyleSheet(Theme.get_label_style("title"))
        self.histogram_title.setStyleSheet(Theme.get_label_style("subhead"))
        for label in (self.subline, self.empty_label, self.count_label, self.mark_label):
            label.setStyleSheet(Theme.get_status_text_style("muted"))
        self.list_combo.setStyleSheet(Theme.get_combo_style())
        self.search.setStyleSheet(Theme.get_input_style())
        self.other_menu.setStyleSheet(Theme.get_menu_style())
        self.choices.refresh_theme()
        self.table.refresh_theme()
        self.histogram.update()
