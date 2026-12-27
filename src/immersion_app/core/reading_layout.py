"""How EPUB text is laid out, and how to find a place again after that changes.

Pages of an EPUB depend on the text size, font, spacing and width. A *place* does not: it is
``(chapter, number of characters before it in the chapter)``.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass

import pymupdf

PAGE_WIDTH = 600.0
PAGE_HEIGHT = 800.0
FONT_SIZE = 11.0

TEXT_SIZES = (80, 90, 100, 110, 125, 150, 175, 200)  # percent
FONTS = {"book": "", "serif": "serif", "sans": "sans-serif"}
SPACINGS = {"book": 0.0, "normal": 1.4, "wide": 1.7, "extra-wide": 2.0}
WIDTHS = {"wide": PAGE_WIDTH, "medium": 480.0, "narrow": 380.0}

# MuPDF doesn't know furigana and prints it full size between the words.
_RUBY_CSS = "rt { font-size: 0.5em; vertical-align: super; } rp { display: none; }"

Place = tuple[int, int]


@dataclass(frozen=True)
class ReadingLayout:
    text_size: int = 100
    font: str = "book"
    spacing: str = "book"
    width: str = "wide"

    @classmethod
    def from_preferences(cls, preferences: dict) -> "ReadingLayout":
        size, font = preferences.get("reading_text_size"), preferences.get("reading_font")
        spacing, width = preferences.get("reading_spacing"), preferences.get("reading_width")
        return cls(size if size in TEXT_SIZES else 100, font if font in FONTS else "book",
                   spacing if spacing in SPACINGS else "book", width if width in WIDTHS else "wide")

    def to_preferences(self) -> dict:
        return {"reading_text_size": self.text_size, "reading_font": self.font,
                "reading_spacing": self.spacing, "reading_width": self.width}

    @property
    def key(self) -> str:
        return f"{self.text_size}/{self.font}/{self.spacing}/{self.width}"

    @classmethod
    def from_key(cls, key) -> "ReadingLayout":
        """The standard layout if ``key`` is missing: that is what books had before there was a choice."""
        parts = str(key or "").split("/")
        if len(parts) != 4 or not parts[0].isdigit():
            return cls()
        return cls.from_preferences(dict(zip(cls().to_preferences(), (int(parts[0]), *parts[1:]))))

    @property
    def scale(self) -> float:
        return self.text_size / 100

    def use_style(self) -> None:
        """MuPDF has one style sheet for all documents and reads it when it opens one."""
        rules = ""
        if family := FONTS[self.font]:
            rules += f"font-family: {family} !important; "
        if spacing := SPACINGS[self.spacing]:
            rules += f"line-height: {spacing} !important; "
        pymupdf.mupdf.fz_set_user_css(_RUBY_CSS + (f" * {{ {rules}}}" if rules else ""))

    def open(self, path):
        """Open a document, with this layout if it is reflowable.

        Larger text is a smaller page shown at a larger zoom, which also works for books
        with fixed font sizes.
        """
        self.use_style()
        doc = pymupdf.open(path)
        if doc.is_reflowable:
            self._lay_out(doc)
        return doc

    def _lay_out(self, doc) -> None:
        doc.layout(width=WIDTHS[self.width] / self.scale, height=PAGE_HEIGHT / self.scale, fontsize=FONT_SIZE)


_current = ReadingLayout()


def current_layout() -> ReadingLayout:
    """What the reader uses, so page numbers mean the same everywhere in the app."""
    return _current


def set_current_layout(layout: ReadingLayout) -> None:
    global _current
    _current = layout


class PlaceFinder:
    """Converts between pages and places of one laid-out document."""

    def __init__(self, doc):
        self._doc = doc
        self._starts: dict[int, list[int]] = {}

    def _chapter_starts(self, chapter: int) -> list[int]:
        """Characters before each page of the chapter, and in all of it."""
        if chapter not in self._starts:
            starts = [0]
            for page in range(self._doc.chapter_page_count(chapter)):
                text = self._doc.load_page((chapter, page)).get_text("text")
                # Without spaces and hyphens, which depend on where lines end.
                starts.append(starts[-1] + sum(1 for c in text if not c.isspace() and c not in "-\u00ad\u2010"))
            self._starts[chapter] = starts
        return self._starts[chapter]

    def place(self, page_index: int) -> Place:
        """Where the page starts; for the page count, the end of the book."""
        if page_index >= self._doc.page_count:
            return self._doc.chapter_count, 0
        chapter, page = self._doc.location_from_page_number(page_index)
        return chapter, self._chapter_starts(chapter)[page]

    def page(self, place: Place) -> int:
        """The page that has the place on it."""
        chapter, offset = place
        if chapter >= self._doc.chapter_count:
            return self._doc.page_count - 1
        starts = self._chapter_starts(chapter)
        page = min(max(0, bisect_right(starts, offset) - 1), max(0, len(starts) - 2))
        return self._doc.page_number_from_location((chapter, page))

    def boundary(self, place: Place) -> int:
        """The page whose start is nearest to the place; the page count for the end of the book."""
        if place[0] >= self._doc.chapter_count:
            return self._doc.page_count
        page = self.page(place)
        starts, first = self._chapter_starts(place[0]), self._doc.page_number_from_location((place[0], 0))
        start, end = starts[page - first], starts[page - first + 1]
        return page + (1 if place[1] - start > end - place[1] else 0)
