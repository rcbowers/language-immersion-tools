"""Counting in a process of its own: resuming, skipping what can't be read, and falling back when Anki is closed."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest

from immersion_app.core import word_count_job as job
from immersion_app.media import text_sections
from immersion_app.media.text_sections import NoTextError, open_sections
from tests.book_files import write_epub, write_pdf


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(job, "WORD_COUNT_DIR", tmp_path / "counts")
    return tmp_path


def _book(path: Path, chapters: list[str]) -> Path:
    items = "".join(f'<item id="c{n}" href="t/c{n}.xhtml" media-type="application/xhtml+xml"/>' for n in range(len(chapters)))
    spine = "".join(f'<itemref idref="c{n}"/>' for n in range(len(chapters)))
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("META-INF/container.xml", '<container xmlns="c"><rootfiles><rootfile full-path="o/b.opf"/></rootfiles></container>')
        archive.writestr("o/b.opf", f'<package xmlns="p"><manifest>{items}</manifest><spine>{spine}</spine></package>')
        for number, text in enumerate(chapters):
            archive.writestr(f"o/t/c{number}.xhtml", f"<html><head><title>no</title></head><body><p>{text}</p></body></html>")
    return path


def _progress(request):
    return json.loads((request.folder / "progress.json").read_text(encoding="utf-8"))


def _bases(request):
    return {word[0] for word in job.load_result(request).words}


def test_a_book_is_counted_and_the_result_kept(tmp_path):
    request = job.CountRequest("es", str(_book(tmp_path / "b.epub", ["La casa grande.", "Un perro viejo."])))
    assert job.load_result(request) is None
    assert job.run(request) == 0
    assert _bases(request) == {"el", "casa", "grande", "uno", "perro", "viejo"}
    assert _progress(request)["finished"] and not _progress(request)["error"]


def test_a_changed_book_is_counted_again(tmp_path):
    request = job.CountRequest("es", str(_book(tmp_path / "b.epub", ["La casa."])))
    job.run(request)
    _book(tmp_path / "b.epub", ["La casa.", "Otro perro más."])
    assert job.load_result(request) is None
    job.run(request)
    assert "perro" in _bases(request)
    assert len(list(request.folder.glob("section-*.json"))) == 2  # the old one is gone


def test_counting_carries_on_where_it_stopped(tmp_path, monkeypatch):
    request = job.CountRequest("es", str(_book(tmp_path / "b.epub", ["Casa.", "Perro.", "Gato."])))
    real, read = text_sections.html_paragraphs, []

    def stopping(markup):
        read.append(markup)
        if len(read) == 3:
            raise KeyboardInterrupt  # the process was ended
        return real(markup)

    monkeypatch.setattr(text_sections, "html_paragraphs", stopping)
    with pytest.raises(KeyboardInterrupt):
        job.run(request)
    assert job.load_result(request) is None
    assert job.run(request) == 0
    assert len(read) == 4 and _bases(request) == {"casa", "perro", "gato"}  # only the last one was read again


def test_one_bad_chapter_is_named_and_the_rest_counts(tmp_path, monkeypatch):
    request = job.CountRequest("es", str(_book(tmp_path / "b.epub", ["Casa.", "ROTO", "Gato."])))
    real = text_sections.html_paragraphs
    monkeypatch.setattr(text_sections, "html_paragraphs", lambda markup: 1 / 0 if "ROTO" in markup else real(markup))
    assert job.run(request) == 0
    result = job.load_result(request)
    assert result.skipped == ["Chapter 2"] and result.sections == 3 and _bases(request) == {"casa", "gato"}


def test_a_season_is_counted_as_one(tmp_path):
    season = tmp_path / "Show"
    (season / "extra").mkdir(parents=True)
    for name, line in {"E10.es.srt": "gato", "E2.es.srt": "perro", "E2.en.srt": "dog", "extra/E3.es.srt": "casa"}.items():
        (season / name).write_text(f"1\n00:00:01,000 --> 00:00:02,000\n{line}\n", encoding="utf-8")
    assert [section.name for section in open_sections(season, "es")] == ["E2.es.srt", "E10.es.srt", "E3.es.srt"]
    request = job.CountRequest("es", str(season))
    job.run(request)
    assert _bases(request) == {"gato", "perro", "casa"}
    with pytest.raises(NoTextError, match="another language"):
        open_sections(season, "it")


def test_what_cannot_be_counted_is_explained(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    (tmp_path / "bad.epub").write_text("no zip")
    (tmp_path / "bad.pdf").write_text("no pdf")
    (tmp_path / "film.mkv").write_text("x")
    for name, message in {"gone.epub": "isn't there", "empty": "no subtitle files", "bad.epub": "valid EPUB",
                          "bad.pdf": "readable PDF", "film.mkv": "no subtitles yet"}.items():
        request = job.CountRequest("es", str(tmp_path / name))
        assert job.run(request) == 1
        assert message in _progress(request)["error"], name


def test_scanned_pages_get_an_explanation(tmp_path):
    request = job.CountRequest("es", write_pdf(tmp_path / "scan.pdf", []))
    assert job.run(request) == 1 and "scanned" in _progress(request)["error"]


def test_pdf_and_furigana(tmp_path):
    pdf = job.CountRequest("ja", write_pdf(tmp_path / "b.pdf", ["母は花が好きだ。"]))
    epub = job.CountRequest("ja", write_epub(tmp_path / "b.epub", "<p><ruby>母<rt>はは</rt></ruby>は花が好きだ。</p>"))
    job.run(pdf)
    job.run(epub)
    assert "母" in _bases(pdf) and _bases(pdf) == _bases(epub)


def test_a_book_in_another_language_is_marked(tmp_path):
    from immersion_app.core.samples import sample_path

    request = job.CountRequest("it", str(sample_path("ja")))
    job.run(request)
    assert job.load_result(request).other_language


def _anki(action, *, _timeout, _url, query="", notes=()):
    return [7] if action == "findNotes" else [{"noteId": 7, "fields": {"Front": {"value": "Una [casa]", "order": 0}}}]


def test_cards_are_kept_for_when_anki_is_closed(tmp_path):
    def closed(*_args, **_params):
        raise ConnectionError("no Anki")

    request = job.CountRequest("es", decks=("D",), sentence_field="Front")
    assert job.run(request, invoke=closed) == 0
    assert _progress(request)["cards_problem"] == "closed" and job.load_cards(request) is None
    job.run(request, invoke=_anki)
    assert _progress(request)["cards_problem"] == "" and job.load_cards(request).targets == {"casa": 2}
    job.run(request, invoke=closed)
    assert job.load_cards(request).targets == {"casa": 2}
    assert job.load_cards(replace(request, decks=("Other",))) is None  # another deck's words would mislead


def test_a_refusal_by_anki_does_not_lose_the_count(tmp_path):
    def refuse(*_args, **_params):
        raise RuntimeError("deck was not found")

    request = job.CountRequest("es", str(_book(tmp_path / "b.epub", ["Casa."])), decks=("D",))
    assert job.run(request, invoke=refuse) == 0
    assert _progress(request)["cards_problem"] == "error" and _bases(request) == {"casa"}


def test_the_real_process(tmp_path):
    """As the window starts it, with a file name that isn't ASCII."""
    book = _book(tmp_path / "Año nuevo 本.epub", ["La casa."])
    root = Path(__file__).resolve().parents[2]
    env = {**os.environ, "IMMERSION_DATA_DIR": str(tmp_path / "data"), "PYTHONPATH": str(root / "src")}
    request = job.CountRequest("es", str(book))
    done = subprocess.run(job.command(request), env=env, capture_output=True, timeout=60)
    assert done.returncode == 0, done.stderr.decode(errors="replace")
    assert _bases(request) == {"el", "casa"}  # in the window's folder, not in the one of its own environment
    assert not (tmp_path / "data" / "word-counts").exists()


def test_a_packaged_app_starts_itself(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert job.command(job.CountRequest("es"))[1] == "--count-words"


def test_progress_is_not_written_at_every_step(tmp_path, monkeypatch):
    written, now = [], [0.0]
    monkeypatch.setattr(job, "write_json", lambda _path, state: written.append(dict(state)))
    progress = job.Progress(tmp_path / "p.json", clock=lambda: now[0])
    for done in range(50):
        progress.tell(step="read", done=done)
        now[0] += 0.01
    assert 5 <= len(written) <= 7 and written[0]["done"] == 0


def test_only_the_newest_counts_are_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(job, "KEPT_SOURCES", 1)
    requests = [job.CountRequest("es", str(_book(tmp_path / f"{n}.epub", ["Casa."]))) for n in range(3)]
    for age, request in enumerate(requests):
        job.run(request)
        os.utime(request.folder, (1000 + age, 1000 + age))
    assert [job.load_result(request) is not None for request in requests] == [False, True, True]


def test_a_count_is_found_however_the_path_is_written(tmp_path):
    (tmp_path / "x").mkdir()
    book = _book(tmp_path / "a.epub", ["Casa."])
    assert job.source_signature(book) == job.source_signature(tmp_path / "x" / ".." / "a.epub")
    before = job.source_signature(book)
    book.write_bytes(book.read_bytes() + b" ")
    assert job.source_signature(book) != before
