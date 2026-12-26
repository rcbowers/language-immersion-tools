"""The Android app (``android/core``) runs the same fixture: both must build identical cards."""

import json
from pathlib import Path

import pytest

from immersion_app.core.anki import highlight_word_in_sentence
from immersion_app.core.screen_miner_service import build_card, join_lines, split_sentences
from immersion_app.core.tokenizer import tokenize

FIXTURE = json.loads((Path(__file__).parents[1] / "fixtures" / "mining_parity.json").read_text(encoding="utf-8"))


def test_text_is_joined_and_split_alike():
    for case in FIXTURE["join_lines"]:
        assert join_lines(case["text"], case["language"]) == case["expected"]
    for case in FIXTURE["split_sentences"]:
        assert split_sentences(case["text"]) == case["expected"]
    for case in FIXTURE["spanish_words"]:
        assert [token.text for token in tokenize(case["text"], "es")] == case["expected"]


def test_book_sentences_are_split_alike():
    splitter = pytest.importorskip("immersion_app.core.sentence_splitter")
    for case in FIXTURE["prose_sentences"]:
        assert splitter.split_sentences(case["text"], prose=True) == case["expected"]


def test_cards_are_alike():
    for case in FIXTURE["cards"]:
        line, selection = case["line"], case["selection"]
        card = build_card(line, tokenize(line, "es"), tuple(selection) if selection else None,
                          language="es", line_translation=case["translation"], gloss=case["gloss"])
        assert highlight_word_in_sentence(card.sentence, card.word, card.word_span) == case["front"]
        assert card.translation == case["back"]
    for case in FIXTURE["highlight"]:
        assert highlight_word_in_sentence(case["sentence"], case["word"], case["span"]) == case["expected"]
