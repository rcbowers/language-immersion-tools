"""Recent-source bookkeeping for Lookup mode (stored in ``user_data["lookup"]``)."""

from __future__ import annotations

import os
import ntpath

MAX_RECENT_SOURCES = 5


def _section(user_data: dict) -> dict:
    section = user_data.get("lookup")
    if not isinstance(section, dict):
        section = {}
        user_data["lookup"] = section
    if not isinstance(section.get("recent_sources"), list):
        section["recent_sources"] = []
    if not isinstance(section.get("positions"), dict):
        section["positions"] = {}
    return section


def _same(a: str, b: str) -> bool:
    """Compare two sources, ignoring case/separators for local paths but not URLs."""
    if a.lower().startswith(("http://", "https://")) or b.lower().startswith(("http://", "https://")):
        return a == b
    if ntpath.splitdrive(a)[0] and ntpath.splitdrive(b)[0]:
        return ntpath.normcase(ntpath.normpath(a)) == ntpath.normcase(ntpath.normpath(b))
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def get_recent_sources(user_data: dict) -> list[str]:
    """Recent sources, newest first (strings only)."""
    return [str(path) for path in _section(user_data)["recent_sources"] if path]


def last_source(user_data: dict) -> str:
    recent = get_recent_sources(user_data)
    return recent[0] if recent else ""


def add_recent_source(user_data: dict, source: str) -> None:
    """Move *source* to the front, keeping at most ``MAX_RECENT_SOURCES``."""
    source = source.strip()
    if not source:
        return
    section = _section(user_data)
    remaining = [path for path in get_recent_sources(user_data) if not _same(path, source)]
    section["recent_sources"] = [source, *remaining][:MAX_RECENT_SOURCES]
    _prune_positions(section)


def remove_recent_source(user_data: dict, source: str) -> None:
    section = _section(user_data)
    section["recent_sources"] = [path for path in get_recent_sources(user_data) if not _same(path, source)]
    _prune_positions(section)


def _prune_positions(section):
    section["positions"] = {
        path: index for path, index in section["positions"].items()
        if any(_same(path, recent) for recent in section["recent_sources"])
    }


def reading_position(user_data, source):
    for path, index in _section(user_data)["positions"].items():
        if _same(path, source) and isinstance(index, int) and index >= 0:
            return index
    return None


def remember_position(user_data, source, index):
    if index is None:
        return
    positions = _section(user_data)["positions"]
    for path in list(positions):
        if _same(path, source):
            del positions[path]
    positions[source] = index
