"""Keeps what is saved about a book (position, completed pages, bookmarks) right when its layout changes.

Page numbers are saved together with the layout they were counted in. A book that is opened in
another layout has them converted, so a change of text size needs no visit to every book.
"""

from __future__ import annotations

import logging

from immersion_app.core.bookmarks import Bookmarks, file_key
from immersion_app.core.completion_tracker import CompletionTracker
from immersion_app.core.reading_layout import Place, PlaceFinder, ReadingLayout, current_layout

logger = logging.getLogger(__name__)


def _ranges(pages: list[int]) -> list[tuple[int, int]]:
    """``[0, 1, 2, 7]`` -> ``[(0, 3), (7, 8)]``."""
    ranges: list[tuple[int, int]] = []
    for page in sorted(pages):
        if ranges and ranges[-1][1] == page:
            ranges[-1] = (ranges[-1][0], page + 1)
        else:
            ranges.append((page, page + 1))
    return ranges


class SavedPlaces:
    def __init__(self, user_data: dict, completion: CompletionTracker, bookmarks: Bookmarks):
        self._user_data = user_data
        self._completion = completion
        self._bookmarks = bookmarks

    @property
    def _layouts(self) -> dict:
        return self._user_data.setdefault("progress", {}).setdefault("layouts", {})

    def convert(self, path: str, doc, page: int, location: tuple[int, int] | None = None,
                place: Place | None = None) -> int:
        """Convert everything saved about the EPUB to the layout of ``doc``; returns the page to open.

        ``page`` and ``location`` (chapter, page in it) are in the saved layout; ``place`` wins over both.
        """
        saved, now = ReadingLayout.from_key(self._layouts.get(file_key(path))), current_layout()
        if saved == now:
            return self._page_at(doc, page, location)
        completed = self._completion.entries(path)
        marks = self._bookmarks.entries(path)
        try:
            old_doc = saved.open(path)
            try:
                last = old_doc.page_count - 1
                old = PlaceFinder(old_doc)
                place = place or old.place(max(0, min(self._page_at(old_doc, page, location), last)))
                ranges = [(old.place(start), old.place(end))
                          for start, end in _ranges([entry["page"] for entry in completed if entry["page"] <= last])]
                mark_places = [tuple(mark.get("place") or old.place(min(mark["page"], last))) for mark in marks]
            finally:
                old_doc.close()
        finally:
            now.use_style()
        new = PlaceFinder(doc)
        pages = sorted({p for start, end in ranges for p in range(new.boundary(start), new.boundary(end))})
        dates = [entry.get("completed_at", "") for entry in completed]
        self._completion.replace(path, [
            {"page": p, "completed_at": dates[index * len(dates) // len(pages)]} for index, p in enumerate(pages)])
        self._bookmarks.replace(path, [{**mark, "place": list(where), "page": new.page(where)}
                                       for mark, where in zip(marks, mark_places)])
        self._layouts[file_key(path)] = now.key
        logger.info("Converted saved pages of %s from layout %s to %s", path, saved.key, now.key)
        return new.page(place)

    @staticmethod
    def _page_at(doc, page: int, location: tuple[int, int] | None) -> int:
        if location is None:
            return page
        try:
            return int(doc.page_number_from_location(location))
        except Exception:
            return page
