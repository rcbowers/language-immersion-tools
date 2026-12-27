"""CLI entrypoint for queued-card processing."""

import logging

from immersion_app.core.logging_config import setup_cli_logging
from immersion_app.core.anki import get_anki_settings, test_anki_connection
from immersion_app.core.language_profiles import activate_profiles
from immersion_app.core.paths import PROCESSED_LOG_PATH, QUEUE_JSON_PATH
from immersion_app.core.anki_service import process_saved_queue
from immersion_app.core.user_data import load_user_data

logger = logging.getLogger(__name__)


def main():
    setup_cli_logging()
    logger.info("=" * 60)
    logger.info("Queued Card Processor - Starting")
    logger.info("=" * 60)
    logger.info(f"Queue file: {QUEUE_JSON_PATH}")
    # Use the deck/note type chosen in the desktop app's Settings.
    activate_profiles(load_user_data())

    if not test_anki_connection():
        settings = get_anki_settings()
        logger.error(
            f"AnkiConnect is not available, or deck '{settings.deck_name}' / note type "
            f"'{settings.note_type}' is missing (choose them in Language Immersion Tools's Settings)"
        )
        return 1

    try:
        successful_entries, failed_entries = process_saved_queue()
    except Exception as exc:
        logger.error("Queue processing failed: %s", exc)
        return 1
    logger.info(f"Processing complete: {len(successful_entries)} added, {len(failed_entries)} failed")
    logger.info(f"Processed log: {PROCESSED_LOG_PATH}")
    return 0 if not failed_entries else 1


if __name__ == "__main__":
    raise SystemExit(main())
