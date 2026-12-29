#!/usr/bin/env python3
"""Command-line version of the Settings dialog (Anki, languages, translation, appearance).

It reads and writes the same file as the desktop app, so changes made here show up
in the app (it reloads them when you switch back to its window) and the other
way round. ``auto_miner.py`` uses these settings too.

    python immersion_settings.py                      # interactive walk-through
    python immersion_settings.py show
    python immersion_settings.py set deck="2025 Spanish Immersion" note-type=Basic
    python immersion_settings.py check                # verify deck/note type/fields in Anki
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Callable, Sequence

SRC_ROOT = Path(__file__).resolve().parent / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from immersion_app.core.anki import AnkiSettings, check_anki_setup, load_anki_options
from immersion_app.core.paths import USER_STATE_PATH
from immersion_app.core.settings_store import SETTING_SPECS, anki_settings_for, apply_pairs, flatten, parse_setting, read_settings


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("show", help="Print the current settings.")
    set_parser = sub.add_parser("set", help="Change settings: key=value ...")
    set_parser.add_argument("pairs", nargs="+", metavar="KEY=VALUE")
    sub.add_parser("check", help="Check the deck, note type and fields against a running Anki.")
    sub.add_parser("wizard", help="Walk through every setting (default).")
    sub.add_parser("keys", help="List the setting keys.")
    args = parser.parse_args(argv)
    args.command = args.command or "wizard"
    return args


def parse_pairs(items: Sequence[str]) -> dict[str, str]:
    pairs: dict[str, str] = {}
    for item in items:
        key, sep, value = item.partition("=")
        if not sep:
            raise ValueError(f"expected KEY=VALUE, got '{item}'")
        pairs[key.strip().lower()] = value
    return pairs


def format_settings(settings: dict) -> str:
    rows = flatten(settings)
    width = max(len(key) for key in rows)
    lines = []
    for key, value in rows.items():
        if isinstance(value, dict):
            value = [f"{name}={keys}" for name, keys in value.items()]
        shown = " ".join(value) if isinstance(value, list) else str(value).replace("\n", "\\n")
        lines.append(f"  {key.ljust(width)}  {shown}")
    return "\n".join(lines)


def run_check(settings: dict, print_fn: Callable = print) -> bool:
    status = check_anki_setup(AnkiSettings.from_dict(settings["anki"]))
    if not status.connected:
        print_fn("Can't reach Anki. Open Anki and make sure the AnkiConnect add-on (2055492159) is installed.")
        return False
    print_fn("OK: deck, note type and fields look good." if status.ok else f"Connected, but {status.message}.")
    return status.ok


def _pick(label: str, current: str, options: list[str], input_fn: Callable, print_fn: Callable) -> str:
    """Numbered pick from ``options`` (or type a value). Blank keeps ``current``."""
    if options:
        for number, option in enumerate(options, 1):
            marker = "*" if option == current else " "
            print_fn(f" {marker}{number:>3}. {option}")
    answer = input_fn(f"{label} [{current}]: ").strip()
    if not answer:
        return current
    if answer.isdigit() and 1 <= int(answer) <= len(options):
        return options[int(answer) - 1]
    return answer


def run_wizard(input_fn: Callable = input, print_fn: Callable = print, load_options: Callable = load_anki_options) -> dict:
    """Ask for each setting (blank keeps the current value), then save. Returns the saved settings."""
    settings = read_settings()
    language = settings["preferences"]["learning_language"]
    while True:  # first, because each language has its own deck and note type
        answer = input_fn(f"learning-language [{language}]: ").strip() or language
        try:
            language = parse_setting("learning-language", answer)[2]
            break
        except ValueError as exc:
            print_fn(f"Invalid: {exc}")
    anki = settings["anki"] = anki_settings_for(language)
    decks: list[str] = []
    fields_by_note_type: dict[str, list[str]] = {}
    try:
        decks, fields_by_note_type = load_options(anki["connect_url"])
        print_fn("Connected to Anki: choose by number or type a name. Blank keeps the current value.\n")
    except Exception:
        print_fn("Anki isn't reachable, so type names by hand. Blank keeps the current value.\n")

    pairs: dict[str, str] = {"learning-language": language}
    current = flatten(settings)
    pairs["url"] = input_fn(f"url [{current['url']}]: ").strip() or current["url"]
    pairs["deck"] = _pick("deck", current["deck"], decks, input_fn, print_fn)
    pairs["note-type"] = _pick("note-type", current["note-type"], sorted(fields_by_note_type), input_fn, print_fn)
    fields = fields_by_note_type.get(pairs["note-type"], [])
    pairs["sentence-field"] = _pick("sentence-field", current["sentence-field"], fields, input_fn, print_fn)
    pairs["translation-field"] = _pick("translation-field", current["translation-field"], fields, input_fn, print_fn)
    pairs["tags"] = input_fn(f"tags [{' '.join(current['tags'])}]: ").strip() or " ".join(current["tags"])
    for key in ("native-language", "prefetch", "auto-send", "theme"):
        shown = "on" if current[key] is True else "off" if current[key] is False else current[key]
        pairs[key] = input_fn(f"{key} [{shown}]: ").strip() or str(shown)

    while True:
        try:
            saved = apply_pairs(pairs)
            break
        except ValueError as exc:
            print_fn(f"Invalid: {exc}")
            key = str(exc).split(":", 1)[0]
            if key not in SETTING_SPECS:
                raise
            pairs[key] = input_fn(f"{key}: ").strip()
    print_fn(f"\nSaved to {USER_STATE_PATH}:\n{format_settings(saved)}")
    return saved


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command == "keys":
        for key, (_, _, _, help_text) in SETTING_SPECS.items():
            print(f"  {key:<18} {help_text}")
        return 0
    if args.command == "show":
        print(f"Settings file: {USER_STATE_PATH}\n{format_settings(read_settings())}")
        return 0
    if args.command == "set":
        try:
            saved = apply_pairs(parse_pairs(args.pairs))
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        print(format_settings(saved))
        print("Saved. The desktop app picks this up when you switch back to its window.")
        return 0
    if args.command == "check":
        return 0 if run_check(read_settings()) else 1
    run_wizard()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
