"""LookupService: source loading, word lookups, duplicate detection and card building."""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from immersion_app.core.lookup_service import (
    LookupService,
    normalize_word,
    source_label_for,
    source_tag,
    source_type_for,
)


@dataclass
class Ctx:
    text: str
    source_name: str = "book.pdf"
    location: str = "Page 1"


CONTEXTS = [
    Ctx("El gato duerme en la casa.", location="Page 1"),
    Ctx("Mi perro corre rápido.", location="Page 2"),
    Ctx("Otro gato negro aparece.", location="Page 3"),
]


def make_service(known=(), contexts=CONTEXTS, translate=lambda word: f"<{word}>"):
    service = LookupService(translate, lambda: known, context_loader=lambda path: list(contexts))
    return service


def test_source_helpers():
    assert source_type_for("C:/books/Libro.PDF") == "pdf"
    assert source_type_for("x.epub") == "epub"
    assert source_type_for("movie.srt") == "srt"
    assert source_type_for("https://example.com/a") == "url"
    assert source_type_for("notes.txt") == ""
    assert source_label_for("C:/books/Libro.pdf") == "Libro.pdf"
    assert source_label_for("https://example.com/a") == "https://example.com/a"
    assert source_tag("Mi Libro.pdf") == "source:Mi_Libro.pdf"
    assert source_tag("  ") == ""
    assert normalize_word("  Gato  ") == "gato"


def test_load_source_records_info():
    service = make_service()
    info = service.load_source('  "C:/books/Libro.pdf" ')
    assert info.path == "C:/books/Libro.pdf"
    assert info.label == "Libro.pdf"
    assert info.source_type == "pdf"
    assert info.context_count == 3
    assert service.has_source


def test_load_source_rejects_blank_and_empty():
    service = make_service()
    with pytest.raises(ValueError):
        service.load_source("   ")
    empty = make_service(contexts=[])
    with pytest.raises(ValueError):
        empty.load_source("x.pdf")
    assert not empty.has_source


def test_lookup_finds_every_occurrence_and_translates():
    service = make_service()
    service.load_source("book.pdf")
    result = service.lookup("gato")
    assert result.has_match
    assert [c.location for c in result.candidates] == ["Page 1", "Page 3"]
    assert result.translation == "<gato>"
    assert not result.duplicate


def test_lookup_without_source_has_no_candidates_but_translates():
    service = make_service()
    result = service.lookup("gato")
    assert not result.has_match
    assert result.translation == "<gato>"


def test_lookup_blank_word_is_empty():
    result = make_service().lookup("   ")
    assert result.word == "" and not result.candidates and result.translation == ""


def test_duplicate_detection_is_case_insensitive():
    service = make_service(known={"Gato", "perro"})
    assert service.lookup("gato").duplicate
    assert service.lookup("PERRO").duplicate
    assert not service.lookup("casa").duplicate


def test_build_card_uses_context_and_source_tag():
    service = make_service()
    service.load_source("C:/books/Mi Libro.pdf")
    candidate = service.lookup("gato").candidates[0]
    card = service.build_card("gato", " cat ", candidate=candidate, bounds=service.initial_bounds(candidate))
    assert card.word == "gato"
    assert card.sentence == "El gato duerme en la casa."
    assert card.translation == "cat"
    assert card.location == "Page 1"
    assert card.source_type == "pdf"
    assert card.tags == ["source:Mi_Libro.pdf"]


def test_build_card_window_adjustment_shrinks_sentence():
    service = make_service()
    service.load_source("book.pdf")
    candidate = service.lookup("gato").candidates[0]
    bounds = service.initial_bounds(candidate)
    shrunk = service.adjust(candidate, bounds, "end_backward")
    assert len(service.render(candidate, shrunk)) < len(service.render(candidate, bounds))
    card = service.build_card("gato", "cat", candidate=candidate, bounds=shrunk)
    assert card.sentence == service.render(candidate, shrunk)


def test_build_card_override_wins():
    service = make_service()
    service.load_source("book.pdf")
    candidate = service.lookup("gato").candidates[0]
    card = service.build_card("gato", "cat", candidate=candidate, sentence_override="  Mi frase gato.  ")
    assert card.sentence == "Mi frase gato."


def test_build_card_without_candidate_falls_back_to_bare_word():
    service = make_service()
    card = service.build_card("gato", "cat")
    assert card.sentence == "gato"
    assert card.word == "gato"
    assert card.tags == [] and card.source_type == "" and card.location == ""


def test_build_card_no_match_with_source_keeps_tag():
    service = make_service()
    service.load_source("book.pdf")
    card = service.build_card("zzz", "?")
    assert card.sentence == "zzz"
    assert card.tags == ["source:book.pdf"]
    assert card.source_type == "pdf"


def test_translate_context_translates_the_shown_window_only():
    seen = []
    service = make_service(translate=lambda text: seen.append(text) or f"<{text}>")
    service.load_source("book.pdf")
    candidate = service.lookup("gato").candidates[0]
    bounds = service.initial_bounds(candidate)
    assert service.translate_context(candidate, bounds) == f"<{service.render(candidate, bounds)}>"
    assert service.translate_context(candidate) == service.translate_context(candidate, bounds)


def test_lookup_ignores_accents_and_uses_source_spelling():
    from dataclasses import dataclass as _dc

    @_dc
    class _Ctx:
        text: str
        source_name: str = "b.pdf"
        location: str = "p. 1"

    translated = []
    service = LookupService(
        lambda w: translated.append(w) or "song",
        lambda: ["canción"],
        context_loader=lambda p: [_Ctx("Una canción."), _Ctx("Otra.")],
    )
    service.load_source("b.pdf")
    result = service.lookup("cancion")
    assert result.word == "canción" and result.duplicate and translated == ["canción"]
    assert result.candidates[0].context_index == 0
    assert service.context_count == 2 and service.context_at(1).text == "Otra."
    assert service.is_duplicate("CANCION")


def test_find_starts_at_match_nearest_noted_position():
    contexts = [Ctx("gato uno"), Ctx("nada"), Ctx("nada"), Ctx("gato dos"), Ctx("gato tres")]
    service = make_service(contexts=contexts)
    service.load_source("book.pdf")
    assert service.find("gato").start == 0  # no position yet: first match
    service.note_position(4)
    result = service.find("gato")
    assert result.start == 2 and result.candidates[2].context_index == 4
    assert [c.context_index for c in result.candidates] == [0, 3, 4]  # still source order
    service.note_position(2)
    assert service.find("gato").start == 1  # context 3 is nearer than 0
    service.note_position(99)  # out of range: ignored
    assert service.anchor == 2
    service.load_source("book.pdf")
    assert service.anchor is None


def test_find_prefers_the_match_ahead_on_a_tie():
    contexts = [Ctx("gato"), Ctx("nada"), Ctx("gato")]
    service = make_service(contexts=contexts)
    service.load_source("book.pdf")
    service.note_position(1)
    assert service.find("gato").start == 1


def test_find_suggests_near_spellings_only_without_a_match():
    service = make_service()
    service.load_source("book.pdf")
    assert service.find("gato").suggestions == ()
    result = service.find("gatp")
    assert not result.has_match and result.suggestions[0] == "gato"
    assert make_service().find("gatp").suggestions == ()  # no source, nothing to suggest
