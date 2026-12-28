"""A book or show as sections of text: chapters, groups of pages, or episodes, each read when it is needed."""

from __future__ import annotations

import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

from immersion_app.core.spaced_text_service import is_protected
from immersion_app.media.source_context import html_paragraphs
from immersion_app.media.subtitle_matching import find_best_srt_for_video
from immersion_app.media.subtitle_parser import SRTParser, SUBTITLE_SUFFIXES

PAGES_PER_SECTION = 10
VIDEO_SUFFIXES = (".mp4", ".mkv", ".avi", ".mov", ".webm")
# Language marks at the end of subtitle names: "Episode 1.en.srt", "Episode 1_spa.srt".
LANGUAGE_MARKS = {
    "es": {"es", "spa", "esp", "spanish", "español", "castellano", "lat"}, "en": {"en", "eng", "english"},
    "fr": {"fr", "fre", "fra", "french"}, "it": {"it", "ita", "italian"},
    "ja": {"ja", "jp", "jpn", "japanese"}, "zh": {"zh", "chi", "zho", "chs", "cht", "chinese"},
    "": {"de", "ger", "deu", "german", "pt", "por", "ko", "kor", "ru", "rus", "ar", "ara", "nl", "dut"},
}


class NoTextError(Exception):
    """The source can't be read at all. The message is for the user."""


@dataclass(frozen=True)
class Section:
    name: str  # "Chapter 3", "Pages 11–20" or the episode's file name
    source: Path  # the file it comes from
    read: Callable[[], list[str]]  # its paragraphs


def open_sections(path: str | Path, language: str) -> list[Section]:
    """The sections of a book, a subtitle file, a video with subtitles, or a folder of episodes."""
    path = Path(path)
    if path.is_dir():
        return _episodes(path, language)
    if not path.is_file():
        raise NoTextError(f"“{path.name}” isn't there any more. It may have been moved or deleted.")
    suffix = path.suffix.lower()
    if suffix == ".epub":
        return _chapters(path)
    if suffix == ".pdf":
        return _pages(path)
    if suffix in VIDEO_SUFFIXES:
        subtitles = find_best_srt_for_video(str(path))
        if subtitles is None:
            raise NoTextError("This video has no subtitles yet. Load or generate them first, then try again.")
        path, suffix = Path(subtitles), Path(subtitles).suffix.lower()
    if suffix in SUBTITLE_SUFFIXES:
        return [_episode(path)]
    raise NoTextError("Only books (EPUB, PDF), subtitles and folders with subtitles can be counted.")


def _episode(path: Path) -> Section:
    return Section(path.name, path, lambda: [subtitle.text for subtitle in SRTParser.from_file(path).subtitles])


def _marked_language(path: Path) -> str | None:
    """The language in a subtitle's name; "" for one the app doesn't know, None without a mark."""
    parts = re.split(r"[.\s_\-\[\]()]+", path.stem.lower())
    for part in reversed([part for part in parts if part][-2:]):
        for language, marks in LANGUAGE_MARKS.items():
            if part in marks and len(parts) > 1:
                return language
    return None


def _natural(path: Path) -> list:
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", str(path).lower())]


def _episodes(folder: Path, language: str) -> list[Section]:
    files = sorted((file for file in folder.rglob("*") if file.suffix.lower() in SUBTITLE_SUFFIXES and file.is_file()),
                   key=_natural)
    if not files:
        raise NoTextError("There are no subtitle files in this folder.")
    marks = {file: _marked_language(file) for file in files}
    wanted = [file for file in files if marks[file] == language] or [file for file in files if marks[file] is None]
    if not wanted:
        raise NoTextError("The subtitles in this folder are in another language.")
    return [_episode(file) for file in wanted]


def _chapters(path: Path) -> list[Section]:
    try:
        with zipfile.ZipFile(path) as archive:
            if is_protected(archive):
                raise NoTextError("This book is copy-protected (DRM), so its text can't be read.")
            names = _reading_order(archive)
    except (OSError, zipfile.BadZipFile) as exc:
        raise NoTextError("This file isn't a valid EPUB.") from exc

    def reader(name: str):
        def read() -> list[str]:
            with zipfile.ZipFile(path) as archive:
                return html_paragraphs(archive.read(name).decode("utf-8", "replace"))
        return read

    return [Section(f"Chapter {number}", path, reader(name)) for number, name in enumerate(names, 1)]


def _reading_order(archive: zipfile.ZipFile) -> list[str]:
    """The chapter files in the book's order, or by name when the book's list can't be used."""
    names = set(archive.namelist())
    try:
        container = ET.fromstring(archive.read("META-INF/container.xml"))
        package = next(element.get("full-path") for element in container.iter() if element.tag.endswith("rootfile"))
        root = ET.fromstring(archive.read(package))
        files = {item.get("id"): posixpath.normpath(posixpath.join(posixpath.dirname(package), unquote(item.get("href", ""))))
                 for item in root.iter() if item.tag.endswith("}item")}
        ordered = [files.get(item.get("idref")) for item in root.iter() if item.tag.endswith("}itemref")]
        if found := [name for name in ordered if name in names]:
            return found
    except (KeyError, StopIteration, ET.ParseError, TypeError):
        pass
    return sorted(name for name in names if name.lower().endswith((".xhtml", ".html", ".htm")))


def _pages(path: Path) -> list[Section]:
    import pymupdf

    try:
        with pymupdf.open(path) as document:
            if document.needs_pass:
                raise NoTextError("This PDF is protected with a password, so its text can't be read here.")
            count = document.page_count
    except (RuntimeError, ValueError) as exc:  # MuPDF's own errors are RuntimeErrors
        raise NoTextError("This file isn't a readable PDF.") from exc

    def reader(first: int, last: int):
        def read() -> list[str]:
            flags = pymupdf.TEXTFLAGS_BLOCKS | pymupdf.TEXT_DEHYPHENATE
            with pymupdf.open(path) as document:
                blocks = [block for page in range(first, last) for block in document[page].get_text("blocks", flags=flags)]
            return [" ".join(block[4].split()) for block in blocks if block[6] == 0]
        return read

    return [Section(f"Pages {first + 1}–{min(first + PAGES_PER_SECTION, count)}", path,
                    reader(first, min(first + PAGES_PER_SECTION, count)))
            for first in range(0, count, PAGES_PER_SECTION)]
