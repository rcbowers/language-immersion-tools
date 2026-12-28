"""Small text helpers for words, times and offsets shown in the window."""

from __future__ import annotations

from collections.abc import Iterable, Iterator


def clean_word(value: str) -> str:
    """``value`` without the punctuation around it."""
    def in_word(character: str) -> bool:
        return character.isalpha() or character.isdigit() or character == "_"

    start, end = 0, len(value)
    while start < end and not in_word(value[start]):
        start += 1
    while end > start and not in_word(value[end - 1]):
        end -= 1
    return value[start:end].strip()


def unique_clean_words(values: Iterable[str]) -> Iterator[str]:
    """The cleaned words in order, each once, without empty ones."""
    seen = {""}
    for value in values:
        cleaned = clean_word(value)
        if cleaned not in seen:
            seen.add(cleaned)
            yield cleaned


def format_ms(ms: float) -> str:
    """``mm:ss``, or ``hh:mm:ss`` from one hour on."""
    minutes, seconds = divmod(max(0, int(ms // 1000)), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}" if hours else f"{minutes:02}:{seconds:02}"


def format_offset(ms: int) -> str:
    seconds = abs(ms / 1000.0)
    if ms > 0:
        return f"Subtitle Offset: {seconds:.2f}s ahead"
    if ms < 0:
        return f"Subtitle Offset: {seconds:.2f}s behind"
    return "Subtitle Offset: 0.00s"
