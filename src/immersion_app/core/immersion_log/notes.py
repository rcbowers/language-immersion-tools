"""Adding text to a Markdown note without changing anything else in it."""

from __future__ import annotations

import re
from dataclasses import dataclass

# What the user can do about a log that was not saved.
CHOOSE_FOLDER = "choose_folder"
OPEN_SETTINGS = "open_settings"

END, START, HEADING = "end", "start", "heading"
PLACES = ((END, "At the end"), (START, "At the start"), (HEADING, "Under a heading"))

_BYTE_ORDER_MARK = "\ufeff"
_FENCE = re.compile(r"^[ >]*(?:[-*+] +|\d+[.)] +)*(`{3,}|~{3,})(.*)$")
_HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?))?(?:[ \t]+#+)?[ \t]*$")


class LogError(Exception):
    """A problem to show as it is. ``fix`` is CHOOSE_FOLDER, OPEN_SETTINGS or ""."""

    def __init__(self, message: str, fix: str = ""):
        super().__init__(message)
        self.fix = fix


@dataclass(frozen=True)
class NoteLine:
    """``next`` is after the line break. ``plain`` is false in the frontmatter and in code."""

    text: str
    start: int
    end: int
    next: int
    plain: bool


def decode_note(data: bytes) -> str:
    """Refuses what would be damaged by writing it back."""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise LogError("This isn't a text note, so nothing was written to it.") from None


def note_path(path: str) -> list[str]:
    """The parts of the path of a note within the vault."""
    parts = [part.strip() for part in path.strip().replace("\\", "/").split("/") if part.strip()]
    if not parts or any(part in (".", "..") for part in parts):
        raise LogError("Choose a note for the log first.", OPEN_SETTINGS)
    if not parts[-1].lower().endswith(".md"):
        parts[-1] += ".md"
    return parts


def lines_of(note: str) -> list[NoteLine]:
    lines = []
    text_start = _frontmatter_end(note)
    fence = ""  # what opened the code block this is in
    start = 0
    while start < len(note):
        newline = note.find("\n", start)
        end = len(note) if newline < 0 else newline
        following = len(note) if newline < 0 else newline + 1
        if end > start and note[end - 1] == "\r":
            end -= 1
        text = note[start:end]
        plain = start >= text_start
        if plain:
            mark = _FENCE.match(text)
            ticks, rest = mark.groups() if mark else ("", "")
            if fence:
                plain = False
                if ticks.startswith(fence) and not rest.strip():
                    fence = ""
            elif ticks.startswith("~") or (ticks and "`" not in rest):
                plain = False
                fence = ticks
        lines.append(NoteLine(text, start, end, following, plain))
        start = following
    return lines


def _frontmatter_end(note: str) -> int:
    """Where the text after the frontmatter starts; 0, or after a byte order mark, if there is none."""
    start = at = 1 if note.startswith(_BYTE_ORDER_MARK) else 0
    first = True
    while at < len(note):
        newline = note.find("\n", at)
        following = len(note) if newline < 0 else newline + 1
        line = note[at:following].rstrip()
        if first and line != "---":
            return start
        if not first and line in ("---", "..."):
            return following
        first = False
        at = following
    return start


def line_break_of(note: str) -> str:
    newline = note.find("\n")
    return "\r\n" if newline > 0 and note[newline - 1] == "\r" else "\n"


def heading_of(line: NoteLine) -> tuple[int, str] | None:
    """(level, title)"""
    match = _HEADING.match(line.text) if line.plain else None
    return (len(match[1]), (match[2] or "").strip()) if match else None


def add_to_note(note: str, text: str, place: str, heading: str = "") -> str:
    """``note`` with ``text`` added as a block of its own. Nothing else changes."""
    at = {END: lambda: len(note), START: lambda: _frontmatter_end(note), HEADING: lambda: _section_end(note, heading)}[place]()
    br = line_break_of(note)
    before, after = note[:at], note[at:]
    if not before.strip() or before == _BYTE_ORDER_MARK:
        lead = ""
    elif not before.endswith("\n"):
        lead = br + br
    else:
        lead = "" if before[len(before.rstrip("\r\n")):].count("\n") >= 2 else br
    trail = "" if not after or not after.split("\n", 1)[0].strip() else br
    return before + lead + text.replace("\r\n", "\n").replace("\n", br) + br + trail + after


def new_note(text: str, place: str, heading: str) -> str:
    """A new note with ``text``, and the ``heading`` it belongs under."""
    if place != HEADING:
        return text + "\n"
    level, title = _wanted(heading)
    return f"{'#' * (level or 1)} {title}\n\n{text}\n"


def _wanted(heading: str) -> tuple[int | None, str]:
    """The level, if it was given, and the title of a heading as it is written in the settings."""
    title = heading.strip().lstrip("#")
    marks = len(heading.strip()) - len(title)
    title = title.strip()
    if not title:
        raise LogError("Choose a heading for the log first.", OPEN_SETTINGS)
    return (marks if 1 <= marks <= 6 else None), title


def _section_end(note: str, heading: str) -> int:
    """After the last text under ``heading``, before the blank lines that follow it."""
    level, title = _wanted(heading)
    lines = lines_of(note)
    headings = [(index, *found) for index, line in enumerate(lines) if (found := heading_of(line))]
    matching = [(index, own) for index, own, name in headings
                if name.lower() == title.lower() and level in (None, own)]
    if not matching:
        raise LogError(f'There is no heading "{title}", so nothing was written.', OPEN_SETTINGS)
    if len(matching) > 1:
        raise LogError(f'There are {len(matching)} headings "{title}", so nothing was written.', OPEN_SETTINGS)
    first, own = matching[0]
    until = next((index for index, other, _name in headings if index > first and other <= own), len(lines))
    return [line for line in lines[first:until] if line.text.strip()][-1].next
