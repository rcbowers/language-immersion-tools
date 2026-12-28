"""Words with their marks from a file: this app's own (desktop or Android), or any list of known words."""

from __future__ import annotations

import re
from pathlib import Path

from immersion_app.core.known_words import WordState
from immersion_app.core.tokenizer import simplified, tokenize
from immersion_app.core.word_forms import normal, word_forms
from immersion_app.core.word_marks import MARKS

LARGEST_FILE = 20_000_000
HEADER = "Word,Status"
MARK_NAMES = {state.value for state in MARKS}


def write_marks(path: str | Path, marks: dict[str, str]) -> None:
    """To move marks to the phone or another computer. ``android/core`` writes and reads the same."""
    with open(path, "w", encoding="utf-8-sig", newline="") as file:
        file.write(f"{HEADER}\r\n" + "".join(f"{word},{mark}\r\n" for word, mark in sorted(marks.items())))


def read_word_file(path: str | Path, language: str) -> dict[str, WordState]:
    """Base forms from the first column. The second may hold a mark, otherwise the word is known. Raises ``ValueError`` with a text for the user."""
    path = Path(path)
    if path.stat().st_size > LARGEST_FILE:
        raise ValueError("This file is too large to be a list of words.")
    data = path.read_bytes()
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = data.decode("utf-16", "replace")
    elif b"\0" in data:
        raise ValueError("This isn't a text file. Save the list as .txt or .csv, with one word per line.")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", "replace")
    forms = word_forms(language)
    found: dict[str, WordState] = {}
    for line in text.splitlines():
        if line.strip().casefold() == HEADER.casefold():
            continue
        first, second, *_rest = [cell.strip().strip('"') for cell in re.split(r"[\t;,]", line)] + ["", ""]
        if first and second.lower() in MARK_NAMES:  # a base form already
            found[simplified(normal(first)) if language == "zh" else normal(first)] = WordState(second.lower())
            continue
        for token in tokenize(first, language):
            if any(character.isalpha() for character in token.text) and (base := forms.look_up(token).base):
                found[base] = WordState.KNOWN
    if not found:
        raise ValueError("No words were found in this file.")
    return found
