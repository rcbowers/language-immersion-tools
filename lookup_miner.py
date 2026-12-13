#!/usr/bin/env python3
"""Look up words you meet on paper and add them to Anki with context from a source file.

Pick a source (a local PDF/EPUB/SRT path or a web URL) once, then type words from
what you are reading. Each word is translated, its sentence is found in the
source automatically, and Enter creates the Anki card.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import threading
from typing import Callable, Sequence

PROJECT_ROOT = Path(__file__).resolve().parent
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from auto_miner import (  # noqa: E402  (shared terminal UI helpers)
    _clear_screen,
    _display_context_window,
    _edit_translation,
    _read_key,
    configure_anki_from_user_settings,
    render_anki_card_preview,
)
from immersion_app.core.anki import (  # noqa: E402
    add_anki_card,
    get_anki_settings,
    start_anki_if_needed,
    test_anki_connection,
)
from immersion_app.core.anki_snapshot import load_snapshot  # noqa: E402
from immersion_app.core.auto_mining import context_window_bounds  # noqa: E402
from immersion_app.core.fallback_translator import build_fallback_translator, build_offline_translator  # noqa: E402
from immersion_app.core.language_config import (  # noqa: E402
    DEFAULT_LEARNING_LANGUAGE,
    DEFAULT_NATIVE_LANGUAGE,
    SUPPORTED_LANGUAGES,
)
from immersion_app.core.lookup_recent import (  # noqa: E402
    add_recent_source,
    format_recent_sources,
    get_recent_sources,
    resolve_source_choice,
)
from immersion_app.core.lookup_service import LookupCard, LookupResult, LookupService  # noqa: E402
from immersion_app.core.user_data import load_user_data, save_user_data  # noqa: E402

YELLOW = "\033[33m"
RESET = "\033[0m"


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source",
        nargs="?",
        default=None,
        metavar="SOURCE",
        help="PDF, EPUB or SRT path, or a web page URL. Omit to be prompted (Enter reuses the last source).",
    )
    parser.add_argument("--source-lang", default=None, choices=sorted(SUPPORTED_LANGUAGES),
                        help="Language of the words you type (default: the app's learning language).")
    parser.add_argument("--target-lang", default=None, choices=sorted(SUPPORTED_LANGUAGES),
                        help="Language to translate into (default: the app's native language).")
    parser.add_argument("--deck", default=None,
                        help="Anki deck to add cards to (default: the deck chosen in the app's Settings).")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--offline", action="store_true",
                      help="Translate only with local MarianMT (no Google Translate) and preload the model at startup. "
                           "This is the default when the app's translation mode is offline.")
    mode.add_argument("--online", action="store_true",
                      help="Use Google Translate (local MarianMT fallback) even if the app's translation mode is offline.")
    return parser.parse_args(argv)


def resolve_offline(args: argparse.Namespace, user_data: dict) -> bool:
    """True for ``--offline``, or when the app's translation mode is offline and ``--online`` is not given."""
    if args.offline or args.online:
        return args.offline
    return user_data.get("preferences", {}).get("translation_mode") == "offline"


def resolve_languages(args: argparse.Namespace, user_data: dict) -> tuple[str, str]:
    preferences = user_data.get("preferences", {})
    source_lang = args.source_lang or preferences.get("learning_language") or DEFAULT_LEARNING_LANGUAGE
    target_lang = args.target_lang or preferences.get("native_language") or DEFAULT_NATIVE_LANGUAGE
    return source_lang, target_lang


def build_translator(args: argparse.Namespace, source_lang: str, target_lang: str):
    """Online-first translator, or with ``--offline`` MarianMT only (it has ``preload``)."""
    if args.offline:
        return build_offline_translator(source_lang, target_lang)
    return build_fallback_translator(source_lang, target_lang)


def preload_in_background(translator) -> None:
    """Load an offline translator's model in a thread, announcing it once.

    A lookup made before the model finishes simply waits on the backend's load lock.
    """
    print("Loading translator...", flush=True)

    def preload() -> None:
        try:
            translator.preload()
        except Exception as exc:  # a failed preload resurfaces on the first lookup
            print(f"Offline model preload failed: {exc}", file=sys.stderr)

    threading.Thread(target=preload, name="marian-preload", daemon=True).start()


def prompt_for_source(user_data: dict, *, input_fn: Callable[[str], str] = input, print_fn: Callable[..., None] = print) -> str:
    """Ask for a source path or URL. Blank reuses the newest recent source, a number picks one."""
    recent = get_recent_sources(user_data)
    if recent:
        print_fn("Recent sources:")
        print_fn(format_recent_sources(recent))
        hint = f" [Enter = {recent[0]}, or 1-{len(recent)}]"
    else:
        hint = " [Enter = none]"
    return resolve_source_choice(input_fn(f"Source (PDF/EPUB/SRT path or URL){hint}: "), recent)


class SentenceCounter:
    """Suffix repeated sentences with ' (2)', ' (3)' like the app does."""

    def __init__(self):
        self._counts: dict[str, int] = {}

    def __call__(self, sentence: str) -> str:
        self._counts[sentence] = self._counts.get(sentence, 0) + 1
        count = self._counts[sentence]
        return sentence if count == 1 else f"{sentence} ({count})"


def review_lookup(
    result: LookupResult,
    service: LookupService,
    add_card: Callable[[LookupCard], object],
    *,
    read_key: Callable[[], str] = _read_key,
    edit_translation: Callable[[str], str] = _edit_translation,
    print_fn: Callable[..., None] = print,
    clear_screen: Callable[[], None] = _clear_screen,
) -> bool:
    """Review one lookup and add the approved card. Return True when a card was added.

    Keys match ``auto_miner``: Left/Right occurrence, ``, . < >`` context window,
    ``E`` edit translation, Enter add, Esc skip.
    """
    candidates = result.candidates
    selected = 0
    bounds = [context_window_bounds(candidate) for candidate in candidates]
    translation = result.translation
    while True:
        candidate = candidates[selected] if candidates else None
        clear_screen()
        if result.duplicate:
            print_fn(f"{YELLOW}Warning: '{result.word}' is already in your deck.{RESET}")
        if candidate is not None:
            front = _display_context_window(candidate, bounds[selected])
        else:
            front = f"\033[31m[{result.word}]\033[0m"
        print_fn(render_anki_card_preview(front, translation))
        print_fn()
        if candidate is not None:
            print_fn(f"Source: {candidate.source_name} {candidate.location}")
        else:
            reason = "no match in source" if service.has_source else "no source loaded"
            print_fn(f"{YELLOW}No context: {reason}; the card will contain just the word.{RESET}")
        if len(candidates) > 1:
            print_fn(f"\n{selected + 1} of {len(candidates)} — Left/Right: choose occurrence")
        keys = "Enter: create card   E: edit translation   Esc: skip"
        if candidate is not None:
            keys += "\n, / .: move context start   < / >: move context end"
        print_fn(keys)

        key = read_key()
        if key == "enter":
            add_card(
                service.build_card(
                    result.word,
                    translation,
                    candidate=candidate,
                    bounds=bounds[selected] if candidate is not None else None,
                )
            )
            return True
        if key == "escape":
            return False
        if key == "e":
            translation = edit_translation(translation)
        elif key in {"start_backward", "start_forward", "end_backward", "end_forward"} and candidate is not None:
            bounds[selected] = service.adjust(candidate, bounds[selected], key)
        elif key == "left" and len(candidates) > 1:
            selected = (selected - 1) % len(candidates)
        elif key == "right" and len(candidates) > 1:
            selected = (selected + 1) % len(candidates)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    user_data = load_user_data()
    configure_anki_from_user_settings(args.deck)
    if not sys.stdin.isatty():
        print("Error: lookup_miner must be run in an interactive terminal.", file=sys.stderr)
        return 1
    try:
        started_anki = start_anki_if_needed()
    except (ConnectionError, FileNotFoundError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if started_anki:
        print("Started Anki and connected to AnkiConnect.")
    if not test_anki_connection():
        settings = get_anki_settings()
        print(
            f"Error: AnkiConnect is unavailable, or deck '{settings.deck_name}' / note type "
            f"'{settings.note_type}' does not exist. Choose them in the app's Settings or pass --deck.",
            file=sys.stderr,
        )
        return 1

    source_lang, target_lang = resolve_languages(args, user_data)
    args.offline = resolve_offline(args, user_data)
    translator = build_translator(args, source_lang, target_lang)
    if args.offline:
        preload_in_background(translator)
    service = LookupService(translator.translate, load_snapshot)

    source = args.source if args.source is not None else prompt_for_source(user_data)
    if source:
        print("Loading source...", flush=True)
        try:
            info = service.load_source(source)
        except (FileNotFoundError, RuntimeError, ValueError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        add_recent_source(user_data, info.path)
        save_user_data(user_data)
        print(f"Loaded {info.label} ({info.context_count} passages).")
    else:
        print("No source: cards will be made without context.")

    counter = SentenceCounter()
    added = skipped = 0

    def add_card(card: LookupCard):
        add_anki_card(counter(card.sentence), card.word, card.translation, extra_tags=card.tags)

    print(f"Translating {source_lang} -> {target_lang}. Type a word and press Enter; blank line to quit.")
    while True:
        try:
            word = input("\nWord: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not word:
            break
        try:
            result = service.lookup(word)
            if review_lookup(result, service, add_card):
                added += 1
                print(f"Added: {result.word}")
            else:
                skipped += 1
        except Exception as exc:  # keep the session alive after a bad lookup or a rejected note
            print(f"Error while processing '{word}': {exc}", file=sys.stderr)

    print(f"Finished: {added} created, {skipped} skipped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
