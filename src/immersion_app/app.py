"""Application entrypoint for the unified workspace."""

from __future__ import annotations

import argparse
import os
import sys

# Must be set before any Qt or PySide6 imports so the multimedia plugin
# loader picks up the FFmpeg backend (supports AV1, HEVC, etc.)
os.environ["QT_MEDIA_BACKEND"] = "ffmpeg"
os.environ.setdefault("QT_FFMPEG_DECODING_HW_DEVICE_TYPES", "")

from pathlib import Path

from PySide6.QtCore import QProcess, Qt, QTimer
from PySide6.QtGui import QFontDatabase, QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from immersion_app.core.data_backup import apply_pending_restore
from immersion_app.core.detach import detach_if_requested, ensure_output_streams
from immersion_app.core.logging_config import setup_logging
from immersion_app.core.paths import DATA_ROOT, ensure_runtime_dirs, migrate_legacy_appname_data, migrate_legacy_data
from immersion_app.gui.controllers.startup import open_again, open_start_mode
from immersion_app.gui.controllers.workspace_controller import DOCUMENT_SUFFIXES
from immersion_app.gui.main_window import UnifiedSentenceMinerWindow
from immersion_app.gui.single_instance import SingleInstance


MODE_ALIASES = {"screen": "screen", "lookup": "lookup", "read": "read", "book": "read",
                "video": "video", "watch": "video"}

HELP_EXAMPLES = """\
commands:
  immerse                   open the launcher
  immerse screen            Screen Miner: the floating window for text in other apps
  immerse read [FILE]       reading (PDF or EPUB); alias: book
  immerse video [FILE]      video (MP4, MKV, AVI, MOV, WEBM); alias: watch
  immerse lookup            Lookup: search words from something you read elsewhere
  immerse FILE              open a document or video in the mode that suits it
  immerse help              show this help (also -h, --help)

Add --terminal to keep the app attached to the terminal and see its log there.

Without FILE, read and video resume your latest one, or ask you to pick.

examples:
  immerse screen
  immerse read ~/Books/libro.epub
  immerse watch
"""


def parse_args(argv: list[str]) -> tuple[str | None, str | None]:
    """``(mode, file)`` from the command line; both ``None`` opens the launcher."""
    parser = argparse.ArgumentParser(
        prog="immerse",
        usage="immerse [MODE] [FILE] [--terminal]",
        description="Language Immersion Tools: immerse in text and video, and mine words into Anki.",
        epilog=HELP_EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("mode", nargs="?", metavar="MODE", help="what to open (see below)")
    parser.add_argument("file", nargs="?", metavar="FILE", help="document or video for read or video mode")
    parser.add_argument("--terminal", action="store_true",
                        help="stay attached to the terminal and show the log there")
    args = parser.parse_args(argv)
    if args.mode and args.mode.lower() == "help" and not args.file:
        parser.print_help()
        parser.exit()
    mode, path = MODE_ALIASES.get((args.mode or "").lower()), args.file
    if args.mode and mode is None:
        if path or not Path(args.mode).is_file():
            parser.error(f"unknown mode or file: {args.mode}")
        path = args.mode  # a bare file opens in the mode that suits it
        mode = "read" if Path(path).suffix.lower() in DOCUMENT_SUFFIXES else "video"
    if path is None:
        return mode, None
    if mode not in ("read", "video"):
        parser.error(f"{mode} mode doesn't take a file")
    if not Path(path).is_file():
        parser.error(f"no such file: {path}")
    if (Path(path).suffix.lower() in DOCUMENT_SUFFIXES) != (mode == "read"):
        parser.error(f"{mode} mode can't open {Path(path).name}")
    return mode, str(Path(path).resolve())


def main(argv: list[str] | None = None):
    ensure_output_streams()
    argv = sys.argv[1:] if argv is None else argv
    mode, path = parse_args(argv)
    if detach_if_requested(argv):
        return 0
    app = QApplication(sys.argv)
    app.setApplicationName("Language Immersion Tools")
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "gui" / "assets" / "app-icon.png")))

    instance = SingleInstance(DATA_ROOT)
    if not instance.acquire():
        if instance.hand_over(mode, path):
            return 0
        QMessageBox.warning(None, "Already open", "Language Immersion Tools is already open but isn't responding. "
                                                  "Close it, then try again.")
        return 1

    # Move pre-1.0 ``<repo>/data`` into the per-user data folder (once).
    migrated = migrate_legacy_data()
    # Carry over the data folder used before the rename from LinguaLoop (once).
    migrated = migrate_legacy_appname_data() or migrated
    ensure_runtime_dirs()
    apply_pending_restore()

    # Setup logging system with dual output (file + terminal)
    setup_logging()

    # Load Inter font family
    font_dir = Path(__file__).parent / "gui" / "fonts"
    font_files = [
        "Inter-Regular.ttf",
        "Inter-Medium.ttf",
        "Inter-SemiBold.ttf",
        "Inter-Bold.ttf"
    ]
    for font_file in font_files:
        font_path = font_dir / font_file
        if font_path.exists():
            QFontDatabase.addApplicationFont(str(font_path))

    if migrated:
        import logging
        logging.getLogger(__name__).info("Legacy ./data folder copied to the per-user data folder")

    window = UnifiedSentenceMinerWindow()
    if mode == "screen":
        # Only the floating window shows; the main one appears maximized on leaving the mode.
        window.setWindowState(Qt.WindowState.WindowMaximized)
    else:
        window.showMaximized()
    if mode:
        QTimer.singleShot(0, lambda: open_start_mode(window, mode, path))  # after deferred startup

    instance.open_requested.connect(lambda new_mode, new_path: open_again(window, new_mode, new_path))
    instance.start_answering()
    code = app.exec()
    instance.release()
    if getattr(window, "restart_requested", False):
        start_again()
    return code


def start_again() -> None:
    arguments = [] if getattr(sys, "frozen", False) else ["-m", "immersion_app.app"]
    environment_path = str(Path(__file__).resolve().parents[1])
    if not getattr(sys, "frozen", False):
        # However this one was started, the new one must find the package.
        os.environ["PYTHONPATH"] = os.pathsep.join(filter(None, [environment_path, os.environ.get("PYTHONPATH")]))
    QProcess.startDetached(sys.executable, arguments)


if __name__ == "__main__":
    raise SystemExit(main())
