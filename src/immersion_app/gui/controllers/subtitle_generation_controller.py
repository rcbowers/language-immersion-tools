"""*Generate subtitles*: asks for the options, runs Whisper in the background and loads the result."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QThreadPool
from PySide6.QtWidgets import QMessageBox

from immersion_app.core.language_config import get_language_label, get_whisper_language_code, list_language_codes
from immersion_app.gui.widgets.subtitle_generator_dialog import SubtitleGeneratorDialog
from immersion_app.integrations.subtitle_generation import RemainingTime, SubtitleGeneratorWorker, missing_requirement


def free_subtitle_path(target: Path) -> Path:
    """``film.srt`` -> ``film.generated.srt``, or a numbered name if that is taken too."""
    candidate = target.with_name(f"{target.stem}.generated{target.suffix}")
    number = 2
    while candidate.exists():
        candidate = target.with_name(f"{target.stem}.generated-{number}{target.suffix}")
        number += 1
    return candidate


class SubtitleGenerationController(QObject):
    def __init__(self, window, video_controller, thread_pool: QThreadPool | None = None):
        super().__init__(window if isinstance(window, QObject) else None)
        self.window = window
        self.video_controller = video_controller
        self._thread_pool = thread_pool or QThreadPool.globalInstance()
        self.dialog: SubtitleGeneratorDialog | None = None
        self._worker: SubtitleGeneratorWorker | None = None
        self._remaining = RemainingTime()

    @staticmethod
    def explain_missing() -> str:
        """Why the menu entry is off; empty if subtitles can be generated."""
        missing = missing_requirement()
        return f"Generate subtitles: needs {missing} (see 'Install from source' on the project page)" if missing else ""

    def open(self) -> None:
        """Ask for the options, or show the progress of what is already running."""
        if self._worker is not None:
            self.dialog.show()
            self.dialog.raise_()
            return
        if not self.video_controller.current_video_path:
            QMessageBox.information(self.window, "No video", "Open a video first.")
            return
        if self.dialog is not None:
            self.dialog.deleteLater()
        self.dialog = SubtitleGeneratorDialog(
            self.window,
            languages=[(get_whisper_language_code(code), get_language_label(code)) for code in list_language_codes()],
            default_language=get_whisper_language_code(self.window.learning_language),
        )
        self.dialog.start_requested.connect(self._start)
        self.dialog.cancel_requested.connect(self.cancel)
        self.dialog.hidden_while_running.connect(self._on_hidden)
        self.dialog.show()  # not modal: watching goes on meanwhile

    def cancel(self) -> None:
        if self._worker is not None:
            self._worker.cancel()
            self.dialog.set_progress("Stopping…", -1)

    def _choose_output(self, video_path: str) -> str | None:
        """Where to write; asks before replacing a file. ``None``: cancelled."""
        target = Path(video_path).with_suffix(".srt")
        if not target.exists():
            return str(target)
        box = QMessageBox(QMessageBox.Icon.Question, "Subtitles already exist",
                          f"{target.name} is already beside this video. Keep it?", parent=self.window)
        keep = box.addButton("Keep both", QMessageBox.ButtonRole.AcceptRole)
        replace = box.addButton("Replace it", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(keep)
        box.exec()
        if box.clickedButton() is replace:
            return str(target)
        return str(free_subtitle_path(target)) if box.clickedButton() is keep else None

    def _start(self) -> None:
        video_path = self.video_controller.current_video_path
        output_path = self._choose_output(video_path)
        if output_path is None:
            return
        self._remaining = RemainingTime()
        worker = SubtitleGeneratorWorker(
            video_path, self.dialog.selected_model(), self.dialog.selected_language(), output_path)
        worker.signals.progress.connect(self._on_progress)
        worker.signals.finished.connect(self._on_finished)
        worker.signals.failed.connect(self._on_failed)
        worker.signals.cancelled.connect(self._on_cancelled)
        self._worker = worker
        self.dialog.set_running(True)
        self.dialog.set_progress("Starting Whisper…", -1)
        self._thread_pool.start(worker)

    def _on_progress(self, step: str, share: float) -> None:
        if self._worker is None or self._worker.is_cancelled:
            return
        if step == "transcribe":
            left = self._remaining.text(share)
            message = f"Listening to the video: {round(share * 100)}%" + (f", {left}" if left else "")
        else:
            message = "Downloading the Whisper model (once)…" if step == "download" else "Starting Whisper…"
        self.dialog.set_progress(message, share)

    def _on_hidden(self) -> None:
        self.window._set_status("Subtitles are still being generated. Choose Subtitles → Generate subtitles to see how far.")

    def _finish(self) -> SubtitleGeneratorWorker:
        worker, self._worker = self._worker, None
        self.dialog.set_running(False)
        self.dialog.hide()
        return worker

    def _on_finished(self, path: str) -> None:
        worker = self._finish()
        name = Path(path).name
        if worker.video_path == self.video_controller.current_video_path:
            self.video_controller.load_subtitles(path)
            self.window._set_status(f"Generated subtitles: {name}")
        else:  # another video was opened meanwhile
            self.window._set_status(f"Generated subtitles for {Path(worker.video_path).name}: {name}")

    def _on_failed(self, message: str) -> None:
        self._finish()
        QMessageBox.critical(self.window, "Subtitles could not be generated", message)

    def _on_cancelled(self) -> None:
        self._finish()
        self.window._set_status("Generating subtitles was cancelled.")
