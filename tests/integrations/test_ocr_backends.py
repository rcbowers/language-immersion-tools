"""OCR parsing, plus real Tesseract runs on rendered subtitles when it is installed."""

import io
import os
import shutil
import subprocess

import pytest

from immersion_app.integrations.ocr_backends import OcrError, TesseractOcr, parse_tsv

_HEADER = "level\tpage\tblock\tpar\tline\tword\tleft\ttop\twidth\theight\tconf\ttext"


def _row(line, confidence, text):
    return f"5\t1\t1\t1\t{line}\t1\t0\t0\t1\t1\t{confidence}\t{text}"


def test_parse_keeps_line_breaks_and_drops_noise():
    tsv = "\n".join([_HEADER, _row(1, 96, "¿Qué"), _row(1, 90, "pasa?"), _row(1, 12, "~#"), _row(2, 80, "Nada.")])
    text, confidence = parse_tsv(tsv)
    assert text == "¿Qué pasa?\nNada."
    assert 80 < confidence < 96


def test_parse_removes_spaces_between_japanese_characters():
    tsv = "\n".join([_HEADER, _row(1, 95, "昨日"), _row(1, 95, "は"), _row(1, 95, "映画"), _row(1, 95, "。")])
    assert parse_tsv(tsv)[0] == "昨日は映画。"


def test_missing_binary_and_language_are_explained(monkeypatch):
    monkeypatch.delenv("TESSERACT_CMD", raising=False)
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    with pytest.raises(OcrError, match="apt install tesseract-ocr"):
        TesseractOcr()._binary()
    with pytest.raises(OcrError, match="No OCR language"):
        TesseractOcr().recognize(b"", "xx")
    pytest.importorskip("PIL")
    failed = subprocess.CompletedProcess([], 1, b"", b"Failed loading language 'jpn'")
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: failed)
    from PIL import Image

    with pytest.raises(OcrError, match="tesseract-ocr-jpn"):
        TesseractOcr("tesseract")._run(Image.new("L", (10, 10)), "jpn")


def _subtitle(text, size, color, background, font_path):
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.truetype(font_path, size)
    image = Image.new("RGB", (size * 16, size * 3), background)
    ImageDraw.Draw(image).text(
        (image.width // 2, size), text, font=font, fill=color, anchor="ma", stroke_width=3, stroke_fill=(0, 0, 0)
    )
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


_FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"


@pytest.mark.skipif(
    not (os.environ.get("TESSERACT_CMD") or shutil.which("tesseract")) or not os.path.exists(_FONT),
    reason="needs tesseract and Noto CJK",
)
@pytest.mark.parametrize("size", [32, 110])  # small window and 4K full screen
@pytest.mark.parametrize("color, background", [((255, 255, 255), (30, 30, 40)), ((255, 230, 60), (90, 120, 80)),
                                               ((255, 255, 255), (200, 205, 210))])
@pytest.mark.parametrize("language, text", [("es", "¿Dónde está el niño?"), ("ja", "昨日は映画を見ました。")])
def test_real_subtitles(language, text, color, background, size):
    pytest.importorskip("PIL")
    assert TesseractOcr().recognize(_subtitle(text, size, color, background, _FONT), language) == text
