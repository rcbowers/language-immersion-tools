"""Bookmarks in PDFs and EPUBs."""

from __future__ import annotations

import os
from datetime import datetime

from PySide6.QtCore import QObject, Signal

from immersion_app.core.user_data import save_user_data


def file_key(path: str) -> str:
    return os.path.normcase(os.path.abspath(path))


class Bookmarks(QObject):
    """Entries are ``{"page", "text", "created_at"}``; EPUBs add ``"place"``, which no layout changes."""

    changed = Signal()

    def __init__(self, user_data: dict):
        super().__init__()
        self._user_data = user_data

    @property
    def _all(self) -> dict:
        return self._user_data.setdefault("progress", {}).setdefault("bookmarks", {})

    def entries(self, path: str) -> list[dict]:
        return list(self._all.get(file_key(path), []))

    def has(self, path: str, page: int) -> bool:
        return any(entry["page"] == page for entry in self.entries(path))

    def add(self, path: str, page: int, text: str, place: tuple[int, int] | None = None) -> None:
        if self.has(path, page):
            return
        entry = {"page": page, "text": text, "created_at": datetime.now().isoformat(timespec="seconds")}
        if place is not None:
            entry["place"] = list(place)
        self.replace(path, [*self.entries(path), entry])

    def remove(self, path: str, page: int) -> None:
        self.replace(path, [entry for entry in self.entries(path) if entry["page"] != page])

    def replace(self, path: str, entries: list[dict]) -> None:
        if entries:
            self._all[file_key(path)] = sorted(entries, key=lambda entry: entry["page"])
        else:
            self._all.pop(file_key(path), None)
        save_user_data(self._user_data)
        self.changed.emit()
