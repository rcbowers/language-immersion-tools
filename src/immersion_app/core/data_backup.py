"""Copies of the user's data: rolling backups of the state file, and one-file export and restore.

* The state file is copied to ``state/backups`` when it is loaded and at most hourly while it
  is saved. A state file that can't be read is set aside and the newest readable copy is used.
* An export is a zip of the state and queue files. Restoring one only prepares it; the files are
  swapped at the next start, before anything has been loaded into memory.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import zipfile
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from .paths import DATA_ROOT, USER_STATE_PATH

logger = logging.getLogger(__name__)

BACKUP_INTERVAL = timedelta(hours=1)
KEEP_NEWEST = 5
KEEP_DAYS = 14
_STAMP = "%Y%m%d-%H%M%S"
_EXPORT_FOLDERS = ("state", "queue")
_EXPORT_NAME = re.compile(r"(state|queue)/[\w-]+\.json")
_STATE_ENTRY = f"state/{USER_STATE_PATH.name}"


# --- rolling backups ---------------------------------------------------------


def _backups(path: Path) -> list[tuple[datetime, Path]]:
    """Backups of ``path`` with their times, newest first."""
    found = []
    for candidate in (path.parent / "backups").glob(f"{path.stem}-*.json"):
        try:
            found.append((datetime.strptime(candidate.stem[len(path.stem) + 1:], _STAMP), candidate))
        except ValueError:
            continue
    return sorted(found, reverse=True)


def _parse(text: str) -> dict | None:
    try:
        loaded = json.loads(text)
    except ValueError:
        return None
    return loaded if isinstance(loaded, dict) else None


def _read(path: Path) -> dict | None:
    try:
        return _parse(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return None


def back_up(path: Path, *, now: datetime | None = None, min_age: timedelta = timedelta(0)) -> Path | None:
    """Copy ``path`` to its backup folder unless nothing changed or a copy younger than ``min_age`` exists.

    Never raises: failing to make a backup must not stop a save.
    """
    now = now or datetime.now()
    if not path.exists():
        return None
    try:
        backups = _backups(path)
        if backups and timedelta(0) <= now - backups[0][0] < min_age:
            return None
        content = path.read_bytes()
        if _parse(content.decode("utf-8")) is None:
            return None
        if backups and backups[0][1].read_bytes() == content:
            return None
        target = path.parent / "backups" / f"{path.stem}-{now.strftime(_STAMP)}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix(".tmp")
        temp.write_bytes(content)
        os.replace(temp, target)
        _prune(path)
        return target
    except (OSError, UnicodeDecodeError) as exc:
        logger.warning("Could not back up %s: %s", path, exc)
        return None


def _prune(path: Path) -> None:
    """Keep the newest few copies, and the last one of each of the latest days."""
    days = set()
    for index, (when, backup) in enumerate(_backups(path)):
        last_of_day = when.date() not in days and len(days) < KEEP_DAYS
        days.add(when.date())
        if index >= KEEP_NEWEST and not last_of_day:
            backup.unlink()


@dataclass(frozen=True)
class Recovery:
    """What was done about a state file that could not be read."""

    damaged_copy: Path | None  # where the unreadable file was kept
    restored_from: datetime | None  # time of the backup in use; None: started from defaults


def is_damaged(path: Path) -> bool:
    return path.exists() and _read(path) is None


def recover(path: Path, *, now: datetime | None = None) -> tuple[dict | None, Recovery]:
    """Set the unreadable ``path`` aside and put its newest readable backup in its place."""
    kept: Path | None = path.with_name(f"{path.stem}.damaged-{(now or datetime.now()).strftime(_STAMP)}.json")
    try:
        os.replace(path, kept)
    except OSError as exc:
        logger.error("Could not set the damaged %s aside: %s", path, exc)
        kept = None
    for when, backup in _backups(path):
        loaded = _read(backup)
        if loaded is None:
            continue
        try:
            shutil.copyfile(backup, path)
        except OSError as exc:
            logger.error("Could not write the restored %s: %s", path, exc)
        logger.warning("%s was unreadable; restored the backup from %s", path, when)
        return loaded, Recovery(kept, when)
    logger.error("%s was unreadable and has no usable backup", path)
    return None, Recovery(kept, None)


# --- export and restore --------------------------------------------------------


def default_export_name(now: datetime | None = None) -> str:
    return f"immersion-backup-{(now or datetime.now()).strftime('%Y-%m-%d')}.zip"


def export_backup(target: Path, data_root: Path | None = None) -> int:
    """Write settings, history, places and queued cards to one zip. Returns the number of files."""
    root = data_root or DATA_ROOT
    files = [
        path for folder in _EXPORT_FOLDERS for path in sorted((root / folder).glob("*.json"))
        if _EXPORT_NAME.fullmatch(f"{folder}/{path.name}")
    ]
    if not files:
        raise ValueError("there is no data to back up yet")
    target = Path(target)
    temp = target.with_name(target.name + ".tmp")
    try:
        with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in files:
                archive.write(path, f"{path.parent.name}/{path.name}")
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)
    return len(files)


def prepare_restore(source: Path, data_root: Path | None = None) -> None:
    """Check a backup and unpack it for :func:`apply_pending_restore`. Raises ``ValueError`` if unusable."""
    root = data_root or DATA_ROOT
    try:
        with zipfile.ZipFile(source) as archive:
            # Only names we write ourselves, so nothing can land outside the data folder.
            contents = {name: archive.read(name) for name in archive.namelist() if _EXPORT_NAME.fullmatch(name)}
    except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
        raise ValueError("this file can't be read as a backup") from exc
    if _STATE_ENTRY not in contents:
        raise ValueError("this file isn't a Language Immersion Tools backup")
    for name, content in contents.items():
        try:
            loaded = json.loads(content.decode("utf-8"))
        except ValueError as exc:
            raise ValueError(f"the backup is damaged ({name})") from exc
        if name == _STATE_ENTRY and not isinstance(loaded, dict):
            raise ValueError(f"the backup is damaged ({name})")
    pending = root / "restore-pending"
    unfinished = root / "restore-unfinished"
    for folder in (pending, unfinished):
        shutil.rmtree(folder, ignore_errors=True)
    for name, content in contents.items():
        (unfinished / name).parent.mkdir(parents=True, exist_ok=True)
        (unfinished / name).write_bytes(content)
    os.replace(unfinished, pending)


def apply_pending_restore(data_root: Path | None = None, now: datetime | None = None) -> Path | None:
    """Swap in a prepared backup; call before loading any data.

    Returns the zip that the replaced data was saved to, or ``None`` if there was nothing to do.
    """
    root = data_root or DATA_ROOT
    pending = root / "restore-pending"
    if not pending.is_dir():
        return None
    saved = root / f"before-restore-{(now or datetime.now()).strftime(_STAMP)}.zip"
    try:
        export_backup(saved, root)
    except ValueError:
        pass  # nothing there yet
    except OSError as exc:
        logger.error("Backup not restored, the current data could not be saved first: %s", exc)
        return None
    for path in sorted(pending.glob("*/*.json")):
        target = root / path.parent.name / path.name
        target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(path, target)
    shutil.rmtree(pending, ignore_errors=True)
    logger.info("Restored a backup; the previous data is in %s", saved)
    return saved
