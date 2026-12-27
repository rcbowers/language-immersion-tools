"""*Export backup* and *Restore backup* in Settings, and telling the user about a damaged state file."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QThreadPool
from PySide6.QtWidgets import QFileDialog, QMessageBox

from immersion_app.core.data_backup import Recovery, default_export_name, export_backup, prepare_restore
from immersion_app.core.lookup_tasks import LookupTask
from immersion_app.core.user_data import flush_user_data, save_user_data

_FILTER = "Backup (*.zip)"


class BackupController(QObject):
    def __init__(self, window, user_data: dict, thread_pool: QThreadPool | None = None):
        super().__init__(window if isinstance(window, QObject) else None)
        self.window = window
        self.user_data = user_data
        self._thread_pool = thread_pool or QThreadPool.globalInstance()
        self._dialog = None  # the Settings dialog that asked
        self._target = Path()

    # ---- export ----------------------------------------------------------
    def export(self, dialog) -> None:
        start = Path.home() / default_export_name()
        path, _ = QFileDialog.getSaveFileName(dialog, "Export backup", str(start), _FILTER)
        if not path:
            return
        self._dialog = dialog
        self._target = Path(path if path.lower().endswith(".zip") else f"{path}.zip")
        save_user_data(self.user_data)
        target = self._target

        def write():
            flush_user_data()  # everything up to now is in the file
            export_backup(target)

        self._run(write, self._on_exported)

    def _on_exported(self, _task_id: int, _result) -> None:
        self._say(QMessageBox.Icon.Information, "Backup saved",
                  f"Your settings, history, places and waiting cards were saved to:\n{self._target}\n\n"
                  "Books, videos and Anki itself are not included.")

    # ---- restore ---------------------------------------------------------
    def restore(self, dialog) -> None:
        path, _ = QFileDialog.getOpenFileName(dialog, "Restore backup", str(Path.home()), _FILTER)
        if not path:
            return
        answer = QMessageBox.question(
            dialog, "Restore backup",
            f"Replace your settings, history, places and waiting cards with those in {Path(path).name}?\n\n"
            "The app restarts. Your current data is saved in the data folder first.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._dialog = dialog
            self._run(lambda: prepare_restore(Path(path)), self._on_restore_ready)

    def _on_restore_ready(self, _task_id: int, _result) -> None:
        self.window.restart()

    # ---- damaged file ------------------------------------------------------
    def tell_about_recovery(self, recovery: Recovery) -> None:
        if recovery.restored_from is not None:
            text = (f"The file with your settings and history was damaged. The copy from "
                    f"{recovery.restored_from:%d %B %Y, %H:%M} was restored.")
        else:
            text = ("The file with your settings and history was damaged, and there is no earlier copy. "
                    "The app starts with default settings.\n\n"
                    "If you have exported a backup, restore it in Settings.")
        if recovery.damaged_copy is not None:
            text += f"\n\nThe damaged file was kept:\n{recovery.damaged_copy}"
        self._dialog = None
        self._say(QMessageBox.Icon.Warning, "Settings file was damaged", text)

    # ---- helpers -----------------------------------------------------------
    def _run(self, work, done) -> None:
        task = LookupTask(0, work)
        task.signals.finished.connect(done)
        task.signals.failed.connect(self._on_failed)
        self._thread_pool.start(task)

    def _on_failed(self, _task_id: int, message: str) -> None:
        self._say(QMessageBox.Icon.Warning, "Backup", f"That didn't work: {message}.")

    def _say(self, icon, title: str, text: str) -> None:
        parent = self._dialog if self._dialog is not None and self._dialog.isVisible() else self.window
        box = QMessageBox(icon, title, text, QMessageBox.StandardButton.Ok, parent)
        box.finished.connect(box.deleteLater)
        box.open()
