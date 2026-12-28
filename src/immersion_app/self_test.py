"""Check a packaged app: ``LanguageImmersionTools --self-test REPORT``.

Loads the parts PyInstaller can leave out without anything failing at build time. The
release workflow runs it on the installed app. Nothing here needs the internet or Anki.
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path


def _samples() -> None:
    import pymupdf

    from immersion_app.core import samples

    for language in ("es", "ja"):
        with pymupdf.open(samples.sample_path(language)) as document:
            assert document.page_count and document[0].get_text().strip()


def _word_splitters() -> None:
    from immersion_app.core.tokenizer import tokenize

    for language, text in (("ja", "昨日は映画を見ました"), ("zh", "我昨天看了电影")):
        count = len(tokenize(text, language))
        assert 1 < count < len(text), f"{language}: {count} words"  # one per character is the fallback


def _word_counting() -> None:
    """The word lists, and that the app can start itself to count a book."""
    import subprocess

    from immersion_app.core import samples
    from immersion_app.core.word_count_job import CountRequest, command, load_result

    request = CountRequest("es", str(samples.sample_path("es")))
    code = subprocess.run(command(request), timeout=120).returncode
    result = load_result(request)
    assert code == 0 and result and len(result.words) > 100, f"exit code {code}"


def _text_recognition() -> None:
    from PySide6.QtCore import QBuffer, Qt
    from PySide6.QtGui import QColor, QFont, QImage, QPainter

    from immersion_app.integrations.ocr_backends import NeuralOcr

    image = QImage(520, 90, QImage.Format.Format_RGB32)
    image.fill(QColor("black"))
    painter = QPainter(image)
    painter.setPen(QColor("white"))
    font = QFont("Inter")
    font.setPixelSize(40)
    painter.setFont(font)
    painter.drawText(image.rect(), Qt.AlignmentFlag.AlignCenter, "La casa grande")
    painter.end()
    buffer = QBuffer()
    buffer.open(QBuffer.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    text = NeuralOcr().recognize(bytes(buffer.data()), "es")
    assert "casa" in text, f"read {text!r}"


def _icons() -> None:
    from PySide6.QtGui import QPixmap

    from immersion_app.gui.widgets.line_icons import line_icon

    assert not QPixmap(str(Path(__file__).parent / "gui" / "assets" / "app-icon.png")).isNull(), "app icon"
    for name in ("tick-light", "tick-dark", "arrow-light", "arrow-dark"):
        assert not QPixmap(str(Path(__file__).parent / "gui" / "assets" / "controls" / f"{name}.png")).isNull(), name

    picture = line_icon("book", "#000000", 32, 1.0).toImage()
    assert any(picture.pixelColor(x, y).alpha() for x in range(picture.width()) for y in range(picture.height()))


def _translation() -> None:
    import ctranslate2  # noqa: F401
    import googletrans  # noqa: F401
    import sentencepiece  # noqa: F401


def _video() -> None:
    from PySide6.QtMultimedia import QMediaPlayer

    assert QMediaPlayer().isAvailable()


def _hotkey() -> None:
    if sys.platform != "win32":
        return
    from immersion_app.gui.controllers.global_hotkey import GlobalHotkey

    hotkey = GlobalHotkey()
    problem = hotkey.start("Ctrl+Alt+Shift+F11")
    hotkey.stop()
    assert not problem, problem


CHECKS = (_samples, _word_splitters, _word_counting, _text_recognition, _icons, _translation, _video, _hotkey)


def run(report: str) -> int:
    """Writes one line per check; a windowed app has no console to print to."""
    from PySide6.QtGui import QFontDatabase
    from PySide6.QtWidgets import QApplication

    from immersion_app.core.paths import ensure_runtime_dirs

    app = QApplication.instance() or QApplication([])  # noqa: F841 (must stay alive)
    ensure_runtime_dirs()
    for font in (Path(__file__).parent / "gui" / "fonts").glob("Inter-*.ttf"):
        QFontDatabase.addApplicationFont(str(font))
    lines, failed = [], False
    for check in CHECKS:
        name = check.__name__.strip("_").replace("_", " ")
        try:
            check()
            lines.append(f"ok      {name}")
        except Exception:
            failed = True
            lines.append(f"FAILED  {name}\n{traceback.format_exc()}")
    Path(report).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return int(failed)
