"""Signal and text tests for small widgets, plus the app entrypoint wiring."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from immersion_app import app as app_module
from immersion_app.core.recent_files import add_recent_file
from immersion_app.core.anki_guide import AnkiAction, AnkiGuide, AnkiState
from immersion_app.gui.widgets.queue_dialog import QueueDialog
from immersion_app.gui.widgets.recent_files_menu import RecentFileMenuItem, RecentFilesMenu


# --- QueueDialog ---------------------------------------------------------


_READY = AnkiGuide(AnkiState.READY, "Ready", "")
_CLOSED = AnkiGuide(AnkiState.CLOSED, "Closed", "Anki is closed.", AnkiAction.START, "Start Anki")
_ENTRIES = [
    {"word": "gato", "translation": "cat", "sentence": "El gato duerme.", "error": "it is a duplicate"},
    {"word": "", "translation": "Hi.", "sentence": "Hola."},
]


@pytest.fixture
def queue_dialog(qtbot):
    dialog = QueueDialog()
    qtbot.addWidget(dialog)
    dialog.set_guide(_READY)
    dialog.show()
    return dialog


def test_queue_dialog_lists_cards_with_the_reason_they_wait(queue_dialog):
    queue_dialog.refresh(_ENTRIES)
    items = [queue_dialog.list_widget.item(i).text() for i in range(queue_dialog.list_widget.count())]
    assert items == ["gato → cat\nEl gato duerme.\nNot sent: Anki already has this card", "Whole sentence → Hi.\nHola."]
    assert not queue_dialog.empty_label.isVisible()


def test_empty_queue_dialog_explains_itself(queue_dialog):
    queue_dialog.refresh(_ENTRIES)
    queue_dialog.refresh([])
    assert queue_dialog.empty_label.isVisible() and not queue_dialog.list_widget.isVisible()
    assert not queue_dialog.send_all_button.isEnabled()


def test_queue_dialog_buttons_follow_selection_anki_and_sending(queue_dialog):
    buttons = (queue_dialog.edit_button, queue_dialog.delete_button, queue_dialog.send_button, queue_dialog.send_all_button)
    enabled = lambda: tuple(button.isEnabled() for button in buttons)
    queue_dialog.refresh(_ENTRIES)
    assert enabled() == (False, False, False, True)
    queue_dialog.list_widget.item(0).setSelected(True)
    assert enabled() == (True, True, True, True)
    queue_dialog.list_widget.selectAll()
    assert enabled() == (False, True, True, True)
    queue_dialog.set_busy(True)
    assert enabled() == (False, False, False, False)
    queue_dialog.set_busy(False)
    queue_dialog.set_guide(_CLOSED)
    assert enabled() == (False, True, False, False)
    assert queue_dialog.fix_button.isVisible() and queue_dialog.fix_button.text() == "Start Anki"


def test_queue_dialog_asks_for_the_selected_cards(queue_dialog):
    sent, deleted, edited = [], [], []
    queue_dialog.send_requested.connect(sent.append)
    queue_dialog.delete_requested.connect(deleted.append)
    queue_dialog.edit_requested.connect(edited.append)
    queue_dialog.refresh(_ENTRIES)
    queue_dialog.list_widget.item(1).setSelected(True)
    queue_dialog.refresh(_ENTRIES)  # keeps the selection
    for button in (queue_dialog.send_button, queue_dialog.send_all_button, queue_dialog.delete_button, queue_dialog.edit_button):
        button.click()
    assert sent == [[_ENTRIES[1]], None] and deleted == [[_ENTRIES[1]]] and edited == [_ENTRIES[1]]


# --- RecentFilesMenu -----------------------------------------------------


def _recent(tmp_path, *names):
    data = {"recent_files": []}
    for name in names:
        path = tmp_path / name
        path.write_bytes(b"x")
        if name.endswith(".pdf"):
            add_recent_file(data, str(path), "pdf", {"page_index": 4})
        else:
            add_recent_file(data, str(path), "video", {"video_position_ms": 65_000})
    return data


def test_menu_shows_empty_state_and_browse(qtbot):
    menu = RecentFilesMenu({"recent_files": []})
    qtbot.addWidget(menu)
    texts = [a.text() for a in menu.actions() if a.text()]
    assert texts == ["No recent files", "Browse for file..."]
    assert not menu.actions()[0].isEnabled()


def test_menu_browse_action_emits_signal(qtbot):
    menu = RecentFilesMenu({"recent_files": []})
    qtbot.addWidget(menu)
    browse = [a for a in menu.actions() if a.text() == "Browse for file..."][0]
    with qtbot.waitSignal(menu.browse_requested, timeout=1000):
        browse.trigger()


def test_menu_lists_existing_files_only(qtbot, tmp_path):
    data = _recent(tmp_path, "book.pdf", "clip.mp4")
    add_recent_file(data, str(tmp_path / "deleted.pdf"), "pdf", {})
    menu = RecentFilesMenu(data)
    qtbot.addWidget(menu)
    items = [a.defaultWidget() for a in menu.actions() if hasattr(a, "defaultWidget") and a.defaultWidget()]
    assert sorted(w.file_data["name"] for w in items) == ["book.pdf", "clip.mp4"]


def test_menu_item_shows_position_and_time(qtbot, tmp_path):
    data = _recent(tmp_path, "book.pdf", "clip.mp4")
    video, pdf = (RecentFileMenuItem(e) for e in data["recent_files"])
    qtbot.addWidget(video)
    qtbot.addWidget(pdf)
    assert "Page 5" in pdf.metadata_label.text() and "Just now" in pdf.metadata_label.text()
    assert "1:05" in video.metadata_label.text()
    assert "clip.mp4" in video.filename_label.text()


def test_clicking_item_emits_path_and_type(qtbot, tmp_path):
    data = _recent(tmp_path, "book.pdf")
    item = RecentFileMenuItem(data["recent_files"][0])
    qtbot.addWidget(item)
    with qtbot.waitSignal(item.clicked, timeout=1000) as blocker:
        QTest.mouseClick(item, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
    assert blocker.args == [data["recent_files"][0]["path"], "pdf"]


def test_menu_forwards_item_selection(qtbot, tmp_path):
    data = _recent(tmp_path, "book.pdf")
    menu = RecentFilesMenu(data)
    qtbot.addWidget(menu)
    item = [a.defaultWidget() for a in menu.actions() if hasattr(a, "defaultWidget") and a.defaultWidget()][0]
    with qtbot.waitSignal(menu.file_selected, timeout=1000) as blocker:
        item.clicked.emit(item.file_path, item.file_type)
    assert blocker.args == [data["recent_files"][0]["path"], "pdf"]


# --- app.main wiring -----------------------------------------------------


def test_main_wires_logging_migration_and_window(qapp, monkeypatch):
    order = []

    class _App:
        def __init__(self, argv):
            order.append("qapp")

        def setApplicationName(self, name):
            order.append(("name", name))

        def setWindowIcon(self, icon):
            assert not icon.pixmap(32, 32).isNull()
            order.append("icon")

        def exec(self):
            order.append("exec")
            return 7

    class _Window:
        def __init__(self):
            order.append("window")

        def showMaximized(self):
            order.append("show")

    monkeypatch.setattr(app_module, "QApplication", _App)
    monkeypatch.setattr(app_module, "UnifiedSentenceMinerWindow", _Window)
    monkeypatch.setattr(app_module, "migrate_legacy_data", lambda: order.append("migrate") or False)
    monkeypatch.setattr(app_module, "ensure_runtime_dirs", lambda: order.append("dirs"))
    monkeypatch.setattr(app_module, "setup_logging", lambda: order.append("logging"))
    monkeypatch.setattr(app_module.QFontDatabase, "addApplicationFont", staticmethod(lambda path: order.append("font") or 0))

    assert app_module.main([]) == 7
    # Data is migrated before the window loads it; logging is up before the window starts.
    assert order.index("migrate") < order.index("dirs") < order.index("logging") < order.index("window")
    assert order.index("icon") < order.index("window")
    assert order[-2:] == ["show", "exec"]
    assert ("name", "Language Immersion Tools") in order
