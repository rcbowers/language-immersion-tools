"""Changing the text of EPUBs must not lose the place, completed pages or bookmarks."""

from __future__ import annotations

import pytest

from epub_fixtures import make_epub  # noqa: F401 (fixture)

from immersion_app.core import reading_layout
from immersion_app.core.bookmarks import Bookmarks
from immersion_app.core.completion_tracker import CompletionTracker
from immersion_app.core.pdf_service import PDFService
from immersion_app.core.reading_layout import PlaceFinder, ReadingLayout, set_current_layout
from immersion_app.core.saved_places import SavedPlaces

LARGE = ReadingLayout(text_size=175, font="sans", spacing="wide", width="narrow")


@pytest.fixture(autouse=True)
def standard_layout():
    set_current_layout(ReadingLayout())
    yield
    set_current_layout(ReadingLayout())
    ReadingLayout().use_style()


@pytest.fixture
def book(qapp, make_epub):  # noqa: F811
    data = {}
    service, tracker, marks = PDFService(), CompletionTracker(data), Bookmarks(data)
    path = str(make_epub(chapters=3))
    yield service, tracker, marks, SavedPlaces(data, tracker, marks), path, data
    service.close_document()


def _words(service, page):
    return service.doc.load_page(page).get_text("text").split()


def test_places_and_pages_convert_both_ways(book):
    service, *_, path, _data = book
    for layout in (ReadingLayout(), LARGE):
        set_current_layout(layout)
        doc = service.load_document(path)
        finder = PlaceFinder(doc)
        for page in range(doc.page_count):
            assert finder.page(finder.place(page)) == page == finder.boundary(finder.place(page))
        assert finder.boundary(finder.place(doc.page_count)) == doc.page_count


def test_everything_saved_moves_to_the_same_words(book):
    service, tracker, marks, places, path, _ = book
    doc = service.load_document(path)
    count = doc.page_count
    tracker.mark_complete_up_to(path, 4)
    marks.add(path, 6, service.first_words(6), service.place_of(6))
    first = _words(service, 5)[:6]
    set_current_layout(LARGE)
    doc = service.load_document(path)
    assert doc.page_count > 2 * count
    page = places.convert(path, doc, 5)
    text = " ".join(_words(service, page))
    assert " ".join(first) in text or " ".join(first[:2]) in text
    # Pages 1-5 were complete and 6 is open: the completed ones end around the open page.
    done = tracker.get_completed_pages(path)
    assert done == list(range(len(done))) and abs(len(done) - page) <= 1
    mark, = marks.entries(path)
    assert mark["page"] > page
    # ... and back again, exactly.
    set_current_layout(ReadingLayout())
    doc = service.load_document(path)
    places.convert(path, doc, page)
    assert tracker.get_completed_pages(path) == [0, 1, 2, 3, 4]
    assert [entry["page"] for entry in marks.entries(path)] == [6]


def test_a_finished_book_stays_finished(book):
    service, tracker, _marks, places, path, _ = book
    doc = service.load_document(path)
    tracker.mark_complete_up_to(path, doc.page_count - 1)
    set_current_layout(LARGE)
    doc = service.load_document(path)
    places.convert(path, doc, 0)
    assert tracker.get_completion_percentage(path, doc.page_count) == 100


def test_an_unchanged_layout_uses_the_saved_location(book):
    service, *_, places, path, data = book
    doc = service.load_document(path)
    assert places.convert(path, doc, 99, (1, 0)) == service.page_for_location(1, 0)
    assert not data["progress"]["layouts"]  # nothing to remember


def test_larger_text_is_a_smaller_page_and_fonts_follow_the_choice(book):
    service, *_, path, _data = book
    set_current_layout(LARGE)
    service.load_document(path)
    assert service.page_size(0) == pytest.approx((380 / 1.75, 800 / 1.75), abs=0.1) and service.text_scale == 1.75
    fonts = {span["font"] for block in service.doc[1].get_text("dict")["blocks"]
             for line in block.get("lines", []) for span in line["spans"]}
    assert all("Sans" in font for font in fonts)


def test_bad_values_mean_the_standard_layout():
    assert ReadingLayout.from_preferences({"reading_text_size": 3, "reading_font": "wingdings"}) == ReadingLayout()
    for key in (None, "", "a/b", "x/serif/book/wide"):
        assert ReadingLayout.from_key(key) == ReadingLayout()
    assert ReadingLayout.from_key(LARGE.key) == LARGE
    assert reading_layout.current_layout() == ReadingLayout()


def test_marking_many_pages_gives_one_signal(qapp):
    tracker, seen = CompletionTracker({}), []
    tracker.completion_changed.connect(lambda *args: seen.append(args))
    tracker.mark_complete_up_to("b.epub", 300)
    assert len(seen) == 1 and len(tracker.get_completed_pages("b.epub")) == 301
