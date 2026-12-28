"""*Words in this book*: opens a source, follows the count, and applies what the user counts as known."""

from __future__ import annotations

import logging
import os
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QFileDialog, QMessageBox

from immersion_app.core.book_words import BookWords, percent_known, write_csv
from immersion_app.core.card_words import fetch_decks_and_fields
from immersion_app.core.known_words import WordState
from immersion_app.core.known_words_state import KnownWordsState
from immersion_app.core.language_config import get_language_label
from immersion_app.core.lookup_tasks import LookupTask
from immersion_app.core.mode import WorkspaceMode
from immersion_app.core.recent_files import get_recent_files
from immersion_app.core.word_count_job import load_result
from immersion_app.core.word_count_service import CountStatus, WordCountService
from immersion_app.core.word_import import read_word_file, write_marks
from immersion_app.gui.controllers.workspace_controller import DOCUMENT_SUFFIXES, VIDEO_SUFFIXES
from immersion_app.gui.widgets.known_choices_panel import CardSourcesDialog
from immersion_app.gui.widgets.words_dialog import WordsDialog
from immersion_app.media.subtitle_parser import SUBTITLE_SUFFIXES

logger = logging.getLogger(__name__)

CARDS_FRESH_FOR = 10 * 60  # seconds before opening the page reads the cards again
_PATTERNS = " ".join(f"*{suffix}" for suffix in (*DOCUMENT_SUFFIXES, *VIDEO_SUFFIXES, *SUBTITLE_SUFFIXES))
CRASHED = ("Counting stopped unexpectedly. What was finished is kept, so trying again goes on from there.\n\n"
           "If it keeps happening, use “Report a problem” in the Tools menu.")


class WordsController(QObject):
    def __init__(self, window, known: KnownWordsState, thread_pool):
        super().__init__(window)
        self.window, self.known, self.thread_pool = window, known, thread_pool
        self.book = BookWords(known, self)
        self.counting = WordCountService(self)
        self.card_reading = WordCountService(self)  # only the cards, when the book is already counted
        self.dialog: WordsDialog | None = None
        self.sources_dialog: CardSourcesDialog | None = None
        self._title = ""  # of what is being opened or counted
        self._cards_problem = ""
        self._ready = False  # counted while the page was closed, not looked at yet
        self._request_id = 0
        self._tasks: dict[int, LookupTask] = {}  # kept until their signal has arrived
        self._then: dict[int, tuple] = {}
        self._percents_id = 0
        self._percent_tasks: dict[int, LookupTask] = {}
        known.changed.connect(lambda _language: self.show_library_percents())
        self.book.changed.connect(self._show_book)
        self.counting.progress.connect(self._on_progress)
        self.counting.finished.connect(self._on_counted)
        self.card_reading.finished.connect(self._on_cards_read)
        window.command_bar.task_clicked.connect(self.show)

    # ---- opening ---------------------------------------------------------
    def open_current(self) -> None:
        """The words of the open book or video, else what was counted last, else a choice."""
        source, title = self._current_source()
        if source:
            self.open(source, title)
        else:
            self.show()

    def _current_source(self) -> tuple[str, str]:
        window, mode = self.window, self.window.mode_manager.current_mode
        if mode == WorkspaceMode.PDF and window.current_pdf_path:
            return window.current_pdf_path, Path(window.current_pdf_path).stem
        if mode == WorkspaceMode.VIDEO and window.current_video_path:
            return window.current_srt_path or window.current_video_path, Path(window.current_video_path).stem
        return "", ""

    def open_library_item(self, path: str) -> None:
        """A video is counted with the subtitles it was last watched with."""
        self.open(self._library_sources([path])[path], Path(path).stem)

    def _library_sources(self, paths: list[str]) -> dict[str, str]:
        def same(path: str) -> str:
            return os.path.normcase(os.path.abspath(path))

        subtitles = {same(entry["path"]): entry.get("srt_path") for entry in get_recent_files(self.window.user_data)}
        return {path: found if (found := subtitles.get(same(path))) and Path(found).is_file() else path for path in paths}

    def show_library_percents(self) -> None:
        """Beside the files on the start page, only for those that were counted before."""
        if self.window.mode_manager.current_mode != WorkspaceMode.WELCOME:
            return  # the start page asks again when it is shown
        language, known, grid = self.window.learning_language, self.known, self.window.welcome_page.library_grid
        sources = self._library_sources([item["path"] for item in self.window.content_browser_manager.get_all_content()])
        if not sources or known.is_empty(language):
            grid.set_known({})
            return
        requests = {path: known.request(language, source) for path, source in sources.items()}
        judge, marks = known.judge(language), dict(known.marks.of(language))

        def read() -> dict[str, int]:
            results = ((path, load_result(request)) for path, request in requests.items() if (request.folder / "result.json").exists())
            return {path: percent_known(result, judge, marks) for path, result in results if result is not None}

        self._percents_id += 1
        task = LookupTask(self._percents_id, read)
        task.setAutoDelete(False)
        task.signals.finished.connect(self._on_percents)
        self._percent_tasks[task.request_id] = task
        self.thread_pool.start(task)

    def _on_percents(self, request_id: int, percents: dict) -> None:
        self._percent_tasks.pop(request_id, None)
        if request_id == self._percents_id:
            self.window.welcome_page.library_grid.set_known(percents)

    def open(self, source: str, title: str = "") -> None:
        language, title = self.window.learning_language, title or Path(source).stem
        request = self.known.request(language, source)
        self._ensure_dialog()
        if self.counting.running and self.counting.request.source == source and self.counting.request.language == language:
            self._raise()
            return
        self._title = title
        self._run(lambda: load_result(request), lambda result: self._on_loaded(request, title, result))

    def _on_loaded(self, request, title: str, result) -> None:
        if result is None:
            self.counting.start(request)  # replaces another count, whose finished sections are kept
        else:
            self.counting.cancel()
            self._show_task("")
            self.dialog.reset_list()
            self.book.show(request.source, title, request.language, result)
            self._show_results()
            if self.known.cards_age(request.language) > CARDS_FRESH_FOR:
                self.read_cards()
        self._raise()

    def show(self) -> None:
        """The page as it is now."""
        self._ensure_dialog()
        if self._ready:
            self._ready = False
            self._show_task("")
        self._raise()

    def _raise(self) -> None:
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()

    def _ensure_dialog(self) -> None:
        if self.dialog is not None:
            return
        self.dialog = dialog = WordsDialog(self.window)
        dialog.file_requested.connect(self._choose_file)
        dialog.folder_requested.connect(self._choose_folder)
        dialog.cancel_requested.connect(self.cancel)
        dialog.retry_requested.connect(self._retry)
        dialog.list_changed.connect(self._show_list)
        dialog.mark_requested.connect(self._mark)
        dialog.undo_requested.connect(self._undo)
        dialog.export_requested.connect(self._export)
        panel = dialog.choices
        panel.choices_changed.connect(self._set_choices)
        panel.sources_requested.connect(self._choose_cards)
        panel.import_requested.connect(self._import)
        panel.export_requested.connect(self._export_marks)
        panel.retry_requested.connect(lambda: self.read_cards())

    def _choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self.dialog, "Choose a book, video or subtitles", self._folder(),
                                              f"Books, videos and subtitles ({_PATTERNS})")
        if path:
            self.open(path)

    def _choose_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self.dialog, "Choose the folder with the episodes' subtitles", self._folder())
        if path:
            self.open(path, Path(path).name)

    def _folder(self) -> str:
        source = self.book.source or self._current_source()[0]
        return str(Path(source).parent) if source else ""

    # ---- counting --------------------------------------------------------
    def _on_progress(self, status: CountStatus) -> None:
        self.dialog.show_progress(self._title, status)
        percent = f" {status.done * 100 // status.total}%" if status.step == "read" and status.total else "…"
        self._show_task(f"Counting words{percent}")

    def _on_counted(self, request, status: CountStatus) -> None:
        self._show_task("")
        self._cards_problem = status.cards_problem
        result = None if status.error or status.crashed else load_result(request)
        if result is None:
            self.dialog.show_problem(f"“{self._title}” couldn't be counted", status.error or CRASHED)
            if not self.dialog.isVisible():
                self.window._set_status(f"The words of “{self._title}” couldn't be counted. {status.error}".strip(), "warning")
            return
        self.known.reload_cards(request.language)
        self.dialog.reset_list()
        self.book.show(request.source, self._title, request.language, result)
        self._show_results()
        if not self.dialog.isVisible():
            self._ready = True
            self._show_task("Words counted ✓")
            summary = self.book.summary
            self.window._set_status(f"“{self._title}” has {summary.total:,} different words." if self._nothing_known()
                                    else f"You know {summary.percent}% of the words of “{self._title}”.")

    def cancel(self) -> None:
        self.counting.cancel()
        self._show_task("")
        self._title = self.book.title
        if self.book.result is not None:
            self._show_results()
        else:
            self.dialog.show_choose()

    def _retry(self) -> None:
        if self.counting.request is not None:
            self.counting.start(self.known.request(self.counting.request.language, self.counting.request.source))

    def _show_task(self, text: str) -> None:
        self.window.command_bar.set_task(text)

    def shutdown(self) -> None:
        self.counting.cancel()
        self.card_reading.cancel()

    # ---- cards -----------------------------------------------------------
    def read_cards(self, language: str = "") -> None:
        """Read the cards again in the background; the page keeps what it has meanwhile."""
        self.card_reading.start(self.known.request(language or self.book.language or self.window.learning_language))
        self._show_choices()

    def _on_cards_read(self, request, status: CountStatus) -> None:
        self._cards_problem = "error" if status.crashed else status.cards_problem
        self.known.reload_cards(request.language)
        self._show_choices()

    def _cards_note(self) -> tuple[str, bool, bool]:
        """(text, whether to offer another try, whether it is a problem)"""
        if self.card_reading.running:
            return "Reading your cards…", False, False
        cards = self.known.cards(self.book.language)
        when = f"{datetime.fromisoformat(cards.fetched_at):%d %B %Y, %H:%M}".lstrip("0") if cards and cards.fetched_at else ""
        if self._cards_problem:
            reason = "Anki is closed." if self._cards_problem == "closed" else "Anki couldn't give your cards."
            if cards:
                return f"{reason} These are your cards as of {when}.", True, False
            return f"{reason} Your cards aren't counted yet. Open Anki and try again.", True, True
        if cards is None:
            return "Your cards haven't been read yet.", True, True
        if not cards.notes:
            return "There are no cards in these decks.", True, True
        return f"{cards.notes:,} notes, read {when}", False, False

    def _choose_cards(self) -> None:
        url = self.known.request(self.book.language).connect_url
        self._run(lambda: fetch_decks_and_fields(url), self._show_card_sources,
                  lambda _message: self._tell("Open Anki first, so your decks can be listed.", "Choose cards"))

    def _show_card_sources(self, found) -> None:
        language = self.book.language
        request, choices = self.known.request(language), self.known.choices(language)
        dialog = CardSourcesDialog(*found, request.decks, request.sentence_field, self.dialog)
        self.sources_dialog = dialog
        dialog.accepted.connect(lambda: self._set_choices(
            type(choices).from_dict({**choices.to_dict(), "decks": dialog.decks(),
                                     "sentence_field": dialog.field_combo.currentText()})))
        dialog.finished.connect(dialog.deleteLater)
        dialog.open()

    # ---- the result ------------------------------------------------------
    def _show_book(self) -> None:
        if self.dialog is not None and self.book.result is not None:
            self._show_results(show=False)

    def _show_results(self, show: bool = True) -> None:
        result, notes = self.book.result, []
        if result.other_language:
            notes.append(f"Most of these words aren't {get_language_label(self.book.language)}. "
                         "Is this in another language? You can change the language at the top of the main window.")
        if result.skipped:
            shown = ", ".join(result.skipped[:3]) + (f" and {len(result.skipped) - 3} more" if len(result.skipped) > 3 else "")
            notes.append(f"Couldn't be read and isn't counted: {shown}.")
        self.dialog.show_results(self.book.title, self.book.summary, show=show, notice="\n".join(notes),
                                 other_language=result.other_language, nothing_known=self._nothing_known())
        self._show_choices()
        self._show_list()

    def _nothing_known(self) -> bool:
        return self.known.is_empty(self.book.language)

    def _show_choices(self) -> None:
        if self.dialog is None or self.book.result is None:
            return
        language, panel = self.book.language, self.dialog.choices
        panel.set_choices(self.known.choices(language), get_language_label(language), self.known.request(language).decks)
        text, retry, warning = self._cards_note()
        panel.set_note(text, retry, warning)

    def _show_list(self) -> None:
        if self.dialog is not None:
            self.dialog.show_words(self.book.listed(*self.dialog.wanted()))
            self.dialog.set_can_undo(self.known.marks.can_undo)

    def _set_choices(self, choices) -> None:
        if self.known.set_choices(self.book.language, choices):
            self.read_cards()

    def _mark(self, words: list[str], state: WordState | None) -> None:
        self.known.mark(self.book.language, words, state)

    def _undo(self) -> None:
        self.known.marks.undo()

    # ---- files -----------------------------------------------------------
    def _export(self) -> None:
        name = f"{self.book.title} - {self.dialog.list_combo.currentText()}.csv"
        path, _ = QFileDialog.getSaveFileName(self.dialog, "Export this list", str(Path(self._folder()) / name), "CSV (*.csv)")
        if not path:
            return
        try:
            write_csv(path, self.book.listed(*self.dialog.wanted()))
        except OSError as exc:
            self._tell(f"The list couldn't be saved: {exc.strerror or exc}", "Export")

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self.dialog, "Choose a list of words you know", "", "Text or CSV (*.txt *.csv *.tsv)")
        if path:
            language = self.book.language
            self._run(lambda: read_word_file(path, language), lambda words: self._confirm_import(language, words),
                      lambda message: self._tell(message, "Add words from a file"))

    def _export_marks(self) -> None:
        marks = self.known.marks.of(self.book.language)
        if not marks:
            self._tell("You haven't marked any words yet.", "Save my marks")
            return
        name = f"My {get_language_label(self.book.language)} words.csv"
        path, _ = QFileDialog.getSaveFileName(self.dialog, "Save my marks", str(Path(self._folder()) / name), "CSV (*.csv)")
        if path:
            try:
                write_marks(path, marks)
            except OSError as exc:
                self._tell(f"The marks couldn't be saved: {exc.strerror or exc}", "Save my marks")

    def _confirm_import(self, language: str, found: dict[str, WordState]) -> None:
        words = list(found)
        known = all(state == WordState.KNOWN for state in found.values())
        question = f"Mark {len(words):,} words as known?" if known else f"Add the marks of {len(words):,} words?"
        sample = ", ".join(words[:8]) + ("…" if len(words) > 8 else "")
        answer = QMessageBox.question(self.dialog, "Add words from a file",
                                      f"{question}\n\n{sample}\n\nUndo takes this back.")
        if answer == QMessageBox.StandardButton.Yes:
            self.known.marks.mark_all(language, found)

    # ---- helpers ---------------------------------------------------------
    def _tell(self, text: str, title: str) -> None:
        QMessageBox.information(self.dialog, title, text)

    def _run(self, work, done, failed=None) -> None:
        """``work`` in the background, then ``done(result)`` here. A newer call replaces an older one."""
        self._request_id += 1
        task = LookupTask(self._request_id, work)
        task.setAutoDelete(False)
        task.signals.finished.connect(self._on_task_done)
        task.signals.failed.connect(self._on_task_failed)
        self._tasks[task.request_id], self._then[task.request_id] = task, (done, failed)
        self.thread_pool.start(task)

    def _on_task_done(self, request_id: int, result) -> None:
        self._tasks.pop(request_id, None)
        done, _failed = self._then.pop(request_id)
        if request_id == self._request_id:
            done(result)

    def _on_task_failed(self, request_id: int, message: str) -> None:
        self._tasks.pop(request_id, None)
        _done, failed = self._then.pop(request_id)
        if request_id != self._request_id:
            return
        if failed is not None:
            failed(message)
        else:
            self._tell("The file couldn't be read. It may have been moved or deleted.", "Words in a book or show")

    def refresh_theme(self) -> None:
        if self.dialog is not None:
            self.dialog.refresh_theme()
            if self.counting.running:
                self.dialog.show_progress(self._title, self.counting.status)
