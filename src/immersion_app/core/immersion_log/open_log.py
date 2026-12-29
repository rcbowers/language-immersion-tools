"""The log that is being written: its drafts, what the user made of them, and what is saved already."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from .activity import Unlogged
from .draft import fill_date, remaining, summarize
from .target import LogTarget


@dataclass
class LogBox:
    """``text`` can be edited, ``written`` stays as it was made. ``goes_to`` names the note or the table."""

    part: str
    written: str
    goes_to: str
    text: str = ""
    saved_to: str = ""

    def __post_init__(self):
        self.text = self.text or self.written


@dataclass
class LogDraft:
    day: date
    language: str
    boxes: list[LogBox] = field(default_factory=list)

    @property
    def key(self) -> tuple[date, str]:
        return self.day, self.language


class OpenLog:
    """``covers``: the activity the drafts are about. ``target_for`` gives the settings of a language."""

    def __init__(self, covers: list[Unlogged], target_for: Callable[[str], LogTarget], name_of: Callable[[str], str]):
        self._covers = covers
        self._target_for = target_for
        self._name_of = name_of
        self.drafts: list[LogDraft] = []
        self.refresh()

    def refresh(self) -> None:
        """The settings may have changed. What was typed or saved stays."""
        old = {(draft.key, box.part): box for draft in self.drafts for box in draft.boxes}
        drafts = []
        for key in sorted({(item.day, item.language) for item in self._covers}, key=lambda it: it[0], reverse=True):
            draft = LogDraft(*key)
            target = self._target_for(draft.language)
            for part in target.parts():
                before = old.get((key, part))
                table = target.table_for(part)
                text = target.draft(part, summarize(*self._named(key), remaining(self._covers, *key, part)))
                goes_to = f"{table.table.name} in {table.note}" if table else fill_date(target.note, draft.day)
                if before and (before.saved_to or before.text != before.written):
                    before.goes_to = goes_to
                    draft.boxes.append(before)
                elif text:
                    draft.boxes.append(LogBox(part, text, goes_to))
            if draft.boxes:
                drafts.append(draft)
        self.drafts = drafts

    def _named(self, key: tuple[date, str]) -> tuple[date, str]:
        return key[0], self._name_of(key[1])

    def ids(self, draft: LogDraft) -> set[int]:
        return {item.id for item in self._covers if (item.day, item.language) == draft.key}

    def to_write(self, draft: LogDraft) -> list[LogBox]:
        needed = self._target_for(draft.language).parts()
        return [box for box in draft.boxes if not box.saved_to and box.part in needed]
