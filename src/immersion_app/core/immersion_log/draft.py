"""The text of a log: dates, the template and what goes into the cells of a table."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date

from .activity import READING, VIDEO, MaterialTally, Unlogged, add_tallies, without_repeats

DEFAULT_TEMPLATE = """## {date:yyyy-MM-dd} {language}
Time: {time}
Material: {material}
Anki words added ({added count}): {added}
Words translated ({translated count}): {translated}"""


# ---- what there is to say ------------------------------------------------------
@dataclass(frozen=True)
class LogItem:
    """One book, video or game."""

    title: str
    kind: str = READING
    minutes: int = 0
    pages: tuple[int, ...] = ()
    added: tuple[str, ...] = ()
    translated: tuple[str, ...] = ()

    def describe(self) -> str:
        """The title in full, then what there is to say about it."""
        count = len(self.pages)
        amount = ", ".join(filter(None, ("1 page" if count == 1 else f"{count} pages" if count else "", _minutes(self.minutes))))
        where = self.title
        if count:
            where += f", {'page' if count == 1 else 'pages'} {page_ranges(self.pages)}"
        return f"{where} ({amount})" if amount else where


@dataclass(frozen=True)
class Summary:
    """What there is to log for a ``language``, by its name, on a day."""

    day: date
    language: str
    minutes: int = 0
    items: tuple[LogItem, ...] = ()
    added: tuple[str, ...] = ()
    translated: tuple[str, ...] = ()

    @property
    def is_empty(self) -> bool:
        return not (self.minutes or self.items or self.added or self.translated)


def remaining(record: Iterable[Unlogged], day: date, language: str, part: str) -> dict[str, MaterialTally]:
    """What of ``record`` still has to go to ``part``, for one day and language."""
    materials: dict[str, MaterialTally] = {}
    for item in record:
        if item.day == day and item.language == language and part not in item.done:
            add_tallies(materials, item.materials)
    return materials


def summarize(day: date, language: str, materials: dict[str, MaterialTally]) -> Summary:
    tallies = list(materials.values())
    items = [LogItem(_one_line(it.title), it.kind, _to_minutes(it.seconds), tuple(sorted(it.pages)),
                     tuple(map(_one_line, it.added)), tuple(map(_one_line, it.translated))) for it in tallies]
    return Summary(
        day, language, _to_minutes(sum(it.seconds for it in tallies)),
        tuple(it for it in items if it.title and (it.minutes or it.pages or it.added or it.translated)),
        tuple(word for it in items for word in it.added),
        tuple(without_repeats([word for it in items for word in it.translated])),
    )


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _to_minutes(seconds: int) -> int:
    return (seconds + 30) // 60


def _minutes(count: int) -> str:
    return f"{count} min" if count else ""


def _number(count: int) -> str:
    return str(count) if count else ""


def page_ranges(pages: Iterable[int]) -> str:
    """Such as "3-5, 9"."""
    ranges: list[list[int]] = []
    for page in sorted(pages):
        if ranges and page <= ranges[-1][1] + 1:
            ranges[-1][1] = page
        else:
            ranges.append([page, page])
    return ", ".join(str(first) if first == last else f"{first}-{last}" for first, last in ranges)


# ---- dates -----------------------------------------------------------------------
_DATE = re.compile(r"\{date(?::([^{}]*))?\}")
_DATE_TOKEN = re.compile(r"'((?:[^']|'')*)'|([A-Za-z])\2*|[^A-Za-z']+")
_DATE_PARTS: dict[str, Callable[[date], str]] = {
    "yyyy": lambda day: f"{day.year:04}", "yy": lambda day: f"{day.year % 100:02}", "y": lambda day: str(day.year),
    "MMMM": lambda day: day.strftime("%B"), "MMM": lambda day: day.strftime("%b"),
    "MM": lambda day: f"{day.month:02}", "M": lambda day: str(day.month),
    "dd": lambda day: f"{day.day:02}", "d": lambda day: str(day.day),
    "EEEE": lambda day: day.strftime("%A"), "EEE": lambda day: day.strftime("%a"),
    "dddd": lambda day: day.strftime("%A"), "ddd": lambda day: day.strftime("%a"),  # Obsidian's
}


def _format_date(day: date, pattern: str) -> str | None:
    """None if ``pattern`` isn't one. Obsidian's YYYY and DD work too."""
    text, at = "", 0
    while at < len(pattern):
        token = _DATE_TOKEN.match(pattern, at)
        if token is None:
            return None
        at = token.end()
        if token[1] is not None:
            text += token[1].replace("''", "'") or "'"
        elif token[2]:
            part = _DATE_PARTS.get(token[0] if len(token[0]) > 2 and token[2] == "D" else token[0].replace("Y", "y").replace("D", "d"))
            if part is None:
                return None
            text += part(day)
        else:
            text += token[0]
    return text


def fill_date(text: str, day: date) -> str:
    """Fill in {date} and {date:pattern}. What isn't a date pattern stays as it is."""
    def fill(match: re.Match) -> str:
        filled = _format_date(day, match[1] or "yyyy-MM-dd")
        return match[0] if filled is None else filled

    return _DATE.sub(fill, text)


# ---- the template ------------------------------------------------------------------
HEADING, DAY, ITEM = "heading", "day", "item"


@dataclass(frozen=True)
class Placeholder:
    """What can stand in a template between braces, besides {date}.

    A HEADING says nothing about what was done. Lines about an ITEM are repeated for each one.
    """

    key: str
    meaning: str
    about: str
    value: Callable[[Summary, LogItem], str] = field(compare=False)


PLACEHOLDERS = (
    Placeholder("language", "The language", HEADING, lambda all, _it: all.language),
    Placeholder("time", "All the time, such as 42 min", DAY, lambda all, _it: _minutes(all.minutes)),
    Placeholder("minutes", "The same, only the number", DAY, lambda all, _it: _number(all.minutes)),
    Placeholder("material", "Title, pages and time of a book, a video or Screen Miner", ITEM, lambda _all, it: it.describe()),
    Placeholder("book", "Its title", ITEM, lambda _all, it: it.title),
    Placeholder("kind", "What it is: reading, video or screen", ITEM, lambda _all, it: it.kind),
    Placeholder("pages", "Its pages, such as 112-118", ITEM, lambda _all, it: page_ranges(it.pages)),
    Placeholder("page count", "How many pages", ITEM, lambda _all, it: _number(len(it.pages))),
    Placeholder("book minutes", "Minutes with it, only the number", ITEM, lambda _all, it: _number(it.minutes)),
    Placeholder("added", "Words added to Anki", DAY, lambda all, _it: ", ".join(all.added)),
    Placeholder("added count", "How many", DAY, lambda all, _it: _number(len(all.added))),
    Placeholder("translated", "Words translated", DAY, lambda all, _it: ", ".join(all.translated)),
    Placeholder("translated count", "How many", DAY, lambda all, _it: _number(len(all.translated))),
)
# The Android app's own. Empty here, so that one text format works in both.
_PHONE_ONLY = tuple(Placeholder(key, "", DAY, lambda _all, _it: "") for key in (
    "photos", "photo minutes", "listening", "listening minutes", "listening material"))
_BY_FIELD = {f"{{{it.key}}}": it for it in PLACEHOLDERS + _PHONE_ONLY}
_FIELD = re.compile(r"\{[^{}]*\}")
_NO_ITEM = LogItem("")


def fill_template(template: str, summary: Summary) -> str:
    """The draft of a log. Lines whose placeholders all have nothing to say are left out."""
    lines = []
    for line in template.replace("\r\n", "\n").split("\n"):
        fields = [_BY_FIELD[match] for match in _FIELD.findall(line) if match in _BY_FIELD]
        telling = [it for it in fields if it.about != HEADING]
        for item in summary.items if any(it.about == ITEM for it in fields) else (_NO_ITEM,):
            if telling and not any(it.value(summary, item) for it in telling):
                continue

            # In one go, so that braces in a title or a word stay as they are.
            def fill(match: re.Match, item=item) -> str:
                known = _BY_FIELD.get(match[0])
                return known.value(summary, item) if known else fill_date(match[0], summary.day)

            lines.append(_FIELD.sub(fill, line))
    return "\n".join(lines)


# ---- table rows ----------------------------------------------------------------------
BLANK, TEXT = "blank", "text"
# What to put in a column: (name, label, value)
CELL_VALUES: tuple[tuple[str, str, Callable[[Summary, LogItem], str]], ...] = (
    (BLANK, "Leave blank", lambda _all, _it: ""),
    (TEXT, "Fixed text", lambda _all, _it: ""),
    ("date", "Date", lambda all, _it: all.day.isoformat()),
    ("language", "Language", lambda all, _it: all.language),
    ("title", "Title", lambda _all, it: it.title),
    ("kind", "Reading, video or screen", lambda _all, it: it.kind),
    ("unit", "“pages”, if there are any", lambda _all, it: "pages" if it.pages else ""),
    ("page_count", "Number of pages", lambda _all, it: _number(len(it.pages))),
    ("pages", "Which pages", lambda _all, it: page_ranges(it.pages)),
    ("minutes", "Minutes", lambda _all, it: _number(it.minutes)),
    ("added", "Words added to Anki", lambda _all, it: ", ".join(it.added)),
    ("added_count", "Number of words added", lambda _all, it: _number(len(it.added))),
    ("translated", "Words translated", lambda _all, it: ", ".join(it.translated)),
    ("translated_count", "Number of words translated", lambda _all, it: _number(len(it.translated))),
)
_CELL_BY_NAME = {name: value for name, _label, value in CELL_VALUES}


@dataclass(frozen=True)
class Cell:
    """``text`` is for TEXT, and may contain the date."""

    value: str = BLANK
    text: str = ""


def guess_cell(name: str) -> Cell:
    """A first idea of what goes in the column ``name``."""
    words = set(re.findall(r"[^\W\d_]+", name.lower()))
    number = "#" in name or bool(words & {"count", "number", "how", "many"})
    for names, value in (
        ({"date", "day", "when", "fecha", "日付"}, "date"),
        ({"translated", "translations", "looked"}, "translated_count" if number else "translated"),
        ({"word", "words", "vocabulary", "vocab", "anki", "cards", "added"}, "added_count" if number or "cards" in words else "added"),
        ({"language", "idioma"}, "language"),
        ({"content", "title", "material", "book", "source", "what", "name", "activity", "libro", "título"}, "title"),
        ({"type", "kind", "tipo"}, "kind"),
        ({"unit", "units"}, "unit"),
        ({"minutes", "mins", "min", "time", "duration", "minutos", "tiempo"}, "minutes"),
        ({"amount", "pages", "quantity", "count", "páginas", "cantidad"}, "page_count"),
    ):
        if words & names:
            return Cell(value)
    return Cell()


def table_rows(items: Iterable[LogItem], summary: Summary, cells: Iterable[Cell]) -> str:
    """A row for each of ``items``."""
    def text_of(cell: Cell, item: LogItem) -> str:
        text = fill_date(cell.text, summary.day) if cell.value == TEXT else _CELL_BY_NAME[cell.value](summary, item)
        return _one_line(text.replace("|", "\\|"))

    cells = tuple(cells)
    return "\n".join(f"| {' | '.join(text_of(cell, item) for cell in cells)} |" for item in items)


def is_video(item: LogItem) -> bool:
    return item.kind == VIDEO
