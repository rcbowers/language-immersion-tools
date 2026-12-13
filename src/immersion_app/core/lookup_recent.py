"""Recent-source bookkeeping for Lookup mode (stored in ``user_data["lookup"]``)."""

from __future__ import annotations

import os

MAX_RECENT_SOURCES = 5


def _section(user_data: dict) -> dict:
    section = user_data.get("lookup")
    if not isinstance(section, dict):
        section = {}
        user_data["lookup"] = section
    if not isinstance(section.get("recent_sources"), list):
        section["recent_sources"] = []
    return section


def _same(a: str, b: str) -> bool:
    """Compare two sources, ignoring case/separators for local paths but not URLs."""
    if a.lower().startswith(("http://", "https://")) or b.lower().startswith(("http://", "https://")):
        return a == b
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


def remove_recent_source(user_data: dict, source: str) -> None:
    section = _section(user_data)
    section["recent_sources"] = [path for path in get_recent_sources(user_data) if not _same(path, source)]


def resolve_source_choice(answer: str, recent: list[str]) -> str:
    """Map a typed answer to a source: blank = newest, ``1``..``N`` = that recent entry, else as typed."""
    answer = answer.strip().strip('"')
    if not answer:
        return recent[0] if recent else ""
    if answer.isdigit() and 1 <= int(answer) <= len(recent):
        return recent[int(answer) - 1]
    return answer


def format_recent_sources(recent: list[str]) -> str:
    """Numbered list for a prompt, newest first (empty string when there is no history)."""
    return "\n".join(f"  {number}. {path}" for number, path in enumerate(recent, 1))
