"""Tokenizer, card building, selection state, hotkey parsing and highlighting."""

import gc
import time

import sys

import pytest

from immersion_app.core import anki, anki_service
from immersion_app.core.screen_miner_service import build_card, gloss_query, join_lines, pasted_line, translation_blocks
from immersion_app.core.screen_miner_settings import ScreenMinerSettings, parse_hotkey
from immersion_app.core.screen_miner_state import ScreenMinerState
from immersion_app.core.tokenizer import tokenize


def _words(line, language):
    return [token.text for token in tokenize(line, language)]


def test_spanish_tokens_keep_offsets_and_skip_punctuation():
    line = "¿Dónde está\nel niño?"
    tokens = tokenize(line, "es")
    assert [t.text for t in tokens] == ["Dónde", "está", "el", "niño"]
    assert all(line[t.start:t.end] == t.text for t in tokens)


def test_french_elision_splits_and_english_contraction_does_not():
    assert _words("l'école", "fr") == ["l'", "école"]
    assert _words("don't stop", "en") == ["don't", "stop"]


def test_japanese_words_carry_dictionary_forms():
    pytest.importorskip("fugashi")
    pytest.importorskip("unidic_lite")
    line = "映画を見ました。"
    tokens = tokenize(line, "ja")
    assert "".join(t.text for t in tokens) == "映画を見ました"
    assert all(line[t.start:t.end] == t.text for t in tokens)
    verb = next(i for i, t in enumerate(tokens) if t.text == "見")
    assert gloss_query(line, tokens, (verb, verb), "ja") == "見る"


def test_chinese_is_split_into_words(monkeypatch):
    assert _words("你好，朋友。", "zh") == ["你好", "朋友"]
    monkeypatch.setitem(sys.modules, "rjieba", None)  # not installed
    assert _words("你好。", "zh") == ["你", "好"]


def test_join_lines_depends_on_script():
    assert join_lines("el niño\n corrió", "es") == "el niño corrió"
    assert join_lines("映画を\n見た", "ja") == "映画を見た"


def test_card_marks_only_the_chosen_occurrence():
    line = "Voy a casa\na pie"
    tokens = tokenize(line, "es")
    second_a = [i for i, t in enumerate(tokens) if t.text == "a"][1]
    card = build_card(line, tokens, (second_a, second_a), language="es", line_translation="x", gloss="on")
    assert (card.sentence, card.word, card.translation) == ("Voy a casa a pie", "a", "on")
    assert card.word_span == (11, 12)
    assert anki.highlight_word_in_sentence(card.sentence, card.word, card.word_span) == (
        'Voy a casa <span style="color: red;">[a]</span> pie'
    )


def test_card_for_a_phrase_across_lines():
    line = "se dio\ncuenta ya"
    tokens = tokenize(line, "es")
    card = build_card(line, tokens, (1, 2), language="es", line_translation="", gloss="realised")
    assert card.word == "dio cuenta"
    assert card.sentence[slice(*card.word_span)] == "dio cuenta"


def test_sentence_card_without_a_selection():
    line = "Voy a casa"
    card = build_card(line, tokenize(line, "es"), None, language="es", line_translation="I go home", gloss="")
    assert (card.word, card.translation, card.word_span) == ("", "I go home", None)
    assert anki.highlight_word_in_sentence(card.sentence, card.word) == "Voy a casa"


def test_highlight_escapes_html_and_ignores_a_stale_span():
    assert anki.highlight_word_in_sentence("a<b", "") == "a&lt;b"
    stale = anki.highlight_word_in_sentence("un gato", "gato", (0, 2))
    assert stale == 'un <span style="color: red;">[gato]</span>'


def test_queued_cards_keep_the_word_span(monkeypatch):
    calls = []
    monkeypatch.setattr(anki_service, "add_anki_card", lambda *args, **kwargs: calls.append(kwargs))
    service = anki_service.AnkiService()
    entry = service.build_queue_payload(
        word="a", sentence="a a", translation="t", source_name="s", source_type="screen", location="", word_span=(2, 3)
    )
    anki_service.QueueProcessTask([entry]).run()
    assert calls == [{"word_span": [2, 3]}]


def test_state_selection_extends_and_toggles():
    state = ScreenMinerState()
    line = "uno dos tres"
    state.set_line(line, tokenize(line, "es"), "es")
    state.step(1)
    assert state.selection == (0, 0)
    state.step(1, extend=True)
    state.step(1, extend=True)
    assert state.selection == (0, 2)
    state.select(1)
    assert state.selection == (1, 1) and state.glossing
    state.select(1)
    assert state.selection is None
    state.step(-1)
    assert state.selection == (2, 2)


@pytest.mark.parametrize(
    "hotkey, expected",
    [
        ("Ctrl+Shift+Space", (("ctrl", "shift"), "space")),
        ("Alt+L", (("alt",), "l")),
        ("F9", ((), "F9")),
        ("Super+Page Up", (("super",), "Prior")),
    ],
)
def test_hotkey_parsing(hotkey, expected):
    assert parse_hotkey(hotkey) == expected


@pytest.mark.parametrize("hotkey", ["L", "Shift+L", "Space", "Ctrl+", "Hyper+L", "Ctrl+Ctrl+L", "Ctrl+banana"])
def test_hotkeys_that_would_hijack_typing_or_are_unknown_are_rejected(hotkey):
    with pytest.raises(ValueError):
        parse_hotkey(hotkey)


def test_settings_round_trip_and_tolerate_garbage(tmp_path):
    path = tmp_path / "screen_miner.json"
    ScreenMinerSettings(hotkey="Alt+L", geometry=[1, 2, 3, 4]).save(path)
    assert ScreenMinerSettings.load(path) == ScreenMinerSettings("Alt+L", [1, 2, 3, 4])
    path.write_text("[not json", encoding="utf-8")
    assert ScreenMinerSettings.load(path) == ScreenMinerSettings()


def test_add_result_survives_a_busy_ui_thread(qtbot, monkeypatch):
    """The task is destroyed before the UI thread handles its signal; the result must still arrive."""
    monkeypatch.setattr(anki_service, "add_anki_card", lambda *args, **kwargs: 1)
    service = anki_service.AnkiService()
    received = []
    service.card_added.connect(received.append)
    for _ in range(10):
        service.add_card_async("a", "b", "c")
    time.sleep(0.3)  # the workers finish while nothing is processing events
    gc.collect()
    qtbot.waitUntil(lambda: len(received) == 10, timeout=2000)


def test_each_sentence_is_translated_and_typed_lines_are_kept():
    text = "¿Dónde estás? Te busqué.\nEl Sr. García\nno está… creo."
    assert translation_blocks(text, "es", split_lines=True) == [
        ["¿Dónde estás?", "Te busqué."], ["El Sr. García"], ["no está… creo."],
    ]
    # A captured subtitle wrapped over two lines is one sentence.
    assert translation_blocks("Fui a ver a\nMaría ayer.", "es", split_lines=False) == [["Fui a ver a María ayer."]]
    assert translation_blocks("- ¿Vienes?\n- No.", "es", split_lines=False) == [["- ¿Vienes?"], ["- No."]]
    assert translation_blocks("どこ？ここだ。\nうん", "ja", split_lines=True) == [["どこ？", "ここだ。"], ["うん"]]


def test_pasted_text_goes_on_one_line():
    assert pasted_line(" No creo que a nadie \r\n\n le importe\u2028eso.\n") == "No creo que a nadie le importe eso."
    assert pasted_line("- ¿Vienes?\n- No.") == "- ¿Vienes? - No."
    assert pasted_line("映画を\n見た") == "映画を見た"
    assert pasted_line(" \n ") == ""
