"""Orchestrates Screen Miner: capture -> OCR -> translate, word glosses and cards."""

from __future__ import annotations

import logging

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, QThreadPool, Signal
from PySide6.QtGui import QCursor, QGuiApplication, QPixmap

from immersion_app.core.capture_support import capture_problem
from immersion_app.core.lookup_tasks import LookupTask
from immersion_app.core.screen_miner_service import build_card, gloss_query, pasted_line, translation_blocks
from immersion_app.core.screen_miner_state import ScreenMinerState
from immersion_app.core.tokenizer import tokenize
from immersion_app.core.user_messages import explain_card_problem
from immersion_app.gui.widgets.snip_overlay import SnipOverlay

logger = logging.getLogger(__name__)


def pixmap_to_png(pixmap: QPixmap) -> bytes:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap.save(buffer, "PNG")
    buffer.close()
    return bytes(data)


class ScreenMinerController(QObject):
    """``preferences()`` returns the current language/translation-mode dict."""

    line_requested = Signal()  # the user captured, pasted or typed something
    word_looked_up = Signal(str, str)  # (word or phrase, its language)

    def __init__(
        self,
        window,
        state: ScreenMinerState,
        *,
        ocr,
        translator,
        anki_service,
        preferences,
        thread_pool: QThreadPool | None = None,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self.window = window
        self.state = state
        self.ocr = ocr
        self.translator = translator
        self.anki_service = anki_service
        self.preferences = preferences
        self._thread_pool = thread_pool or QThreadPool.globalInstance()
        self._overlay: SnipOverlay | None = None
        self._capture_id = 0  # results for an older line are ignored
        self._gloss_request = 0
        self._glosses: dict[str, str] = {}
        self._glossed_selection = None
        self._add_pending = False  # Ctrl+Enter pressed before the translation arrived
        self._adding = False

        window.lasso_requested.connect(self.start_lasso)
        window.paste_requested.connect(self.paste_text)
        window.line_clear_requested.connect(self.clear_line)
        window.add_requested.connect(self.add_card)
        window.edit_requested.connect(self.start_edit)
        window.type_requested.connect(self.start_typing)
        window.edit_confirmed.connect(self.finish_edit)
        window.edit_cancelled.connect(lambda: state.set_editing(False))
        window.clear_requested.connect(state.clear_selection)
        window.step_requested.connect(state.step)
        window.token_clicked.connect(state.select)
        state.changed.connect(self._request_gloss)
        anki_service.card_added.connect(self._on_card_added)
        anki_service.card_add_failed.connect(self._on_card_add_failed)
        anki_service.card_queued.connect(self._on_card_queued)

    def _language(self) -> str:
        return self.preferences().get("learning_language", "es")

    def _run(self, request_id: int, fn, on_done, on_failed) -> None:
        task = LookupTask(request_id, fn)
        task.signals.finished.connect(on_done)
        task.signals.failed.connect(on_failed)
        self._thread_pool.start(task)

    # ---- capture --------------------------------------------------------------
    def start_lasso(self) -> None:
        """Freeze the screen under the cursor and let the user drag over it."""
        if self._overlay is not None:
            return
        if problem := capture_problem():
            self.state.set_status(f"{problem} Paste or type the text instead.", "warning")
            return
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        screenshot = screen.grabWindow(0)  # before anything covers the subtitle
        if screenshot.isNull():
            self.state.set_status("Could not capture the screen.", "error")
            return
        self._overlay = SnipOverlay(screenshot)
        self._overlay.selected.connect(self._on_region_selected)
        self._overlay.cancelled.connect(self._close_overlay)
        self._overlay.show_on(screen)

    def _close_overlay(self) -> None:
        if self._overlay is not None:
            self._overlay.deleteLater()
            self._overlay = None

    def _on_region_selected(self, pixmap: QPixmap) -> None:
        self._close_overlay()
        self.state.set_collapsed(False)  # the result has to be seen
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()
        self.read_image(pixmap_to_png(pixmap))

    def read_image(self, png: bytes) -> None:
        self.line_requested.emit()
        self._new_line()
        language = self._language()
        self.state.begin_capture()

        def work():
            line = self.ocr.recognize(png, language)
            return line, tokenize(line, language), language

        self._run(self._capture_id, work, self._on_text_read, self._on_read_failed)

    def paste_text(self) -> None:
        """Use the clipboard text as the line, without its line breaks."""
        line = pasted_line(QGuiApplication.clipboard().text())
        if not line:
            self.state.set_status("There is no text on the clipboard.", "warning")
            return
        self.line_requested.emit()
        self.state.set_collapsed(False)
        language = self._language()
        self._new_line()
        self._show_line(line, tokenize(line, language), language)

    def clear_line(self) -> None:
        self._new_line()  # drops any result still on its way
        self.state.clear()

    @staticmethod
    def _tidy(text: str) -> str:
        """Trimmed, non-empty lines."""
        return "\n".join(part.strip() for part in text.splitlines() if part.strip())

    def _new_line(self) -> None:
        self._capture_id += 1
        self._gloss_request += 1
        self._glosses = {}
        self._glossed_selection = None
        self._add_pending = False

    def _on_text_read(self, request_id: int, result) -> None:
        if request_id != self._capture_id:
            return
        line, tokens, language = result
        if not line.strip():
            self.state.set_status("No text found there. Try a tighter box around the subtitle.", "warning")
            return
        self._show_line(line, tokens, language)

    def _on_read_failed(self, request_id: int, message: str) -> None:
        if request_id == self._capture_id:
            self.state.set_status(message, "error")

    def _show_line(self, line: str, tokens, language: str, *, split_lines: bool = False) -> None:
        self.state.set_line(line, tokens, language, split_lines=split_lines)  # original first
        blocks = translation_blocks(line, language, split_lines=split_lines)
        self._run(
            self._capture_id,
            self.translator.block_translator(blocks),
            self._on_translated,
            self._on_translation_failed,
        )

    def _on_translated(self, request_id: int, translation: str) -> None:
        if request_id != self._capture_id:
            return
        self.state.set_translation(translation)
        self._resume_add()

    def _on_translation_failed(self, request_id: int, message: str) -> None:
        if request_id != self._capture_id:
            return
        self._add_pending = False
        self.state.set_translation("")
        self.state.set_status(f"Translation failed: {message}", "error")

    # ---- editing ----------------------------------------------------------------
    def start_edit(self) -> None:
        if self.state.line:
            self._add_pending = False
            self.state.set_editing(True)

    def start_typing(self) -> None:
        """Let the user type any text to translate."""
        if self.state.editing:
            return
        self._add_pending = False
        if not self.state.line:
            self._new_line()  # a capture still being read must not replace what is typed
            self.state.set_status("")
        self.state.start_typing()

    def finish_edit(self, text: str) -> None:
        line = self._tidy(text)
        typed = self.state.typing
        if not line or (line == self.state.line and not typed):
            self.state.set_editing(False)
            return
        self.line_requested.emit()
        language = self._language() if typed else self.state.language
        split_lines = typed or self.state.split_lines
        self._new_line()
        self._show_line(line, tokenize(line, language), language, split_lines=split_lines)

    # ---- word gloss ---------------------------------------------------------------
    def _request_gloss(self) -> None:
        state = self.state
        selection = state.selection
        if selection == self._glossed_selection:
            return
        self._glossed_selection = selection
        self._gloss_request += 1
        if selection is None:
            return
        query = gloss_query(state.line, state.tokens, selection, state.language)
        if query in self._glosses:
            state.set_gloss(self._glosses[query])
            return
        capture_id = self._capture_id
        blocks = translation_blocks(state.line, state.language, split_lines=state.split_lines)
        translate = self.translator.word_translator(blocks)
        self._run(
            self._gloss_request,
            lambda: (capture_id, query, translate(query)),
            self._on_glossed,
            self._on_gloss_failed,
        )

    def _on_glossed(self, request_id: int, result) -> None:
        capture_id, query, gloss = result
        if capture_id != self._capture_id:
            return
        self._glosses[query] = gloss
        self.word_looked_up.emit(query, self.state.language)
        if request_id == self._gloss_request:
            self.state.set_gloss(gloss)
            self._resume_add()

    def _on_gloss_failed(self, request_id: int, message: str) -> None:
        if request_id != self._gloss_request:
            return
        self._add_pending = False
        self._glossed_selection = None  # selecting the word again retries
        self.state.set_gloss("")
        self.state.set_status(f"Translation failed: {message}", "error")

    # ---- card -------------------------------------------------------------------
    def _resume_add(self) -> None:
        if self._add_pending:
            self._add_pending = False
            self.add_card()

    def add_card(self) -> None:
        state = self.state
        if not state.line or state.editing or self._adding:
            return
        waiting = state.glossing if state.selection is not None else state.translating
        if waiting:
            self._add_pending = True
            state.set_status("Will add the card once it is translated…")
            return
        card = build_card(
            state.line,
            state.tokens,
            state.selection,
            language=state.language,
            line_translation=state.translation,
            gloss=state.gloss,
        )
        if not card.translation:
            state.set_status("No translation yet: press E then Enter to retry.", "warning")
            return
        self._adding = True
        state.set_status("Adding to Anki…")
        self.anki_service.submit_card_async(card, origin="screen")

    def _on_card_added(self, result: dict) -> None:
        if result.get("origin") != "screen":
            return
        self._adding = False
        self.state.set_status(f"Added to Anki: {result['word'] or 'whole line'}", "ok")

    def _on_card_queued(self, result: dict, reason: str) -> None:
        if result.get("origin") != "screen":
            return
        self._adding = False
        self.state.set_status(f"{explain_card_problem(reason)}: the card waits until it can be added.", "warning")

    def _on_card_add_failed(self, payload: dict, message: str, is_connection_error: bool) -> None:
        if payload.get("origin") != "screen":
            return
        self._adding = False
        self.state.set_status(f"Card not added: {explain_card_problem(message)}", "error")

    def deactivate(self):
        self._close_overlay()
        self.clear_line()
