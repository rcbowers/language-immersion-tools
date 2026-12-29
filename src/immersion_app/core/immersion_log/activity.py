"""What was done in the app and isn't in a log yet."""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from immersion_app.core.data_backup import is_damaged, recover

logger = logging.getLogger(__name__)

READING, VIDEO, SCREEN = "reading", "video", "screen"  # kinds of material, as they are written in a log
KEPT_DAYS = 7

# One thread, so that a newer record is never overwritten by an older one.
_WRITE_POOL = QThreadPool()
_WRITE_POOL.setMaxThreadCount(1)


@dataclass(frozen=True)
class Material:
    """A book, a video, or what is on the screen. Without a title only the words done with it are logged."""

    id: str
    title: str
    kind: str = READING


@dataclass
class MaterialTally:
    title: str
    kind: str = READING
    seconds: int = 0
    pages: set[int] = field(default_factory=set)  # 1-based
    added: list[str] = field(default_factory=list)
    translated: list[str] = field(default_factory=list)

    def add(self, later: MaterialTally) -> None:
        self.title, self.kind = later.title, later.kind
        self.seconds += later.seconds
        self.pages |= later.pages
        self.added += later.added
        self.translated = without_repeats(self.translated + later.translated)


def without_repeats(words: list[str]) -> list[str]:
    """"Balsa" at the start of a sentence is the same word as "balsa"."""
    first: dict[str, str] = {}
    for word in words:
        first.setdefault(word.casefold(), word)
    return list(first.values())


def add_tallies(tallies: dict[str, MaterialTally], more: dict[str, MaterialTally]) -> None:
    for material_id, tally in more.items():
        tallies.setdefault(material_id, MaterialTally(tally.title, tally.kind)).add(tally)


@dataclass
class Unlogged:
    """Activity in one language on one day that isn't logged yet, or only in the parts that are ``done``."""

    id: int
    day: date
    language: str
    materials: dict[str, MaterialTally] = field(default_factory=dict)
    done: set[str] = field(default_factory=set)

    def to_dict(self) -> dict:
        return {
            "day": self.day.isoformat(), "language": self.language, "done": sorted(self.done),
            "materials": [{"id": material_id, "title": it.title, "kind": it.kind, "seconds": it.seconds,
                           "pages": sorted(it.pages), "added": it.added, "translated": it.translated}
                          for material_id, it in self.materials.items()],
        }

    @classmethod
    def from_dict(cls, item_id: int, data: dict) -> Unlogged:
        materials = {str(it["id"]): MaterialTally(
            str(it["title"]), str(it["kind"]), int(it["seconds"]), {int(page) for page in it["pages"]},
            [str(word) for word in it["added"]], [str(word) for word in it["translated"]],
        ) for it in data["materials"]}
        return cls(item_id, date.fromisoformat(data["day"]), str(data["language"]), materials, set(data["done"]))


class ImmersionRecord(QObject):
    """Single source of truth for what isn't logged yet. Kept in a file, so it survives closing the app."""

    changed = Signal()

    def __init__(self, path: Path, today: Callable[[], date] = date.today, parent: QObject | None = None):
        super().__init__(parent)
        self._path = path
        self._today = today
        self._next_id = 0
        self._first_open = 0  # items with a lower id are, or were, in a draft: nothing more is added to them
        self.items: list[Unlogged] = []
        self._load()

    # ---- what happens ---------------------------------------------------
    def add_time(self, day: date, language: str, material: Material, seconds: int, pages=()) -> None:
        self._add(day, language, material, MaterialTally(material.title, material.kind, int(seconds), set(pages)))

    def add_card(self, language: str, material: Material, word: str) -> None:
        self._add(self._today(), language, material, MaterialTally(material.title, material.kind, added=[word]))

    def add_translated(self, language: str, material: Material, words: str) -> None:
        self._add(self._today(), language, material, MaterialTally(material.title, material.kind, translated=[words]))

    def remove_card(self, language: str, word: str) -> None:
        """The card was undone. If it is logged already, nothing changes."""
        for item in reversed(self.items):
            for tally in item.materials.values():
                if item.language == language and word in tally.added:
                    tally.added.reverse()
                    tally.added.remove(word)
                    tally.added.reverse()
                    self._save()
                    return

    def _add(self, day: date, language: str, material: Material, tally: MaterialTally) -> None:
        item = next((it for it in self.items
                     if it.id >= self._first_open and it.day == day and it.language == language), None)
        if item is None:
            item = Unlogged(self._new_id(), day, language)
            self.items.append(item)
        add_tallies(item.materials, {material.id: tally})
        self._save()

    # ---- logging --------------------------------------------------------
    def close(self) -> list[Unlogged]:
        """Everything until now, for a draft. What happens from here on is kept apart from it."""
        self._tidy()
        self._first_open = self._next_id
        return list(self.items)

    def mark_done(self, ids: set[int], part: str, needed: set[str]) -> None:
        """``ids`` were written to ``part``. They are forgotten once that is so for all that are ``needed``."""
        for item in self.items:
            if item.id in ids:
                item.done.add(part)
        self.items = [item for item in self.items if not (item.id in ids and item.done >= needed)]
        self._save()

    def _tidy(self) -> None:
        """One item for all that belongs together, without what is too old."""
        oldest = self._today() - timedelta(days=KEPT_DAYS - 1)
        merged: dict[tuple, Unlogged] = {}
        for item in self.items:
            if item.day < oldest:
                continue
            key = (item.day, item.language, frozenset(item.done))
            if key not in merged:
                merged[key] = Unlogged(self._new_id(), item.day, item.language, {}, set(item.done))
            add_tallies(merged[key].materials, item.materials)
        self.items = list(merged.values())

    def _new_id(self) -> int:
        self._next_id += 1
        return self._next_id - 1

    # ---- the file -------------------------------------------------------
    def _load(self) -> None:
        if is_damaged(self._path):
            recover(self._path)  # sets it aside
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            self.items = [Unlogged.from_dict(self._new_id(), item) for item in data["items"]]
        except FileNotFoundError:
            return
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logger.warning("The unlogged activity could not be read (%s)", type(exc).__name__)
            return
        self._tidy()

    def _save(self) -> None:
        text = json.dumps({"items": [item.to_dict() for item in self.items]}, ensure_ascii=False)
        _WRITE_POOL.start(_WriteTask(self._path, text))
        self.changed.emit()

    @staticmethod
    def flush(timeout_ms: int = 5000) -> bool:
        """Wait until everything is written."""
        return _WRITE_POOL.waitForDone(timeout_ms)


class _WriteTask(QRunnable):
    def __init__(self, path: Path, text: str):
        super().__init__()
        self._path, self._text = path, text

    def run(self) -> None:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temp = self._path.with_suffix(".tmp")
            temp.write_text(self._text, encoding="utf-8")
            os.replace(temp, self._path)
        except OSError as exc:
            logger.warning("The unlogged activity could not be saved: %s", exc)
