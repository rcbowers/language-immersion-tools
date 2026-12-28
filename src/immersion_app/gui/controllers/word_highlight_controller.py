"""Which words are highlighted on pages and subtitles, and keeping them up to date with Anki."""

from __future__ import annotations

import logging

from PySide6.QtCore import QObject

from immersion_app.core.anki_snapshot import load_snapshot, save_snapshot

logger = logging.getLogger(__name__)


class WordHighlightController(QObject):
    def __init__(self, window, anki_analytics):
        super().__init__(window)
        self.window = window
        self.anki_analytics = anki_analytics
        anki_analytics.set_snapshot_words(load_snapshot())
        self.words = set(anki_analytics.vocabulary_seen)
        anki_analytics.stats_changed.connect(self._update_words)
        logger.info("Highlighting %d words", len(self.words))

    def start(self, anki_service) -> None:
        """Follow changes. Call it once the widgets that show words exist."""
        self.anki_analytics.stats_changed.connect(self._on_stats_changed)
        anki_service.vocabulary_loaded.connect(self._on_vocabulary_loaded)

    def _update_words(self, *_counts):
        self.words = set(self.anki_analytics.vocabulary_seen)

    def record_card_added(self, word_text: str) -> None:
        self.anki_analytics.record_successful_card_add(word_text)
        logger.info("Recorded a card (total cards: %d, vocabulary: %d words)",
                    self.anki_analytics.total_cards_added(), len(self.words))

    def _on_stats_changed(self, today_count: int, total_count: int):
        self.window.command_bar.set_stats(today_count, total_count)
        self.refresh()

    def _on_vocabulary_loaded(self, words):
        save_snapshot(words)
        self.anki_analytics.set_snapshot_words(words)  # emits stats_changed

    def refresh(self) -> None:
        if self.window.doc and self.window.current_pdf_path:
            self.window.pdf_controller.refresh_word_highlights()
        self.window.subtitle_label.set_vocabulary_seen(self.words)
