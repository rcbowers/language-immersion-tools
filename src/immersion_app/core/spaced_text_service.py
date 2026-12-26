"""Make a copy of a PDF or EPUB with one sentence per block, for reading dense text.

The copy is always an EPUB. EPUB sources keep everything except their paragraphs;
PDF sources are rebuilt from their text and pictures (``pdf_text_extractor``).
"""

from __future__ import annotations

import html
import json
import os
import re
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable
from uuid import uuid4

from PySide6.QtCore import QObject, QRunnable, Signal

from immersion_app.core.pdf_text_extractor import HEADING, PICTURE, Element, extract_elements
from immersion_app.core.sentence_splitter import split_sentences, split_steps
from immersion_app.core.signals import safe_emit
from immersion_app.core.spaced_text_index import MARKER_PATH, is_spaced_copy

# Spacing of the copy, in units of the text size.
SENTENCE_GAP = 2.2
STEP_INDENT = 2.0
STEP_GAP = 0.35
LINE_HEIGHT = 1.45
# A sentence longer than this could be taller than a page, so it may be cut by a page break.
MAX_WHOLE_SENTENCE_CHARS = 1500
PARAGRAPH_MARK = "· · ·"
# A new chapter file (which starts on a new page) needs at least this much text before it.
MIN_CHAPTER_CHARS = 1500

STYLE = f"""
.spaced-sentence {{ margin: 0 0 {SENTENCE_GAP}em 0; padding: 0; border: 0; page-break-inside: avoid; }}
.spaced-sentence td {{ margin: 0; padding: 0; border: 0; text-align: left; }}
.spaced-sentence p {{ margin: 0; padding: 0; text-indent: 0; text-align: left; line-height: {LINE_HEIGHT}; }}
.spaced-sentence p.spaced-step {{ margin: {STEP_GAP}em 0 0 {STEP_INDENT}em; }}
p.spaced-mark {{ margin: 0 0 {SENTENCE_GAP}em 0; text-align: center; text-indent: 0; }}
.spaced-one {{ margin-bottom: {SENTENCE_GAP}em; line-height: {LINE_HEIGHT}; }}
"""

Progress = Callable[[int, int], None]


class SpacedTextError(Exception):
    """A problem to show to the user as is."""


class SpacedTextCancelled(Exception):
    pass


def default_target(source: str | Path) -> Path:
    source = Path(source)
    return source.with_name(f"{source.stem} (spaced).epub")


def create_spaced_copy(source: str | Path, target: str | Path, progress: Progress = lambda done, total: None,
                       is_cancelled: Callable[[], bool] = lambda: False) -> Path:
    """Write the spaced copy to ``target``. Nothing is left behind on failure or cancellation."""
    source, target = Path(source), Path(target)
    if target.exists() and source.exists() and os.path.samefile(source, target):
        raise SpacedTextError("Choose a different name, so the original isn't overwritten.")
    is_epub = source.suffix.lower() == ".epub"
    if is_epub and is_spaced_copy(source):
        raise SpacedTextError("This document already has its sentences spaced out.")

    def step(done: int, total: int):
        if is_cancelled():
            raise SpacedTextCancelled
        progress(done, total)

    partial = target.with_name(f".{target.name}.{uuid4().hex[:8]}.part")
    sentences: list[str] = []
    try:
        with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as output:
            if is_epub:
                _space_epub(source, output, sentences, step)
            else:
                _space_pdf(source, output, sentences, step)
            output.writestr(MARKER_PATH, json.dumps({"version": 1, "sentences": sentences}, ensure_ascii=False))
        if is_cancelled():
            raise SpacedTextCancelled
        os.replace(partial, target)
    finally:
        partial.unlink(missing_ok=True)
    return target


# ------------------------------------------------------------------ paragraphs


def _clean(text: str) -> str:
    return " ".join(text.replace("\u00ad", "").split())


def _sentence_html(sentence: str) -> str:
    first, *others = split_steps(sentence)
    lines = f"<p>{html.escape(first, quote=False)}</p>"
    lines += "".join(f'<p class="spaced-step">{html.escape(step, quote=False)}</p>' for step in others)
    if len(sentence) > MAX_WHOLE_SENTENCE_CHARS:
        return f'<div class="spaced-sentence">{lines}</div>'
    # MuPDF ignores page-break-inside but never cuts a table cell, so this keeps a sentence on one page.
    return f'<table class="spaced-sentence"><tr><td>{lines}</td></tr></table>'


def _mark_html() -> str:
    return f'<p class="spaced-mark">{PARAGRAPH_MARK}</p>'


# ------------------------------------------------------------------ EPUB

_BLOCK_TAGS = (
    "p|div|h[1-6]|ul|ol|li|dl|dt|dd|table|tbody|thead|tr|td|th|blockquote|section|article|aside|header|footer|nav|"
    "figure|figcaption|pre|hr|body|style|script|img|image|svg|math|video|audio|object"
)
# The innermost <p> or <div>: one with no other block or picture inside. Anything else is left alone.
_PARAGRAPH = re.compile(
    rf"<(?P<tag>p|div)\b(?P<attributes>[^>]*)(?<!/)>(?P<inner>(?:[^<]|<(?!/?(?:{_BLOCK_TAGS})\b))*)</(?P=tag)\s*>",
    re.IGNORECASE,
)
_ID = re.compile(r"""\b(?:id|name)\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
_CLASS = re.compile(r"""\bclass\s*=\s*(["'])""", re.IGNORECASE)
_FONT_SUFFIXES = (".otf", ".ttf", ".woff", ".woff2")


class _InlineText(HTMLParser):
    """Plain text of a paragraph, one entry per ``<br>``-separated line, and the ids inside it."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines = [""]
        self.ids: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "br":
            self.lines.append("")
        self.ids.extend(value for name, value in attrs if name == "id" and value)

    def handle_data(self, data):
        self.lines[-1] += data


def _space_markup(markup: str, sentences: list[str]) -> str:
    """Rewrite the paragraphs of one XHTML file; all other markup is returned byte for byte."""
    pieces: list[str] = []
    position = 0
    previous_end = None
    previous_count = 0
    for match in _PARAGRAPH.finditer(markup):
        parser = _InlineText()
        parser.feed(match["inner"])
        parser.close()
        lines = [cleaned for line in parser.lines if (cleaned := _clean(line))]
        if not lines:
            continue  # an empty anchor or a spacer
        found = [sentence for line in lines for sentence in split_sentences(line, prose=True)]
        sentences.extend(found)
        pieces.append(markup[position:match.start()])
        adjacent = previous_end is not None and not markup[previous_end:match.start()].strip()
        # Dialogue and lists of one-liners would drown in marks.
        if adjacent and max(len(found), previous_count) > 1:
            pieces.append(_mark_html())
        if len(found) == 1 and len(split_steps(found[0])) == 1:
            pieces.append(_with_class(match.group(), match["tag"]))  # keeps titles centred, italics, links
        else:
            ids = _ID.findall(match["attributes"]) + parser.ids
            anchors = "".join(f'<a id="{html.escape(value)}"></a>' for value in dict.fromkeys(ids))
            body = "".join(_sentence_html(sentence) for sentence in found)
            pieces.append(body.replace("<p>", f"<p>{anchors}", 1))
        position = previous_end = match.end()
        previous_count = len(found)
    pieces.append(markup[position:])
    return "".join(pieces)


def _with_class(element: str, tag: str) -> str:
    opening, rest = element[:element.index(">")], element[element.index(">"):]
    if _CLASS.search(opening):
        return _CLASS.sub(r"class=\1spaced-one ", opening, count=1) + rest
    return opening[:len(tag) + 1] + ' class="spaced-one"' + opening[len(tag) + 1:] + rest


def _is_protected(archive: zipfile.ZipFile) -> bool:
    """True for DRM. Scrambled fonts are listed in the same file but don't affect the text."""
    if "META-INF/encryption.xml" not in archive.namelist():
        return False
    listing = archive.read("META-INF/encryption.xml").decode("utf-8", "replace")
    targets = re.findall(r"""CipherReference\b[^>]*\bURI\s*=\s*["']([^"']+)""", listing)
    return any(not target.lower().endswith(_FONT_SUFFIXES) for target in targets)


def _space_epub(source: Path, output: zipfile.ZipFile, sentences: list[str], step: Progress):
    try:
        archive = zipfile.ZipFile(source)
    except zipfile.BadZipFile as exc:
        raise SpacedTextError("This file isn't a valid EPUB.") from exc
    with archive:
        if _is_protected(archive):
            raise SpacedTextError("This book is copy-protected (DRM), so its text can't be read.")
        entries = [info for info in archive.infolist() if not info.is_dir()]
        entries.sort(key=lambda info: info.filename != "mimetype")  # the format needs it first
        for index, info in enumerate(entries):
            step(index, len(entries))
            data = archive.read(info)
            if info.filename.lower().endswith((".xhtml", ".html", ".htm")):
                data = _space_chapter(data, sentences)
            stored = zipfile.ZIP_STORED if info.filename == "mimetype" else zipfile.ZIP_DEFLATED
            output.writestr(info.filename, data, compress_type=stored)
    if not sentences:
        raise SpacedTextError("No text was found in this book.")


def _space_chapter(data: bytes, sentences: list[str]) -> bytes:
    encoding = "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8"
    declared = re.match(rb"""\s*<\?xml[^>]*encoding=["']([\w-]+)""", data)
    if declared:
        encoding = declared[1].decode("ascii")
    try:
        markup = data.decode(encoding)
    except (UnicodeDecodeError, LookupError):
        return data
    if re.search(r"""epub:type\s*=\s*["']toc["']""", markup):
        return data
    spaced = _space_markup(markup, sentences)
    spaced = re.sub(r"</head\s*>", lambda m: f'<style type="text/css">{STYLE}</style>{m.group()}', spaced,
                    count=1, flags=re.IGNORECASE)
    return spaced.encode(encoding, "xmlcharrefreplace")


# ------------------------------------------------------------------ PDF

_PICTURE_TYPES = {"png": "image/png", "jpeg": "image/jpeg", "jpg": "image/jpeg", "gif": "image/gif"}


def _space_pdf(source: Path, output: zipfile.ZipFile, sentences: list[str], step: Progress):
    book = _BookWriter(source.stem, output, sentences)
    for element in extract_elements(source, step):
        book.add(element)
    if not sentences:
        raise SpacedTextError(
            "No text was found in this PDF. It may be a scan: pictures of pages, without text that can be selected.")
    book.finish()


class _BookWriter:
    """Writes extracted PDF elements as a small EPUB with a contents list."""

    def __init__(self, title: str, output: zipfile.ZipFile, sentences: list[str]):
        self.title = title
        self.output = output
        self.sentences = sentences
        self.manifest: list[tuple[str, str]] = []  # file name, media type
        self.contents: list[tuple[str, str]] = []  # title, link
        self.body: list[str] = []
        self.chars = 0
        self.chapter = 0
        self.previous = 0  # sentences in the paragraph just before, 0 after anything else
        output.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)

    @property
    def _file(self) -> str:
        return f"chapter{self.chapter:04}.xhtml"

    def add(self, element: Element):
        if element.kind == PICTURE:
            self._add_picture(element)
            return
        text = _clean(element.text)
        titles = element.contents or ([text] if element.kind == HEADING and not element.has_contents_list else [])
        anchor = ""
        if titles:
            if self.chars >= MIN_CHAPTER_CHARS:
                self._write_chapter()
            anchor = f'<a id="part{len(self.contents)}"></a>'
            link = f"{self._file}#part{len(self.contents)}"
            self.contents += [(title, link) for title in titles]
        if element.kind == HEADING:
            self.body.append(f"<h2>{anchor}{html.escape(text, quote=False)}</h2>")
            self.sentences.append(text)
            self.previous = 0
            return
        found = split_sentences(text, prose=True)
        self.sentences.extend(found)
        if self.previous and max(self.previous, len(found)) > 1:
            self.body.append(_mark_html())
        self.body.append("".join(map(_sentence_html, found)).replace("<p>", f"<p>{anchor}", 1))
        self.previous = len(found)
        self.chars += len(text)

    def _add_picture(self, element: Element):
        name = f"picture{len(self.manifest):05}.{element.extension}"
        self.output.writestr(f"OEBPS/{name}", element.data, compress_type=zipfile.ZIP_STORED)
        self.manifest.append((name, _PICTURE_TYPES[element.extension]))
        self.body.append(f'<div class="picture"><img src="{name}" alt=""/></div>')
        self.previous = 0

    def _write_chapter(self):
        self.output.writestr(f"OEBPS/{self._file}", _page(
            self.title, "".join(self.body),
            STYLE + "h2 { text-align: center; margin: 1em 0 1.5em 0; }\n"
                    "div.picture { text-align: center; margin: 1em 0 2em 0; }\ndiv.picture img { max-width: 100%; }"))
        self.manifest.append((self._file, "application/xhtml+xml"))
        self.chapter += 1
        self.body = []
        self.chars = 0

    def finish(self):
        self._write_chapter()
        title = html.escape(self.title)
        links = "".join(f'<li><a href="{link}">{html.escape(name)}</a></li>' for name, link in
                        self.contents or [(self.title, "chapter0000.xhtml")])
        self.output.writestr("OEBPS/nav.xhtml", _page(self.title, f'<nav epub:type="toc"><ol>{links}</ol></nav>'))
        items = "".join(f'<item id="i{index}" href="{name}" media-type="{kind}"/>'
                        for index, (name, kind) in enumerate(self.manifest))
        spine = "".join(f'<itemref idref="i{index}"/>' for index, (_, kind) in enumerate(self.manifest)
                        if kind == "application/xhtml+xml")
        self.output.writestr("OEBPS/content.opf", (
            '<?xml version="1.0" encoding="utf-8"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" '
            'unique-identifier="id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
            f'<dc:identifier id="id">urn:uuid:{uuid4()}</dc:identifier><dc:title>{title}</dc:title>'
            '<dc:language>und</dc:language></metadata><manifest>'
            '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
            f'{items}</manifest><spine>{spine}</spine></package>'))
        self.output.writestr("META-INF/container.xml", (
            '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
            "</rootfiles></container>"))


def _page(title: str, body: str, style: str = "") -> str:
    return ('<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml" '
            f'xmlns:epub="http://www.idpf.org/2007/ops"><head><title>{html.escape(title)}</title>'
            f'<style type="text/css">{style}</style></head><body>{body}</body></html>')


# ------------------------------------------------------------------ worker


class _SpacedTextSignals(QObject):
    progress = Signal(int, int)  # done, total
    finished = Signal(str)  # path of the copy
    failed = Signal(str)
    cancelled = Signal()


class SpacedTextTask(QRunnable):
    """Runs ``create_spaced_copy`` on a worker thread."""

    def __init__(self, source: str, target: str):
        super().__init__()
        self.source = source
        self.target = target
        self.signals = _SpacedTextSignals()
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        try:
            path = create_spaced_copy(
                self.source, self.target,
                lambda done, total: safe_emit(self.signals.progress, done, total),
                lambda: self._cancelled,
            )
        except SpacedTextCancelled:
            safe_emit(self.signals.cancelled)
        except Exception as exc:
            safe_emit(self.signals.failed, str(exc) or type(exc).__name__)
        else:
            safe_emit(self.signals.finished, str(path))
