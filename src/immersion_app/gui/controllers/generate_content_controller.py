"""The launcher's "Generate content" actions: dialogs, background work and opening the result."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QThreadPool
from PySide6.QtWidgets import QFileDialog, QMessageBox, QProgressBar, QProgressDialog

from immersion_app.core.spaced_text_service import SpacedTextTask, default_target
from immersion_app.gui.theme import Theme


class GenerateContentController(QObject):
    def __init__(self, window, pdf_controller, thread_pool: QThreadPool):
        super().__init__(window)
        self.window = window
        self.pdf_controller = pdf_controller
        self.thread_pool = thread_pool
        self._task: SpacedTextTask | None = None
        self._progress: QProgressDialog | None = None
        self._bar: QProgressBar | None = None

    def space_out_sentences(self):
        """Ask for a document and a target, then make the spaced copy in the background."""
        if self._task is not None:
            return
        source, _ = QFileDialog.getOpenFileName(
            self.window, "Choose a document to space out", "", "Documents (*.pdf *.epub)")
        if not source:
            return
        target = self._ask_target(source)
        if not target:
            return
        task = SpacedTextTask(source, target)
        task.setAutoDelete(False)  # this object keeps the task until a result signal arrives
        task.signals.progress.connect(self._on_progress)
        task.signals.finished.connect(self._on_finished)
        task.signals.failed.connect(self._on_failed)
        task.signals.cancelled.connect(self._clear)
        self._task = task
        self._show_progress(Path(source).name)
        self.thread_pool.start(task)

    def cancel(self):
        if self._task is not None:
            self._task.cancel()

    def _ask_target(self, source: str) -> str:
        suggestion = str(default_target(source))
        while True:
            target, _ = QFileDialog.getSaveFileName(
                self.window, "Save the spaced-out copy", suggestion, "EPUB (*.epub)")
            if not target or target.lower().endswith(".epub"):
                return target
            # The dialog only confirmed overwriting the name as typed, so ask again if the full name is taken.
            target += ".epub"
            if not os.path.exists(target):
                return target
            suggestion = target

    def _show_progress(self, name: str):
        dialog = QProgressDialog(f"Spacing out sentences in {name}…", "Cancel", 0, 0, self.window)
        dialog.setWindowTitle("Space out sentences")
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        dialog.setMinimumDuration(0)
        dialog.setAutoClose(False)
        dialog.setAutoReset(False)
        dialog.setStyleSheet(Theme.get_dialog_style())
        # Updated directly: QProgressDialog.setValue() runs the event loop when the dialog is modal.
        self._bar = QProgressBar()
        self._bar.setRange(0, 0)
        dialog.setBar(self._bar)
        dialog.canceled.connect(self.cancel)
        self._progress = dialog
        dialog.show()

    def _on_progress(self, done: int, total: int):
        if self._bar is not None:
            self._bar.setRange(0, total)
            self._bar.setValue(done)

    def _clear(self):
        self._task = None
        if self._progress is not None:
            self._progress.canceled.disconnect(self.cancel)
            self._progress.close()
            self._progress.deleteLater()
            self._progress = None
            self._bar = None

    def _on_finished(self, path: str):
        self._clear()
        self.pdf_controller.load_pdf(path)

    def _on_failed(self, message: str):
        self._clear()
        QMessageBox.warning(self.window, "Space out sentences", f"The copy couldn't be made.\n\n{message}")
