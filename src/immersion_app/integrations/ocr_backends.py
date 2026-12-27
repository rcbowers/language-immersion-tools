"""OCR for on-screen subtitles and game text. Blocking; call off the UI thread.

``NeuralOcr`` (RapidOCR running the PaddleOCR models) is the engine of choice: it
reads pixel fonts, which Tesseract mostly can't. ``TesseractOcr`` is the fallback
when RapidOCR or its models are unavailable.

Subtitles are bright text over arbitrary video and game text is dark text in a box,
so both engines read the image more than one way and keep the most confident reading.
"""

from __future__ import annotations

import io
import logging
import os
import re
import shutil
import subprocess
import sys
import threading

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
            if not sys.platform.startswith("linux"):
                raise OcrError("The text couldn't be read. Paste or type it instead.")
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


# Recognition model per language: (LangRec, OCRVersion, ModelType) value names.
# ``None`` is RapidOCR's default multilingual model, which covers Chinese and Japanese.
_LATIN_MODEL = ("LATIN", "PPOCRV5", "MOBILE")
_NEURAL_MODELS = {"es": _LATIN_MODEL, "fr": _LATIN_MODEL, "it": _LATIN_MODEL, "en": _LATIN_MODEL,
                  "ja": None, "zh": None}
_MIN_LINE_SCORE = 0.5
_LINE_HEIGHT = 48  # what the recognition models are trained on
_MIN_INK_CONTRAST = 40
_DETECT_SIDE = 960
# The Latin model also knows Greek, and pixel "k", "a" and "o" can look Greek.
_GREEK_LOOKALIKES = str.maketrans("καο", "kao")
_INVERTED_EXCLAMATION = re.compile(r"(?<!\w)i(?=[A-ZÁÉÍÓÚÑ¿])")


def merge_rows(boxes) -> list[tuple[int, int, int, int]]:
    """Join word boxes ``(left, top, right, bottom)`` on the same row, top row first.

    The detector often returns one box per word on widely spaced pixel fonts.
    """
    rows: list[list[int]] = []
    for left, top, right, bottom in sorted(boxes, key=lambda box: box[1] + box[3]):
        row = rows[-1] if rows else None
        if row and min(bottom, row[3]) - max(top, row[1]) > 0.5 * min(bottom - top, row[3] - row[1]):
            row[:] = min(row[0], left), min(row[1], top), max(row[2], right), max(row[3], bottom)
        else:
            rows.append([left, top, right, bottom])
    return [tuple(row) for row in rows]


def clean_text(text: str, language_code: str) -> str:
    """Undo the recognition mistakes pixel fonts cause."""
    if language_code in ("ja", "zh"):
        return _CJK_GAP.sub("", text)
    text = text.translate(_GREEK_LOOKALIKES)
    return _INVERTED_EXCLAMATION.sub("¡", text) if language_code == "es" else text


def _black_on_white(crop):
    """The crop as smooth black text on white, dropping drop shadows and the background colour.

    The background is taken to be the typical colour of the crop's edge. ``None`` if
    nothing stands out from it.
    """
    import numpy as np
    from PIL import Image, ImageFilter, ImageOps

    gray = np.asarray(crop.convert("L"), dtype=np.int16)
    edge = np.concatenate([gray[0], gray[-1], gray[:, 0], gray[:, -1]])
    contrast = np.abs(gray - int(np.median(edge))).astype(np.uint8)
    # Otsu's threshold: text on one side, background and faint shadow on the other.
    histogram = np.bincount(contrast.ravel(), minlength=256) / contrast.size
    weight = np.cumsum(histogram)
    mean = np.cumsum(histogram * np.arange(256))
    variance = (mean[-1] * weight - mean) ** 2 / np.maximum(weight * (1 - weight), 1e-12)
    ink = contrast > max(int(np.argmax(variance)), _MIN_INK_CONTRAST)
    rows, columns = np.where(ink.any(axis=1))[0], np.where(ink.any(axis=0))[0]
    if not rows.size:
        return None
    ink = ink[rows[0]:rows[-1] + 1, columns[0]:columns[-1] + 1]
    image = Image.fromarray(np.where(ink, 0, 255).astype(np.uint8))
    width = max(1, round(image.width * _LINE_HEIGHT / image.height))
    image = image.resize((width, _LINE_HEIGHT), Image.Resampling.BICUBIC)
    image = ImageOps.expand(image, _LINE_HEIGHT // 3, fill=255)
    return image.filter(ImageFilter.GaussianBlur(1))  # joins the gaps between blocky pixels


class NeuralOcr:
    """RapidOCR: finds the text rows, then reads each one as is and as black on white."""

    def __init__(self):
        self._engines: dict = {}
        self._lock = threading.Lock()  # captures run on pool threads

    def _engine(self, model):
        if model not in self._engines:
            from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR

            # RapidOCR's default enlarges small images to 736 px before detecting, which
            # takes seconds on a lasso capture and splits pixel text into single words.
            params = {"Global.log_level": "warning", "Det.limit_type": "max", "Det.limit_side_len": _DETECT_SIDE}
            if model:
                language, version, size = model
                params |= {"Rec.lang_type": LangRec[language], "Rec.ocr_version": OCRVersion[version],
                           "Rec.model_type": ModelType[size]}
            self._engines[model] = RapidOCR(params=params)  # downloads the models on first use
        return self._engines[model]

    def load_all(self) -> None:
        """Get the models of every language, so the installer can include them."""
        for model in set(_NEURAL_MODELS.values()):
            self._engine(model)

    @staticmethod
    def _read_line(engine, image) -> tuple[str, float]:
        import numpy as np

        result = engine(np.asarray(image.convert("RGB"))[:, :, ::-1].copy(),
                        use_det=False, use_cls=False, use_rec=True)
        if not result.txts:
            return "", 0.0
        return result.txts[0].strip(), float(result.scores[0])

    def recognize(self, png: bytes, language_code: str) -> str:
        import numpy as np
        from PIL import Image, ImageOps

        with self._lock:
            engine = self._engine(_NEURAL_MODELS[language_code])
            image = Image.open(io.BytesIO(png)).convert("RGB")
            # A margin, so text touching the edge of a tight lasso is still found.
            margin = max(16, image.height // 8)
            image = ImageOps.expand(image, margin, fill=image.getpixel((0, 0)))
            found = engine(np.asarray(image)[:, :, ::-1].copy(), use_det=True, use_cls=False, use_rec=False)
            boxes = [] if found.boxes is None else found.boxes
            rows = merge_rows(
                (int(box[:, 0].min()), int(box[:, 1].min()), int(box[:, 0].max()), int(box[:, 1].max()))
                for box in boxes
            )
            lines, scores = [], []
            for row in rows:
                crop = image.crop(row)
                reading = self._read_line(engine, crop)
                cleaned = _black_on_white(crop)
                if cleaned is not None:
                    reading = max(reading, self._read_line(engine, cleaned), key=lambda item: item[1])
                if reading[0] and reading[1] >= _MIN_LINE_SCORE:
                    lines.append(clean_text(reading[0], language_code))
                    scores.append(reading[1])
        text = "\n".join(lines)
        logger.info("OCR (neural, %s) confidence %.0f, %d characters",
                    language_code, 100 * min(scores, default=0), len(text))
        return text


class ScreenOcr:
    """The neural engine, falling back to Tesseract when it can't run or finds nothing."""

    def __init__(self, neural: NeuralOcr | None = None, tesseract: TesseractOcr | None = None):
        self._neural = neural or NeuralOcr()
        self._tesseract = tesseract or TesseractOcr()

    def recognize(self, png: bytes, language_code: str) -> str:
        if language_code not in _NEURAL_MODELS:
            return self._tesseract.recognize(png, language_code)
        try:
            text = self._neural.recognize(png, language_code)
        except ImportError:
            logger.warning("RapidOCR is not installed (requirements-screen.txt); using Tesseract")
            return self._tesseract.recognize(png, language_code)
        except Exception:  # model download or inference failure
            logger.exception("Neural OCR failed; using Tesseract")
            return self._tesseract.recognize(png, language_code)
        if text:
            return text
        try:
            return self._tesseract.recognize(png, language_code)
        except OcrError as exc:
            logger.info("Tesseract fallback unavailable: %s", exc)
            return ""
