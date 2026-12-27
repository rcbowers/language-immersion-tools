"""Tooltips that name the keys a shortcut has now."""

from __future__ import annotations

import re

from PySide6.QtWidgets import QWidget

from immersion_app.core.shortcut_specs import fill_keys

_TIP = "shortcutTip"


def set_tip(widget: QWidget, text: str) -> None:
    """``text`` names shortcuts by id, as in ``"Next page ({next-page})"``.

    A button without words on it also gets the text as its name for screen readers.
    """
    widget.setProperty(_TIP, text)
    widget.setToolTip(fill_keys(text))
    label = widget.text() if hasattr(widget, "text") else ""
    if not any(character.isalpha() for character in label):
        widget.setAccessibleName(re.sub(r" \(\{[^}]*\}\)", "", text).splitlines()[0])


def refresh_tips(root: QWidget) -> None:
    for widget in root.findChildren(QWidget):
        if text := widget.property(_TIP):
            widget.setToolTip(fill_keys(text))
