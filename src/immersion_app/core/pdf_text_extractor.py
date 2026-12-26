"""Rebuild the running text of a PDF: paragraphs, headings and pictures in reading order. No GUI."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median
from typing import Callable, Iterator

import pymupdf

HEADING = "heading"
PARAGRAPH = "paragraph"
PICTURE = "picture"

# Sizes relative to the size of the body text.
HEADING_SIZE = 1.15
NOTE_SIZE = 0.88
MAX_HEADING_WORDS = 14
# A header or footer is the same (apart from numbers), at the same height, on at least this many
# pages with small gaps (left and right pages often differ). Bibliographies also repeat lines like
# "Fölsing, p. 19" at page edges, but not that regularly.
REPEATED_PAGES = 3
REPEATED_GAP = 2
EDGE_ROWS = 2
# Pages read to learn the body text size and line spacing.
SAMPLE_PAGES = 60
MIN_PICTURE_POINTS = 24
FULL_PAGE = 0.85
EPUB_PICTURES = ("png", "jpeg", "jpg", "gif")

_ENDS_SENTENCE = re.compile(r"""[.!?…:。！？][\"'»”’)\]」』]*(?:\[?\d{1,3}\]?)?$""")
_PAGE_NUMBER = re.compile(r"^\W*\d{1,4}\W*$")
_BULLET = re.compile(r"^(?:[•◦▪■●*]|[-–]\s|\(?\d{1,2}[.)]\s|\(?[a-z]\)\s)")


@dataclass
class Element:
    kind: str
    text: str = ""
    data: bytes = b""
    extension: str = ""
    contents: list[str] = field(default_factory=list)  # contents-list titles that point here
    has_contents_list: bool = False


@dataclass
class _Row:
    """One printed line."""

    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    size: float
    left: float = 0.0  # edges of the column it belongs to
    right: float = 0.0

    @property
    def width(self) -> float:
        return max(1.0, self.right - self.left)


@dataclass
class _Picture:
    data: bytes
    extension: str


def _letters(text: str) -> str:
    return "".join(char for char in text.casefold() if char.isalnum())


def extract_elements(path: str | Path, step: Callable[[int, int], None]) -> Iterator[Element]:
    """Yield the document's elements. ``step(done, total)`` is called for every page and may raise."""
    with pymupdf.open(path) as doc:
        if doc.needs_pass:
            raise ValueError("This PDF is password-protected. Save a copy without the password first.")
        yield from _Reader(doc, step).elements()


class _Reader:
    def __init__(self, doc, step):
        self.doc = doc
        self.step = step
        self.contents: dict[int, list[str]] = {}
        for _, title, page in doc.get_toc():
            if page >= 1 and title.strip():
                self.contents.setdefault(page - 1, []).append(" ".join(title.split()))
        self.repeated: set[tuple[str, int]] = set()
        self.logos: set[bytes] = set()
        self.body_size = 11.0
        self.pitch = 14.0
        # Paragraph being built, and what has to wait until it is complete.
        self.rows: list[_Row] = []
        self.is_heading = False
        self.titles: list[str] = []
        self.waiting: list[Element] = []
        self.notes: list[_Row] = []

    # -------------------------------------------------------------- first pass

    def _survey(self):
        """Learn the text size, line spacing, running headers and repeated pictures."""
        edges: dict[tuple[str, int], list[int]] = {}
        logos: Counter[bytes] = Counter()
        sizes: Counter[float] = Counter()
        pitches: list[float] = []
        count = self.doc.page_count
        sample = set(range(0, count, max(1, count // SAMPLE_PAGES)))
        for index in range(count):
            self.step(index, count * 2)
            page = self.doc.load_page(index)
            rows = self._page_rows(page.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT))
            for row in self._edge_rows(rows):
                edges.setdefault(self._edge_key(row), []).append(index)
            logos.update({info["digest"] for info in page.get_image_info(hashes=True)})
            if index in sample:
                for row in rows:
                    sizes[round(row.size, 1)] += len(row.text)
                pitches += [b.y0 - a.y0 for a, b in zip(rows, rows[1:]) if 0 < b.y0 - a.y0 < 3 * a.size]
        self.repeated = {key for key, pages in edges.items() if self._longest_run(pages) >= REPEATED_PAGES}
        self.logos = {digest for digest, pages in logos.items() if pages >= REPEATED_PAGES}
        if sizes:
            self.body_size = sizes.most_common(1)[0][0]
        if pitches:
            self.pitch = median(pitches)

    @staticmethod
    def _edge_key(row: _Row) -> tuple[str, int]:
        return re.sub(r"\d+", "#", " ".join(row.text.split())), round(row.y0 / 4)

    @staticmethod
    def _longest_run(pages: list[int]) -> int:
        longest = run = 1
        for previous, page in zip(pages, pages[1:]):
            if page != previous:  # the same line twice on one page counts once
                run = run + 1 if page - previous <= REPEATED_GAP else 1
                longest = max(longest, run)
        return longest

    @staticmethod
    def _edge_rows(rows: list[_Row]) -> list[_Row]:
        ordered = sorted(rows, key=lambda row: row.y0)
        return ordered[:EDGE_ROWS] + ordered[EDGE_ROWS:][-EDGE_ROWS:]

    def _page_rows(self, page_dict: dict) -> list[_Row]:
        return [row for block in page_dict["blocks"] if block["type"] == 0 for row in self._block_rows(block)]

    @staticmethod
    def _block_rows(block: dict) -> list[_Row]:
        rows: list[_Row] = []
        for line in block["lines"]:
            if abs(line["dir"][1]) > 0.1:
                continue  # rotated text: margin stamps, axis labels
            text = "".join(span["text"] for span in line["spans"])
            if not text.strip():
                continue
            size = max(line["spans"], key=lambda span: len(span["text"].strip()))["size"]
            x0, y0, x1, y1 = line["bbox"]
            last = rows[-1] if rows else None
            # Wide gaps split one printed line into several.
            if last and x0 >= last.x1 - 1 and min(y1, last.y1) - max(y0, last.y0) > 0.5 * min(y1 - y0, last.y1 - last.y0):
                last.text = f"{last.text.rstrip()} {text.strip()}"
                last.x1, last.y0, last.y1 = x1, min(y0, last.y0), max(y1, last.y1)
                last.size = max(last.size, size)
            else:
                rows.append(_Row(text.strip(), x0, y0, x1, y1, size))
        return rows

    # ------------------------------------------------------------- second pass

    def elements(self) -> Iterator[Element]:
        self._survey()
        count = self.doc.page_count
        for index in range(count):
            self.step(count + index, count * 2)
            page = self.doc.load_page(index)
            yield from self._page_elements(page, self.contents.get(index, []))
        yield from self._close()

    def _page_elements(self, page, titles: list[str]) -> Iterator[Element]:
        blocks = page.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT)["blocks"]
        has_text = any(block["type"] == 0 for block in blocks)
        logos = {info["number"] for info in page.get_image_info(hashes=True) if info["digest"] in self.logos}
        items: list[_Row | _Picture] = []
        for block in blocks:
            if block["type"] == 0:
                items += self._block_rows(block)
            elif block["number"] not in logos:
                picture = self._picture(block, page.rect, has_text)
                if picture:
                    items.append(picture)
        rows = [item for item in items if isinstance(item, _Row)]
        edge = {id(row) for row in self._edge_rows(rows)}
        # Large text is a heading, even when only its number changes from page to page.
        dropped = {id(row) for row in rows if id(row) in edge and row.size < HEADING_SIZE * self.body_size
                   and (self._edge_key(row) in self.repeated or _PAGE_NUMBER.match(row.text))}
        items = [item for item in items if id(item) not in dropped]
        rows = [row for row in rows if id(row) not in dropped]
        self._set_columns(rows)

        targets = self._title_rows(rows, titles)
        unplaced = [title for title in titles if title not in {t for found in targets.values() for t in found}]
        first_on_page = True
        for item in items:
            if isinstance(item, _Picture):
                element = Element(PICTURE, data=item.data, extension=item.extension)
                if self.rows:
                    self.waiting.append(element)  # don't cut the paragraph around it
                else:
                    yield element
                continue
            if item.size < NOTE_SIZE * self.body_size:
                self.notes.append(item)
                continue
            starting = targets.get(id(item), [])
            heading = self._is_heading(item) or (bool(starting) and self._is_title_only(item, starting))
            if self.rows and (starting or self._starts_paragraph(item, heading, first_on_page)):
                yield from self._close()
            if not self.rows:
                self.titles = unplaced
                unplaced = []
                self.is_heading = heading
            self.titles = self.titles + starting
            self.rows.append(item)
            first_on_page = False
        if unplaced and self.rows:
            self.titles = self.titles + unplaced  # one paragraph runs through the whole page
        elif unplaced:
            self.contents.setdefault(page.number + 1, [])[:0] = unplaced
        if not self.rows:
            yield from self._close()

    def _picture(self, block: dict, page_rect, has_text: bool) -> _Picture | None:
        x0, y0, x1, y1 = block["bbox"]
        if min(x1 - x0, y1 - y0) < MIN_PICTURE_POINTS:
            return None
        # A page-sized picture under text is the scan the text was read from, or a background.
        if has_text and (x1 - x0) * (y1 - y0) > FULL_PAGE * page_rect.width * page_rect.height:
            return None
        data, extension = block["image"], block["ext"]
        if extension not in EPUB_PICTURES:
            try:
                pixmap = pymupdf.Pixmap(data)
                if pixmap.colorspace is None or pixmap.colorspace.n > 3:
                    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pixmap)
                data, extension = pixmap.tobytes("png"), "png"
            except Exception:
                return None  # one unreadable picture must not lose the text
        return _Picture(data, extension)

    @staticmethod
    def _set_columns(rows: list[_Row]):
        """Give every row the edges of its column (the page has one or two)."""
        if not rows:
            return
        left, right = min(row.x0 for row in rows), max(row.x1 for row in rows)
        middle = (left + right) / 2
        slack = 0.03 * (right - left)
        sides = {
            "left": [row for row in rows if row.x1 <= middle + slack],
            "right": [row for row in rows if row.x0 >= middle - slack],
        }
        two = all(len(side) >= max(5, 0.25 * len(rows)) for side in sides.values())
        groups = [*sides.values(), [r for r in rows if r.x1 > middle + slack and r.x0 < middle - slack]] if two else [rows]
        for group in groups:
            if not group:
                continue
            starts = Counter(round(row.x0) for row in group)
            edge = starts.most_common(1)[0][0]
            end = sorted(row.x1 for row in group)[int(0.9 * (len(group) - 1))]
            for row in group:
                row.left, row.right = float(edge), end

    @staticmethod
    def _title_rows(rows: list[_Row], titles: list[str]) -> dict[int, list[str]]:
        """Rows where contents-list titles are printed, by ``id(row)``."""
        found: dict[int, list[str]] = {}
        for title in titles:
            wanted = _letters(title)
            for row in rows:
                text = _letters(row.text)
                if len(text) >= 3 and wanted and (text == wanted or (len(text) >= 8 and wanted.startswith(text))):
                    found.setdefault(id(row), []).append(title)
                    break
        return found

    @staticmethod
    def _is_title_only(row: _Row, titles: list[str]) -> bool:
        return len(row.text.split()) <= MAX_HEADING_WORDS and any(
            _letters(title).startswith(_letters(row.text)) for title in titles)

    def _is_heading(self, row: _Row) -> bool:
        if len(row.text.split()) > MAX_HEADING_WORDS or not _letters(row.text):
            return False
        if row.size >= HEADING_SIZE * self.body_size:
            return True
        before, after = row.x0 - row.left, row.right - row.x1
        centred = min(before, after) > 0.04 * row.width and abs(before - after) < 0.06 * row.width
        return centred and not _ENDS_SENTENCE.search(row.text)

    def _starts_paragraph(self, row: _Row, heading: bool, first_on_page: bool) -> bool:
        last = self.rows[-1]
        if self._is_drop_cap(last, row):
            self.is_heading = False
            return False
        if heading != self.is_heading:
            return True
        moved = first_on_page or row.y0 < last.y0  # next page or column
        gap = 0.0 if moved else row.y0 - last.y0
        if heading:
            return moved or gap > 2 * max(self.pitch, row.size) or abs(row.size - last.size) > 1
        if gap > 1.45 * self.pitch or _BULLET.match(row.text):
            return True
        ended = bool(_ENDS_SENTENCE.search(last.text))
        short = last.x1 < last.right - 0.12 * last.width
        indented = 0.6 * row.size < row.x0 - row.left < 0.3 * row.width
        # A hanging indent repeats on every line, a first-line indent doesn't.
        indented = indented and (moved or row.x0 - last.x0 > 0.5 * row.size)
        return ended and (short or indented)

    @staticmethod
    def _is_drop_cap(last: _Row, row: _Row) -> bool:
        return len(last.text) == 1 and last.text.isalpha() and last.size > 1.5 * row.size and row.y0 < last.y1 - row.size

    def _close(self) -> Iterator[Element]:
        """Finish the current paragraph, then release the pictures and notes that waited for it."""
        if self.rows:
            yield Element(HEADING if self.is_heading else PARAGRAPH, _join(self.rows), contents=self.titles,
                          has_contents_list=bool(self.contents))
        yield from self.waiting
        if self.notes:
            yield Element(PARAGRAPH, _join(self.notes), has_contents_list=bool(self.contents))
        self.rows, self.waiting, self.notes, self.titles = [], [], [], []


def _join(rows: list[_Row]) -> str:
    text = rows[0].text
    if len(rows) > 1 and _Reader._is_drop_cap(rows[0], rows[1]):
        text, rows = text + rows[1].text, rows[1:]
    for row in rows[1:]:
        if re.search(r"[^\W\d_][-\u00ad\u2010]$", text) and row.text[:1].islower():
            text = text[:-1] + row.text  # a word split over two lines
        elif re.search(r"[\u3040-\u30ff\u3400-\u9fff、。]$", text):
            text += row.text
        else:
            text = f"{text} {row.text}"
    return text
