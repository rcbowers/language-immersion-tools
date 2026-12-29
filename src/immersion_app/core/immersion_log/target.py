"""Where each language's log goes, and the other settings of the log."""

from __future__ import annotations

from dataclasses import dataclass

from immersion_app.core.language_config import SUPPORTED_LANGUAGES

from .draft import CELL_VALUES, DEFAULT_TEMPLATE, Cell, Summary, fill_template, guess_cell, is_video, table_rows
from .notes import END, PLACES
from .tables import NoteTable

# What a log is written to.
NOTE, TABLE, VIDEO_TABLE = "note", "table", "video_table"

DEFAULT_SCREEN_IDLE = 10
LOG_DEFAULTS = {"log_enabled": False, "log_vault": "", "log_targets": {}, "screen_idle_minutes": DEFAULT_SCREEN_IDLE}
SCREEN_IDLE_MINUTES = (2, 5, 10, 15, 20, 30)


@dataclass(frozen=True)
class TableTarget:
    """A table that rows are added to. ``cells`` has one for each of its columns."""

    note: str
    table: NoteTable
    cells: tuple[Cell, ...]
    top: bool = False

    @classmethod
    def of(cls, note: str, table: NoteTable) -> TableTarget:
        return cls(note, table, tuple(map(guess_cell, table.columns)))

    def to_dict(self) -> dict:
        return {"note": self.note, "label": self.table.label, "columns": list(self.table.columns), "top": self.top,
                "cells": [{"value": cell.value, "text": cell.text} for cell in self.cells]}

    @classmethod
    def from_dict(cls, data) -> TableTarget | None:
        try:
            columns = tuple(str(name) for name in data["columns"])
            known = {name for name, _label, _value in CELL_VALUES}
            cells = [Cell(cell["value"], str(cell["text"])) if cell["value"] in known else Cell() for cell in data["cells"]]
            cells = (cells + [Cell()] * len(columns))[:len(columns)]
            return cls(str(data["note"]), NoteTable(str(data["label"]), columns), tuple(cells), bool(data["top"]))
        except (KeyError, TypeError):
            return None


@dataclass(frozen=True)
class LogTarget:
    """``note`` is a path in the vault and may contain the date."""

    note: str = "Immersion log.md"
    place: str = END
    heading: str = ""
    template: str = DEFAULT_TEMPLATE
    to_table: bool = False
    table: TableTarget | None = None
    video_apart: bool = False  # videos have a table of their own
    video_table: TableTarget | None = None

    def parts(self) -> tuple[str, ...]:
        """What has to be written before activity counts as logged."""
        parts = [NOTE]
        if self.to_table and self.table:
            parts.append(TABLE)
            if self.video_apart and self.video_table:
                parts.append(VIDEO_TABLE)
        return tuple(parts)

    def table_for(self, part: str) -> TableTarget | None:
        return {TABLE: self.table, VIDEO_TABLE: self.video_table}.get(part)

    def draft(self, part: str, summary: Summary) -> str:
        """The text a part starts with; the user may change it."""
        if part == NOTE:
            return "" if summary.is_empty else fill_template(self.template, summary)
        apart = VIDEO_TABLE in self.parts()
        items = [item for item in summary.items if not apart or is_video(item) == (part == VIDEO_TABLE)]
        return table_rows(items, summary, self.table_for(part).cells)

    def to_dict(self) -> dict:
        return {
            "note": self.note, "place": self.place, "heading": self.heading, "template": self.template,
            "to_table": self.to_table, "table": self.table and self.table.to_dict(),
            "video_apart": self.video_apart, "video_table": self.video_table and self.video_table.to_dict(),
        }

    @classmethod
    def from_dict(cls, data) -> LogTarget:
        """Takes anything; what is missing or wrong gets its default."""
        data = data if isinstance(data, dict) else {}
        default = cls()

        def text(name: str) -> str:
            return data[name] if isinstance(data.get(name), str) else getattr(default, name)

        return cls(
            text("note"), data["place"] if data.get("place") in dict(PLACES) else default.place, text("heading"),
            text("template"), data.get("to_table") is True, TableTarget.from_dict(data.get("table")),
            data.get("video_apart") is True, TableTarget.from_dict(data.get("video_table")),
        )


def log_preferences(preferences: dict) -> dict:
    """The settings of the log out of ``preferences``, cleaned up."""
    targets = preferences.get("log_targets")
    idle = preferences.get("screen_idle_minutes")
    return {
        "log_enabled": preferences.get("log_enabled") is True,
        "log_vault": str(preferences.get("log_vault") or ""),
        "log_targets": {code: LogTarget.from_dict(target).to_dict() for code, target in targets.items()
                        if code in SUPPORTED_LANGUAGES} if isinstance(targets, dict) else {},
        "screen_idle_minutes": idle if idle in SCREEN_IDLE_MINUTES else DEFAULT_SCREEN_IDLE,
    }


def target_for(preferences: dict, language: str) -> LogTarget:
    return LogTarget.from_dict((preferences.get("log_targets") or {}).get(language))
