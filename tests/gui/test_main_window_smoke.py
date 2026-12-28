"""Smoke test for the real main window (offscreen Qt, no Anki, no network).

``main_window.py`` is a known problem file; one construct/show/close test covers most of
its start-up code and guards the creation-order ``hasattr`` checks. Logic extracted from
the window later should get its own tests (see AGENTS.md).
"""

from __future__ import annotations

import json

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication

from immersion_app.core.anki import AnkiSetupStatus
from immersion_app.core import user_data
from immersion_app.core.anki_service import AnkiService
from immersion_app.core.mode import WorkspaceMode
from immersion_app.core.translation_service import TranslationService
from immersion_app.gui import main_window as mw
from immersion_app.gui.controllers import word_highlight_controller as whc


class _OfflineAnkiService(AnkiService):
    """Real signals and state, but never talks to AnkiConnect."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.refresh_calls = 0

    def refresh_connection(self, quiet: bool = False) -> None:
        self.refresh_calls += 1
        self.status_check_started.emit(self.refresh_calls)


class _FakeAvailabilityTranslationService(TranslationService):
    """Availability probes answer instantly from a dict instead of touching the network."""

    probe_result = {"online": True, "offline": False}

    def check_availability_async(self) -> None:
        self._on_availability_checked(dict(type(self).probe_result))


@pytest.fixture
def window(qtbot, tmp_path, monkeypatch):
    state_path = tmp_path / "state" / "user.json"
    state_path.parent.mkdir()
    state_path.write_text(json.dumps({"recent_files": []}), encoding="utf-8")  # not a new user: no setup
    monkeypatch.setattr(user_data, "USER_STATE_PATH", state_path)
    monkeypatch.setattr(user_data, "LEGACY_USER_STATE_PATH", tmp_path / "legacy.json")
    monkeypatch.setattr(mw, "AnkiService", _OfflineAnkiService)
    monkeypatch.setattr(mw, "TranslationService", _FakeAvailabilityTranslationService)
    monkeypatch.setattr(whc, "load_snapshot", lambda: set())
    monkeypatch.setattr(whc, "save_snapshot", lambda words: None)
    _FakeAvailabilityTranslationService.probe_result = {"online": True, "offline": False}
    win = mw.UnifiedSentenceMinerWindow()
    qtbot.addWidget(win)
    win._state_path = state_path
    yield win
    win._block_detector.stop()


def _wait_for_startup(qtbot, win):
    qtbot.waitUntil(lambda: win._startup_overlay is None, timeout=5000)


def test_window_constructs_shows_and_starts_in_welcome_mode(qtbot, window):
    window.show()
    _wait_for_startup(qtbot, window)
    assert window.isVisible()
    assert window.mode_manager.current_mode == WorkspaceMode.WELCOME
    assert window.windowTitle() == "Language Immersion Tools"
    assert window.anki_service.refresh_calls == 1  # status checked once at start, not per widget


def test_all_controllers_are_wired(window):
    for name in (
        "mining_controller", "pdf_controller", "video_controller", "workspace_controller",
        "analytics_controller", "settings_controller", "command_bar", "subtitle_label", "transport_bar",
    ):
        assert getattr(window, name) is not None, name


def test_close_event_flushes_user_data(qtbot, window):
    window.show()
    _wait_for_startup(qtbot, window)
    window.user_data["analytics"]["cards_added_total"] = 7
    window.close()
    assert window._state_path.exists()
    saved = json.loads(window._state_path.read_text(encoding="utf-8"))
    assert saved["analytics"]["cards_added_total"] == 7
    assert saved["last_session"]["pdf_path"] == "" and saved["last_session"]["video_path"] == ""
    assert not window._state_path.with_suffix(".tmp").exists()


@pytest.mark.parametrize("status, button", [
    (AnkiSetupStatus(connected=True, note_type_exists=True), "Create deck"),
    (AnkiSetupStatus(connected=False, anki_running=True), "Get add-on"),
    (AnkiSetupStatus(connected=True, deck_exists=True, note_type_exists=True), ""),
])
def test_start_page_says_what_anki_needs_without_cutting_it_off(qtbot, window, status, button):
    window.resize(1366, 768)
    window.show()
    _wait_for_startup(qtbot, window)
    window.anki_service.setup_status = status
    window.anki_setup_controller._on_status_changed(status)
    row = window.welcome_page.getting_started_panel.anki_step
    assert row.button.isVisible() is bool(button) and row.button.text() == button
    qtbot.waitUntil(lambda: row.text.height() >= row.text.heightForWidth(row.text.width()), timeout=2000)
    assert ("Create deck" == button) == ("Deck missing" in window.pdf_status_bar.anki_status_label.text())


def test_translation_policy_is_automatic(qtbot, window):
    _wait_for_startup(qtbot, window)
    assert window.translation_service.translation_mode == "auto"
    assert window.user_data["preferences"]["translation_mode"] == "auto"


def test_saved_translation_mode_is_used_at_startup(qtbot, tmp_path, monkeypatch):
    """*Offline only* must hold from the first translation on."""
    state_path = tmp_path / "state" / "user.json"
    state_path.parent.mkdir(parents=True)
    state_path.write_text(json.dumps({"preferences": {"translation_mode": "offline"}}), encoding="utf-8")
    monkeypatch.setattr(user_data, "USER_STATE_PATH", state_path)
    monkeypatch.setattr(user_data, "LEGACY_USER_STATE_PATH", tmp_path / "legacy.json")
    monkeypatch.setattr(mw, "AnkiService", _OfflineAnkiService)
    monkeypatch.setattr(mw, "TranslationService", _FakeAvailabilityTranslationService)
    monkeypatch.setattr(whc, "load_snapshot", lambda: set())
    _FakeAvailabilityTranslationService.probe_result = {"online": True, "offline": False}
    win = mw.UnifiedSentenceMinerWindow()
    qtbot.addWidget(win)
    try:
        assert win.translation_service.translation_mode == "offline"
    finally:
        win._block_detector.stop()


def test_lookup_mode_opens_from_landing_page_and_returns(qtbot, window):
    window.show()
    _wait_for_startup(qtbot, window)
    window.welcome_page.launcher.lookup_button.click()
    assert window.mode_manager.current_mode == WorkspaceMode.LOOKUP
    assert window.workspace_stack.currentWidget() is window.lookup_page
    window.lookup_page.back_button.click()
    assert window.mode_manager.current_mode == WorkspaceMode.WELCOME
    assert window.workspace_stack.currentWidget() is window.welcome_page


def test_add_now_shortcut_routes_to_lookup_panel_in_lookup_mode(qtbot, window):
    window.show()
    _wait_for_startup(qtbot, window)
    window.mode_manager.set_mode(WorkspaceMode.LOOKUP)
    with qtbot.waitSignal(window.lookup_page.add_requested):
        window._add_now()


def test_launcher_routes_local_modes(qtbot, window, monkeypatch):
    window.show()
    _wait_for_startup(qtbot, window)
    choices = []
    monkeypatch.setattr(window.workspace_controller, "open_content_dialog", choices.append)
    window.welcome_page.launcher.video_button.click()
    window.welcome_page.launcher.document_button.click()
    assert choices == ["video", "document"]


def test_screen_miner_shares_services_and_returns_to_launcher(qtbot, window, monkeypatch):
    window.show()
    _wait_for_startup(qtbot, window)
    screen = window.screen_workspace_controller
    hotkeys = []
    monkeypatch.setattr(screen.hotkey, "start", lambda key: hotkeys.append(key) or "")
    monkeypatch.setattr(screen.hotkey, "stop", lambda: hotkeys.append("stopped"))
    paste_hotkeys = []
    monkeypatch.setattr(screen.paste_hotkey, "start", lambda key: paste_hotkeys.append(key) or "")
    monkeypatch.setattr(screen.paste_hotkey, "stop", lambda: paste_hotkeys.append("stopped"))
    monkeypatch.setattr(type(screen.settings), "save", lambda self: None)
    window.welcome_page.launcher.screen_button.click()
    assert window.mode_manager.current_mode == WorkspaceMode.SCREEN
    assert screen.window.isVisible() and not window.isVisible()
    assert screen.controller.anki_service is window.anki_service
    assert screen.controller.translator is window.translation_service
    screen.window.mode_button.mode_actions[WorkspaceMode.WELCOME].trigger()
    assert window.mode_manager.current_mode == WorkspaceMode.WELCOME
    assert window.isVisible() and not screen.window.isVisible()
    assert hotkeys == [screen.settings.hotkey, "stopped"]
    assert paste_hotkeys == ["Ctrl+Alt+V", "stopped"]
    window.welcome_page.launcher.screen_button.click()
    screen.window.close()
    assert window.isVisible() and not screen.window.isVisible()


def test_global_paste_hotkey_fills_screen_miner_and_reports_when_taken(qtbot, window, monkeypatch):
    screen = window.screen_workspace_controller
    monkeypatch.setattr(screen.hotkey, "start", lambda key: "")
    monkeypatch.setattr(screen.paste_hotkey, "start", lambda key: "another program already uses it")
    monkeypatch.setattr(screen.controller, "_run", lambda *args: None)  # no translation
    screen._active = True
    screen.apply_settings()
    screen._active = False
    assert "Ctrl+Alt+V unavailable" in screen.state.status and screen.state.status_kind == "warning"
    QGuiApplication.clipboard().setText("Hola mundo")
    screen.paste_hotkey.triggered.emit()
    assert screen.state.line == "Hola mundo"


def test_saved_document_is_offered_on_launcher_without_opening(qtbot, tmp_path, monkeypatch):
    book = tmp_path / "book.epub"
    book.touch()
    state_path = tmp_path / "user.json"
    state_path.write_text(json.dumps({"last_session": {
        "content_type": "pdf", "pdf_path": str(book), "page_index": 4,
        "chapter": 2, "chapter_page": 1,
    }}))
    monkeypatch.setattr(user_data, "USER_STATE_PATH", state_path)
    monkeypatch.setattr(user_data, "LEGACY_USER_STATE_PATH", tmp_path / "legacy.json")
    monkeypatch.setattr(mw, "AnkiService", _OfflineAnkiService)
    monkeypatch.setattr(mw, "TranslationService", _FakeAvailabilityTranslationService)
    monkeypatch.setattr(whc, "load_snapshot", lambda: set())
    window = mw.UnifiedSentenceMinerWindow()
    qtbot.addWidget(window)
    try:
        window.show()
        _wait_for_startup(qtbot, window)
        assert window.mode_manager.current_mode == WorkspaceMode.WELCOME
        assert window.pdf_service.doc is None
        entry = window.user_data["recent_files"][0]
        assert entry["path"] == str(book)
        assert (entry["page_index"], entry["chapter"], entry["chapter_page"]) == (4, 2, 1)
        button = window.welcome_page.launcher.continue_button
        assert button.isVisible() and button.title_label.text() == "Continue: book.epub"
        assert button.description_label.text().startswith("Page 5")
    finally:
        window._block_detector.stop()


def test_screen_miner_collapses_to_an_edge_tab_and_back(qtbot, window, monkeypatch):
    screen = window.screen_workspace_controller
    for hotkey in (screen.hotkey, screen.paste_hotkey):
        monkeypatch.setattr(hotkey, "start", lambda key: "")
        monkeypatch.setattr(hotkey, "stop", lambda: None)
    monkeypatch.setattr(type(screen.settings), "save", lambda self: None)
    monkeypatch.setattr(screen.controller, "_run", lambda *args: None)
    window.show()
    screen.enter()
    before = screen.window.geometry()
    screen.window.collapse_button.click()
    assert screen.tab.isVisible() and not screen.window.isVisible() and not window.isVisible()
    area = screen.tab.screen().availableGeometry()
    assert screen.tab.x() in (area.left(), area.right() - screen.tab.width() + 1)
    qtbot.mouseClick(screen.tab, Qt.MouseButton.LeftButton)
    assert screen.window.isVisible() and not screen.tab.isVisible()
    assert screen.window.geometry() == before
    # A paste from another application brings it back.
    screen.state.set_collapsed(True)
    QGuiApplication.clipboard().setText("Hola")
    screen.paste_hotkey.triggered.emit()
    assert screen.window.isVisible() and screen.state.line == "Hola"
    # Leaving the mode while collapsed removes the tab and keeps the full size.
    before = screen.window.geometry()  # the pasted line made it taller
    screen.state.set_collapsed(True)
    screen.leave()
    assert not screen.tab.isVisible() and window.isVisible() and not screen.state.collapsed
    assert screen.settings.geometry[2:] == [before.width(), before.height()]
