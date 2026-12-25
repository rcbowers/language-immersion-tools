"""Spaced copies of small synthetic EPUBs and PDFs (real PyMuPDF)."""

from __future__ import annotations

import re
import zipfile

import pymupdf
import pytest

from epub_fixtures import make_epub  # noqa: F401

from immersion_app.core.pdf_service import PDFService
from immersion_app.core.spaced_text_index import MARKER_PATH, SpacedTextIndex
from immersion_app.core.spaced_text_service import (
    SpacedTextCancelled,
    SpacedTextError,
    SpacedTextTask,
    _space_markup,
    create_spaced_copy,
    default_target,
)

LONG = ("Cada vez que evocamos un recuerdo lo reconstruimos, mezclando lo que ocurrió con lo que hemos "
        "aprendido después, de modo que el pasado nunca permanece intacto.")
# Different on every page: identical last lines would be a running footer.
ENDINGS = [
    "Ninguno miente.",
    "Los historiadores conocen bien este problema y trabajan también con los silencios de la gente.",
    "Quien escucha con paciencia acaba descubriendo que las dos versiones pueden ser ciertas.",
    "Al final solo queda aceptar la duda y seguir preguntando a los que estuvieron allí.",
]
PIXEL = pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 40, 40), False)
PIXEL.clear_with(120)


def _letters(text):
    return re.sub(r"[\W_]", "", text)


def _text(path):
    with pymupdf.open(path) as doc:
        return "\n".join(page.get_text() for page in doc)


def _pdf(path, pages=4, contents=(), picture=False):
    doc = pymupdf.open()
    for number in range(pages):
        page = doc.new_page(width=400, height=600)
        page.insert_text((50, 30), f"Libro de prueba {number + 1}", fontsize=9)
        page.insert_text((150, 80), f"Parte {number + 1}", fontsize=18)
        page.insert_textbox((50, 110, 350, 400), f"Hoy es el día {number + 1}. {LONG} {ENDINGS[number]}", fontsize=11)
        if picture and number == 1:
            page.insert_image((100, 420, 200, 520), pixmap=PIXEL)
    if contents:
        doc.set_toc([list(entry) for entry in contents])
    doc.save(str(path))
    doc.close()
    return path


def test_default_target_is_beside_the_original(tmp_path):
    assert default_target(tmp_path / "Libro.pdf") == tmp_path / "Libro (spaced).epub"


def test_epub_keeps_text_contents_and_original(tmp_path, make_epub):
    source = make_epub()
    before = source.read_bytes()
    target = create_spaced_copy(source, tmp_path / "out.epub")

    assert source.read_bytes() == before
    assert _letters(_text(target)) == _letters(_text(source))
    with pymupdf.open(source) as old, pymupdf.open(target) as new:
        assert [entry[1] for entry in new.get_toc()] == [entry[1] for entry in old.get_toc()]
        assert new.page_count > old.page_count
    with zipfile.ZipFile(target) as archive:
        assert archive.namelist()[0] == "mimetype"
        assert archive.getinfo("mimetype").compress_type == zipfile.ZIP_STORED
        assert MARKER_PATH in archive.namelist()


def test_only_text_paragraphs_are_rewritten():
    sentences = []
    picture = '<p class="fig"><img src="a.png"/>Pie. Otro.</p>'
    title = '<p class="t"><i>El título</i></p>'
    markup = f'<body><h1>Uno. Dos.</h1>{title}<div><p id="p1">Hola <b id="x">mundo</b> &amp; m&aacute;s. {LONG}</p>{picture}</div></body>'

    spaced = _space_markup(markup, sentences)

    assert sentences == ["El título", "Hola mundo & más.", LONG]
    assert "<h1>Uno. Dos.</h1>" in spaced and picture in spaced
    assert '<p class="spaced-one t"><i>El título</i></p>' in spaced
    assert 'id="p1"' in spaced and 'id="x"' in spaced
    assert "Hola mundo &amp; más." in spaced
    assert spaced.count('class="spaced-step"') == 2


def test_paragraph_mark_skips_runs_of_single_sentences():
    assert "· · ·" not in _space_markup("<p>—Hola.</p>\n<p>—Adiós.</p>", [])
    assert _space_markup("<p>Uno va. Dos va.</p>\n<p>Tres va.</p>", []).count("· · ·") == 1


def test_pdf_becomes_chapters_without_running_headers(tmp_path):
    target = create_spaced_copy(_pdf(tmp_path / "a.pdf", picture=True), tmp_path / "a.epub")

    text = _text(target)
    assert "Libro de prueba" not in text
    assert [f"Parte {n}" in text for n in range(1, 5)] == [True] * 4
    assert _letters(text).count(_letters(LONG)) == 4
    with pymupdf.open(target) as doc:
        assert [entry[1] for entry in doc.get_toc()] == ["Parte 1", "Parte 2", "Parte 3", "Parte 4"]
        assert sum(len(page.get_images()) or len([b for b in page.get_text("dict")["blocks"] if b["type"] == 1])
                   for page in doc) == 1


def test_pdf_contents_list_is_used(tmp_path):
    source = _pdf(tmp_path / "a.pdf", contents=[(1, "Parte 1", 1), (1, "El final", 4)])
    with pymupdf.open(create_spaced_copy(source, tmp_path / "a.epub")) as doc:
        assert [entry[1] for entry in doc.get_toc()] == ["Parte 1", "El final"]


def test_pdf_joins_hyphenated_words_and_paragraphs_across_pages(tmp_path):
    doc = pymupdf.open()
    lines = ["El marinero que estaba en la cubierta vio cómo el des-",
             "tructor se alejaba lentamente hacia el horizonte de la"]
    page = doc.new_page(width=400, height=200)
    for index, line in enumerate(lines):
        page.insert_text((50, 60 + 14 * index), line, fontsize=11)
    doc.new_page(width=400, height=200).insert_text((50, 60), "bahía sin que nadie dijera nada. Era tarde.", fontsize=11)
    doc.save(str(tmp_path / "a.pdf"))

    target = create_spaced_copy(tmp_path / "a.pdf", tmp_path / "a.epub")

    assert SpacedTextIndex.load(target).sentences == [
        "El marinero que estaba en la cubierta vio cómo el destructor se alejaba lentamente hacia el horizonte "
        "de la bahía sin que nadie dijera nada.", "Era tarde."]


def test_bibliography_lines_at_page_edges_are_not_running_headers(tmp_path):
    doc = pymupdf.open()
    for number in range(16):
        page = doc.new_page(width=400, height=300)
        first = f"Fölsing, p. {number}." if number % 5 == 0 else f"Autor{chr(97 + number)}, obra."
        for index, line in enumerate([first, "Otra nota.", f"Nota {number} bis.", "Una más.", f"Fin{chr(97 + number)}."]):
            page.insert_text((50, 60 + 40 * index), line, fontsize=11)
    doc.save(str(tmp_path / "a.pdf"))
    assert _text(create_spaced_copy(tmp_path / "a.pdf", tmp_path / "a.epub")).count("Fölsing") == 4


def test_unreadable_sources_explain_themselves(tmp_path, make_epub):
    target = tmp_path / "out.epub"
    scan = pymupdf.open()
    scan.new_page().insert_image((0, 0, 500, 700), pixmap=PIXEL)
    scan.save(str(tmp_path / "scan.pdf"))
    locked = pymupdf.open()
    locked.new_page().insert_text((50, 50), "Hola.")
    locked.save(str(tmp_path / "locked.pdf"), encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="a", owner_pw="b")
    protected = make_epub("drm.epub")
    with zipfile.ZipFile(protected, "a") as archive:
        archive.writestr("META-INF/encryption.xml", '<CipherReference URI="OEBPS/c0.xhtml"/>')
    (tmp_path / "bad.epub").write_bytes(b"nope")
    spaced = create_spaced_copy(make_epub(), tmp_path / "spaced.epub")

    for source, message in ((tmp_path / "scan.pdf", "scan"), (tmp_path / "locked.pdf", "password"),
                            (protected, "DRM"), (tmp_path / "bad.epub", "valid EPUB"), (spaced, "already")):
        with pytest.raises((SpacedTextError, ValueError), match=message):
            create_spaced_copy(source, target)
        assert not target.exists() and not list(tmp_path.glob(".*.part"))


def test_scrambled_fonts_are_not_copy_protection(tmp_path, make_epub):
    source = make_epub()
    with zipfile.ZipFile(source, "a") as archive:
        archive.writestr("META-INF/encryption.xml", '<CipherReference URI="OEBPS/font.otf"/>')
    assert create_spaced_copy(source, tmp_path / "out.epub").exists()


def test_original_is_never_overwritten(make_epub):
    source = make_epub()
    before = source.read_bytes()
    with pytest.raises(SpacedTextError, match="different name"):
        create_spaced_copy(source, source)
    assert source.read_bytes() == before


def test_cancelling_keeps_an_existing_target(tmp_path, make_epub):
    target = tmp_path / "out.epub"
    target.write_bytes(b"old")
    calls = []
    with pytest.raises(SpacedTextCancelled):
        create_spaced_copy(make_epub(), target, is_cancelled=lambda: calls.append(1) or len(calls) > 2)
    assert target.read_bytes() == b"old" and not list(tmp_path.glob(".*.part"))


def test_task_reports_outcomes(qapp, tmp_path, make_epub):
    source = str(make_epub())
    results = []

    def run(path, cancel=False):
        task = SpacedTextTask(path, str(tmp_path / "out.epub"))
        task.signals.finished.connect(lambda value: results.append(("finished", value)))
        task.signals.failed.connect(lambda value: results.append(("failed", bool(value))))
        task.signals.cancelled.connect(lambda: results.append(("cancelled",)))
        if cancel:
            task.cancel()
        task.run()

    run(source)
    run(str(tmp_path / "missing.epub"))
    run(source, cancel=True)
    assert results == [("finished", str(tmp_path / "out.epub")), ("failed", True), ("cancelled",)]


def test_every_step_gives_cards_the_whole_sentence(qapp, tmp_path):
    source = _pdf(tmp_path / "a.pdf", pages=1)
    service = PDFService()
    service.load_document(str(create_spaced_copy(source, tmp_path / "a.epub")))
    result = service.render_page(0, 1.0)
    context = {word[4]: service.extract_context([word], result.line_map) for word in result.word_order}

    assert context["evocamos"] == context["mezclando"] == context["intacto."] == LONG
    assert context["miente."] == "Ninguno miente."
    service.close_document()


def test_sentences_stay_whole_across_page_breaks(qapp, tmp_path, make_epub):
    source = make_epub("largo.epub", chapters=1, paragraphs=1)
    with zipfile.ZipFile(source) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    files["OEBPS/c0.xhtml"] = f'<html xmlns="http://www.w3.org/1999/xhtml"><head/><body><p>{(LONG + " ") * 40}</p></body></html>'.encode()
    with zipfile.ZipFile(source, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    service = PDFService()
    doc = service.load_document(str(create_spaced_copy(source, tmp_path / "a.epub")))
    assert doc.page_count > 2
    assert all(page.get_text().startswith("Cada vez") for page in doc)
    service.close_document()
