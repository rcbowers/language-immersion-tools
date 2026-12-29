"""*Tools → Log immersion*: what is recorded, the draft, saving it to a folder of notes, and the settings page."""

from __future__ import annotations

from datetime import date, datetime

import pytest
from PySide6.QtCore import QRect
from PySide6.QtWidgets import QFileDialog

from immersion_app.core.immersion_log import vault as vault_module
from immersion_app.core.immersion_log.notes import HEADING
from immersion_app.core.immersion_log.tables import NoteTable
from immersion_app.core.immersion_log.target import NOTE, TABLE, VIDEO_TABLE, LogTarget, TableTarget, target_for
from immersion_app.core.mode import WorkspaceMode
from immersion_app.gui.controllers import immersion_log_controller as ilc
from immersion_app.gui.widgets.log_settings_panel import LogSettingsPanel
from tests.gui.test_main_window_smoke import window  # noqa: F401 (fixture)

TABLE_NOTE = "# Log\n\n| Date | Title | Minutes |\n| --- | --- | --- |\n"


@pytest.fixture(autouse=True)
def own_files(tmp_path, monkeypatch):
    monkeypatch.setattr(ilc, "RECORD_PATH", tmp_path / "state" / "immersion_log.json")
    monkeypatch.setattr(ilc, "find_vaults", lambda: [])
    monkeypatch.setattr(vault_module, "COPIES_DIR", tmp_path / "copies")


@pytest.fixture
def vault(tmp_path):
    folder = tmp_path / "vault"
    folder.mkdir()
    return folder


@pytest.fixture
def log(window, vault):  # noqa: F811
    window.user_data["preferences"].update(log_enabled=True, log_vault=str(vault))
    return window.immersion_log_controller


def _session(seconds=600, **changes):
    return {"file_path": "/b/roma.pdf", "file_type": "pdf", "start_time": datetime.now().isoformat(), "language": "es",
            "duration_seconds": seconds, "metadata": {"source_name": "Roma.pdf"}, **changes}


def _card(word, origin="screen", **changes):
    card = {"word": word, "sentence": f"La {word}.", "language": "es"}
    return {**card, "origin": origin, "queue_payload": card, **changes}


def _set_target(window, target):  # noqa: F811
    window.user_data["preferences"]["log_targets"] = {"es": target.to_dict()}


def test_nothing_is_recorded_until_it_is_switched_on(window):  # noqa: F811
    window.usage_tracker.time_recorded.emit(_session(), [1])
    window.anki_service.card_added.emit(_card("casa"))
    window.mining_controller.word_looked_up.emit("casa")
    assert window.immersion_log_controller.record.items == []
    window.command_bar.tools_button.log_action.trigger()
    dialog = window.settings_controller._dialog
    assert dialog.page_list.currentItem().text() == "Immersion log"
    dialog.reject()


def test_a_log_goes_into_a_note(window, log, vault, qtbot):  # noqa: F811
    window.usage_tracker.time_recorded.emit(_session(), [1, 2])
    log.open()
    dialog = log._dialog
    edit = dialog._edits[NOTE]
    assert "Material: Roma, pages 1-2 (2 pages, 10 min)" in edit.toPlainText()
    edit.setPlainText("My own words")
    dialog.save_button.click()
    qtbot.waitUntil(lambda: log._dialog is None)
    assert (vault / "Immersion log.md").read_text(encoding="utf-8") == "My own words\n"
    assert log.record.items == [] and "Immersion log.md" in window.status_state.message
    log.open()
    assert not log._dialog.empty_label.isHidden() and log._dialog.save_button.isHidden()
    log._dialog.reject()


def test_a_table_that_is_gone_doesnt_lose_or_repeat_anything(window, log, vault, qtbot):  # noqa: F811
    (vault / "t.md").write_text("empty", encoding="utf-8")
    table = TableTarget.of("t.md", NoteTable("Log", ("Date", "Title", "Minutes")))
    _set_target(window, LogTarget(to_table=True, table=table))
    window.usage_tracker.time_recorded.emit(_session(), [])
    log.open()
    log._dialog.save_button.click()
    qtbot.waitUntil(lambda: "is gone" in log._dialog.problem_label.text())
    assert list(log._dialog._edits) == [TABLE]  # the note is written
    (vault / "t.md").write_text(TABLE_NOTE, encoding="utf-8")
    log._dialog.save_button.click()
    qtbot.waitUntil(lambda: log._dialog is None)
    assert (vault / "t.md").read_text(encoding="utf-8") == TABLE_NOTE + f"| {date.today()} | Roma | 10 |\n"
    assert (vault / "Immersion log.md").read_text(encoding="utf-8").count("Roma") == 1


def test_a_missing_folder_is_said_before_saving_and_settings_keep_the_text(window, log, vault, qtbot):  # noqa: F811
    window.user_data["preferences"]["log_vault"] = ""
    window.usage_tracker.time_recorded.emit(_session(), [])
    log.open()
    qtbot.waitUntil(lambda: "Choose your vault folder" in log._dialog.problem_label.text())
    log._dialog._edits[NOTE].setPlainText("mine")
    log._dialog.settings_button.click()
    settings = window.settings_controller._dialog
    assert settings.parent() is log._dialog
    settings.log_panel.set_vault_folder(str(vault))
    settings.accept()
    assert log._dialog.problem_label.isHidden() and log._dialog._edits[NOTE].toPlainText() == "mine"
    log._dialog.save_button.click()
    qtbot.waitUntil(lambda: log._dialog is None)
    assert (vault / "Immersion log.md").read_text(encoding="utf-8") == "mine\n"


def test_words_and_cards_belong_to_what_is_open(window, log):  # noqa: F811
    window.usage_tracker.on_video_loaded("/f/Roma.mkv")
    window.mining_controller.word_looked_up.emit("casa")
    window.anki_service.card_added.emit(_card("casa", "viewer"))
    window.lookup_controller.word_looked_up.emit("mar")
    window.usage_tracker.on_screen_started("Zelda")
    window.screen_workspace_controller.controller.word_looked_up.emit("espada", "ja")
    window.anki_service.card_queued.emit(_card("", "screen"), "")
    window.anki_service.card_added.emit(_card("otra", "auto"))  # not mined here
    spanish, japanese = log.record.items
    assert {it.title: (it.translated, it.added) for it in spanish.materials.values()} == {
        "Roma": (["casa"], ["casa"]), "": (["mar"], []), "Zelda": ([], ["La ."])}
    assert japanese.materials["screen:Zelda"].translated == ["espada"]
    window.anki_service.card_removed.emit(_card("casa", "viewer"))
    assert spanish.materials[next(iter(spanish.materials))].added == []


def test_lookup_sources_can_be_books_subtitles_and_web_pages(window, log, monkeypatch):  # noqa: F811
    from immersion_app.core.lookup_service import SourceInfo

    for path, label, kind in (("/b/Roma.epub", "Roma.epub", "epub"), ("/f/Film.srt", "Film.srt", "srt"),
                              ("https://example.org/a", "An article", "url")):
        monkeypatch.setattr(window.lookup_state, "_source", SourceInfo(path, label, kind, 1))
        window.lookup_controller.word_looked_up.emit("mar")
    materials = log.record.items[0].materials
    assert [(it.title, it.kind) for it in materials.values()] == [
        ("Roma", "reading"), ("Film", "video"), ("An article", "reading")]


def test_cached_translations_count_as_looked_up(window, log, monkeypatch):  # noqa: F811
    monkeypatch.setattr(window.translation_service, "cached_translation", lambda _text: "house")
    monkeypatch.setattr(window.translation_service, "alternatives_async", lambda _text: None)
    window.mining_controller.request_translation("casa")
    assert log.record.items[0].materials["viewer"].translated == ["casa"]


def test_screen_miner_counts_time_under_its_title(window, monkeypatch):  # noqa: F811
    workspace, tracker = window.screen_workspace_controller, window.usage_tracker
    monkeypatch.setattr(workspace.settings, "save", lambda: None)
    monkeypatch.setattr(workspace.hotkey, "start", lambda _key: "")
    monkeypatch.setattr(workspace.paste_hotkey, "start", lambda _key: "")
    workspace.settings.title = "Zelda"
    workspace.enter()
    assert tracker.current_source == ("screen:Zelda", "screen", "Zelda")
    tracker._activity_buffer.clear()
    workspace.controller.line_requested.emit()
    assert tracker.is_currently_active()
    workspace.settings_controller.apply_own({"screen_title": "Celeste"})
    assert tracker.current_source[2] == "Celeste"
    window.mode_manager.set_mode(WorkspaceMode.WELCOME)
    assert tracker.current_source is None


def test_the_language_switch_reaches_the_tracker(window):  # noqa: F811
    assert window.usage_tracker._language == window.learning_language
    window.language_controller.set_learning("ja")
    assert window.usage_tracker._language == "ja"


# ---- settings -----------------------------------------------------------------------
@pytest.fixture
def panel(qtbot):
    panel = LogSettingsPanel()
    qtbot.addWidget(panel)
    panel.set_values({"log_enabled": True, "log_vault": "/v", "log_targets": {}}, "es", "Spanish")
    return panel


def test_each_language_keeps_its_own_settings(panel):
    assert panel.values()["log_targets"] == {}
    panel.set_language("ja", "Japanese")
    panel.note_edit.setText("日本語.md")
    panel.set_language("es", "Spanish")
    assert panel.note_edit.text() == "Immersion log.md"
    assert {code: target["note"] for code, target in panel.values()["log_targets"].items()} == {"ja": "日本語.md"}


def test_a_table_and_its_columns(panel):
    panel.table_checkbox.setChecked(True)
    twins = NoteTable("", ("x",))
    panel.set_tables(TABLE, "t.md", [NoteTable("A", ("Date", "Notes")), twins, twins, NoteTable("B", ("Title",))])
    form = panel.tables[TABLE]
    assert [form.table_combo.itemText(index) for index in range(form.table_combo.count())] == ["A", "B"]
    combo, edit = form._cells[1]
    combo.setCurrentIndex(combo.findData("text"))
    edit.setText("read")
    target = target_for(panel.values(), "es")
    assert [(cell.value, cell.text) for cell in target.table.cells] == [("date", ""), ("text", "read")]
    form.table_combo.setCurrentIndex(1)
    form.table_combo.activated.emit(1)
    assert target_for(panel.values(), "es").table.table.label == "B"
    assert target_for(panel.values(), "es").parts() == (NOTE, TABLE)
    panel.set_tables(TABLE, "t.md", [twins, twins])
    assert form.target() is None and "label of its own" in form.note_label.text()


def test_rows_that_are_not_needed_are_hidden(panel):
    panel.show()
    assert not panel.heading_edit.isVisible() and not panel.tables[TABLE].isVisible()
    panel.place_combo.setCurrentIndex(panel.place_combo.findData(HEADING))
    panel.table_checkbox.setChecked(True)
    panel.video_checkbox.setChecked(True)
    assert panel.heading_edit.isVisible() and panel.tables[VIDEO_TABLE].isVisible()
    panel.enabled_checkbox.setChecked(False)
    assert not panel.vault_combo.isVisible()


def test_a_suggested_vault_is_only_kept_when_the_log_is_on(panel):
    panel.set_values({}, "es", "Spanish")
    panel.set_known_vaults(["/home/me/notes"])
    assert panel.values()["log_vault"] == ""
    panel.enabled_checkbox.setChecked(True)
    assert panel.values()["log_vault"] == "/home/me/notes"


def test_choosing_a_note_and_a_table(window, log, vault, qtbot, monkeypatch):  # noqa: F811
    (vault / "Logs").mkdir()
    (vault / "Logs" / "t.md").write_text(TABLE_NOTE, encoding="utf-8")
    window._open_settings("log")
    panel = window.settings_controller._dialog.log_panel
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_args: (str(vault / "Logs" / "t.md"), ""))
    panel.browse_note_requested.emit(NOTE)
    assert panel.note_edit.text() == "Logs/t.md"
    panel.browse_note_requested.emit(TABLE)
    qtbot.waitUntil(lambda: panel.tables[TABLE].target() is not None)
    assert panel.tables[TABLE].target() == TableTarget.of("Logs/t.md", NoteTable("Log", ("Date", "Title", "Minutes")))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_args: (str(vault.parent / "x.md"), ""))
    panel.browse_note_requested.emit(NOTE)
    assert "inside the vault" in panel.problem_label.text()
    window.settings_controller._dialog.accept()
    assert target_for(window.user_data["preferences"], "es").note == "Logs/t.md"


def test_both_windows_fit_a_small_screen(window, log, qtbot):  # noqa: F811
    window._open_settings("log")
    settings = window.settings_controller._dialog
    settings.log_panel.table_checkbox.setChecked(True)
    page = settings._pages.currentWidget()
    assert settings.log_panel.minimumSizeHint().width() <= page.viewport().width()
    settings.reject()
    window.usage_tracker.time_recorded.emit(_session(), [])
    log.open()
    assert QRect(0, 0, 1280, 670).contains(QRect(0, 0, *log._dialog.minimumSizeHint().toTuple()))
    log._dialog.reject()
