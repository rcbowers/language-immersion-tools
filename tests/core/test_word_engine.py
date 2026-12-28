"""Base forms, counting the words of a text, card text, and what counts as known."""

from __future__ import annotations

import json

import pytest

from immersion_app.core.card_text import mined_word, plain_text
from immersion_app.core.card_words import deck_query, fetch_card_words
from immersion_app.core.known_words import (
    BANDS, CardLevel, CardWords, KnownChoices, WordState, band_name, band_of, summarise, word_state,
)
from immersion_app.core.language_config import list_language_codes
from immersion_app.core.tokenizer import Token, tokenize
from immersion_app.core.word_count import count_words, looks_like_another_language, merge
from immersion_app.core.word_forms import word_forms
from immersion_app.core.word_marks import WordMarks


# --- base forms -----------------------------------------------------------------
@pytest.mark.parametrize("language, forms", [
    ("es", {"hablaron": "hablar", "Casas": "casa", "verlo": "ver", "quedarse": "quedar", "dímelo": "decir", "muy": "muy",
            "muerte": "muerte", "visto": "ver", "vámonos": "ir", "niñas": "niño", "vives": "vivir", "flores": "flor", "ratones": "ratón"}),
    ("fr", {"yeux": "œil", "l’": "le", "était": "être", "sommes": "être"}),
    ("it", {"andarono": "andare", "detto": "dire"}),
    ("en", {"went": "go", "playing": "play", "mice": "mouse", "making": "make"}),
    ("zh", {"電影": "电影"}),
])
def test_base_forms(language, forms):
    found = word_forms(language)
    assert {word: found.look_up(word).base for word in forms} == forms


def test_forms_share_the_rank_of_their_base_form():
    forms = word_forms("es")
    assert forms.look_up("hablaron").rank == forms.look_up("hablar").rank < 500
    unknown = forms.look_up("xyzzy")
    assert (unknown.base, unknown.rank, unknown.listed) == ("xyzzy", None, False)


def test_japanese_uses_the_splitters_dictionary_form():
    forms = word_forms("ja")
    found = [forms.look_up(token) for token in tokenize("昨日は映画を見ました", "ja")]
    assert "見る" in [word.base for word in found] and all(word.rank for word in found)


def test_every_language_has_a_list_and_finds_its_first_and_last_entry():
    for language in list_language_codes():
        forms = word_forms(language)
        lines = forms._data.decode("utf-8").strip("\n").split("\n")
        for line in (lines[0], lines[len(lines) // 3], lines[-1]):
            assert forms._find(line.split("\t")[0]).listed, (language, line)
    assert word_forms("xx") is None


def test_hyphenated_words_are_split_only_when_the_parts_are_the_words():
    def parts(text):
        return [(token.text, token.start) for token in word_forms("fr").split(Token(5, 5 + len(text), text))]

    assert parts("veux-tu") == [("veux", 5), ("tu", 10)]
    assert parts("xq-zzv") == [("xq-zzv", 5)] and parts("maison") == [("maison", 5)]


# --- counting --------------------------------------------------------------------
def _count(text, language="es"):
    return count_words(text.split("\n"), language, word_forms(language))


def test_each_word_counts_once_with_its_first_example():
    words = _count("La casa es grande. Las casas son 3.\nVives en una casa.")
    assert set(words) == {"el", "casa", "ser", "grande", "vivir", "en", "uno"}
    assert (words["casa"].form, words["casa"].example) == ("casa", "La casa es grande.")


def test_names_are_set_apart():
    words = _count("Ayer vi a Marta en Sevilla. Ella dijo: «Hola, Marta».\nCASA EN VENTA\nMañana vuelvo. Vi a Marta.")
    assert {base for base, word in words.items() if word.is_name} == {"marta", "sevilla"}


def test_a_word_also_seen_without_a_capital_is_no_name():
    words = merge(_count("Hablé con Rosa ayer."), _count("Una rosa roja."))
    assert not words["rosa"].is_name


def test_english_capitals_are_no_names():
    words = _count("Yes, I think so. See you on Monday, Bob.", "en")
    assert not words["i"].is_name and not words["monday"].is_name and words["bob"].is_name


def test_japanese_names_come_from_the_splitter():
    words = _count("田中さんは東京に行きました。", "ja")
    assert words["東京"].is_name and not words["行く"].is_name


def test_a_text_in_another_language_is_noticed():
    from immersion_app.core.samples import sample_path
    from immersion_app.media.text_sections import open_sections

    def counted(language):
        total = {}
        for section in open_sections(sample_path("es"), "es"):
            merge(total, count_words(section.read(), language, word_forms(language)))
        return total

    assert not looks_like_another_language(counted("es"))
    assert looks_like_another_language(counted("ja"))
    assert not looks_like_another_language(_count("Hola."))  # too little to say


# --- cards -----------------------------------------------------------------------
@pytest.mark.parametrize("field, word, text", [
    ('Una <span style="color: red;">[casa]</span> grande', "casa", "Una casa grande"),
    ("Una [casa] grande [sound:a.mp3]", "casa", "Una casa grande"),
    ("Una {{c1::casa::hogar}} grande", "casa", "Una casa grande"),
    ("<div>Uno</div><div>dos &amp; tres</div>", "", "Uno\ndos & tres"),
    ("<ruby>母<rt>はは</rt></ruby>は", "", "母は"),
    ("", "", ""),
])
def test_card_text(field, word, text):
    assert (mined_word(field), plain_text(field)) == (word, text)


def test_deck_query_leaves_out_the_decks_of_other_languages():
    query = deck_query(["Mining"], ["Mining::Japanese", "Other", "Mining"])
    assert query == '("deck:Mining") -"deck:Mining::Japanese"'
    assert deck_query(['a "b"', "c_d"]) == '("deck:a \\"b\\"" OR "deck:c\\_d")'


def test_cards_give_their_words_with_the_furthest_level():
    notes = {
        1: {"Front": {"value": "Una <span style='color: red'>[casa]</span> grande", "order": 0}},
        2: {"Front": {"value": "Mi [casa] vieja", "order": 0}},
        3: {"Texto": {"value": "Un [perro]", "order": 0}, "Back": {"value": "a dog", "order": 1}},
    }

    def invoke(action, *, _timeout, _url, query="", notes=()):
        if action == "findNotes":
            return [2] if "ivl" in query else [1, 2] if "is:new" in query else [1, 2, 3]
        return [{"noteId": number, "fields": all_notes[number]} for number in notes]

    all_notes, steps = notes, []
    cards = fetch_card_words(["D"], "Front", "es", word_forms("es"), invoke=invoke, progress=lambda *step: steps.append(step))
    assert cards.targets == {"casa": CardLevel.MATURE, "perro": CardLevel.ANY}
    assert cards.sentences["grande"] == CardLevel.REVIEWED and cards.sentences["viejo"] == CardLevel.MATURE
    assert "dog" not in cards.sentences and cards.notes == 3 and steps == [(0, 3), (3, 3)]
    assert CardWords.from_dict(json.loads(json.dumps(cards.to_dict()))) == cards


# --- known words ------------------------------------------------------------------
CARDS = CardWords(targets={"casa": 1, "perro": 0}, sentences={"casa": 1, "grande": 2, "perro": 0, "nuevo": 0})


@pytest.mark.parametrize("choices, known", [
    (KnownChoices(), {"casa", "grande"}),
    (KnownChoices(sentence_words=False), {"casa"}),
    (KnownChoices(card_words=False), {"casa", "grande"}),  # "casa" is in a sentence too
    (KnownChoices(cards=CardLevel.ANY), {"casa", "perro", "grande", "nuevo"}),
    (KnownChoices(cards=CardLevel.MATURE), {"grande"}),
    (KnownChoices(card_words=False, sentence_words=False), set()),
    (KnownChoices(card_words=False, sentence_words=False, common_limit=1000), {"grande", "nuevo"}),
])
def test_what_counts_as_known(choices, known):
    ranks = {"casa": 1001, "perro": 3000, "grande": 90, "nuevo": 1000, "raro": None}
    assert {word for word, rank in ranks.items()
            if word_state(word, rank, choices, CARDS, {}) == WordState.KNOWN} == known


def test_words_on_cards_that_do_not_count_yet_are_being_learned():
    assert word_state("perro", None, KnownChoices(), CARDS, {}) == WordState.LEARNING
    assert word_state("nuevo", None, KnownChoices(sentence_words=False), CARDS, {}) == WordState.NEW


def test_a_mark_wins_over_everything():
    choices = KnownChoices(common_limit=5000)
    for mark in ("learning", "ignored", "known"):
        assert word_state("casa", 1, choices, CARDS, {"casa": mark}).value == mark


def test_choices_survive_saving_and_bad_values():
    choices = KnownChoices(False, True, 1500, CardLevel.MATURE, ("A", "B"), "Text")
    assert KnownChoices.from_dict(json.loads(json.dumps(choices.to_dict()))) == choices
    assert KnownChoices.from_dict({"common_limit": "x", "cards": 9, "decks": "A", "sentence_field": 3}) == KnownChoices()
    assert KnownChoices.from_dict(None) == KnownChoices() and KnownChoices.from_dict({"common_limit": 10**9}).common_limit == 60_000


def test_summary_counts_each_word_once_and_leaves_out_ignored_ones():
    summary = summarise([(1, WordState.KNOWN), (1500, WordState.LEARNING), (None, WordState.NEW), (5, WordState.IGNORED)])
    assert (summary.known, summary.total, summary.percent) == (1, 3, 33)
    assert summary.bands[1][WordState.LEARNING] == 1 and summary.bands[-1][WordState.NEW] == 1
    assert summarise([]).percent == 0
    assert summarise([(1, WordState.KNOWN)] * 999 + [(1, WordState.NEW)]).percent == 99  # never 100 with a word missing


def test_bands_meet_without_gaps():
    assert [band_of(rank) for rank in (1, 1000, 1001, 2000, 20_000, 20_001, None)] == [0, 0, 1, 1, 4, 5, 5]
    assert band_name(0) == "Top 1,000" and band_name(1) == "1,000–2,000" and band_name(len(BANDS)) == "Rarer than 20,000"


# --- marks ------------------------------------------------------------------------
def test_marks_are_saved_and_can_be_undone(tmp_path):
    path = tmp_path / "state" / "word_marks.json"
    marks, changes = WordMarks(path), []
    marks.changed.connect(changes.append)
    could_undo = []
    marks.changed.connect(lambda _language: could_undo.append(marks.can_undo))
    assert marks.mark("es", ["casa", "perro"], WordState.KNOWN) == 2
    assert marks.mark("es", ["casa"], WordState.KNOWN) == 0  # nothing new, so undo still means the first
    assert WordMarks(path).of("es") == {"casa": "known", "perro": "known"}
    marks.mark("es", ["casa"], WordState.IGNORED)
    assert marks.undo() and marks.of("es")["casa"] == "known" and not marks.undo()
    marks.mark("es", ["casa"], WordState.NEW)
    assert WordMarks(path).of("es") == {"perro": "known"} and WordMarks(path).of("ja") == {}
    assert changes == ["es"] * 4 and could_undo == [True, True, False, True]


def test_damaged_marks_are_set_aside_not_overwritten(tmp_path):
    path = tmp_path / "word_marks.json"
    path.write_text("{broken")
    marks = WordMarks(path)
    marks.mark("es", ["casa"], WordState.KNOWN)
    assert [file.read_text() for file in tmp_path.glob("word_marks.damaged-*.json")] == ["{broken"]
