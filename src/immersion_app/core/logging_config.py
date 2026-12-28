"""Comprehensive logging configuration for Language Immersion Tools.

Provides dual-output logging:
- File logs: DEBUG level, detailed format with timestamps and module info
- Terminal logs: INFO level, simplified format for interactive runs

Creates timestamped log files for each session in data/logs/.
"""

from __future__ import annotations

import logging
import sys
from datetime import datetime
from pathlib import Path

from immersion_app.core.paths import LOG_DIR


def _suppress_noisy_loggers() -> None:
    """Suppress verbose third-party library loggers.

    Sets noisy HTTP/networking libraries to WARNING level to prevent
    debug spam from flooding log files.
    """
    noisy_loggers = [
        'hpack.hpack',
        'hpack.table',
        'httpcore.http2',
        'httpcore.http11',
        'httpcore.connection',
        'httpx',
        'urllib3',
        'requests',
    ]

    for logger_name in noisy_loggers:
        logging.getLogger(logger_name).setLevel(logging.WARNING)


def _create_log_filename(prefix: str = "session") -> str:
    """Create timestamped log filename.

    Args:
        prefix: Filename prefix (default: "session")

    Returns:
        Filename in format: {prefix}_YYYY-MM-DD_HHMMSS.log
    """
    timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    return f"{prefix}_{timestamp}.log"


def setup_logging(level: int = logging.INFO) -> Path:
    """Configure dual-output logging system for the GUI application.

    Sets up two handlers:
    1. FileHandler: Writes DEBUG-level logs to timestamped file with detailed format
    2. StreamHandler: Writes INFO-level logs to the Python terminal with simple format

    Args:
        level: Minimum log level for terminal output (default: INFO)

    Returns:
        Path to created log file

    Example:
        >>> log_file = setup_logging()
        >>> import logging
        >>> logger = logging.getLogger(__name__)
        >>> logger.info("Application started")
    """
    # Ensure log directory exists
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    # Create timestamped log file
    log_filename = _create_log_filename("session")
    log_file_path = LOG_DIR / log_filename

    # Configure root logger to DEBUG level (handlers filter individually)
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)

    # Clear any existing handlers (avoid duplicates on reconfiguration)
    root_logger.handlers.clear()

    # Create file handler with detailed format
    file_handler = logging.FileHandler(log_file_path, encoding='utf-8')
    file_handler.setLevel(logging.DEBUG)
    file_formatter = logging.Formatter(
        '[%(asctime)s] [%(levelname)-8s] [%(name)s:%(funcName)s:%(lineno)d] %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    file_handler.setFormatter(file_formatter)
    root_logger.addHandler(file_handler)

    # Create terminal stream handler with simplified format
    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setLevel(level)
    console_formatter = logging.Formatter('[%(levelname)s] %(message)s')
    console_handler.setFormatter(console_formatter)
    root_logger.addHandler(console_handler)

    # Suppress noisy third-party loggers
    _suppress_noisy_loggers()

    # Log initialization success
    logger = logging.getLogger(__name__)
    logger.info(f"Logging system initialized: {log_file_path}")
    logger.debug(f"File log level: DEBUG, terminal log level: {logging.getLevelName(level)}")

    return log_file_path


def setup_cli_logging(level: int = logging.INFO) -> Path:
    """Configure logging for CLI tools (file output plus terminal stream).

    Sets up FileHandler that writes to timestamped CLI log file with detailed format.

    Args:
        level: Minimum log level (default: INFO)

    Returns:
        Path to created log file

    Example:
        >>> from immersion_app.core.logging_config import setup_cli_logging
        >>> log_file = setup_cli_logging()
        >>> import logging
        >>> logger = logging.getLogger(__name__)
        >>> logger.info("CLI tool started")
    """
    # Ensure log directory exists
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    # Create timestamped log file
    log_filename = _create_log_filename("cli")
    log_file_path = LOG_DIR / log_filename

    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    # Clear any existing handlers
    root_logger.handlers.clear()

    # Create file handler with detailed format
    file_handler = logging.FileHandler(log_file_path, encoding='utf-8')
    file_handler.setLevel(level)
    file_formatter = logging.Formatter(
        '[%(asctime)s] [%(levelname)-8s] [%(name)s:%(funcName)s:%(lineno)d] %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    file_handler.setFormatter(file_formatter)
    root_logger.addHandler(file_handler)

    # Also add console handler for CLI tools (stderr)
    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setLevel(level)
    console_formatter = logging.Formatter('[%(levelname)s] %(message)s')
    console_handler.setFormatter(console_formatter)
    root_logger.addHandler(console_handler)

    # Suppress noisy third-party loggers
    _suppress_noisy_loggers()

    # Log initialization success
    logger = logging.getLogger(__name__)
    logger.info(f"CLI logging initialized: {log_file_path}")

    return log_file_path


def get_logger(name: str) -> logging.Logger:
    """Convenience function to get a logger for a module.

    Args:
        name: Logger name (typically __name__)

    Returns:
        Logger instance

    Example:
        >>> logger = get_logger(__name__)
        >>> logger.info("Message")
    """
    return logging.getLogger(name)


def log_startup(user_data: dict) -> None:
    """Log the settings a session starts with, and what was open last."""
    logger = get_logger(__name__)
    preferences, session = user_data["preferences"], user_data["last_session"]
    logger.info("=" * 60)
    logger.info("Language Immersion Tools - Application Startup")
    logger.info("=" * 60)
    logger.info("Learning Language: %s", preferences["learning_language"])
    logger.info("Native Language: %s", preferences["native_language"])
    logger.info("Translation Mode: %s", preferences["translation_mode"])
    logger.info("Theme Mode: %s", preferences.get("theme_mode", "light"))
    logger.info("Video Playback Speed: %sx", preferences["video_playback_speed"])
    logger.info("Recent Files: %d file(s)", len(user_data["recent_files"]))
    logger.info("Total Cards Added: %s", user_data["analytics"]["cards_added_total"])
    logger.info("Vocabulary Seen: %d words", len(user_data["analytics"].get("vocabulary_seen", [])))
    logger.info("-" * 60)
    if not session.get("content_type"):
        logger.info("Last Session: None (starting fresh)")
    else:
        logger.info("Last Session Type: %s", session["content_type"])
        if session.get("pdf_path"):
            logger.info("  PDF: %s", session["pdf_path"])
            logger.info("  Page: %d", session.get("page_index", 0) + 1)
        if session.get("video_path"):
            logger.info("  Video: %s", session["video_path"])
            logger.info("  Position: %.1fs", session.get("video_position_ms", 0) / 1000)
            if session.get("srt_path"):
                logger.info("  Subtitles: %s", session["srt_path"])
                logger.info("  Subtitle Offset: %sms", session.get("subtitle_offset_ms", 0))
    logger.info("=" * 60)
