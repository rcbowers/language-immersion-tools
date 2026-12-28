"""The sentence and the mined word in an Anki field. Pure Python."""

from __future__ import annotations

import html
import re

_RED = re.compile(r"<span[^>]*color:\s*red[^>]*>(.*?)</span>", re.IGNORECASE | re.DOTALL)
_BRACKETS = re.compile(r"\[([^\[\]]+)\]")
_SOUND = re.compile(r"\[(?:sound|anki):[^\]]+\]", re.IGNORECASE)
_CLOZE = re.compile(r"\{\{c\d+::(.*?)(?:::[^}]*)?\}\}", re.IGNORECASE | re.DOTALL)
_BREAK = re.compile(r"<\s*(?:br|/?div|/?p|/?li|/?tr|/?h\d)\b[^>]*>", re.IGNORECASE)
_RUBY = re.compile(r"<r[tp]\b[^>]*>.*?</r[tp]>", re.IGNORECASE | re.DOTALL)
_HIDDEN = re.compile(r"<(style|script)\b.*?</\1>", re.IGNORECASE | re.DOTALL)
_TAG = re.compile(r"<[^>]+>")


def _without_tags(field: str) -> str:
    field = _HIDDEN.sub(" ", _RUBY.sub("", field))
    return html.unescape(_TAG.sub("", _BREAK.sub("\n", field))).replace("\u200b", "").replace("\xa0", " ")


def mined_word(field: str) -> str:
    """The word the app marked: red, or in square brackets, or the answer of a cloze. "" without a mark."""
    field = _SOUND.sub(" ", field)
    if red := _RED.search(field):
        inner = _without_tags(red.group(1)).strip()
        brackets = _BRACKETS.search(inner)
        return (brackets.group(1) if brackets else inner).strip()
    if brackets := _BRACKETS.search(_without_tags(field)):
        return brackets.group(1).strip()
    cloze = _CLOZE.search(field)
    return _without_tags(cloze.group(1)).strip() if cloze else ""


def plain_text(field: str) -> str:
    """The field as it reads on the card, without marks."""
    text = _without_tags(_CLOZE.sub(r"\1", _SOUND.sub(" ", field)))
    lines = (" ".join(_BRACKETS.sub(r"\1", line).split()) for line in text.splitlines())
    return "\n".join(line for line in lines if line)
