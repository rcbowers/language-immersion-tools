from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, QRect, QTimer, Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QInputDialog, QLineEdit, QMessageBox

from immersion_app.core import word_steps
from immersion_app.core.mode import WorkspaceMode
from immersion_app.core.page_words import SplitWord, text_of, whole_text
from immersion_app.core.tokenizer import UNSPACED_LANGUAGES
from immersion_app.core.pdf_render_cache import PdfRenderCache
from immersion_app.core.perf import perf_span, perf_timed
from immersion_app.core.pdf_service import PasswordNeeded, ProtectedBook
from immersion_app.core.reading_layout import PAGE_WIDTH, set_current_layout
from immersion_app.core.recent_files import add_recent_file
from immersion_app.core.user_data import save_user_data
from immersion_app.gui.theme import Theme


logger = logging.getLogger(__name__)

SLOW_RENDER_STATUS_DELAY_MS = 150
MIN_ZOOM = 0.5
MAX_ZOOM = 4.0
TAP_SNAP_PX = 16  # a finger tap this close to a word still selects it


def _trimmed(span: tuple[int, int] | None, sentence: str, word: str) -> tuple[int, int] | None:
    """``span`` without the punctuation at its ends that ``word`` doesn't have."""
    start = sentence.find(word, span[0]) if span else -1
    return (start, start + len(word)) if start >= 0 else None


class PDFController:
    def __init__(self, window, pdf_service, selection_state, mining_controller, content_browser_manager=None,
                 saved_places=None):
        self.window = window
        self.pdf_service = pdf_service
        self.selection = selection_state
        self.mining_controller = mining_controller
        self.content_browser_manager = content_browser_manager
        self.saved_places = saved_places  # converts page numbers when the layout of EPUBs has changed
        self._place: tuple | None = None  # (page, place) to go back to after several changes of layout
        self.current_pdf_path = ""
        self.current_page_index = 0
        self.zoom_factor = 2.0
        self.page_words = []
        self.page_word_order = []
        self.page_word_index = {}
        self.page_line_words = {}
        # Async rendering state. ``_generation`` changes whenever cached/in-flight renders become invalid
        # (document opened/closed); ``_request_id`` identifies the render the UI is currently waiting for.
        self._cache = PdfRenderCache()
        self._generation = 0
        self._request_id = 0
        self._inflight: set = set()
        self.render_pending = False
        self._zoom_anchor: tuple | None = None  # (page, zoom, pdf point, viewport point) after a pinch
        self._drag_word: tuple | None = None
        self._drag_text = ""
        self._word_geometry: list[tuple[QRect, str]] = []
        if hasattr(pdf_service, "page_rendered"):
            pdf_service.page_rendered.connect(self._on_page_rendered)
            pdf_service.page_render_failed.connect(self._on_page_render_failed)

    def position_snapshot(self) -> dict:
        """Current reading position. EPUBs add ``chapter``/``chapter_page`` since page indexes depend on layout."""
        position = {"page_index": self.current_page_index}
        location = self.pdf_service.location_for_page(self.current_page_index)
        if location is not None:
            position["chapter"], position["chapter_page"] = location
        return position

    def load_pdf(self, path: str, initial_page_index: int = 0, initial_location: tuple[int, int] | None = None):
        """Open a PDF or EPUB. ``initial_location`` is a ``(chapter, chapter_page)`` pair that wins over the index (EPUB)."""
        doc = self._open_document(path)
        if doc is None:
            return
        self._place = None
        if self.saved_places is not None and doc.is_reflowable:
            with self.pdf_service.document_lock:
                initial_page_index = self.saved_places.convert(path, doc, initial_page_index, initial_location)
        elif initial_location is not None:
            located = self.pdf_service.page_for_location(*initial_location)
            if located is not None:
                initial_page_index = located
        self.reset_render_state()
        self.current_pdf_path = path
        self.window.current_pdf_path = path
        self.current_page_index = max(0, min(initial_page_index, doc.page_count - 1))
        self.window.current_page_index = self.current_page_index
        self.window.current_source_name = Path(path).name
        self.window.current_source_location = f"Page {self.current_page_index + 1}"
        if hasattr(self.window, "usage_tracker"):
            self.window.usage_tracker.set_pdf_page_index(self.current_page_index)
        self.mining_controller.clear_selection()
        QTimer.singleShot(0, self.fit_width)
        QTimer.singleShot(0, self.window._reset_pdf_scroll_position)
        self.window._update_source_summary()
        self.window._persist_session()
        self.window._set_status(f"Opened {self.pdf_service.doc_kind.upper()}: {Path(path).name}")
        self.window.command_bar.set_title(Path(path).name, f"{doc.page_count} pages")
        self.window.command_bar.set_file_loaded(True)
        self.window.command_bar.set_page_info(self.current_page_index + 1, doc.page_count)
        self.window._update_command_bar_stats()
        self.window.mode_manager.set_pdf_loaded(True)
        self.window.mode_manager.set_mode(WorkspaceMode.PDF, force=True)
        add_recent_file(self.window.user_data, str(path), self.pdf_service.doc_kind, self.position_snapshot())

        # Add to content browser
        if self.content_browser_manager:
            self.content_browser_manager.add_content(
                file_path=str(path),
                content_type=self.pdf_service.doc_kind,
                page_count=doc.page_count,
                last_position=self.position_snapshot()
            )

        save_user_data(self.window.user_data)

    def _open_document(self, path: str):
        """The opened document, or None once the user knows why not."""
        name, password, question = Path(path).name, "", "is protected. Its password:"
        while True:
            try:
                return self.pdf_service.load_document(path, password)
            except PasswordNeeded:
                password, ok = QInputDialog.getText(
                    self.window, "Password", f"“{name}” {question}", QLineEdit.EchoMode.Password)
                if not ok:
                    self.window._set_status(f"“{name}” was not opened: it needs a password.", "warning")
                    return None
                question = "did not open with that password. Try again:"
            except ProtectedBook:
                message = ("This book has copy protection (DRM), so only the app of the shop it came from can open it.")
                break
            except Exception as exc:
                logger.warning("Could not open %s: %s", path, exc)
                message = f"This file can't be read. It may be damaged or not really a {Path(path).suffix[1:].upper()} file."
                break
        QMessageBox.critical(self.window, "Can't open the file", f"“{name}”\n\n{message}")
        return None

    def change_layout(self, layout) -> None:
        """Lay out EPUBs anew and stay at the same words."""
        if not self.pdf_service.is_reflowable:
            set_current_layout(layout)
            return
        path, page, old_scale = self.current_pdf_path, self.current_page_index, self.pdf_service.text_scale
        if self._place is None or self._place[0] != page:
            self._place = page, self.pdf_service.place_of(page)
        place = self._place[1]
        self.reset_render_state()
        set_current_layout(layout)
        doc = self.pdf_service.load_document(path)
        with self.pdf_service.document_lock:
            page = self.saved_places.convert(path, doc, page, place=place)
        self._place = page, place
        self.zoom_factor *= self.pdf_service.text_scale / old_scale
        self.window.command_bar.set_title(Path(path).name, f"{doc.page_count} pages")
        self.jump_to_page(page + 1)

    # ------------------------------------------------------------------ rendering

    def reset_render_state(self):
        """Forget cached and in-flight renders (document opened/closed)."""
        self._generation += 1
        self._request_id += 1
        self._cache.clear()
        self._inflight.clear()
        self.render_pending = False

    def _is_dark(self) -> bool:
        return bool(getattr(self.window.appearance_manager.current_mode, "is_dark", False))

    def _colors(self) -> tuple[bool, int]:
        """(dark, paper colour) of the active theme."""
        return self._is_dark(), Theme.paper_rgb(self.window.appearance_manager.current_mode)

    def _split_language(self) -> str:
        """The learning language if it is written without spaces, else empty."""
        language = getattr(self.window, "learning_language", "")
        return language if language in UNSPACED_LANGUAGES else ""

    def _cache_key(self, page_index: int):
        dark, paper = self._colors()
        return PdfRenderCache.make_key(
            self.current_pdf_path, page_index, self.zoom_factor, dark, paper, self._split_language()
        )

    @perf_timed("pdf_controller.render_current_page")
    def render_current_page(self):
        """Show the current page: instantly from the cache, otherwise via a background render."""
        if self.pdf_service.doc is None:
            return
        cached = self._cache.get(self._cache_key(self.current_page_index))
        if cached is not None:
            self._request_id += 1  # supersede any render still in flight
            self.render_pending = False
            self._apply_page(cached)
            return
        self._request_render()

    def _request_render(self):
        self._request_id += 1
        request_id = self._request_id
        generation = self._generation
        dark, paper = self._colors()
        zoom = self.zoom_factor
        page_index = self.current_page_index
        tag = self._cache_key(page_index)
        self.render_pending = True
        self._inflight.add(tag)

        def is_stale() -> bool:
            return generation != self._generation or request_id != self._request_id

        self.pdf_service.render_async(page_index, zoom, dark, request_id, generation, tag, is_stale, priority=1,
                                      paper=paper, split_language=self._split_language())
        # Keep the previous page on screen; only tell the user if the render is actually slow.
        QTimer.singleShot(SLOW_RENDER_STATUS_DELAY_MS, lambda: self._notify_if_still_rendering(request_id))

    def _notify_if_still_rendering(self, request_id: int):
        if self.render_pending and request_id == self._request_id and hasattr(self.window, "_set_status"):
            self.window._set_status("Rendering page...")

    def _prefetch_neighbors(self):
        """Warm the cache with the pages the reader is most likely to open next."""
        page_count = self.pdf_service.page_count()
        dark, paper = colors = self._colors()
        zoom = self.zoom_factor
        generation = self._generation
        split_language = self._split_language()
        for page_index in (self.current_page_index + 1, self.current_page_index - 1):
            if not 0 <= page_index < page_count:
                continue
            tag = self._cache_key(page_index)
            if tag in self._cache or tag in self._inflight:
                continue
            self._inflight.add(tag)

            def is_stale(zoom=zoom, colors=colors, generation=generation) -> bool:
                return (generation != self._generation or zoom != self.zoom_factor or colors != self._colors()
                        or split_language != self._split_language())

            self.pdf_service.render_async(page_index, zoom, dark, -1, generation, tag, is_stale, priority=0,
                                          paper=paper, split_language=split_language)

    def _on_page_rendered(self, request_id, generation, tag, result):
        self._inflight.discard(tag)
        if result is None or generation != self._generation:
            return  # skipped as stale, or belongs to a document that is no longer open
        self._cache.put(tag, result)
        if request_id == self._request_id:
            self.render_pending = False
            self._apply_page(result)

    def _on_page_render_failed(self, request_id, generation, tag, message):
        self._inflight.discard(tag)
        if generation != self._generation:
            return
        if request_id == self._request_id:
            self.render_pending = False
            if hasattr(self.window, "_set_status"):
                self.window._set_status(f"Could not render page: {message}", "error")

    def _zoomed_rect(self, x0, y0, x1, y1) -> QRect:
        return QRect(
            int(x0 * self.zoom_factor),
            int(y0 * self.zoom_factor),
            max(1, int((x1 - x0) * self.zoom_factor)),
            max(1, int((y1 - y0) * self.zoom_factor)),
        )

    def refresh_word_highlights(self):
        """Rebuild the seen/new word backgrounds (vocabulary or theme changed). No re-rasterizing."""
        vocabulary = self.window.analytics_vocabulary
        seen, new = Theme.to_qcolor(Theme.HL_SEEN), Theme.to_qcolor(Theme.HL_NEW)
        items = [(rect, seen if word in vocabulary else new) for rect, word in self._word_geometry]
        self.window.pdf_label.set_word_highlights(items)

    def _rebuild_word_geometry(self):
        """Per-page, vocabulary-independent word rects + normalised text (computed once per applied page)."""
        clean = self.window._clean_word
        geometry = []
        for word in self.page_words:
            cleaned = clean(whole_text(word))
            if cleaned:
                geometry.append((self._zoomed_rect(*word[:4]), cleaned.lower()))
        self._word_geometry = geometry

    def refresh_highlights(self):
        """Move the selection highlight (and popover) without touching the page image."""
        rects = [self._zoomed_rect(*bbox) for bbox in self.selection.pdf.highlight_bboxes]
        self.window.pdf_label.set_selection_rects(rects, Theme.to_qcolor(Theme.HL_SELECTED))
        if (
            self.window.mode_manager.current_mode == WorkspaceMode.PDF
            and self.selection.pdf.selected_words
            and self.selection.translation
            and not self.selection.translation_pending
        ):
            self.window._show_translation_popover()
        elif not self.selection.pdf.selected_words:
            self.window._close_popover()

    def _apply_page(self, result):
        """Display a rendered page. Runs once per page/zoom/theme change, not per click."""
        if self.window.mode_manager.current_mode != WorkspaceMode.PDF:
            return  # finished in the background; switching back to reading applies it
        with perf_span("pdf_controller.apply_page"):
            image = QImage(result.samples, result.width, result.height, result.stride, QImage.Format.Format_RGB888)
            pixmap = QPixmap.fromImage(image)  # copies, so ``result.samples`` may stay cached
            self.window.pdf_label.setPixmap(pixmap)
            self.window.pdf_label.resize(pixmap.size())
            self._restore_zoom_anchor()
            self.page_words = result.words
            self.page_word_order = result.word_order
            self.page_line_words = result.line_map
            self.page_word_index = {self.pdf_service.word_key(word): idx for idx, word in enumerate(result.word_order)}
            self._rebuild_word_geometry()
            self.refresh_word_highlights()
            self.window.current_source_location = f"Page {self.current_page_index + 1}"
            if hasattr(self.window, "usage_tracker"):
                self.window.usage_tracker.set_pdf_page_index(self.current_page_index)
            self.window._update_source_summary()
            self.window.command_bar.set_page_info(self.current_page_index + 1, result.page_count)
            self.window.pdf_status_bar.set_zoom_level(self.zoom_factor / self._text_scale())
            if getattr(self.window, "reading_controller", None) is not None:
                self.window.reading_controller.refresh()
            words = list(self.window._iter_unique_clean_words(whole_text(word) for word in self.page_word_order))
            self.mining_controller.prefetch_translations(words)
            self.refresh_highlights()
            if getattr(self.window, "find_controller", None) is not None:
                self.window.find_controller.refresh_highlights()
        self._prefetch_neighbors()

    @perf_timed("pdf_controller.click_at")
    def click_at(self, point, modifiers):
        if not self.page_words:
            return
        x_pdf = point.x() / self.zoom_factor
        y_pdf = point.y() / self.zoom_factor
        hit_word = self.pdf_service.word_at_point(self.page_word_order, x_pdf, y_pdf)
        if not hit_word:
            self.mining_controller.clear_selection()
            self.refresh_highlights()
            return
        self._pick_word(hit_word, bool(modifiers & Qt.KeyboardModifier.ShiftModifier))

    def step_word(self, delta: int, *, extend: bool = False, by_line: bool = False):
        """Select the next word with the keyboard; the first time, the first word on screen."""
        words = self.page_word_order
        if not words:
            return

        def usable(index):
            return bool(self.window._clean_word(words[index][4]))

        selected = [self.page_word_index[self.pdf_service.word_key(word)] for word in self.selection.pdf.selected_words
                    if self.pdf_service.word_key(word) in self.page_word_index]
        current = word_steps.caret(selected, self.page_word_index.get(self.selection.pdf.anchor_key))
        if current is None:
            viewport = self.window.scroll_area.viewport()
            top = self.window.pdf_label.mapFrom(viewport, viewport.rect().topLeft()).y() / self.zoom_factor
            first = next((index for index, word in enumerate(words) if word[1] >= top), 0)
            target = word_steps.step(first - 1, 1, len(words), usable)
        elif by_line:
            target = word_steps.step_line(words, current, delta, usable)
        else:
            target = word_steps.step(current, delta, len(words), usable)
        if target is None:
            return
        self._pick_word(words[target], extend)
        x0, y0, x1, y1 = words[target][:4]
        middle = QPoint(int((x0 + x1) / 2 * self.zoom_factor), int((y0 + y1) / 2 * self.zoom_factor))
        area = self.window.scroll_area
        middle = self.window.pdf_label.mapTo(area.widget(), middle)
        area.ensureVisible(middle.x(), middle.y(), Theme.WORD_STEP_MARGIN, Theme.WORD_STEP_MARGIN)

    def _pick_word(self, hit_word, extend: bool):
        selected_words, anchor_key = self.pdf_service.resolve_selected_words(
            hit_word,
            extend,
            self.selection.pdf.anchor_key,
            self.page_word_order,
            self.page_word_index,
        )
        translation_text = self._select_words(selected_words, anchor_key)
        if translation_text:
            self.mining_controller.request_translation(translation_text)

    def _select_words(self, selected_words: list[tuple], anchor_key) -> str:
        """Make ``selected_words`` the selection; returns the text to translate ("" if there is no word)."""
        cleaned_words = [self.window._clean_word(selected[4]) for selected in selected_words if self.window._clean_word(selected[4])]
        if not cleaned_words:
            return ""
        unspaced = all(isinstance(word, SplitWord) for word in selected_words)
        display_word = self.window._clean_word(text_of(selected_words)) if unspaced else " ".join(cleaned_words)
        # For phrases, join raw PDF tokens (which retain attached punctuation like "Bueno,")
        # so the translation model receives properly punctuated input.
        if unspaced or len(selected_words) == 1:
            translation_text = display_word
        else:
            translation_text = " ".join(w[4] for w in selected_words).strip()
        self.selection.pdf.anchor_key = anchor_key
        sentence, span = self.pdf_service.context_and_span(selected_words, self.page_line_words)
        self.selection.set_pdf_selection(
            word=display_word,
            sentence=sentence,
            word_span=_trimmed(span, sentence, display_word),
            selected_words=list(selected_words),
            highlight_bboxes=self.pdf_service.merge_highlight_bboxes(selected_words),
        )
        self.window.current_source_location = f"Page {self.current_page_index + 1}"
        self.refresh_highlights()
        return translation_text

    # ------------------------------------------------------------------ touch

    def tap_at(self, point):
        """A finger tap: like a click, but a near miss still hits the word."""
        x_pdf, y_pdf = point.x() / self.zoom_factor, point.y() / self.zoom_factor
        word = self.pdf_service.word_at_point(self.page_word_order, x_pdf, y_pdf) or self.pdf_service.nearest_word(
            self.page_word_order, x_pdf, y_pdf, max_distance=TAP_SNAP_PX / self.zoom_factor
        )
        if word is not None:
            point = QPointF((word[0] + word[2]) / 2 * self.zoom_factor, (word[1] + word[3]) / 2 * self.zoom_factor)
        self.click_at(point, Qt.KeyboardModifier.NoModifier)

    def begin_drag_selection(self, point):
        self.mining_controller.cancel_translation()
        self._drag_text = ""
        self._drag_word = None
        self.selection.pdf.anchor_key = None
        self.extend_drag_selection(point)

    def extend_drag_selection(self, point):
        """Select from the first word to the one nearest the finger. Translates nothing yet."""
        word = self.pdf_service.nearest_word(
            self.page_word_order, point.x() / self.zoom_factor, point.y() / self.zoom_factor
        )
        if word is None or word == self._drag_word:
            return
        self._drag_word = word
        selected_words, anchor_key = self.pdf_service.resolve_selected_words(
            word, True, self.selection.pdf.anchor_key, self.page_word_order, self.page_word_index
        )
        self._drag_text = self._select_words(selected_words, anchor_key) or self._drag_text

    def finish_drag_selection(self):
        text, self._drag_text, self._drag_word = self._drag_text, "", None
        if text and self.selection.pdf.selected_words:
            self.mining_controller.request_translation(text)

    def click_outside_page(self):
        """A click on the blank area around the page drops the selection, like a blank spot on the page."""
        self.mining_controller.clear_selection()
        self.refresh_highlights()

    def hover_at(self, point, modifiers):
        if not (modifiers & Qt.KeyboardModifier.ControlModifier):
            return
        if not self.page_words:
            return
        x_pdf = point.x() / self.zoom_factor
        y_pdf = point.y() / self.zoom_factor
        hit_word = self.pdf_service.word_at_point(self.page_word_order, x_pdf, y_pdf)
        if hit_word is None:
            return
        word_text = self.window._clean_word(whole_text(hit_word))
        if not word_text or word_text == self.selection.word:
            return
        selected_words, anchor_key = self.pdf_service.resolve_selected_words(
            hit_word, False, None, self.page_word_order, self.page_word_index
        )
        self.mining_controller.request_translation(self._select_words(selected_words, anchor_key))

    def jump_to_page(self, page_number: int):
        if self.pdf_service.doc is None or not (1 <= page_number <= self.pdf_service.doc.page_count):
            return
        self.current_page_index = page_number - 1
        self.window.current_page_index = self.current_page_index
        self.mining_controller.clear_selection()
        self.render_current_page()
        self.window._reset_pdf_scroll_position()
        if hasattr(self.window, "usage_tracker"):
            self.window.usage_tracker.record_activity()
        if self.content_browser_manager and self.current_pdf_path:
            self.content_browser_manager.update_last_position(
                self.current_pdf_path,
                self.position_snapshot()
            )
        self.window._persist_session()

    def prev_page(self):
        if self.pdf_service.doc is None or self.current_page_index <= 0:
            return
        self.current_page_index -= 1
        self.window.current_page_index = self.current_page_index
        self.mining_controller.clear_selection()
        self.render_current_page()
        self.window._reset_pdf_scroll_position()
        if hasattr(self.window, "usage_tracker"):
            self.window.usage_tracker.record_activity()
        if self.content_browser_manager and self.current_pdf_path:
            self.content_browser_manager.update_last_position(
                self.current_pdf_path,
                self.position_snapshot()
            )
        self.window._persist_session()

    def next_page(self):
        if self.pdf_service.doc is None or self.current_page_index >= self.pdf_service.doc.page_count - 1:
            return
        self.current_page_index += 1
        self.window.current_page_index = self.current_page_index
        self.mining_controller.clear_selection()
        self.render_current_page()
        self.window._reset_pdf_scroll_position()
        if hasattr(self.window, "usage_tracker"):
            self.window.usage_tracker.record_activity()
        if self.content_browser_manager and self.current_pdf_path:
            self.content_browser_manager.update_last_position(
                self.current_pdf_path,
                self.position_snapshot()
            )
        self.window._persist_session()

    def _text_scale(self) -> float:
        """Zoom at which an EPUB page looks as large as an ordinary one at 100%."""
        return getattr(self.pdf_service, "text_scale", 1.0)

    def set_zoom(self, factor: float, anchor=None):
        """Zoom to ``factor``. ``anchor`` is a point on the page label that should stay where it is on screen."""
        if self.pdf_service.doc is None:
            return
        scale = self._text_scale()
        factor = max(MIN_ZOOM * scale, min(MAX_ZOOM * scale, factor))
        if abs(factor - self.zoom_factor) < 0.01:
            self.window.pdf_status_bar.set_zoom_level(self.zoom_factor / self._text_scale())
            return
        if anchor is not None:
            label = self.window.pdf_label
            on_screen = label.mapTo(self.window.scroll_area.viewport(), anchor.toPoint())
            self._zoom_anchor = (self.current_page_index, factor, anchor / self.zoom_factor, on_screen)
        self.zoom_factor = factor
        self.render_current_page()

    def preview_zoom(self, scale: float):
        """Show the percentage a running pinch would give; the page is rendered once, at the end."""
        self.window.pdf_status_bar.set_zoom_level(
            max(MIN_ZOOM, min(MAX_ZOOM, self.zoom_factor / self._text_scale() * scale)))

    def _restore_zoom_anchor(self):
        anchor, self._zoom_anchor = self._zoom_anchor, None
        if anchor is None or anchor[:2] != (self.current_page_index, self.zoom_factor):
            return
        _page, zoom, pdf_point, on_screen = anchor
        area = self.window.scroll_area
        area.horizontalScrollBar().setValue(round(pdf_point.x() * zoom - on_screen.x()))
        area.verticalScrollBar().setValue(round(pdf_point.y() * zoom - on_screen.y()))

    def zoom_in(self):
        if self.pdf_service.doc is not None:
            self.zoom_factor = min(MAX_ZOOM * self._text_scale(), self.zoom_factor + 0.25 * self._text_scale())
            self.render_current_page()

    def zoom_out(self):
        if self.pdf_service.doc is not None:
            self.zoom_factor = max(MIN_ZOOM * self._text_scale(), self.zoom_factor - 0.25 * self._text_scale())
            self.render_current_page()

    def reset_zoom(self):
        if self.pdf_service.doc is not None:
            self.zoom_factor = 2.0 * self._text_scale()
            self.render_current_page()

    def fit_width(self):
        if self.pdf_service.doc is None:
            return
        page_width, _page_height = self.pdf_service.page_size(self.current_page_index)
        reading_column = self.window.scroll_area.parent()
        available = max(200, reading_column.width() - 72)
        scale = self._text_scale()
        if self.pdf_service.is_reflowable:
            page_width = PAGE_WIDTH / scale  # a narrow column stays narrow instead of getting larger text
        self.zoom_factor = max(MIN_ZOOM * scale, min(MAX_ZOOM * scale, (available / page_width) - 0.25 * scale))
        self.render_current_page()

    def selection_anchor_rect(self):
        if not self.selection.pdf.selected_words:
            return QRect()
        first_line_key = (int(self.selection.pdf.selected_words[0][5]), int(self.selection.pdf.selected_words[0][6]))
        first_line_words = [word for word in self.selection.pdf.selected_words if (int(word[5]), int(word[6])) == first_line_key]
        left = min(word[0] for word in first_line_words)
        top = min(word[1] for word in first_line_words)
        right = max(word[2] for word in first_line_words)
        bottom = max(word[3] for word in first_line_words)
        local_rect = QRect(
            int(left * self.zoom_factor),
            int(top * self.zoom_factor),
            max(1, int((right - left) * self.zoom_factor)),
            max(1, int((bottom - top) * self.zoom_factor)),
        )
        return QRect(self.window.pdf_label.mapTo(self.window, local_rect.topLeft()), local_rect.size())
