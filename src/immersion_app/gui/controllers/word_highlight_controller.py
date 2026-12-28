"""Which words are highlighted on pages and subtitles, marking them, and keeping up with Anki."""

from __future__ import annotations

import logging

from PySide6.QtCore import QObject, QTimer

from immersion_app.core.anki_snapshot import load_snapshot, save_snapshot
from immersion_app.core.known_words import WordState
from immersion_app.core.lookup_tasks import LookupTask
from immersion_app.core.word_forms import word_forms
from immersion_app.core.word_highlighter import CARDS, NEW, WordHighlighter, highlight_preferences, legend_name, word_tokens

logger = logging.getLogger(__name__)

CARDS_FRESH_FOR = 10 * 60  # seconds
AFTER_A_CARD_MS = 30_000  # cards usually come in groups; their sentences are read together


class WordHighlightController(QObject):
    def __init__(self, window, anki_analytics):
        super().__init__(window)
        self.window = window
        self.anki_analytics = anki_analytics
        anki_analytics.set_snapshot_words(load_snapshot())
        self.words = set(anki_analytics.vocabulary_seen)
        self._forms = None
        self._highlighter: WordHighlighter | None = None
        self._request_id = 0
        self._tasks: dict[int, LookupTask] = {}  # kept until their signal has arrived
        self._card_timer = QTimer(self)
        self._card_timer.setSingleShot(True)
        self._card_timer.setInterval(AFTER_A_CARD_MS)
        self._card_timer.timeout.connect(self._read_cards)
        anki_analytics.stats_changed.connect(self._update_words)
        logger.info("Highlighting %d words", len(self.words))

    def start(self, anki_service) -> None:
        """Follow changes. Call it once the widgets that show words exist."""
        self.anki_analytics.stats_changed.connect(self._on_stats_changed)
        anki_service.vocabulary_loaded.connect(self._on_vocabulary_loaded)
        self.window.known_words.changed.connect(self._on_known_changed)
        self.load_forms()

    # ---- which words -------------------------------------------------------
    @property
    def _settings(self) -> dict:
        return highlight_preferences(self.window.user_data["preferences"])

    def shows(self, word: str) -> bool:
        if self._highlighter is None:
            window, language, settings = self.window, self.window.learning_language, self._settings
            known = window.known_words
            self._highlighter = WordHighlighter(
                settings["highlight_words"], settings["highlight_skip_common"], language, self._forms, known.judge(language),
                known.marks.of(language), known.cards(language), self.words)
        return self._highlighter.shows(word)

    def rebuild(self) -> None:
        """The settings, the cards or the marks have changed."""
        self._highlighter = None
        self._read_cards_if_old()
        self.refresh()

    def refresh(self) -> None:
        window = self.window
        window.pdf_status_bar.set_highlight(legend_name(self._settings["highlight_words"]))
        if window.doc and window.current_pdf_path:
            window.pdf_controller.refresh_word_highlights()
        window.subtitle_label.set_highlighted(self.shows)

    def load_forms(self) -> None:
        """The word list of the language being learned. Until it is there, only words exactly as on the cards show."""
        self._forms = self._highlighter = None
        self._request_id += 1
        language = self.window.learning_language
        task = LookupTask(self._request_id, lambda: word_forms(language))
        task.setAutoDelete(False)
        task.signals.finished.connect(self._on_forms_loaded)
        task.signals.failed.connect(lambda request_id, _message: self._tasks.pop(request_id, None))
        self._tasks[task.request_id] = task
        self.window.thread_pool.start(task)

    def _on_forms_loaded(self, request_id: int, forms) -> None:
        self._tasks.pop(request_id, None)
        if request_id == self._request_id:
            self._forms = forms
            self.rebuild()

    # ---- cards -------------------------------------------------------------
    def _update_words(self, *_counts):
        self.words = set(self.anki_analytics.vocabulary_seen)
        self._highlighter = None

    def record_card_added(self, word_text: str) -> None:
        self.anki_analytics.record_successful_card_add(word_text)
        logger.info("Recorded a card (total cards: %d, vocabulary: %d words)",
                    self.anki_analytics.total_cards_added(), len(self.words))
        if self._needs_cards:
            self._card_timer.start()

    def _on_stats_changed(self, today_count: int, total_count: int):
        self.window.command_bar.set_stats(today_count, total_count)
        self.refresh()

    def _on_vocabulary_loaded(self, words):
        save_snapshot(words)
        self.anki_analytics.set_snapshot_words(words)  # emits stats_changed
        self._read_cards_if_old()

    @property
    def _needs_cards(self) -> bool:
        """The other choices do with the words the app has anyway."""
        return self._settings["highlight_words"] in (CARDS, NEW)

    def _read_cards_if_old(self) -> None:
        window = self.window
        if self._needs_cards and window.anki_service.is_connected and \
                window.known_words.cards_age(window.learning_language) > CARDS_FRESH_FOR:
            self._read_cards()

    def _read_cards(self) -> None:
        words = self.window.words_controller
        if not words.card_reading.running and not words.counting.running:  # a count reads them too
            words.read_cards(self.window.learning_language)

    # ---- marking -----------------------------------------------------------
    def _on_known_changed(self, language: str) -> None:
        if language == self.window.learning_language:
            self._highlighter = None
            self.refresh()

    def _selected_base(self) -> str:
        """Base form of the selected word; empty for a phrase, or while the word list loads."""
        word = self.window.selection.word
        if self._forms is None or not word:
            return ""
        tokens = word_tokens(word, self.window.learning_language, self._forms)
        return self._forms.look_up(tokens[0]).base if len(tokens) == 1 else ""

    def mark_of_selection(self) -> str | None:
        """Its mark, "" for none, or None if the selection can't be marked."""
        base = self._selected_base()
        return self.window.known_words.marks.of(self.window.learning_language).get(base, "") if base else None

    def toggle_known(self) -> None:
        self.mark(WordState(self.mark_of_selection() or WordState.KNOWN))

    def mark(self, state: WordState) -> None:
        """Mark the selected word, or remove the mark if it has this one already."""
        window, base = self.window, self._selected_base()
        if not base:
            window._set_status("Select one word to mark it.")
            return
        remove = self.mark_of_selection() == state.value
        window.known_words.mark(window.learning_language, [base], None if remove else state)
        window._set_status(f"“{base}” isn't marked any more." if remove else {
            WordState.KNOWN: f"“{base}” is marked as known.", WordState.LEARNING: f"“{base}” is marked as learning.",
            WordState.IGNORED: f"“{base}” is ignored."}[state] + " Ctrl+Z undoes this.")
        window._update_selection_panel()

    def undo_mark(self) -> None:
        if self.window.known_words.marks.undo():
            self.window._set_status("The last mark was undone.")
            self.window._update_selection_panel()
        else:
            self.window._set_status("There is no mark to undo.")
