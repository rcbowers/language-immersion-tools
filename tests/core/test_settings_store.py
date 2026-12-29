"""settings_store: validation and non-destructive read/modify/write of the shared settings file."""

from __future__ import annotations

import json

import pytest

from immersion_app.core import settings_store as store


def test_parse_setting_validates_and_normalizes():
    assert store.parse_setting("deck", "  2025 Spanish Immersion ") == ("anki", "deck_name", "2025 Spanish Immersion")
    assert store.parse_setting("tags", "a, b  c") == ("anki", "tags", ["a", "b", "c"])
    assert store.parse_setting("learning-language", "FR") == ("preferences", "learning_language", "fr")
    assert store.parse_setting("prefetch", "off") == ("preferences", "prefetch_enabled", False)
    assert "translation-mode" not in store.SETTING_SPECS


@pytest.mark.parametrize(
    "key,value",
    [("nope", "x"), ("deck", "  "), ("learning-language", "xx"), ("translation-mode", "carrier-pigeon"),
     ("prefetch", "maybe"), ("theme", "neon")],
)
def test_parse_setting_rejects_bad_input(key, value):
    with pytest.raises(ValueError):
        store.parse_setting(key, value)


def test_update_preserves_everything_else_in_the_file(tmp_path):
    path = tmp_path / "state" / "user.json"
    path.parent.mkdir()
    path.write_text(json.dumps({
        "analytics": {"cards_added_total": 42},
        "recent_files": ["a.pdf"],
        "preferences": {"learning_language": "es", "video_playback_speed": 1.5},
        "anki": {"deck_name": "Old", "note_type": "Basic"},
    }), encoding="utf-8")
    saved = store.apply_pairs({"deck": "2025 Spanish Immersion", "native-language": "it"}, path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["analytics"]["cards_added_total"] == 42 and raw["recent_files"] == ["a.pdf"]
    assert raw["preferences"]["video_playback_speed"] == 1.5 and raw["preferences"]["native_language"] == "it"
    assert raw["anki"]["deck_name"] == "2025 Spanish Immersion" and raw["anki"]["note_type"] == "Basic"
    assert saved["anki"]["deck_name"] == "2025 Spanish Immersion"
    assert not path.with_suffix(".tmp").exists()


def test_invalid_pair_writes_nothing(tmp_path):
    path = tmp_path / "user.json"
    with pytest.raises(ValueError):
        store.apply_pairs({"deck": "Fine", "theme": "neon"}, path)
    assert not path.exists()


def test_missing_file_is_created_with_defaults(tmp_path):
    path = tmp_path / "new" / "user.json"
    store.apply_pairs({"deck": "D"}, path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["anki"]["deck_name"] == "D" and "analytics" in raw and "lookup" in raw


def test_read_settings_fills_defaults(tmp_path):
    path = tmp_path / "user.json"
    path.write_text("{}", encoding="utf-8")
    settings = store.read_settings(path)
    assert settings["anki"]["deck_name"] and settings["preferences"]["learning_language"] == "es"
    flat = store.flatten(settings)
    assert set(flat) == set(store.SETTING_SPECS)


def test_the_log_settings_are_those_of_the_language(tmp_path):
    path = tmp_path / "user.json"
    store.apply_pairs({"learning-language": "ja", "log": "on", "log-note": "Daily/{date}.md", "log-format": r"a\nb", "screen-idle": "15"}, path)
    saved = store.apply_pairs({"log-place": "heading"}, path)
    assert saved["preferences"]["log_enabled"] is True and saved["preferences"]["screen_idle_minutes"] == 15
    assert list(saved["preferences"]["log_targets"]) == ["ja"]
    assert (saved["log"]["note"], saved["log"]["place"], saved["log"]["template"]) == ("Daily/{date}.md", "heading", "a\nb")
    assert store.apply_pairs({"learning-language": "es"}, path)["log"]["note"] == "Immersion log.md"
