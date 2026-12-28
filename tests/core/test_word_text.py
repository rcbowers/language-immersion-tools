"""Cleaning words, and times and offsets as text."""

import pytest

from immersion_app.core.word_text import clean_word, format_ms, format_offset, unique_clean_words


@pytest.mark.parametrize("value, cleaned", [
    ("«hola,", "hola"), ("...", ""), ("", ""), ("franco-alemán.", "franco-alemán"), ("(3)", "3"), ("_x_", "_x_"),
])
def test_clean_word(value, cleaned):
    assert clean_word(value) == cleaned


def test_unique_clean_words_keep_their_order():
    assert list(unique_clean_words(["la,", "casa", "—", "la", "Casa."])) == ["la", "casa", "Casa"]


@pytest.mark.parametrize("ms, text", [(-5, "00:00"), (61_900, "01:01"), (3_661_000, "01:01:01")])
def test_format_ms(ms, text):
    assert format_ms(ms) == text


def test_format_offset():
    assert format_offset(250).endswith("0.25s ahead") and format_offset(-500).endswith("0.50s behind")
    assert format_offset(0) == "Subtitle Offset: 0.00s"
