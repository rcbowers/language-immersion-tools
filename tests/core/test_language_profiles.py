"""Every learning language has its own deck and card format."""

import json

import pytest

from immersion_app.core import anki, anki_service, settings_store, user_data
from immersion_app.core.anki import AnkiSettings
from immersion_app.core.language_profiles import activate_profiles, get_profile, load_profiles, set_profile, switch_language
from immersion_app.core.shortcut_specs import SHORTCUTS, clean_overrides, conflicts, parse_overrides


@pytest.fixture(autouse=True)
def restore():
    previous = anki.get_anki_settings()
    yield
    anki.configure_anki(previous)


@pytest.fixture
def data():
    data = user_data.default_user_data()
    data["anki"] = AnkiSettings(deck_name="2025 Spanish", note_type="Cloze", tags=("mine",)).to_dict()
    return data


def test_switching_back_and_forth_keeps_each_deck(data):
    switch_language(data, "ja")
    assert data["preferences"]["learning_language"] == "ja"
    japanese = AnkiSettings.from_dict(data["anki"])
    assert japanese.deck_name == "Language Immersion Tools::Japanese"
    assert (japanese.note_type, japanese.tags) == ("Cloze", ("mine",))  # a good start

    set_profile(data, "ja", japanese.with_changes(deck_name="日本語", note_type="Basic"))
    switch_language(data, "es")
    assert data["anki"]["deck_name"] == "2025 Spanish" and data["anki"]["note_type"] == "Cloze"
    assert get_profile(data, "ja").deck_name == "日本語"
    switch_language(data, "ja")
    assert data["anki"]["deck_name"] == "日本語" and list(data["anki_by_language"]) == ["es"]


def test_the_anki_address_is_shared(data):
    switch_language(data, "ja")
    data["anki"]["connect_url"] = "http://localhost:9999"
    assert get_profile(data, "es").connect_url == "http://localhost:9999"


def test_old_settings_files_keep_their_deck(tmp_path, monkeypatch):
    path = tmp_path / "user.json"
    path.write_text(json.dumps({"preferences": {"learning_language": "fr"}, "anki": {"deck_name": "Français"}}))
    monkeypatch.setattr(user_data, "USER_STATE_PATH", path)
    loaded = user_data.load_user_data()
    assert loaded["anki"]["deck_name"] == "Français" and loaded["anki_by_language"] == {}
    assert load_profiles({"xx": {}, "ja": "no", "es": {"deck_name": "E"}})["es"]["deck_name"] == "E"
    assert set(load_profiles({"xx": {}, "ja": "no", "es": {}})) == {"es"}


def test_a_waiting_card_goes_to_the_deck_of_its_language(data, monkeypatch):
    switch_language(data, "ja")
    activate_profiles(data)
    notes = []
    monkeypatch.setattr(anki, "anki_connect_invoke", lambda action, note, **_: notes.append(note) or 1)
    cards = [{"word": "gato", "sentence": "El gato", "translation": "cat", **extra} for extra in ({"language": "es"}, {})]
    assert anki_service.process_entries(cards) == (cards, [])
    assert [note["deckName"] for note in notes] == ["2025 Spanish", "Language Immersion Tools::Japanese"]


def test_a_missing_deck_only_holds_up_its_own_language(monkeypatch):
    def add(sentence, word, translation, language=""):
        if language == "ja":
            raise RuntimeError("deck was not found: 日本語")

    monkeypatch.setattr(anki_service, "add_anki_card", add)
    cards = [{"word": w, "sentence": w, "translation": "t", "language": lang}
             for w, lang in (("猫", "ja"), ("犬", "ja"), ("gato", "es"))]
    sent, unsent = anki_service.process_entries(cards)
    assert [card["word"] for card in sent] == ["gato"]
    assert [card["word"] for card in unsent] == ["猫", "犬"] and all("auto_send" not in card for card in unsent)


def test_the_settings_cli_switches_language_too(tmp_path):
    path = tmp_path / "user.json"
    settings_store.apply_pairs({"deck": "Mi mazo"}, path)
    saved = settings_store.apply_pairs({"learning-language": "ja", "deck": "日本語"}, path)
    assert saved["anki"]["deck_name"] == "日本語" and saved["anki_by_language"]["es"]["deck_name"] == "Mi mazo"
    assert settings_store.apply_pairs({"learning-language": "es"}, path)["anki"]["deck_name"] == "Mi mazo"


# --- shortcuts -------------------------------------------------------------


def test_the_usual_keys_are_written_the_way_qt_writes_them_and_do_not_clash():
    from PySide6.QtGui import QKeySequence
    portable = QKeySequence.SequenceFormat.PortableText
    assert [QKeySequence(s.keys, portable).toString(portable) for s in SHORTCUTS] == [s.keys for s in SHORTCUTS]
    assert conflicts({}) == [] and len({s.id for s in SHORTCUTS}) == len(SHORTCUTS)


def test_conflicts_only_count_where_both_work():
    assert conflicts({"replay-subtitle": "Ctrl+F"}) == []  # Find is for reading
    clash, = conflicts({"replay-subtitle": "Ctrl+E"})
    assert {spec.id for spec in clash} == {"replay-subtitle", "edit-card"}
    assert conflicts({"replay-subtitle": "", "back": ""}) == []


def test_only_changed_keys_are_kept(tmp_path):
    assert clean_overrides({"find": "Ctrl+F", "open": "Ctrl+P", "close": "X", "nope": "Y", "add-card": 3}) == {"open": "Ctrl+P"}
    assert parse_overrides("open=Ctrl+P zoom-in=Ctrl+= find=") == {"open": "Ctrl+P", "find": ""}
    for bad in ("nope=A", "open", "close=X", "open=Ctrl+E"):
        with pytest.raises(ValueError):
            parse_overrides(bad)
    path = tmp_path / "user.json"
    saved = settings_store.apply_pairs({"shortcuts": "open=Ctrl+P"}, path)
    assert saved["preferences"]["shortcuts"] == {"open": "Ctrl+P"}
