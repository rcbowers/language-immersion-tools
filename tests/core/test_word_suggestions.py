"""Typo suggestions: edit distance and ranking of source words."""

from __future__ import annotations

from dataclasses import dataclass

from immersion_app.core.word_suggestions import build_vocabulary, edit_distance, suggest_words


@dataclass
class Ctx:
    text: str
    source_name: str = "book.pdf"
    location: str = "Page 1"


def test_edit_distance_counts_swaps_as_one_and_stops_past_limit():
    assert edit_distance("gato", "gato", 2) == 0
    assert edit_distance("gato", "gatp", 2) == 1
    assert edit_distance("gato", "agto", 2) == 1  # transposition
    assert edit_distance("cancion", "canion", 2) == 1
    assert edit_distance("cancion", "cansoin", 2) == 2
    assert edit_distance("gato", "elefante", 2) == 3  # limit + 1


def test_vocabulary_folds_case_and_accents_and_keeps_source_spelling():
    vocab = build_vocabulary([Ctx("La Canción y 1999."), Ctx("otra canción")])
    assert vocab["cancion"].spelling == "Canción"
    assert vocab["cancion"].context_indices == [0, 1]
    assert "1999" not in vocab


def test_short_words_allow_one_edit_long_words_two():
    vocab = build_vocabulary([Ctx("gato rato pato mesa cancion")])
    assert suggest_words("gxtx", vocab) == []  # two edits on a short word: too loose
    assert suggest_words("gatx", vocab) == ["gato"]
    assert suggest_words("cansoin", vocab) == ["cancion"]


def test_suggestions_rank_by_distance_then_nearness_to_anchor():
    contexts = [Ctx("rato"), Ctx("nada"), Ctx("nada"), Ctx("pato"), Ctx("gatos")]
    vocab = build_vocabulary(contexts)
    assert suggest_words("gato", vocab, anchor=3) == ["pato", "gatos", "rato"]
    assert suggest_words("gato", vocab, anchor=0) == ["rato", "pato", "gatos"]
    assert suggest_words("gatoss", vocab, anchor=0) == ["gatos"]  # one edit beats two


def test_multi_word_and_empty_queries_get_no_suggestions():
    vocab = build_vocabulary([Ctx("el gato")])
    assert suggest_words("el gatp", vocab) == []
    assert suggest_words("  ", vocab) == []
