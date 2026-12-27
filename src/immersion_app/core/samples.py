"""A short public-domain story in each language, to try the app without finding a book first."""

from __future__ import annotations

import html
import re
import zipfile
from pathlib import Path

from .paths import DATA_ROOT

SAMPLE_DIR = DATA_ROOT / "samples"
_TEXTS = Path(__file__).resolve().parent.parent / "samples"
_LANGUAGE_TAGS = {"zh": "zh-Hans"}


def _text(language: str) -> str:
    return (_TEXTS / f"{language}.html").read_text(encoding="utf-8")


def sample_title(language: str) -> str:
    return html.unescape(re.search(r"<h1>(.*?)</h1>", _text(language)).group(1))


def sample_path(language: str) -> Path:
    """The story as an EPUB in the data folder, written when it isn't there yet."""
    title = sample_title(language)
    path = SAMPLE_DIR / f"{title.replace(':', ' –')}.epub"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".tmp")
        _write_epub(partial, title, _text(language), _LANGUAGE_TAGS.get(language, language))
        partial.replace(path)
    return path


def _write_epub(path: Path, title: str, body: str, language: str) -> None:
    title = html.escape(title)
    page = ('<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml" '
            'xmlns:epub="http://www.idpf.org/2007/ops">' f"<head><title>{title}</title></head><body>")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as book:
        book.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        book.writestr("META-INF/container.xml", (
            '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="content.opf" media-type="application/oebps-package+xml"/>'
            "</rootfiles></container>"))
        book.writestr("content.opf", (
            '<?xml version="1.0" encoding="utf-8"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" '
            'unique-identifier="id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
            f'<dc:identifier id="id">immersion-sample-{language}</dc:identifier><dc:title>{title}</dc:title>'
            f"<dc:language>{language}</dc:language></metadata><manifest>"
            '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
            '<item id="story" href="story.xhtml" media-type="application/xhtml+xml"/></manifest>'
            '<spine><itemref idref="story"/></spine></package>'))
        book.writestr("nav.xhtml", (
            f'{page}<nav epub:type="toc"><ol><li><a href="story.xhtml">{title}</a></li></ol></nav></body></html>'))
        book.writestr("story.xhtml", f"{page}{body}</body></html>")
