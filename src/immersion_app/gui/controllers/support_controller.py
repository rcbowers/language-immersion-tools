"""Problem reports and the notice about a new version."""

from __future__ import annotations

import sys

from PySide6.QtCore import QObject, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication

from immersion_app.core.help_topics import MODE_NAMES
from immersion_app.core.problem_report import build_report, issue_url
from immersion_app.core.update_check import DOWNLOAD_URL, UpdateCheckTask
from immersion_app.gui.widgets.report_dialog import ReportDialog


class SupportController(QObject):
    def __init__(self, window, tools_button):
        super().__init__(window)
        self.window = window
        self.tools_button = tools_button
        tools_button.report_requested.connect(self.report_problem)
        tools_button.update_requested.connect(lambda: self._open(DOWNLOAD_URL))
        self.dialog: ReportDialog | None = None

    # ---- problem report ----------------------------------------------------
    def report_problem(self) -> None:
        if self.dialog is not None:
            return
        window = self.window
        self.dialog = ReportDialog(build_report({
            "Mode": MODE_NAMES[window.mode_manager.current_mode],
            "Languages": f"{window.learning_language} to {window.native_language}",
            "Translation": window.translation_service.translation_mode,
            "Installed": "from the installer" if getattr(sys, "frozen", False) else "from source",
        }), window)
        self.dialog.send_requested.connect(self._send)
        self.dialog.destroyed.connect(self._forget)
        self.dialog.open()

    def _forget(self) -> None:
        self.dialog = None

    def _send(self, report: str) -> None:
        QGuiApplication.clipboard().setText(report)
        self._open(issue_url())
        self.window._set_status("The report is copied. Paste it into the page that opens.")

    # ---- new version ---------------------------------------------------------
    def check_for_update(self) -> None:
        """Only for installed apps: a source checkout is updated with git."""
        if not getattr(sys, "frozen", False) or not self.window.user_data["preferences"].get("check_updates", True):
            return
        task = UpdateCheckTask()
        task.signals.found.connect(self._on_update_found)
        self.window.thread_pool.start(task)

    def _on_update_found(self, version: str) -> None:
        self.tools_button.set_update(version)
        self.window._set_status(f"Version {version} is available. Get it from the Tools menu.")

    @staticmethod
    def _open(url: str) -> None:
        QDesktopServices.openUrl(QUrl(url))
