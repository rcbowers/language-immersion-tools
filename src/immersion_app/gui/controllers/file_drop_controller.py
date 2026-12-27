"""Files dropped on the window open in the mode they belong to."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QObject

from immersion_app.core.mode import WorkspaceMode
from immersion_app.gui.controllers.workspace_controller import DOCUMENT_SUFFIXES, VIDEO_SUFFIXES
from immersion_app.media.subtitle_parser import SUBTITLE_SUFFIXES

_SUFFIXES = {*DOCUMENT_SUFFIXES, *VIDEO_SUFFIXES, *SUBTITLE_SUFFIXES}


def dropped_file(mime_data) -> str:
    """The first file in ``mime_data`` that the app can open, or ""."""
    paths = (url.toLocalFile() for url in mime_data.urls() if url.isLocalFile())
    return next((path for path in paths if Path(path).suffix.lower() in _SUFFIXES), "")


class FileDropController(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        window.setAcceptDrops(True)
        window.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.DragEnter:
            if dropped_file(event.mimeData()):
                event.acceptProposedAction()
            return True
        if event.type() == QEvent.Type.Drop:
            if path := dropped_file(event.mimeData()):
                event.acceptProposedAction()
                self.open(path)
            return True
        return super().eventFilter(watched, event)

    def open(self, path: str) -> None:
        window, suffix = self.window, Path(path).suffix.lower()
        mode = window.mode_manager.current_mode
        if mode == WorkspaceMode.LOOKUP and suffix not in VIDEO_SUFFIXES:
            window.lookup_controller.load_source(path)
        elif suffix not in SUBTITLE_SUFFIXES:
            window._persist_session()
            window.workspace_controller.open_path(path)
        elif mode == WorkspaceMode.VIDEO:
            window.video_controller.load_subtitles(path)
        else:
            window._set_status("Open the video first, then drop its subtitles on it.", "warning")
