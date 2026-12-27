"""One app per data folder, backup buttons, and asking before subtitles are replaced."""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QFileDialog, QMessageBox, QWidget

from immersion_app.core.data_backup import Recovery
from immersion_app.gui.controllers import backup_controller as bc
from immersion_app.gui.controllers import settings_controller as sc
from immersion_app.gui.controllers import video_controller as vc
from immersion_app.gui.single_instance import SingleInstance

SRC = Path(__file__).resolve().parents[2] / "src"
_SECOND_START = """
import sys
from pathlib import Path
from PySide6.QtCore import QCoreApplication
from immersion_app.gui.single_instance import SingleInstance
app = QCoreApplication([])
second = SingleInstance(Path(sys.argv[1]))
print(second.acquire(), second.hand_over("read", "/libro ñ.epub", 8.0))
"""


def _start_second(folder):
    return subprocess.Popen(
        [sys.executable, "-c", _SECOND_START, str(folder)], stdout=subprocess.PIPE, text=True,
        env={**os.environ, "PYTHONPATH": str(SRC)},
    )


def test_second_start_hands_its_request_to_the_first(qtbot, tmp_path):
    first = SingleInstance(tmp_path)
    assert first.acquire()
    requests = []
    first.open_requested.connect(lambda mode, path: requests.append((mode, path)))
    process = _start_second(tmp_path)
    first.start_answering()
    qtbot.waitUntil(lambda: process.poll() is not None, timeout=15000)
    assert process.communicate()[0].split() == ["False", "True"]
    assert requests == [("read", "/libro ñ.epub")]
    first.release()


def test_other_data_folders_and_released_locks_are_free(qapp, tmp_path):
    first, other = SingleInstance(tmp_path / "a"), SingleInstance(tmp_path / "b")
    assert first.acquire() and other.acquire()
    first.release()
    again = SingleInstance(tmp_path / "a")
    assert again.acquire()
    again.release()
    other.release()


# --- backup buttons ------------------------------------------------------


class _Pool:
    def start(self, task):
        task.run()


class _Window(QWidget):
    restarts = 0

    def restart(self):
        self.restarts += 1


@pytest.fixture
def backup(qtbot, monkeypatch):
    window = _Window()
    qtbot.addWidget(window)
    monkeypatch.setattr(bc, "save_user_data", lambda data: None)
    monkeypatch.setattr(bc, "flush_user_data", lambda: None)
    controller = bc.BackupController(window, {}, _Pool())
    said = []
    monkeypatch.setattr(controller, "_say", lambda icon, title, text: said.append((title, text)))
    return SimpleNamespace(controller=controller, window=window, said=said)


def test_export_adds_the_extension_and_reports(backup, monkeypatch, tmp_path):
    written = []
    monkeypatch.setattr(bc, "export_backup", written.append)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(tmp_path / "mine"), ""))
    backup.controller.export(None)
    assert written == [tmp_path / "mine.zip"] and backup.said[0][0] == "Backup saved"


@pytest.mark.parametrize("answer, problem, restarts, said", [
    (QMessageBox.StandardButton.Yes, None, 1, 0),
    (QMessageBox.StandardButton.No, None, 0, 0),
    (QMessageBox.StandardButton.Yes, "this file isn't a backup", 0, 1),
])
def test_restore_asks_checks_and_restarts(backup, monkeypatch, answer, problem, restarts, said):
    def prepare(path):
        if problem:
            raise ValueError(problem)

    monkeypatch.setattr(bc, "prepare_restore", prepare)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: ("/x/b.zip", ""))
    monkeypatch.setattr(QMessageBox, "question", lambda *args: answer)
    backup.controller.restore(None)
    assert backup.window.restarts == restarts and len(backup.said) == said


def test_recovery_message_names_the_copy_in_use(backup):
    backup.controller.tell_about_recovery(Recovery(Path("/d/x.json"), datetime(2026, 12, 27, 14, 5)))
    backup.controller.tell_about_recovery(Recovery(None, None))
    assert "27 December 2026, 14:05" in backup.said[0][1] and "x.json" in backup.said[0][1]
    assert "default settings" in backup.said[1][1]


def test_running_app_repairs_a_damaged_file_from_memory(qapp, tmp_path, monkeypatch):
    path = tmp_path / "user.json"
    path.write_text("{")
    saved = []
    monkeypatch.setattr(sc, "USER_STATE_PATH", path)
    monkeypatch.setattr(sc, "flush_user_data", lambda timeout_ms=0: None)
    monkeypatch.setattr(sc, "save_user_data", saved.append)
    data = {"preferences": {"learning_language": "ja"}}
    controller = sc.SettingsController(None, data, None, watch_external=False)
    assert controller.reload_from_disk() is False and saved == [data]


# --- subtitles -----------------------------------------------------------


@pytest.mark.parametrize("button, expected", [("Keep both", "film.generated-2.srt"), ("Replace it", "film.srt"), ("Cancel", None)])
def test_existing_subtitles_are_only_replaced_on_request(qtbot, tmp_path, monkeypatch, button, expected):
    window = QWidget()
    qtbot.addWidget(window)
    controller = vc.VideoController(window, None, None)
    controller.current_video_path = str(tmp_path / "film.mp4")
    assert controller._choose_subtitle_output() == str(tmp_path / "film.srt")  # nothing to ask
    (tmp_path / "film.srt").touch()
    (tmp_path / "film.generated.srt").touch()

    def click(box):
        next(b for b in box.buttons() if b.text().replace("&", "") == button).click()

    monkeypatch.setattr(QMessageBox, "exec", click)
    assert controller._choose_subtitle_output() == (expected and str(tmp_path / expected))
