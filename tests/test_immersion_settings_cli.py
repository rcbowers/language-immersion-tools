"""immersion_settings CLI: set/show/check/wizard against a temporary settings file."""

from __future__ import annotations

import json

import pytest

import immersion_settings
from immersion_app.core import settings_store as store
from immersion_app.core.anki import AnkiSetupStatus


@pytest.fixture
def state(tmp_path, monkeypatch):
    path = tmp_path / "user.json"
    real_read, real_update = store.read_settings, store.update_settings
    monkeypatch.setattr(store, "USER_STATE_PATH", path)
    monkeypatch.setattr(store, "LEGACY_USER_STATE_PATH", tmp_path / "legacy.json")
    monkeypatch.setattr(store, "read_settings", lambda p=None: real_read(p or path))
    monkeypatch.setattr(store, "update_settings", lambda c, p=None: real_update(c, p or path))
    monkeypatch.setattr(immersion_settings, "read_settings", store.read_settings)
    monkeypatch.setattr(immersion_settings, "apply_pairs", lambda pairs, p=None: store.apply_pairs(pairs, p or path))
    return path


def test_parse_pairs():
    assert immersion_settings.parse_pairs(['deck=2025 Spanish Immersion', "Note-Type=Basic"]) == {
        "deck": "2025 Spanish Immersion",
        "note-type": "Basic",
    }
    with pytest.raises(ValueError):
        immersion_settings.parse_pairs(["deck"])


def test_set_saves_and_show_prints(state, capsys):
    assert immersion_settings.main(["set", "deck=2025 Spanish Immersion"]) == 0
    assert json.loads(state.read_text(encoding="utf-8"))["anki"]["deck_name"] == "2025 Spanish Immersion"
    capsys.readouterr()
    assert immersion_settings.main(["show"]) == 0
    assert "2025 Spanish Immersion" in capsys.readouterr().out


def test_set_with_bad_value_exits_2_and_writes_nothing(state, capsys):
    assert immersion_settings.main(["set", "theme=neon"]) == 2
    assert "error" in capsys.readouterr().err and not state.exists()


def test_check_reports_status(state, monkeypatch, capsys):
    monkeypatch.setattr(immersion_settings, "check_anki_setup", lambda s: AnkiSetupStatus(connected=True, deck_exists=True, note_type_exists=True))
    assert immersion_settings.main(["check"]) == 0
    monkeypatch.setattr(immersion_settings, "check_anki_setup", lambda s: AnkiSetupStatus(connected=True, message="deck 'X' not found"))
    assert immersion_settings.main(["check"]) == 1
    monkeypatch.setattr(immersion_settings, "check_anki_setup", lambda s: AnkiSetupStatus(connected=False))
    assert immersion_settings.main(["check"]) == 1
    assert "Can't reach Anki" in capsys.readouterr().out


def test_wizard_picks_from_anki_by_number_and_keeps_blank(state):
    options = lambda url: (["Default", "2025 Spanish Immersion"], {"Basic": ["Front", "Back"], "Cloze": ["Text", "Extra"]})
    # url, deck, note-type, sentence, translation, tags, learning, native, prefetch, auto-send, theme
    answers = iter(["", "2", "2", "1", "2", "", "", "", "", "", "", ""])
    out = []
    saved = immersion_settings.run_wizard(lambda prompt: next(answers), out.append, load_options=options)
    assert saved["anki"]["deck_name"] == "2025 Spanish Immersion"
    assert saved["anki"]["note_type"] == "Cloze"
    assert (saved["anki"]["sentence_field"], saved["anki"]["translation_field"]) == ("Text", "Extra")
    assert saved["preferences"]["learning_language"] == "es" and saved["preferences"]["prefetch_enabled"] is True


def test_wizard_reprompts_on_invalid_value(state):
    def offline(url):
        raise ConnectionError("closed")

    answers = iter(["", "D", "", "", "", "", "xx", "", "", "", "", "fr"])
    out = []
    saved = immersion_settings.run_wizard(lambda prompt: next(answers), out.append, load_options=offline)
    assert saved["preferences"]["learning_language"] == "fr" and saved["anki"]["deck_name"] == "D"
    assert any(line.startswith("Invalid") for line in out)
