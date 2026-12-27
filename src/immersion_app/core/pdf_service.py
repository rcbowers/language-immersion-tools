"""PDF document service."""

from __future__ import annotations

import re
import threading
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import pymupdf
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from immersion_app.core.perf import perf_timed
from immersion_app.core.reading_layout import Place, PlaceFinder, current_layout
from immersion_app.core.signals import safe_emit
from immersion_app.core.page_words import SplitWord, same_token, sentence_around, split_page, text_of
from immersion_app.core.tokenizer import has_unspaced_script
from immersion_app.core.spaced_text_index import SpacedTextIndex


DOC_KIND_PDF = "pdf"
DOC_KIND_EPUB = "epub"
REFLOWABLE_SUFFIXES = {".epub"}
MAX_SENTENCE_CONTEXT_CHARS = 400


class PasswordNeeded(Exception):
    """The document is encrypted and the password was missing or wrong."""


class ProtectedBook(Exception):
    """The book has DRM: only the shop's own app can open it."""


def _has_drm(path: str) -> bool:
    try:
        with zipfile.ZipFile(path) as book:
            return bool({"META-INF/rights.xml", "META-INF/sinf.xml", "META-INF/license.lcpl"} & set(book.namelist()))
    except (OSError, zipfile.BadZipFile):
        return False


def doc_kind_for_path(path: str) -> str:
    """Document kind ("pdf" or "epub") derived from the file suffix."""
    return DOC_KIND_EPUB if Path(path).suffix.lower() in REFLOWABLE_SUFFIXES else DOC_KIND_PDF


@dataclass
class PdfRenderResult:
    page_index: int
    page_count: int
    width: int
    height: int
    stride: int
    samples: bytes
    words: list[tuple]
    word_order: list[tuple]
    line_map: dict[tuple[int, int], list[tuple]]
    zoom_factor: float = 1.0
    dark: bool = False

    @property
    def nbytes(self) -> int:
        return len(self.samples)


class _RenderTaskSignals(QObject):
    # request_id, generation, tag, result (None when the task was skipped as stale)
    finished = Signal(int, int, object, object)
    failed = Signal(int, int, object, str)


class PdfRenderTask(QRunnable):
    """Rasterize one page on a worker thread.

    Emits ``finished`` with ``result=None`` when ``is_stale()`` is true at start,
    so callers can clear their in-flight bookkeeping without doing the work.
    """

    def __init__(self, service: "PDFService", page_index: int, zoom_factor: float, dark: bool,
                 request_id: int, generation: int, tag, is_stale: Callable[[], bool], paper: int | None = None,
                 split_language: str = ""):
        super().__init__()
        self.service = service
        self.page_index = page_index
        self.zoom_factor = zoom_factor
        self.dark = dark
        self.paper = paper
        self.split_language = split_language
        self.request_id = request_id
        self.generation = generation
        self.tag = tag
        self.is_stale = is_stale
        self.signals = _RenderTaskSignals()

    def run(self):
        try:
            if self.is_stale():
                safe_emit(self.signals.finished, self.request_id, self.generation, self.tag, None)
                return
            result = self.service.render_page(self.page_index, self.zoom_factor, self.dark, self.paper,
                                              self.split_language)
        except Exception as exc:
            safe_emit(self.signals.failed, self.request_id, self.generation, self.tag, str(exc))
            return
        safe_emit(self.signals.finished, self.request_id, self.generation, self.tag, result)


class _SearchTaskSignals(QObject):
    # request_id, matches as ``[(page_index, (x0, y0, x1, y1)), ...]`` in reading order
    finished = Signal(int, object)


class PdfSearchTask(QRunnable):
    """Search the whole document on a worker thread. Emits nothing once ``is_stale()`` is true."""

    def __init__(self, service: "PDFService", query: str, request_id: int, is_stale: Callable[[], bool]):
        super().__init__()
        self.service = service
        self.query = query
        self.request_id = request_id
        self.is_stale = is_stale
        self.signals = _SearchTaskSignals()

    def run(self):
        matches = []
        # The lock is taken per page so page renders can interleave with a long search.
        for page_index in range(self.service.page_count()):
            if self.is_stale():
                return
            try:
                rects = self.service.search_page(page_index, self.query)
            except Exception:
                continue  # one unreadable page must not lose the rest of the results
            matches.extend((page_index, rect) for rect in rects)
        safe_emit(self.signals.finished, self.request_id, matches)


class PDFService(QObject):
    document_loaded = Signal(str, int)
    document_closed = Signal()
    # request_id, generation, tag, result (None = skipped as stale)
    page_rendered = Signal(int, int, object, object)
    page_render_failed = Signal(int, int, object, str)
    # request_id, matches
    search_finished = Signal(int, object)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.doc = None
        self.current_path = ""
        self._places: PlaceFinder | None = None  # EPUB only
        # Original sentences when the document is a "Space out sentences" copy, else None.
        self._spaced_index: SpacedTextIndex | None = None
        # ``pymupdf.Document`` is not safe for concurrent use: every access goes through this lock.
        self._doc_lock = threading.RLock()
        self._page_sizes: dict[int, tuple[float, float]] = {}
        # One dedicated render thread so page rendering never starves the global pool
        # (translation, Anki, previews) and renders run strictly in priority order.
        self._render_pool = QThreadPool(self)
        self._render_pool.setMaxThreadCount(1)

    def load_document(self, path: str, password: str = ""):
        """Raises ``PasswordNeeded``, ``ProtectedBook`` or whatever MuPDF says about a damaged file."""
        if doc_kind_for_path(path) == DOC_KIND_EPUB and _has_drm(path):
            raise ProtectedBook(path)
        doc = current_layout().open(path)
        if doc.needs_pass and not doc.authenticate(password):
            doc.close()
            raise PasswordNeeded(path)
        spaced_index = SpacedTextIndex.load(path) if doc.is_reflowable else None
        self.close_document()
        self._spaced_index = spaced_index
        with self._doc_lock:
            self.doc = doc
            self._places = PlaceFinder(doc) if doc.is_reflowable else None
            self.current_path = path
            self._page_sizes = {}
        self.document_loaded.emit(path, doc.page_count)
        return doc

    @property
    def doc_kind(self) -> str:
        """"epub" for reflowable documents, otherwise "pdf"."""
        return doc_kind_for_path(self.current_path) if self.current_path else DOC_KIND_PDF

    @property
    def is_reflowable(self) -> bool:
        return self.doc is not None and bool(self.doc.is_reflowable)

    @property
    def document_lock(self):
        """Hold it for direct use of ``doc``: pages may be rendering on another thread."""
        return self._doc_lock

    @property
    def text_scale(self) -> float:
        """How much larger than usual the text of an EPUB is laid out."""
        return current_layout().scale if self.is_reflowable else 1.0

    def place_of(self, page_index: int) -> Place | None:
        """The start of an EPUB page, independent of the layout."""
        with self._doc_lock:
            return self._places.place(page_index) if self._places is not None and self.doc is not None else None

    def first_words(self, page_index: int, count: int = 8) -> str:
        with self._doc_lock:
            words = self.doc.load_page(page_index).get_text("text").split() if self.doc is not None else []
        text = " ".join(words[:count])
        return text if len(text) <= 80 else text[:80] + "…"

    def get_toc(self) -> list[tuple[int, str, int]]:
        """Table of contents as ``(level, title, 0-based page index)`` entries."""
        with self._doc_lock:
            if self.doc is None:
                return []
            entries = []
            for level, title, page in self.doc.get_toc():
                if page >= 1:
                    entries.append((int(level), str(title), int(page) - 1))
            return entries

    def location_for_page(self, page_index: int) -> tuple[int, int] | None:
        """Layout-independent-ish ``(chapter, page_in_chapter)`` for reflowable docs, else None."""
        with self._doc_lock:
            if not self.is_reflowable or not (0 <= page_index < self.doc.page_count):
                return None
            chapter, page = self.doc.location_from_page_number(page_index)
            return int(chapter), int(page)

    def page_for_location(self, chapter: int, page: int) -> int | None:
        """Inverse of ``location_for_page``; None when unavailable or out of range."""
        with self._doc_lock:
            if not self.is_reflowable:
                return None
            try:
                index = int(self.doc.page_number_from_location((int(chapter), int(page))))
            except Exception:
                return None
            return index if 0 <= index < self.doc.page_count else None

    def close_document(self):
        with self._doc_lock:
            had_doc = self.doc is not None
            if had_doc:
                self.doc.close()
                self.doc = None
                self._places = None
                self._spaced_index = None
                self.current_path = ""
                self._page_sizes = {}
        if had_doc:
            self.document_closed.emit()

    def page_size(self, page_index: int) -> tuple[float, float]:
        """Page size in PDF points. Cached so the UI thread rarely waits on the render lock."""
        cached = self._page_sizes.get(page_index)
        if cached is not None:
            return cached
        with self._doc_lock:
            rect = self.doc.load_page(page_index).rect
            size = (float(rect.width), float(rect.height))
            self._page_sizes[page_index] = size
        return size

    def render_async(self, page_index: int, zoom_factor: float, dark: bool, request_id: int, generation: int,
                     tag, is_stale: Callable[[], bool], priority: int = 0, paper: int | None = None,
                     split_language: str = "") -> PdfRenderTask:
        """Queue a render; results arrive on the UI thread via ``page_rendered`` / ``page_render_failed``."""
        task = PdfRenderTask(self, page_index, zoom_factor, dark, request_id, generation, tag, is_stale, paper,
                             split_language)
        # Connecting to QObject methods makes Qt queue the delivery onto the UI thread.
        task.signals.finished.connect(self._on_render_finished)
        task.signals.failed.connect(self._on_render_failed)
        self._render_pool.start(task, priority)
        return task

    def _on_render_finished(self, request_id, generation, tag, result):
        self.page_rendered.emit(request_id, generation, tag, result)

    def _on_render_failed(self, request_id, generation, tag, message):
        self.page_render_failed.emit(request_id, generation, tag, message)

    def wait_for_renders(self, timeout_ms: int = 5000) -> bool:
        return self._render_pool.waitForDone(timeout_ms)

    def search_page(self, page_index: int, query: str) -> list[tuple[float, float, float, float]]:
        """Bounding boxes (page points) of ``query`` on one page, case-insensitive."""
        with self._doc_lock:
            if self.doc is None or not (0 <= page_index < self.doc.page_count):
                return []
            return [tuple(rect) for rect in self.doc.load_page(page_index).search_for(query)]

    def search_async(self, query: str, request_id: int, is_stale: Callable[[], bool]) -> PdfSearchTask:
        """Search every page; results arrive on the UI thread via ``search_finished``."""
        task = PdfSearchTask(self, query, request_id, is_stale)
        task.signals.finished.connect(self._on_search_finished)
        QThreadPool.globalInstance().start(task)
        return task

    def _on_search_finished(self, request_id, matches):
        self.search_finished.emit(request_id, matches)

    def page_count(self) -> int:
        return 0 if self.doc is None else self.doc.page_count

    @perf_timed("pdf_service.render_page")
    def render_page(self, page_index: int, zoom_factor: float, dark: bool = False,
                    paper: int | None = None, split_language: str = "") -> PdfRenderResult | None:
        """Rasterize a page plus its word boxes. Pure page content: no selection/vocabulary highlights.

        Safe to call from a worker thread. ``dark`` inverts the page colours.
        ``paper`` (0xRRGGBB) replaces the page's white (black once inverted); the text keeps its colour.
        ``split_language`` (Japanese or Chinese) splits lines without spaces into words.
        """
        with self._doc_lock:
            if self.doc is None:
                return None
            page = self.doc.load_page(page_index)
            matrix = pymupdf.Matrix(zoom_factor, zoom_factor)
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            if dark:
                pix.invert_irect()
            if paper is not None:
                pix.tint_with(paper if dark else 0x000000, 0xFFFFFF if dark else paper)
            words = page.get_text("words")
            raw = None
            if split_language and any(has_unspaced_script(word[4]) for word in words):
                raw = page.get_text("rawdict", flags=pymupdf.TEXTFLAGS_WORDS)
            page_count = self.doc.page_count
            rect = page.rect
            self._page_sizes[page_index] = (float(rect.width), float(rect.height))
            width, height, stride, samples = pix.width, pix.height, pix.stride, bytes(pix.samples)
        if raw is not None:
            words = split_page(raw, split_language)
        word_order = sorted(words, key=lambda w: (int(w[5]), int(w[6]), int(w[7]), float(w[1]), float(w[0])))
        return PdfRenderResult(
            page_index=page_index,
            page_count=page_count,
            width=width,
            height=height,
            stride=stride,
            samples=samples,
            words=words,
            word_order=word_order,
            line_map=self.build_line_index(words),
            zoom_factor=zoom_factor,
            dark=dark,
        )

    def build_line_index(self, words: list[tuple]) -> dict[tuple[int, int], list[tuple]]:
        line_map: dict[tuple[int, int], list[tuple]] = {}
        for word in words:
            key = (int(word[5]), int(word[6]))
            line_map.setdefault(key, []).append(word)
        for key in line_map:
            line_map[key].sort(key=lambda item: item.number if isinstance(item, SplitWord) else item[0])
        return line_map

    def word_key(self, word: tuple):
        return (
            float(word[0]),
            float(word[1]),
            float(word[2]),
            float(word[3]),
            str(word[4]),
            int(word[5]),
            int(word[6]),
            int(word[7]),
        )

    def word_at_point(self, word_order: list[tuple], x_pdf: float, y_pdf: float):
        for word in word_order:
            if word[0] <= x_pdf <= word[2] and word[1] <= y_pdf <= word[3]:
                return word
        return None

    @staticmethod
    def nearest_word(word_order: list[tuple], x_pdf: float, y_pdf: float, max_distance: float | None = None):
        """The word closest to a point, preferring its line; None if farther than ``max_distance``."""
        best, best_score = None, None
        for word in word_order:
            dx = max(word[0] - x_pdf, 0.0, x_pdf - word[2])
            dy = max(word[1] - y_pdf, 0.0, y_pdf - word[3])
            if max_distance is not None and max(dx, dy) > max_distance:
                continue
            score = dx + 3 * dy
            if best_score is None or score < best_score:
                best, best_score = word, score
        return best

    def resolve_selected_words(self, hit_word: tuple, shift_pressed: bool, anchor_key: tuple | None, page_word_order: list[tuple], page_word_index: dict[tuple, int]):
        hit_key = self.word_key(hit_word)
        hit_index = page_word_index.get(hit_key)
        if not shift_pressed or anchor_key is None:
            anchor_key = hit_key
        anchor_index = page_word_index.get(anchor_key)
        if anchor_index is None or hit_index is None:
            return [hit_word], hit_key
        start_idx = min(anchor_index, hit_index)
        end_idx = max(anchor_index, hit_index)
        # A word that runs over a line end is selected whole.
        while start_idx > 0 and same_token(page_word_order[start_idx - 1], page_word_order[start_idx]):
            start_idx -= 1
        while end_idx + 1 < len(page_word_order) and same_token(page_word_order[end_idx + 1], page_word_order[end_idx]):
            end_idx += 1
        return page_word_order[start_idx : end_idx + 1], anchor_key

    def extract_context(self, selected_words: list[tuple], line_map: dict[tuple[int, int], list[tuple]]) -> str:
        """The sentence (or line) the selection is in."""
        return self.context_and_span(selected_words, line_map)[0]

    def context_and_span(self, selected_words: list[tuple], line_map: dict[tuple[int, int], list[tuple]]
                         ) -> tuple[str, tuple[int, int] | None]:
        """The context, and in Japanese and Chinese where in it the selection is."""
        if not selected_words or not isinstance(selected_words[0], SplitWord):
            return self._spaced_language_context(selected_words, line_map), None
        if self._spaced_index is not None and (sentence := self._spaced_sentence(selected_words[0], line_map)):
            return sentence, None
        block = selected_words[0].block
        paragraph = [word for key in sorted(k for k in line_map if k[0] == block) for word in line_map[key]]
        sentence, start = sentence_around(selected_words, paragraph)
        if len(sentence) > MAX_SENTENCE_CONTEXT_CHARS:
            return text_of(line_map[(block, selected_words[0].line)]), None
        return sentence, (start, start + len(text_of(selected_words)))

    def _spaced_language_context(self, selected_words, line_map) -> str:
        if not selected_words:
            return ""
        line_key = (int(selected_words[0][5]), int(selected_words[0][6]))
        line_words = line_map.get(line_key, [selected_words[0]])
        line_text = " ".join(item[4] for item in line_words)
        if not self.is_reflowable:
            return line_text
        if self._spaced_index is not None:
            sentence = self._spaced_sentence(selected_words[0], line_map)
            if sentence:
                return sentence if len(sentence) <= MAX_SENTENCE_CONTEXT_CHARS else line_text
        # Book text flows across lines, so a full sentence is a better mining context than one line.
        return self._sentence_context(selected_words[0], line_map) or line_text

    def _spaced_sentence(self, word: tuple, line_map: dict[tuple[int, int], list[tuple]]) -> str:
        """The original sentence behind one step of a spaced copy ("" if not found)."""
        ordered = [item for key in sorted(line_map) for item in line_map[key]]
        position = next((index for index, item in enumerate(ordered) if item[5:8] == word[5:8]), None)
        if position is None:
            return ""
        before = " ".join(str(item[4]) for item in ordered[max(0, position - 40):position])
        after = " ".join(str(item[4]) for item in ordered[position + 1:position + 41])
        return self._spaced_index.sentence_at(before, str(word[4]), after)

    def _sentence_context(self, word: tuple, line_map: dict[tuple[int, int], list[tuple]]) -> str:
        """The punctuation-delimited sentence on the page containing ``word`` ("" if it can't be found)."""
        # Sentences never cross a block (paragraph/heading) boundary, so only the word's own block is searched.
        block = int(word[5])
        pieces: list[str] = []
        start = None
        offset = 0
        for key in sorted(k for k in line_map if k[0] == block):
            for item in line_map[key]:
                if key[1] == int(word[6]) and int(item[7]) == int(word[7]):
                    start = offset
                pieces.append(str(item[4]))
                offset += len(item[4]) + 1
        if start is None:
            return ""
        text = " ".join(pieces)
        for match in re.finditer(r"[^.!?…]+(?:[.!?…]+|$)", text, flags=re.DOTALL):
            if match.start() <= start < match.end():
                sentence = " ".join(match.group(0).split())
                return sentence if len(sentence) <= MAX_SENTENCE_CONTEXT_CHARS else ""
        return ""

    def source_name(self) -> str:
        return Path(self.current_path).name if self.current_path else ""

    def merge_highlight_bboxes(self, selected_words: list[tuple]) -> list[tuple[float, float, float, float]]:
        """
        Merge bounding boxes for consecutive words on the same line into continuous highlights.

        Args:
            selected_words: List of word tuples with structure (x0, y0, x1, y1, text, block, line, word_num, ...)

        Returns:
            List of merged bounding boxes (x0, y0, x1, y1) - one per line
        """
        if not selected_words:
            return []

        # Group words by line (block number and line number)
        lines = {}
        for word in selected_words:
            line_key = (int(word[5]), int(word[6]))
            if line_key not in lines:
                lines[line_key] = []
            lines[line_key].append(word)

        # Create merged bounding boxes for each line
        merged_bboxes = []
        for line_words in lines.values():
            # Find the extents of all words on this line
            x0 = min(w[0] for w in line_words)
            y0 = min(w[1] for w in line_words)
            x1 = max(w[2] for w in line_words)
            y1 = max(w[3] for w in line_words)
            merged_bboxes.append((x0, y0, x1, y1))

        return merged_bboxes
