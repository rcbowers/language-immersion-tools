"""Small Japanese and Chinese documents for tests."""

from __future__ import annotations

from pathlib import Path
import zipfile

import pymupdf


def write_epub(path: Path, body: str, language: str = "ja") -> str:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("mimetype", "application/epub+zip")
        archive.writestr("META-INF/container.xml", (
            '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="c.opf" media-type="application/oebps-package+xml"/></rootfiles></container>'))
        archive.writestr("c.opf", (
            '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="i">'
            '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>t</dc:title>'
            f'<dc:identifier id="i">x</dc:identifier><dc:language>{language}</dc:language></metadata>'
            '<manifest><item id="a" href="a.xhtml" media-type="application/xhtml+xml"/></manifest>'
            '<spine><itemref idref="a"/></spine></package>'))
        archive.writestr("a.xhtml", (
            '<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml">'
            f'<head><title>t</title></head><body>{body}</body></html>'))
    return str(path)


def write_pdf(path: Path, lines: list[str], font: str = "japan") -> str:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 80), lines, fontname=font, fontsize=14)
    doc.save(path)
    doc.close()
    return str(path)
