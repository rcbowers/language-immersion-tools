"""Which words are highlighted, for every choice in Settings."""

from __future__ import annotations

import pytest

from immersion_app.core.card_words import target_bases
from immersion_app.core.known_words import CardWords, KnownChoices, word_state
from immersion_app.core.settings_store import parse_setting
from immersion_app.core.word_forms import word_forms
from immersion_app.core.word_highlighter import HIGHLIGHTS, WordHighlighter, highlight_preferences, legend_name

CARDS = CardWords(targets={"casa": 1}, sentences={"casa": 1, "grande": 1, "el": 1})
MARKS = {"perro": "known", "gato": "learning", "marta": "ignored"}


def _shown(show, words, *, skip=0, forms="es", vocabulary=("tortuga",), language="es"):
    def judge(base, rank):
        return word_state(base, rank, KnownChoices(common_limit=20), CARDS, MARKS)

    loaded = word_forms(forms) if forms else None
    made = WordHighlighter(show, skip, language, loaded, judge, MARKS, CARDS, vocabulary)
    return [word for word in words.split() if made.shows(word)]


TEXT = "La casas grandes perros gatas Marta tortugas quilombo 1984 de"


@pytest.mark.parametrize("show, shown", [
    ("targets", "casas tortugas"),
    ("cards", "La casas grandes tortugas"),
    ("marked", "perros gatas"),
    ("new", "quilombo"),
    ("nothing", ""),
])
def test_each_choice(show, shown):
    assert _shown(show, TEXT) == shown.split()


def test_common_words_can_be_left_out():
    assert _shown("cards", TEXT, skip=1000) == ["tortugas"]
    assert _shown("cards", TEXT, skip=20) == ["casas", "grandes", "tortugas"]


def test_before_the_list_is_loaded_words_as_written_on_the_cards_show():
    assert _shown("targets", "Tortuga tortugas casas", forms=None) == ["Tortuga"]
    assert _shown("new", "quilombo", forms=None) == []


def test_an_article_before_an_apostrophe_does_not_count():
    assert _shown("targets", "l'homme l'eau", forms="fr", language="fr", vocabulary=("homme", "le")) == ["l'homme"]


def test_a_card_for_a_phrase_or_a_conjugated_word_gives_the_words_that_matter():
    assert target_bases("a la tortuga", "es", word_forms("es")) == {"tortuga"}
    assert target_bases("食べました", "ja", word_forms("ja")) == {"食べる"}
    assert target_bases("a lo mejor", "es", word_forms("es")) == {"mejor"}
    assert target_bases("de", "es", word_forms("es")) == {"de"}


def test_settings():
    assert highlight_preferences({}) == {"highlight_words": "targets", "highlight_skip_common": 0}
    assert highlight_preferences({"highlight_words": "x", "highlight_skip_common": "9"})["highlight_words"] == "targets"
    assert highlight_preferences({"highlight_words": "new", "highlight_skip_common": -4})["highlight_skip_common"] == 0
    assert legend_name("nothing") == "" and all(legend_name(name) for name, *_ in HIGHLIGHTS[:-1])
    assert parse_setting("highlight-skip-common", "2000")[2] == 2000
    for key, value in (("highlight", "all"), ("highlight-skip-common", "-1"), ("highlight-skip-common", "x")):
        with pytest.raises(ValueError):
            parse_setting(key, value)
