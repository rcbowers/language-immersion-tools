#!/usr/bin/env python3
"""Full-screen (Textual) version of ``lookup_miner.py``.

Same flow and options as ``lookup_miner.py``: pick a source once, type words from
the page, review the context found in the source and press Enter to add the card.
Needs the optional ``textual`` package (``pip install -r requirements-tui.txt``).

``connect_anki`` and ``build_session`` set up everything but the screen, so other
front ends (the study dashboard's lookup panel) run the same miner.
"""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import sys
from typing import Callable, Sequence

PROJECT_ROOT = Path(__file__).resolve().parent
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from lookup_miner import (  # noqa: E402  (reuse the plain CLI's args, language and sentence helpers)
    SentenceCounter,
    build_translator,
    parse_args,
    resolve_languages,
    resolve_offline,
)
from auto_miner import configure_anki_from_user_settings  # noqa: E402
from immersion_app.core.anki import (  # noqa: E402
    add_anki_card,
    get_anki_settings,
    start_anki_if_needed,
    test_anki_connection,
)
from immersion_app.core.anki_snapshot import load_snapshot  # noqa: E402
from immersion_app.core.lookup_recent import add_recent_source, get_recent_sources  # noqa: E402
from immersion_app.core.lookup_service import LookupCard, LookupService, SourceInfo  # noqa: E402
from immersion_app.core.user_data import load_user_data, save_user_data  # noqa: E402


class MinerSetupError(RuntimeError):
    """The miner can't start (e.g. Anki or its deck is unavailable); the message says why."""


@dataclass
class MinerSession:
    """Everything a lookup front end needs, ready to use."""

    service: LookupService
    add_card: Callable[[LookupCard], None]
    languages: tuple[str, str]
    deck: str
    initial_source: str | None
    recent_sources: list[str]
    remember_source: Callable[[SourceInfo], None]
    preload: Callable[[], None] | None  # loads the offline model; None when online


def connect_anki(args) -> bool:
    """Start Anki if needed and check the deck and note type. True if it started Anki.

    Raises MinerSetupError with a message for the user.
    """
    configure_anki_from_user_settings(args.deck)
    try:
        started_anki = start_anki_if_needed()
    except (ConnectionError, FileNotFoundError, RuntimeError) as exc:
        raise MinerSetupError(str(exc)) from exc
    if not test_anki_connection():
        settings = get_anki_settings()
        raise MinerSetupError(
            f"AnkiConnect is unavailable, or deck '{settings.deck_name}' / note type "
            f"'{settings.note_type}' does not exist. Choose them in the app's Settings or pass --deck."
        )
    return started_anki


def build_session(args, user_data: dict | None = None) -> MinerSession:
    """The lookup service, translator and card adder for *args* (call ``connect_anki`` first)."""
    if user_data is None:
        user_data = load_user_data()
    source_lang, target_lang = resolve_languages(args, user_data)
    args.offline = resolve_offline(args, user_data)
    translator = build_translator(args, source_lang, target_lang)
    service = LookupService(translator.translate, load_snapshot)
    counter = SentenceCounter()

    def add_card(card: LookupCard):
        add_anki_card(counter(card.sentence), card.word, card.translation, extra_tags=card.tags)

    def remember_source(info) -> None:
        add_recent_source(user_data, info.path)
        save_user_data(user_data)

    return MinerSession(
        service=service,
        add_card=add_card,
        languages=(source_lang, target_lang),
        deck=get_anki_settings().deck_name,
        initial_source=args.source,
        recent_sources=get_recent_sources(user_data),
        remember_source=remember_source,
        preload=translator.preload if args.offline else None,
    )


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        from immersion_app.cli.lookup_tui import LookupApp
    except ImportError:
        print(
            "Error: the full-screen version needs Textual. Install it with\n"
            "    pip install -r requirements-tui.txt\n"
            "or use lookup_miner.py for the plain terminal version.",
            file=sys.stderr,
        )
        return 1

    user_data = load_user_data()
    # textual-serve (browser) talks over pipes and says so through TEXTUAL_DRIVER.
    if not sys.stdin.isatty() and "TEXTUAL_DRIVER" not in os.environ:
        print("Error: lookup_miner_tui must be run in an interactive terminal.", file=sys.stderr)
        return 1
    try:
        started_anki = connect_anki(args)
    except MinerSetupError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if started_anki:
        print("Started Anki and connected to AnkiConnect.")

    session = build_session(args, user_data)
    app = LookupApp(
        session.service,
        session.add_card,
        languages=session.languages,
        deck=session.deck,
        initial_source=session.initial_source,
        recent_sources=session.recent_sources,
        on_source_loaded=session.remember_source,
        preload=session.preload,
    )
    app.run()
    print(f"Finished: {app.added} created, {app.skipped} skipped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
