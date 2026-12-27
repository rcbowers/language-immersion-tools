"""Moving through words with the keyboard: which word comes next."""

from __future__ import annotations

from collections.abc import Callable, Sequence


def caret(selected: Sequence[int], anchor: int | None) -> int | None:
    """The end of the selection that moves: the one the selection did not start from."""
    if not selected:
        return None
    return selected[0] if anchor == selected[-1] else selected[-1]


def step(current: int, delta: int, count: int, usable: Callable[[int], bool]) -> int | None:
    """The next usable word from ``current``; None at the end."""
    index = current + delta
    while 0 <= index < count:
        if usable(index):
            return index
        index += delta
    return None


def step_line(words: Sequence[tuple], current: int, delta: int, usable: Callable[[int], bool]) -> int | None:
    """The word above or below ``current`` in a list of (x0, y0, x1, y1, text, block, line, …)."""
    def line(index):
        return words[index][5], words[index][6]

    first = step(current, delta, len(words), lambda index: line(index) != line(current) and usable(index))
    if first is None:
        return None
    middle = (words[current][0] + words[current][2]) / 2
    return min((index for index in range(len(words)) if line(index) == line(first) and usable(index)),
               key=lambda index: abs((words[index][0] + words[index][2]) / 2 - middle))
