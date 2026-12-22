"""Recent-source bookkeeping for Lookup mode and its user_data section."""

from __future__ import annotations

from immersion_app.core.lookup_recent import (
    MAX_RECENT_SOURCES,
    add_recent_source,
    get_recent_sources,
    last_source,
    remove_recent_source,
)
from immersion_app.core.user_data import default_user_data


def test_add_moves_to_front_and_dedupes():
    data = default_user_data()
    add_recent_source(data, "C:/b/one.pdf")
    add_recent_source(data, "C:/b/two.pdf")
    add_recent_source(data, "C:/b/ONE.pdf")  # same file, different case (Windows)
    assert get_recent_sources(data)[0] == "C:/b/ONE.pdf"
    assert len(get_recent_sources(data)) == 2
    assert last_source(data) == "C:/b/ONE.pdf"


def test_urls_are_compared_exactly_and_blank_is_ignored():
    data = default_user_data()
    add_recent_source(data, "https://x.test/A")
    add_recent_source(data, "https://x.test/a")
    add_recent_source(data, "   ")
    assert get_recent_sources(data) == ["https://x.test/a", "https://x.test/A"]


def test_capped_at_max():
    data = default_user_data()
    for index in range(MAX_RECENT_SOURCES + 3):
        add_recent_source(data, f"C:/b/{index}.pdf")
    recent = get_recent_sources(data)
    assert len(recent) == MAX_RECENT_SOURCES
    assert recent[0] == f"C:/b/{MAX_RECENT_SOURCES + 2}.pdf"


def test_remove_and_missing_section():
    data = {}
    assert get_recent_sources(data) == [] and last_source(data) == ""
    add_recent_source(data, "C:/b/one.pdf")
    remove_recent_source(data, "C:/b/one.pdf")
    assert get_recent_sources(data) == []

def test_reading_position_follows_source_history():
    from immersion_app.core.lookup_recent import reading_position, remember_position

    data = default_user_data()
    add_recent_source(data, "C:/b/one.pdf")
    remember_position(data, "C:/b/one.pdf", 12)
    add_recent_source(data, "C:/b/ONE.pdf")
    assert reading_position(data, "C:/b/ONE.pdf") == 12
    remove_recent_source(data, "C:/b/one.pdf")
    assert reading_position(data, "C:/b/ONE.pdf") is None
