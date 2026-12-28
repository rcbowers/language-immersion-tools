"""Known words from a text file, such as another program's list."""

from __future__ import annotations

import re
from pathlib import Path

from immersion_app.core.tokenizer import tokenize
from immersion_app.core.word_forms import word_forms

LARGEST_FILE = 20_000_000


def read_word_file(path: str | Path, language: str) -> list[str]:
    """Base forms of the first column of each line. Raises ``ValueError`` with a text for the user."""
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
    found: dict[str, None] = {}
    for line in text.splitlines():
        first = re.split(r"[\t;,]", line, maxsplit=1)[0].strip().strip('"')
        for token in tokenize(first, language):
            if any(character.isalpha() for character in token.text) and (base := forms.look_up(token).base):
                found[base] = None
    if not found:
        raise ValueError("No words were found in this file.")
    return list(found)
