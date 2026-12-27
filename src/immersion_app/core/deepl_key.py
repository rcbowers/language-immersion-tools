"""The user's DeepL key, in a file of its own so it never ends up in an exported backup."""

from __future__ import annotations

import os

from .paths import STATE_DIR

DEEPL_KEY_PATH = STATE_DIR / "deepl_key.txt"


def read_deepl_key() -> str:
    try:
        return DEEPL_KEY_PATH.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return ""


def write_deepl_key(key: str) -> None:
    key = key.strip()
    if not key:
        DEEPL_KEY_PATH.unlink(missing_ok=True)
        return
    DEEPL_KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(os.open(DEEPL_KEY_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as handle:
        handle.write(key)
