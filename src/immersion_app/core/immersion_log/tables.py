"""Finding the tables of a Markdown note and adding rows to one of them."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .notes import OPEN_SETTINGS, LogError, NoteLine, heading_of, line_break_of, lines_of

_SEPARATOR = re.compile(r"^:?-+:?$")
_QUOTE = re.compile(r"^ {0,3}(?:> ?)*")
_INDENTED = re.compile(r"^(?: {4}|\t)")  # code
_LABEL = re.compile(r"^(?:\*\*.+\*\*:?|__.+__:?|.*:(?:\*\*|__)?)$")
_BAR = re.compile(r"(?<!\\)\|")


@dataclass(frozen=True)
class NoteTable:
    """Told apart from the others by the heading or ``label`` above it and its ``columns``."""

    label: str
    columns: tuple[str, ...]

    @property
    def name(self) -> str:
        return self.label or " · ".join(self.columns)


@dataclass(frozen=True)
class _Found:
    table: NoteTable
    prefix: str
    separator: NoteLine
    last: NoteLine


def _cells_of(row: str) -> list[str] | None:
    """The cells of a row; None if it has no bars."""
    text = row.strip()
    cells = _BAR.split(text)
    if len(cells) == 1:
        return None
    if text.startswith("|"):
        cells = cells[1:]
    if text.endswith("|") and cells and not cells[-1]:
        cells = cells[:-1]
    return [cell.strip() for cell in cells]


def _find(note: str) -> list[_Found]:
    lines = lines_of(note)

    def prefix(line: NoteLine) -> str:
        return _QUOTE.match(line.text)[0]

    def cells(line: NoteLine) -> list[str] | None:
        content = line.text[len(prefix(line)):]
        code = _INDENTED.match(content if ">" in prefix(line) else line.text)
        return None if not line.plain or code or heading_of(line) else _cells_of(content)

    found = []
    index = 0
    while index + 1 < len(lines):
        columns, marks = cells(lines[index]), cells(lines[index + 1])
        if not columns or marks is None or len(marks) != len(columns) or not all(map(_SEPARATOR.match, marks)):
            index += 1
            continue
        last = index + 1
        while last + 1 < len(lines) and cells(lines[last + 1]) is not None:
            last += 1
        table = NoteTable(_label_above(lines, index), tuple(columns))
        found.append(_Found(table, prefix(lines[index]), lines[index + 1], lines[last]))
        index = last + 1
    return found


def _label_above(lines: list[NoteLine], table: int) -> str:
    """The label right above a table, or else the heading it is under."""
    above = next((line for line in reversed(lines[:table]) if _QUOTE.sub("", line.text, count=1).strip()), None)
    if above is not None and above.plain and not heading_of(above):
        text = _QUOTE.sub("", above.text, count=1).strip()
        if _LABEL.match(text) and _cells_of(text) is None:
            return re.sub(r"\*\*|__", "", text).strip().rstrip(":").strip()
    return next((found[1] for line in reversed(lines[:table]) if (found := heading_of(line))), "")


def tables_in(note: str) -> list[NoteTable]:
    """In order. Those that look the same are all there."""
    return [found.table for found in _find(note)]


def add_rows(note: str, table: NoteTable, rows: str, top: bool) -> str:
    """``note`` with ``rows`` below the other rows of ``table`` or, with ``top``, above them. Nothing else changes."""
    matching = [found for found in _find(note) if found.table == table]
    name = f'the table "{table.label}"' if table.label else "the chosen table"
    if not matching:
        raise LogError(f"{name[0].upper()}{name[1:]} is gone, or its columns have changed. Nothing was written.", OPEN_SETTINGS)
    if len(matching) > 1:
        raise LogError(f"There are {len(matching)} tables that look like {name}, so nothing was written.", OPEN_SETTINGS)
    found = matching[0]
    after = found.separator if top else found.last
    br = line_break_of(note)
    # Blank lines would end the table.
    text = br.join(found.prefix + row for row in rows.splitlines() if row.strip())
    added = br + text if after.next == after.end else text + br
    return note[:after.next] + added + note[after.next:]
