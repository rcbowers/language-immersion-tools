"""Open the workspace named on the command line (``immerse screen``, ``immerse read book.epub``)."""

from __future__ import annotations

from pathlib import Path

from immersion_app.core.mode import WorkspaceMode
from immersion_app.core.recent_files import get_recent_files
from immersion_app.gui.controllers.workspace_controller import DOCUMENT_SUFFIXES

_WORKSPACE_MODES = {
    "screen": WorkspaceMode.SCREEN, "lookup": WorkspaceMode.LOOKUP,
    "read": WorkspaceMode.PDF, "video": WorkspaceMode.VIDEO,
}


def open_start_mode(window, mode: str, path: str | None = None) -> None:
    """``mode`` is ``screen``, ``lookup``, ``read`` or ``video``.

    Reading and video open ``path``, else the most recent file of that kind, else ask for one.
    """
    if mode == "screen":
        window.screen_workspace_controller.enter()
        return
    if mode == "lookup":
        window.lookup_controller.enter()
        return
    wants_document = mode == "read"
    if path is None:
        path = next(
            (entry["path"] for entry in get_recent_files(window.user_data, validate_exists=True)
             if (Path(entry["path"]).suffix.lower() in DOCUMENT_SUFFIXES) == wants_document),
            None,
        )
    if path is None:
        window.workspace_controller.open_content_dialog("document" if wants_document else "video")
        return
    window.workspace_controller.on_recent_file_selected(path, "pdf" if wants_document else "video")


def open_again(window, mode: str | None, path: str | None = None) -> None:
    """The app was started a second time: do what was asked in the window that is already open."""
    if mode is not None and path is None:
        # Resumes what is loaded, unlike a fresh start, which reopens the latest file.
        window.mode_switch_controller.switch_to(_WORKSPACE_MODES[mode])
    elif mode is not None:
        open_start_mode(window, mode, path)
    window.bring_forward()
