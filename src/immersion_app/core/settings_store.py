"""Read and write the user-editable settings shared by the GUI Settings dialog and the CLI.

Both front ends use the same file (``USER_STATE_PATH``). The CLI never rewrites
the whole file from a stale copy: :func:`update_settings` re-reads it, changes only
the settings keys and writes atomically, so analytics, progress and recent files
written by the app are preserved.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from .anki import AnkiSettings
from .appearance_manager import available_themes
from .data_backup import is_damaged, recover
from .language_config import SUPPORTED_LANGUAGES
from .language_profiles import get_profile, load_profiles, switch_language
from .paths import LEGACY_USER_STATE_PATH, USER_STATE_PATH
from .reading_layout import FONTS, SPACINGS, TEXT_SIZES, WIDTHS, ReadingLayout
from .shortcut_specs import clean_overrides, parse_overrides
from .immersion_log.notes import PLACES
from .immersion_log.target import LOG_DEFAULTS, SCREEN_IDLE_MINUTES, LogTarget, log_preferences, target_for
from .known_words import LARGEST_LIMIT
from .word_highlighter import DEFAULTS, HIGHLIGHTS, highlight_preferences
from .user_data import TRANSLATION_MODES, default_user_data

_BOOL_TRUE = {"1", "true", "yes", "on", "y"}
_BOOL_FALSE = {"0", "false", "no", "off", "n"}


def _text(value: str) -> str:
    text = str(value).strip()
    if not text:
        raise ValueError("value cannot be empty")
    return text


def _language(value: str) -> str:
    code = str(value).strip().lower()
    if code not in SUPPORTED_LANGUAGES:
        raise ValueError(f"unknown language '{value}' (choose from {', '.join(sorted(SUPPORTED_LANGUAGES))})")
    return code


def _choice(*options: str):
    def parse(value: str) -> str:
        text = str(value).strip().lower()
        if text not in options:
            raise ValueError(f"must be one of: {', '.join(options)}")
        return text

    return parse


def _text_size(value) -> int:
    return int(_choice(*map(str, TEXT_SIZES))(str(value).rstrip("%")))


def _limit(value) -> int:
    limit = int(value)
    if not 0 <= limit <= LARGEST_LIMIT:
        raise ValueError(f"must be between 0 and {LARGEST_LIMIT}")
    return limit


def _folder(value) -> str:
    return str(Path(str(value).strip()).expanduser()) if str(value).strip() else ""


def _lines(value) -> str:
    return _text(str(value).replace("\\n", "\n"))


def _theme(value: str) -> str:
    ids = [theme_id for theme_id, _ in available_themes()]
    return _choice(*ids)(value)


def _bool(value: str) -> bool:
    text = str(value).strip().lower()
    if text in _BOOL_TRUE:
        return True
    if text in _BOOL_FALSE:
        return False
    raise ValueError("must be on/off (or true/false, yes/no)")


def _tags(value) -> list[str]:
    if isinstance(value, str):
        return value.replace(",", " ").split()
    return [str(tag).strip() for tag in value if str(tag).strip()]


# CLI key -> (section, field, parser, help text)
SETTING_SPECS: dict[str, tuple[str, str, object, str]] = {
    # The Anki settings are those of the language being learned; each language has its own.
    "deck": ("anki", "deck_name", _text, "Anki deck new cards go into"),
    "note-type": ("anki", "note_type", _text, "Anki note type (model)"),
    "sentence-field": ("anki", "sentence_field", _text, "Note field that receives the sentence"),
    "translation-field": ("anki", "translation_field", _text, "Note field that receives the translation"),
    "url": ("anki", "connect_url", _text, "AnkiConnect URL"),
    "tags": ("anki", "tags", _tags, "Space-separated tags added to every card"),
    "learning-language": ("preferences", "learning_language", _language, "Language you are learning"),
    "native-language": ("preferences", "native_language", _language, "Language translations are shown in"),
    "translation": ("preferences", "translation_mode", _choice(*TRANSLATION_MODES),
                    "How to translate: auto (offline first), offline or online only"),
    "prefetch": ("preferences", "prefetch_enabled", _bool, "Pre-translate pages in the background (on/off)"),
    "check-updates": ("preferences", "check_updates", _bool, "Look for a new version when the app starts (on/off)"),
    "auto-send": ("preferences", "auto_send_queue", _bool, "Send waiting cards when Anki opens (on/off)"),
    "pause-on-click": ("preferences", "pause_on_click", _bool, "Pause the video while a translation is open (on/off)"),
    "highlight": ("preferences", "highlight_words", _choice(*(name for name, _long, _short in HIGHLIGHTS)),
                  "Words to highlight in Reading and Video: " + ", ".join(name for name, _long, _short in HIGHLIGHTS)),
    "highlight-skip-common": ("preferences", "highlight_skip_common", _limit,
                              "Don't highlight this many of the most common words (0: highlight them too)"),
    "text-size": ("preferences", "reading_text_size", _text_size, "Text size of EPUB books in percent"),
    "font": ("preferences", "reading_font", _choice(*FONTS), "Font of EPUB books"),
    "line-spacing": ("preferences", "reading_spacing", _choice(*SPACINGS), "Space between the lines of EPUB books"),
    "page-width": ("preferences", "reading_width", _choice(*WIDTHS), "Width of the text column in EPUB books"),
    "theme": ("preferences", "theme_mode", _theme, "Appearance theme id"),
    "screen-idle": ("preferences", "screen_idle_minutes", lambda value: int(_choice(*map(str, SCREEN_IDLE_MINUTES))(value)),
                    "Minutes that count as study time after a capture or lookup in Screen Miner"),
    "log": ("preferences", "log_enabled", _bool, "Keep an immersion log for your notes (on/off)"),
    "log-vault": ("preferences", "log_vault", _folder, "Obsidian vault, or another folder with Markdown notes"),
    # Each language has its own; these are for the one being learned. Tables can only be chosen in the app.
    "log-note": ("log", "note", _text, "Note the log goes to; may contain the date, as in Daily/{date:yyyy-MM-dd}.md"),
    "log-place": ("log", "place", _choice(*(name for name, _label in PLACES)), "Where in the note: end, start or heading"),
    "log-heading": ("log", "heading", lambda value: str(value).strip(), "Heading it goes under, with log-place=heading"),
    "log-format": ("log", "template", _lines, "Text of a log, with placeholders; \\n starts a new line"),
    "shortcuts": ("preferences", "shortcuts", parse_overrides,
                  "Changed keyboard shortcuts, e.g. 'add-card=Ctrl+D find=Ctrl+G' (all others get their usual keys)"),
}


def parse_setting(key: str, value) -> tuple[str, str, object]:
    """Validate one ``key=value`` pair; returns ``(section, field, parsed_value)``."""
    if key not in SETTING_SPECS:
        raise ValueError(f"unknown setting '{key}' (known: {', '.join(SETTING_SPECS)})")
    section, field, parser, _ = SETTING_SPECS[key]
    try:
        return section, field, parser(value)
    except ValueError as exc:
        raise ValueError(f"{key}: {exc}") from None


def _read_raw(path: Path | None = None) -> dict:
    candidates = [path] if path is not None else [USER_STATE_PATH, LEGACY_USER_STATE_PATH]
    for candidate in candidates:
        if not candidate.exists():
            continue
        try:
            loaded = json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(loaded, dict):
            return loaded
    return {}


def read_settings(path: Path | None = None) -> dict:
    """Return ``{"anki": {...}, "anki_by_language": {...}, "preferences": {...}}`` with defaults filled in."""
    raw = _read_raw(path)
    defaults = default_user_data()
    prefs = {**defaults["preferences"], **(raw.get("preferences") if isinstance(raw.get("preferences"), dict) else {})}
    keep = ("learning_language", "native_language", "translation_mode", "prefetch_enabled", "auto_send_queue", "check_updates", "pause_on_click", "theme_mode", "shortcuts",
            *DEFAULTS, *LOG_DEFAULTS, *ReadingLayout().to_preferences())
    prefs.update(ReadingLayout.from_preferences(prefs).to_preferences())
    prefs["shortcuts"] = clean_overrides(prefs["shortcuts"])
    prefs.update(highlight_preferences(prefs))
    prefs.update(log_preferences(prefs))
    return {
        "anki": AnkiSettings.from_dict(raw.get("anki")).to_dict(),
        "anki_by_language": load_profiles(raw.get("anki_by_language")),
        "preferences": {name: prefs[name] for name in keep},
        "log": target_for(prefs, prefs["learning_language"]).to_dict(),
    }


def update_settings(changes: dict[str, dict], path: Path | None = None) -> dict:
    """Merge ``{"anki": {...}, "preferences": {...}}`` into the shared file and save atomically.

    Everything else in the file is left untouched. Returns the settings as saved.
    """
    target = path if path is not None else USER_STATE_PATH
    if is_damaged(target):
        recover(target)  # never save defaults over a file that only has to be repaired
    payload = _read_raw(path) or default_user_data()
    if language := (changes.get("preferences") or {}).get("learning_language"):
        switch_language(payload, language)  # first: the Anki changes are for the new language
    if isinstance(changes.get("anki"), dict):
        merged = {**AnkiSettings.from_dict(payload.get("anki")).to_dict(), **changes["anki"]}
        payload["anki"] = AnkiSettings.from_dict(merged).to_dict()
    if isinstance(changes.get("preferences"), dict):
        prefs = payload.get("preferences") if isinstance(payload.get("preferences"), dict) else {}
        payload["preferences"] = {**prefs, **changes["preferences"]}
    if changes.get("log"):
        prefs = payload.setdefault("preferences", {})
        language = prefs.get("learning_language") or default_user_data()["preferences"]["learning_language"]
        log_target = LogTarget.from_dict({**target_for(prefs, language).to_dict(), **changes["log"]})
        prefs["log_targets"] = {**log_preferences(prefs)["log_targets"], language: log_target.to_dict()}
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, target)
    return read_settings(target)


def anki_settings_for(language: str) -> dict:
    """The Anki settings ``language`` has, or would get when switching to it."""
    return get_profile(_read_raw() or default_user_data(), language).to_dict()


def apply_pairs(pairs: dict[str, object], path: Path | None = None) -> dict:
    """Validate CLI ``key -> value`` pairs, then save them. Raises ``ValueError`` before writing anything."""
    changes: dict[str, dict] = {"anki": {}, "preferences": {}, "log": {}}
    for key, value in pairs.items():
        section, field, parsed = parse_setting(key, value)
        changes[section][field] = parsed
    return update_settings(changes, path)


def flatten(settings: dict) -> dict[str, object]:
    """Settings as ``{cli key: value}`` for display."""
    return {key: settings[section][field] for key, (section, field, _, _) in SETTING_SPECS.items()}
