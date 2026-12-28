"""The Android app (``android/core``) runs the same fixture: both must count the same words."""

import json
from pathlib import Path

import pytest

from immersion_app.core.card_text import mined_word, plain_text
from immersion_app.core.card_words import target_bases
from immersion_app.core.tokenizer import tokenize
from immersion_app.core.word_count import count_words
from immersion_app.core.word_forms import word_forms
from immersion_app.core.word_import import read_word_file, write_marks

FIXTURE = json.loads((Path(__file__).parents[1] / "fixtures" / "counting_parity.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", FIXTURE["counts"], ids=lambda case: case["language"])
def test_words_are_split_and_counted_alike(case):
    language = case["language"]
    assert [[token.text for token in tokenize(text, language)] for text in case["text"]] == case["tokens"]
    words = count_words(case["text"], language, word_forms(language)).values()
    assert sorted([word.base, word.rank, word.is_name] for word in words) == case["words"]


def test_cards_are_read_alike():
    for case in FIXTURE["card_fields"]:
        assert (mined_word(case["field"]), plain_text(case["field"])) == (case["word"], case["text"])
    for case in FIXTURE["card_targets"]:
        assert sorted(target_bases(case["text"], case["language"], word_forms(case["language"]))) == case["expected"]


def test_marks_move_between_devices(tmp_path):
    """The text is what ``marksText`` in ``android/core`` writes."""
    marks = {"casa": "known", "mar": "learning", "marta": "ignored"}
    path = tmp_path / "marks.csv"
    write_marks(path, marks)
    assert path.read_bytes().decode("utf-8") == "\ufeffWord,Status\r\ncasa,known\r\nmar,learning\r\nmarta,ignored\r\n"
    assert read_word_file(path, "es") == marks
