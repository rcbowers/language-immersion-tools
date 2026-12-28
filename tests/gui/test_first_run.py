"""Setup for a new user, the start page and dropped files, in the real window."""

from __future__ import annotations

import json

import pytest
from PySide6.QtCore import QMimeData, QPoint, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QApplication

from immersion_app.core import samples, user_data
from immersion_app.core.anki import AnkiSetupStatus
from immersion_app.core.mode import WorkspaceMode
from immersion_app.core.recent_files import add_recent_file
from immersion_app.gui import main_window as mw
from immersion_app.gui.controllers import word_highlight_controller as whc
from immersion_app.gui.widgets import setup_panel as sp
from tests.gui.test_main_window_smoke import _FakeAvailabilityTranslationService, _OfflineAnkiService


def _window(qtbot, tmp_path, monkeypatch, state=None):
    path = tmp_path / "state" / "user.json"
    path.parent.mkdir()
    if state is not None:
        path.write_text(json.dumps(state), encoding="utf-8")
    monkeypatch.setattr(user_data, "USER_STATE_PATH", path)
    monkeypatch.setattr(user_data, "LEGACY_USER_STATE_PATH", tmp_path / "legacy.json")
    monkeypatch.setattr(samples, "SAMPLE_DIR", tmp_path / "samples")
    monkeypatch.setattr(mw, "AnkiService", _OfflineAnkiService)
    monkeypatch.setattr(mw, "TranslationService", _FakeAvailabilityTranslationService)
    monkeypatch.setattr(whc, "load_snapshot", lambda: set())
    win = mw.UnifiedSentenceMinerWindow()
    qtbot.addWidget(win)
    win.show()
    qtbot.waitUntil(lambda: win._startup_overlay is None, timeout=5000)
    return win


@pytest.fixture
def new_user(qtbot, tmp_path, monkeypatch):
    win = _window(qtbot, tmp_path, monkeypatch)
    yield win
    win._block_detector.stop()


@pytest.fixture
def known_user(qtbot, tmp_path, monkeypatch):
    win = _window(qtbot, tmp_path, monkeypatch, {"recent_files": []})
    yield win
    win._block_detector.stop()


def test_setup_leads_from_languages_to_the_sample_story(qtbot, new_user):
    page, setup = new_user.welcome_page, new_user.welcome_page.setup_panel
    assert setup.isVisible() and not page.launcher.isVisible()
    setup.native_combo.setCurrentIndex(setup.native_combo.findData("es"))
    assert not setup.next_button.isEnabled() and setup.same_label.isVisible()
    setup.native_combo.setCurrentIndex(setup.native_combo.findData("en"))
    setup.learning_combo.setCurrentIndex(setup.learning_combo.findData("fr"))
    setup.next_button.click()
    assert new_user.learning_language == "fr"
    assert "French → English" in setup.pack_label.text() and setup.pack_button.isVisible()
    assert new_user.translation_service.online_prefetcher._allowed is False
    for label in setup._texts[2:5]:  # nothing is cut off
        qtbot.waitUntil(lambda: label.height() >= label.heightForWidth(label.width()), timeout=2000)
    setup.next_button.click()
    assert new_user.translation_service.online_prefetcher._allowed is True  # Google was explained on that page

    status = AnkiSetupStatus(connected=True, note_type_exists=True)
    new_user.anki_service.setup_status = status
    new_user.anki_setup_controller._on_status_changed(status)
    assert setup.anki_button.text() == "Create deck" and setup.deck_button.isVisible()
    assert setup.next_button.text() == "Not now"
    status = AnkiSetupStatus(connected=True, deck_exists=True, note_type_exists=True)
    new_user.anki_service.setup_status = status
    new_user.anki_setup_controller._on_status_changed(status)
    assert setup.next_button.text() == "Next" and not setup.anki_button.isVisible()

    setup.next_button.click()
    setup.next_button.click()  # Open the story
    assert new_user.mode_manager.current_mode == WorkspaceMode.PDF
    assert "Seguin" in new_user.current_pdf_path
    assert "Click a word" in new_user.status_state.message
    assert new_user.user_data["onboarding"]["setup_done"] is True
    assert new_user.translation_setup_controller._dialogs == []
    new_user._close_current_file()
    assert page.launcher.isVisible() and not setup.isVisible()
    assert "Seguin" in page.launcher.continue_button.title_label.text()


def test_setup_can_be_skipped_and_does_not_come_back(new_user):
    new_user.welcome_page.setup_panel.skip_button.click()
    assert new_user.welcome_page.launcher.isVisible()
    user_data.flush_user_data()
    assert user_data.load_user_data()["onboarding"]["setup_done"] is True


def test_people_who_already_use_the_app_see_no_setup(known_user):
    page = known_user.welcome_page
    assert page.launcher.isVisible() and not page.setup_panel.isVisible()
    assert not page.launcher.continue_button.isVisible() and not page.recent_files.isVisible()
    assert page.getting_started_panel.card_step.state == "pending"


def test_continue_is_the_last_file_and_recent_lists_the_others(known_user, tmp_path):
    for name in ("one.epub", "two.epub"):
        (tmp_path / name).touch()
        add_recent_file(known_user.user_data, str(tmp_path / name), "epub", {"page_index": 2})
    known_user.welcome_controller.refresh()
    page, opened = known_user.welcome_page, []
    assert page.launcher.continue_button.title_label.text() == "Continue: two.epub"
    assert page.recent_files.count == 1
    known_user.workspace_controller.on_recent_file_selected = lambda *args: opened.append(args)
    page.launcher.continue_button.click()
    assert opened == [(str(tmp_path / "two.epub"), "epub")]


def _drop(window, path):
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(path))])
    details = (Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    enter = QDragEnterEvent(QPoint(200, 200), *details)
    QApplication.sendEvent(window, enter)
    if enter.isAccepted():
        QApplication.sendEvent(window, QDropEvent(QPoint(200, 200), *details))


def test_dropped_files_open_where_they_belong(known_user, monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(known_user.workspace_controller, "open_path", lambda path: calls.append(("open", path)))
    monkeypatch.setattr(known_user.lookup_controller, "load_source", lambda path: calls.append(("lookup", path)))
    monkeypatch.setattr(known_user.video_controller, "load_subtitles", lambda path: calls.append(("subtitles", path)))
    # As Qt writes paths: with / on Windows too.
    book, video, subtitles, other = ((tmp_path / n).as_posix() for n in ("a.EPUB", "b.mkv", "b.srt", "c.docx"))
    for path in (book, video, other):
        _drop(known_user, path)
    assert calls == [("open", book), ("open", video)]
    _drop(known_user, subtitles)
    assert "Open the video first" in known_user.status_state.message
    known_user.mode_manager.set_mode(WorkspaceMode.LOOKUP)
    _drop(known_user, subtitles)
    known_user.mode_manager.set_mode(WorkspaceMode.VIDEO, force=True)
    _drop(known_user, subtitles)
    assert calls[2:] == [("lookup", subtitles), ("subtitles", subtitles)]
