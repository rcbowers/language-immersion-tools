"""Reading and writing notes in a folder on this computer. Works with any folder of Markdown files."""

from __future__ import annotations

import json
import os
import shutil
import sys
from datetime import date, datetime
from pathlib import Path

from immersion_app.core.paths import DATA_ROOT

from .draft import fill_date
from .notes import (
    CHOOSE_FOLDER, HEADING, OPEN_SETTINGS, LogError, add_to_note, decode_note, new_note, note_path,
)
from .tables import NoteTable, add_rows, tables_in
from .target import NOTE, LogTarget

COPIES_DIR = DATA_ROOT / "note-copies"
COPIES_KEPT = 50


def _obsidian_settings() -> list[Path]:
    """Where Obsidian may keep its list of vaults."""
    home = Path.home()
    if sys.platform == "win32":
        return [Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming") / "obsidian" / "obsidian.json"]
    if sys.platform == "darwin":
        return [home / "Library" / "Application Support" / "obsidian" / "obsidian.json"]
    config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
    return [config / "obsidian" / "obsidian.json",
            home / ".var" / "app" / "md.obsidian.Obsidian" / "config" / "obsidian" / "obsidian.json",
            home / "snap" / "obsidian" / "current" / ".config" / "obsidian" / "obsidian.json"]


def find_vaults(settings: list[Path] | None = None) -> list[str]:
    """The vaults Obsidian knows on this computer, the last used first."""
    found: dict[str, int] = {}
    for path in _obsidian_settings() if settings is None else settings:
        try:
            for vault in json.loads(path.read_text(encoding="utf-8"))["vaults"].values():
                if Path(vault["path"]).is_dir():
                    found[vault["path"]] = int(vault.get("ts") or 0)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return sorted(found, key=lambda vault: -found[vault])


class Vault:
    def __init__(self, folder: str):
        self.folder = folder

    def root(self) -> Path:
        if not self.folder:
            raise LogError("Choose your vault folder first.", CHOOSE_FOLDER)
        root = Path(self.folder).expanduser()
        if not root.is_dir():
            raise LogError(f"The vault folder {self.folder} isn't there any more. Choose it again.", CHOOSE_FOLDER)
        return root

    def relative(self, path: str) -> str:
        """The path of a file the user picked, as it is kept in the settings."""
        try:
            return Path(path).resolve().relative_to(self.root().resolve()).as_posix()
        except ValueError:
            raise LogError("Choose a note inside the vault folder.") from None

    def read(self, parts: list[str]) -> bytes | None:
        """None if there is no such note."""
        path = self.root().joinpath(*parts)
        if path.is_dir():
            raise LogError(f"{'/'.join(parts)} is a folder, not a note.", OPEN_SETTINGS)
        try:
            return path.read_bytes()
        except FileNotFoundError:
            return None

    def tables(self, note: str) -> list[NoteTable]:
        data = self.read(note_path(note))
        if data is None:
            raise LogError(f"{note} isn't in the vault any more.")
        return tables_in(decode_note(data))

    def replace(self, parts: list[str], before: bytes | None, after: bytes) -> None:
        """Write the note in one step, or make it with its folders, unless it isn't as it was in ``before`` any more."""
        path = self.root().joinpath(*parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        path = path.resolve()  # a link stays one
        temp = path.with_name(f".{path.name}.tmp")  # Obsidian ignores names with a dot
        try:
            temp.write_bytes(after)
            if before is not None:
                shutil.copymode(path, temp)
            if self.read(parts) != before:
                raise LogError("The note was changed at the same moment, so nothing was written. Try again.")
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def _keep_copy(name: str, data: bytes, folder: Path) -> None:
    """Notes as they were before the app changed them."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{datetime.now():%Y%m%d-%H%M%S-%f} {name}").write_bytes(data)
    for old in sorted(folder.iterdir(), reverse=True)[COPIES_KEPT:]:
        old.unlink(missing_ok=True)


def write_log(vault: Vault, target: LogTarget, part: str, text: str, day: date, copies: Path | None = None) -> str:
    """Add ``text`` to the note or table of ``part``; returns the path of the note. Raises ``LogError``."""
    table = target.table_for(part)
    if part != NOTE and table is None:
        raise LogError("Choose a table first.", OPEN_SETTINGS)
    parts = note_path(table.note if table else fill_date(target.note, day))
    name = "/".join(parts)
    if not table and "{date" in name:
        raise LogError(f"The date in {name} isn't written in a way the app knows.", OPEN_SETTINGS)
    try:
        before = vault.read(parts)
        try:
            note = None if before is None else decode_note(before)
            if table:
                if note is None:
                    raise LogError("This note isn't in the vault any more.", OPEN_SETTINGS)
                after = add_rows(note, table.table, text, table.top)
            elif note is None or (not note.strip() and target.place == HEADING):
                after = new_note(text, target.place, target.heading)
            else:
                after = add_to_note(note, text, target.place, target.heading)
        except LogError as exc:
            raise LogError(f"{name}: {exc}", exc.fix) from None
        if before is not None:
            _keep_copy(parts[-1], before, copies or COPIES_DIR)
        vault.replace(parts, before, after.encode("utf-8"))
    except OSError as exc:
        raise LogError(f"Could not write to {name}: {exc.strerror or exc}") from exc
    return name
