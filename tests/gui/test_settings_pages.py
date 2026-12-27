"""Settings pages, language profiles in the dialog, changeable shortcuts and the language button."""

from __future__ import annotations

import pytest
from PySide6.QtGui import QKeySequence

from immersion_app.core import anki
from immersion_app.core.anki import AnkiSettings
from immersion_app.gui.widgets.screen_miner_settings_dialog import ScreenMinerSettingsDialog
from immersion_app.gui.widgets.settings_dialog import SettingsDialog
from tests.gui.test_main_window_smoke import window  # noqa: F401 (fixture)

LANGUAGES = [("es", "Spanish"), ("ja", "Japanese"), ("en", "English")]


@pytest.fixture(autouse=True)
def restore():
    previous = anki.get_anki_settings()
    yield
    anki.configure_anki(previous)


@pytest.fixture
def dialog(qtbot):
    dialog = SettingsDialog(languages=LANGUAGES, data_folder="/tmp/data")
    qtbot.addWidget(dialog)
    profiles = {code: AnkiSettings(deck_name=f"Deck {code}").to_dict() for code, _ in LANGUAGES}
    dialog.set_values({"anki": profiles["es"], "anki_profiles": profiles, "learning_language": "es",
                       "native_language": "en", "theme_mode": "light"})
    return dialog


def _choose(dialog, code):
    dialog.learning_combo.setCurrentIndex(dialog.learning_combo.findData(code))


def test_the_anki_page_follows_the_language(dialog):
    _choose(dialog, "ja")
    assert dialog.deck_combo.currentText() == "Deck ja" and "Japanese" in dialog.anki_note.text()
    dialog.deck_combo.setEditText("日本語")
    _choose(dialog, "es")
    values = dialog.values()
    assert values["anki"]["deck_name"] == "Deck es"
    assert values["anki_profiles"]["ja"]["deck_name"] == "日本語"
    _choose(dialog, "ja")
    assert dialog.values()["anki"]["deck_name"] == "日本語"


def test_only_looking_at_a_language_changes_nothing(dialog):
    _choose(dialog, "ja")
    _choose(dialog, "es")
    assert dialog.values()["anki_profiles"] == {}


def test_two_actions_with_the_same_keys_give_a_warning(dialog):
    editor = dialog.shortcut_editor
    assert editor.overrides() == {} and editor.conflict_label.isHidden()
    editor.edits["open"].setKeySequence(QKeySequence("Ctrl+E"))
    assert "Open a file" in editor.conflict_label.text() and not editor.conflict_label.isHidden()
    assert "⚠" in dialog.page_list.item(dialog._page_names.index("shortcuts")).text()
    editor.reset_button.click()
    assert editor.overrides() == {} and editor.conflict_label.isHidden()


def test_screen_miner_opens_its_own_page(qtbot):
    dialog = ScreenMinerSettingsDialog(languages=LANGUAGES, data_folder="/tmp/data")
    qtbot.addWidget(dialog)
    shown = [n for i, n in enumerate(dialog._page_names) if not dialog.page_list.item(i).isHidden()]
    assert shown == ["general", "languages", "anki", "translation", "screen-miner"]
    assert dialog.page_list.currentItem().text() == "Screen Miner"


def test_switching_language_from_the_top_bar(window):  # noqa: F811
    button = window.command_bar.language_button
    window.settings_controller.apply({**window.settings_controller.current_values(),
                                      "anki": AnkiSettings(deck_name="Español").to_dict()})
    button.language_actions["ja"].trigger()
    assert window.learning_language == "ja" and button.text().startswith("Japanese")
    assert button.language_actions["ja"].isChecked() and not button.language_actions["es"].isChecked()
    assert anki.get_anki_settings().deck_name == "Language Immersion Tools::Japanese"
    assert anki.get_anki_settings("es").deck_name == "Español"
    button.language_actions["es"].trigger()
    assert anki.get_anki_settings().deck_name == "Español"
    assert not button.language_actions["en"].isVisible()  # translations are in English


def test_the_dialog_saves_everything_at_once(window):  # noqa: F811
    """Changing language and both decks in one go must not mix them up."""
    controller = window.settings_controller
    controller.apply({
        **controller.current_values(), "learning_language": "ja",
        "anki": AnkiSettings(deck_name="日本語").to_dict(),
        "anki_profiles": {"es": AnkiSettings(deck_name="Español").to_dict()},
        "shortcuts": {"find": "Ctrl+G"}, "hotkey": "Alt+L",
    })
    assert window.user_data["anki"]["deck_name"] == "日本語"
    assert anki.get_anki_settings("es").deck_name == "Español"
    assert window.shortcuts.actions["find"].shortcut().toString() == "Ctrl+G"
    assert window.shortcuts.actions["open"].shortcut().toString() == "Ctrl+O"
    assert window.screen_workspace_controller.settings.hotkey == "Alt+L"
    controller.apply({**controller.current_values(), "hotkey": "L"})  # would fire while typing
    assert window.screen_workspace_controller.settings.hotkey == "Alt+L"
