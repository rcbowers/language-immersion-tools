"""Counts the words of a book or show in a process of its own.

The window starts ``python -m immersion_app.core.word_count_job REQUEST`` (a packaged app: ``--count-words
REQUEST``) and follows ``progress.json`` in the request's folder. Because of that a slow or crashing count can't
freeze or close the app, and stopping it is just ending the process: each section is saved when it is finished
and isn't counted again.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import sys
import time
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from immersion_app.core.paths import WORD_COUNT_DIR
from immersion_app.core.known_words import CardWords

logger = logging.getLogger(__name__)

VERSION = 1  # raise it when counting changes, so that old results aren't used
PROGRESS_INTERVAL = 0.1
KEPT_SOURCES = 40  # the longest unused counts are deleted


@dataclass(frozen=True)
class CountRequest:
    language: str
    source: str = ""  # a file or folder; empty: only the cards
    decks: tuple[str, ...] = ()  # empty: don't ask Anki
    other_decks: tuple[str, ...] = ()  # decks of the other languages
    sentence_field: str = ""
    connect_url: str = ""

    @property
    def folder(self) -> Path:
        """Everything about this source and language."""
        name = f"{os.path.normcase(os.path.abspath(self.source))}|{self.language}" if self.source else f"cards|{self.language}"
        return WORD_COUNT_DIR / hashlib.sha1(name.encode("utf-8", "surrogatepass")).hexdigest()[:20]

    @property
    def cards_file(self) -> Path:
        return WORD_COUNT_DIR / f"cards-{self.language}.json"

    @property
    def cards_key(self) -> str:
        return json.dumps([VERSION, sorted(self.decks), sorted(self.other_decks), self.sentence_field])


@dataclass
class CountResult:
    """Every different word: ``[base form, form in the text, rank or None, example, is a name]``."""

    words: list[list] = field(default_factory=list)
    signature: str = ""  # changes when the source does
    sections: int = 0
    skipped: list[str] = field(default_factory=list)  # sections that couldn't be read
    other_language: bool = False
    counted_at: str = ""

    @classmethod
    def from_dict(cls, data: dict) -> "CountResult":
        return cls(**{item.name: data[item.name] for item in fields(cls) if item.name in data})


def write_json(path: Path, data) -> None:
    """All or nothing, so a reader never sees half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    for attempt in range(5):
        try:
            os.replace(temp, path)
            return
        except PermissionError:  # Windows: the window is reading the old one
            if attempt == 4:
                raise
            time.sleep(0.05)


def read_json(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def source_signature(source: str | Path) -> str:
    """Changes when the file does, or any file with text in the folder. How ``source`` itself is written doesn't
    matter: on Windows the library keeps paths in lower case.
    """
    from immersion_app.media.subtitle_parser import SUBTITLE_SUFFIXES

    path = Path(source)
    files = sorted(file for file in path.rglob("*") if file.suffix.lower() in SUBTITLE_SUFFIXES) if path.is_dir() else [path]
    found = [VERSION]
    for file in files:
        try:
            info = file.stat()
        except OSError:
            continue
        name = os.path.normcase(file.relative_to(path)) if file != path else ""
        found.append([name, info.st_size, info.st_mtime_ns])
    return hashlib.sha1(json.dumps(found).encode("utf-8", "surrogatepass")).hexdigest()


def load_result(request: CountRequest) -> CountResult | None:
    """What was counted before, unless the source has changed since."""
    data = read_json(request.folder / "result.json")
    if data is None or data.get("signature") != source_signature(request.source):
        return None
    try:
        return CountResult.from_dict(data)
    except TypeError:
        return None


def load_cards(request: CountRequest) -> CardWords | None:
    """The cards as last seen, if they were read with the same deck and field."""
    data = read_json(request.cards_file)
    if data is None or data.get("key") != request.cards_key:
        return None
    try:
        return CardWords.from_dict(data["cards"])
    except (KeyError, TypeError, AttributeError):
        return None


def note_crash(request: CountRequest) -> bool:
    """After the process died: leave out the section it was reading next time. False if it wasn't reading."""
    state = read_json(request.folder / "progress.json") or {}
    if state.get("step") != "read" or not state.get("detail"):
        return False
    path = request.folder / "crashed.json"
    names = (read_json(path) or {}).get("sections", [])
    write_json(path, {"signature": source_signature(request.source), "sections": [*names, state["detail"]]})
    return True


class Progress:
    """Writes ``progress.json``; not at every step, because the window only looks a few times a second."""

    def __init__(self, path: Path, clock=time.monotonic):
        self._path = path
        self._clock = clock
        self._last = float("-inf")
        self._state = {"step": "", "done": 0, "total": 0, "detail": "", "error": "", "cards_problem": "", "finished": False}

    def tell(self, *, now: bool = False, **changes) -> None:
        now = now or changes.get("step", self._state["step"]) != self._state["step"]
        self._state.update(changes)
        if now or self._clock() - self._last >= PROGRESS_INTERVAL:
            self._last = self._clock()
            write_json(self._path, self._state)


def run(request: CountRequest, *, invoke=None) -> int:
    """0 when finished. Problems the user should know are in ``progress.json``."""
    from immersion_app.core.word_forms import word_forms
    from immersion_app.media.text_sections import NoTextError

    for half in (*request.folder.glob("*.tmp"), *WORD_COUNT_DIR.glob("*.tmp")):  # from a count that was stopped
        half.unlink(missing_ok=True)
    progress = Progress(request.folder / "progress.json")
    progress.tell(step="prepare", now=True)
    forms = word_forms(request.language)
    try:
        if forms is None:
            raise NoTextError("Words can't be counted in this language yet.")
        if request.source and load_result(request) is None:
            _count_source(request, forms, progress)
    except NoTextError as exc:
        progress.tell(error=str(exc), finished=True, now=True)
        return 1
    if request.decks:
        _read_cards(request, forms, progress, invoke)
    progress.tell(step="done", finished=True, now=True)
    _forget_old_counts(keep=request.folder)
    return 0


def _count_source(request: CountRequest, forms, progress: Progress) -> None:
    from immersion_app.core.word_count import CountedWord, count_words, looks_like_another_language, merge
    from immersion_app.media.text_sections import NoTextError, open_sections

    signature = source_signature(request.source)
    sections = open_sections(request.source, request.language)
    words, skipped, used = {}, [], set()
    crash = read_json(request.folder / "crashed.json") or {}
    crashed = crash.get("sections", []) if crash.get("signature") == signature else []
    for index, section in enumerate(sections):
        progress.tell(step="read", done=index, total=len(sections), detail=section.name, now=True)
        if section.name in crashed:
            skipped.append(section.name)
            continue
        info = section.source.stat()
        key = json.dumps([VERSION, str(section.source), info.st_size, info.st_mtime_ns, section.name, request.language])
        saved = request.folder / f"section-{hashlib.sha1(key.encode('utf-8', 'surrogatepass')).hexdigest()[:20]}.json"
        used.add(saved.name)
        data = read_json(saved)
        try:
            found = {item[0]: CountedWord(*item) for item in data["words"]}
        except (KeyError, TypeError):
            try:
                found = count_words(section.read(), request.language, forms)
            except Exception as exc:  # one bad chapter must not cost the rest of the book
                logger.warning("Section %d couldn't be counted: %s", index + 1, type(exc).__name__)
                skipped.append(section.name)
                continue
            write_json(saved, {"words": [list(asdict(word).values()) for word in found.values()]})
        merge(words, found)
    if not words:
        raise NoTextError("No chapter could be read. The file may be damaged." if skipped else
                          "No text was found. If these are scanned pages, they are pictures, and their words can't be counted.")
    result = CountResult(
        [[word.base, word.form, word.rank, word.example, word.is_name] for word in words.values()],
        signature, len(sections), skipped, looks_like_another_language(words), time.strftime("%Y-%m-%dT%H:%M:%S"))
    write_json(request.folder / "result.json", asdict(result))
    for old in request.folder.glob("section-*.json"):
        if old.name not in used:
            old.unlink(missing_ok=True)


def _read_cards(request: CountRequest, forms, progress: Progress, invoke) -> None:
    from immersion_app.core.anki import anki_connect_invoke
    from immersion_app.core.card_words import fetch_card_words

    progress.tell(step="cards", done=0, total=0, detail="")
    try:
        cards = fetch_card_words(
            request.decks, request.sentence_field, request.language, forms, other_decks=request.other_decks,
            url=request.connect_url or None, invoke=invoke or anki_connect_invoke,
            progress=lambda done, total: progress.tell(done=done, total=total))
    except ConnectionError:
        progress.tell(cards_problem="closed", now=True)
    except Exception as exc:  # AnkiConnect's own errors, a time-out in the middle of an answer
        logger.warning("The cards couldn't be read: %s", type(exc).__name__)
        progress.tell(cards_problem="error", now=True)
    else:
        write_json(request.cards_file, {"key": request.cards_key, "cards": cards.to_dict()})


def _forget_old_counts(keep: Path) -> None:
    folders = sorted((path for path in WORD_COUNT_DIR.iterdir() if path.is_dir() and path != keep),
                     key=lambda path: path.stat().st_mtime, reverse=True)
    for folder in folders[KEPT_SOURCES:]:
        for file in folder.glob("*.json"):
            file.unlink(missing_ok=True)
        try:
            folder.rmdir()
        except OSError:
            pass


def command(request: CountRequest) -> list[str]:
    """Writes the request down and returns the command that runs it."""
    path = request.folder / "request.json"
    write_json(path, asdict(request))
    (request.folder / "progress.json").unlink(missing_ok=True)
    if getattr(sys, "frozen", False):
        return [sys.executable, "--count-words", str(path)]
    return [sys.executable, "-m", "immersion_app.core.word_count_job", str(path)]


def main(request_path: str) -> int:
    global WORD_COUNT_DIR
    WORD_COUNT_DIR = Path(request_path).resolve().parents[1]  # the window's folder, whatever this process would use
    data = read_json(Path(request_path))
    if data is None:
        return 2
    lists = {name: tuple(data.get(name) or ()) for name in ("decks", "other_decks")}
    return run(CountRequest(**{**data, **lists}))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
