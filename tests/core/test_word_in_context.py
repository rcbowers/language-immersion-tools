import pytest

from immersion_app.core.word_in_context import meaning_in_context

BANCO = ["bank", "Bank", "bank.", "Bench", "bench", "the bank"]


@pytest.mark.parametrize("sentence, meaning", [
    ("He sat on the park bench.", "bench"),
    ("I work in a bank.", "bank"),
    ("Benches everywhere.", "bank"),  # not used: the usual meaning
    ("", "bank"),
])
def test_the_sentence_decides_between_meanings(sentence, meaning):
    assert meaning_in_context("banco", BANCO, sentence) == meaning


def test_a_meaning_of_several_words_must_stand_together():
    candidates = ["Early morning", "early morning", "Get up early", "get up early"]
    assert meaning_in_context("madrugar", candidates, "I have to get up early tomorrow.") == "get up early"
    assert meaning_in_context("madrugar", candidates, "Get him up; it is early.") == "early morning"


def test_the_stop_and_capital_of_a_single_word_go():
    assert meaning_in_context("gana", ["Win.", "wins.", "win."], "I don't want to go.") == "win"
    assert meaning_in_context("Mañana", ["Tomorrow", "Morning"], "I'm late tomorrow.") == "tomorrow"
    assert meaning_in_context("lunes", ["Monday", "Monday."], "See you.") == "Monday"  # no lower-case form was offered
    assert meaning_in_context("¡Vamos!", ["Let's go!"], "") == "Let's go!"


def test_an_article_or_to_does_not_matter():
    assert meaning_in_context("aguantar", ["Hold on.", "To endure"], "I can endure it.") == "endure"
