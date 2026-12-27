"""Each language you learn has its own deck, note type, fields and tags.

``user_data["anki"]`` holds the settings of the language being learned now, and
``user_data["anki_by_language"]`` those of the others. The AnkiConnect address is shared.
"""

from __future__ import annotations

from .anki import DEFAULT_DECK_NAME, AnkiSettings, configure_anki
from .language_config import DEFAULT_LEARNING_LANGUAGE, SUPPORTED_LANGUAGES, get_language_label


def _current(user_data: dict) -> str:
    return (user_data.get("preferences") or {}).get("learning_language") or DEFAULT_LEARNING_LANGUAGE


def _others(user_data: dict) -> dict:
    others = user_data.get("anki_by_language")
    if not isinstance(others, dict):
        others = user_data["anki_by_language"] = {}
    return others


def load_profiles(raw) -> dict[str, dict]:
    """Clean up what was read from the settings file."""
    if not isinstance(raw, dict):
        return {}
    return {code: AnkiSettings.from_dict(data).to_dict() for code, data in raw.items()
            if code in SUPPORTED_LANGUAGES and isinstance(data, dict)}


def get_profile(user_data: dict, language: str) -> AnkiSettings:
    """A language that was never used gets a deck of its own and the current card format."""
    active = AnkiSettings.from_dict(user_data.get("anki"))
    if language == _current(user_data):
        return active
    if saved := _others(user_data).get(language):
        return AnkiSettings.from_dict(saved).with_changes(connect_url=active.connect_url)
    return active.with_changes(deck_name=f"{DEFAULT_DECK_NAME}::{get_language_label(language)}")


def set_profile(user_data: dict, language: str, settings: AnkiSettings) -> None:
    if language == _current(user_data):
        user_data["anki"] = settings.to_dict()
    else:
        _others(user_data)[language] = settings.to_dict()


def switch_language(user_data: dict, language: str) -> None:
    """Learn ``language`` from now on, with its own Anki settings."""
    previous = _current(user_data)
    if language == previous:
        return
    settings, others = get_profile(user_data, language), _others(user_data)
    others[previous] = AnkiSettings.from_dict(user_data.get("anki")).to_dict()
    others.pop(language, None)
    user_data["anki"] = settings.to_dict()
    user_data.setdefault("preferences", {})["learning_language"] = language


def activate_profiles(user_data: dict) -> None:
    """Tell the Anki functions about them. Call at the start and after every change."""
    configure_anki(
        AnkiSettings.from_dict(user_data.get("anki")), _current(user_data),
        {code: get_profile(user_data, code) for code in _others(user_data)})
