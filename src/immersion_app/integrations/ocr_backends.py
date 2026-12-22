"""OCR for on-screen subtitles using the Tesseract program.

Subtitles are bright text over arbitrary video, so each image is read a few ways
(only the near-white pixels, only the bright pixels, plain grayscale) and the most
confident reading wins. Blocking; call off the UI thread.
"""

from __future__ import annotations

import io
import logging
import os
import re
import shutil
import subprocess

logger = logging.getLogger(__name__)

TESSERACT_LANGUAGES = {"es": "spa", "ja": "jpn", "fr": "fra", "it": "ita", "zh": "chi_sim", "en": "eng"}

# Pixels whose red AND green exceed the threshold count as text: 225 isolates white
# subtitles even on light backgrounds, 190 also catches yellow and dimmer text.
_BRIGHT_THRESHOLDS = (225, 190)
_GOOD_CONFIDENCE = 70.0
_MIN_WORD_CONFIDENCE = 40.0
_BORDER = 20
_TIMEOUT_SECONDS = 20

# Scripts written without spaces (kana, CJK ideographs, CJK and full-width punctuation).
_CJK = "\u3000-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef"
_CJK_GAP = re.compile(f"(?<=[{_CJK}]) +(?=[{_CJK}])")


class OcrError(RuntimeError):
    """OCR could not run; the message says what to install or what failed."""


def parse_tsv(tsv: str) -> tuple[str, float]:
    """Tesseract TSV output as ``(text, confidence)``, keeping the on-screen line breaks.

    Low-confidence words (background noise) are dropped. Confidence is weighted by
    word length, so a few stray marks don't outvote a sentence.
    """
    lines: dict[tuple[str, str, str], list[str]] = {}
    weighted = 0.0
    characters = 0
    for row in tsv.splitlines()[1:]:
        cells = row.split("\t")
        if len(cells) < 12 or not cells[11].strip():
            continue
        confidence = float(cells[10])
        if confidence < _MIN_WORD_CONFIDENCE:
            continue
        word = cells[11].strip()
        lines.setdefault((cells[2], cells[3], cells[4]), []).append(word)
        weighted += confidence * len(word)
        characters += len(word)
    text = "\n".join(_CJK_GAP.sub("", " ".join(words)) for words in lines.values())
    return text, (weighted / characters if characters else 0.0)


def _variants(png: bytes):
    """Black-on-white versions of the capture to try, best bets first."""
    try:
        from PIL import Image, ImageChops, ImageOps
    except ImportError as exc:
        raise OcrError("OCR requires Pillow. Install requirements-screen.txt, or paste text instead.") from exc

    image = Image.open(io.BytesIO(png)).convert("RGB")
    # Tesseract wants large glyphs; small captures are upscaled.
    scale = 3 if image.height < 60 else 2 if image.height < 200 else 1
    if scale > 1:
        image = image.resize((image.width * scale, image.height * scale), Image.Resampling.LANCZOS)
    red, green, _blue = image.split()
    brightness = ImageChops.darker(red, green)
    for threshold in _BRIGHT_THRESHOLDS:
        mask = brightness.point(lambda value, limit=threshold: 0 if value > limit else 255)
        yield ImageOps.expand(mask, _BORDER, fill=255)
    gray = image.convert("L")
    # Make sure the background is the light side.
    if sum(index * count for index, count in enumerate(gray.histogram())) / (gray.width * gray.height) < 128:
        gray = ImageOps.invert(gray)
    yield ImageOps.expand(gray, _BORDER, fill=255)


class TesseractOcr:
    """Runs ``tesseract`` (override the binary with ``TESSERACT_CMD``)."""

    def __init__(self, command: str | None = None):
        self._command = command

    def _binary(self) -> str:
        command = self._command or os.environ.get("TESSERACT_CMD") or shutil.which("tesseract")
        if not command:
            raise OcrError("Tesseract is not installed. Run: sudo apt install tesseract-ocr")
        return command

    def _run(self, image, language: str) -> str:
        buffer = io.BytesIO()
        image.save(buffer, "PNG")
        try:
            done = subprocess.run(
                [self._binary(), "stdin", "stdout", "-l", language, "--psm", "6", "tsv"],
                input=buffer.getvalue(),
                capture_output=True,
                timeout=_TIMEOUT_SECONDS,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise OcrError(f"Tesseract failed: {exc}") from exc
        if done.returncode != 0:
            error = done.stderr.decode("utf-8", "replace").strip()
            if "Failed loading language" in error or "couldn't load any languages" in error:
                raise OcrError(
                    f"Tesseract has no '{language}' language data. "
                    f"Run: sudo apt install tesseract-ocr-{language.replace('_', '-')}"
                )
            raise OcrError(f"Tesseract failed: {error[-300:]}")
        return done.stdout.decode("utf-8", "replace")

    def recognize(self, png: bytes, language_code: str) -> str:
        """Text in the PNG image, for an app language code such as ``es`` or ``ja``."""
        language = TESSERACT_LANGUAGES.get(language_code)
        if language is None:
            raise OcrError(f"No OCR language configured for '{language_code}'")
        variants = _variants(png)
        bright = [parse_tsv(self._run(next(variants), language)) for _ in _BRIGHT_THRESHOLDS]
        best = max(bright, key=lambda reading: (reading[1], len(reading[0])))
        if best[1] < _GOOD_CONFIDENCE:  # dark or coloured subtitles: try without thresholding
            gray = parse_tsv(self._run(next(variants), language))
            best = max(best, gray, key=lambda reading: (reading[1], len(reading[0])))
        logger.info("OCR (%s) confidence %.0f, %d characters", language, best[1], len(best[0]))
        return best[0]
