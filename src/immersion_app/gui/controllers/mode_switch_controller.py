"""Switch between immersion modes, keeping the open document and video loaded."""

from pathlib import Path

from PySide6.QtCore import QObject

from immersion_app.core.word_text import format_ms
from immersion_app.core.mode import WorkspaceMode


class ModeSwitchController(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.mode_manager = window.mode_manager
        window.command_bar.mode_requested.connect(self.switch_to)
        window.screen_workspace_controller.window.mode_requested.connect(self.switch_to)
        self.mode_manager.mode_changed.connect(self._on_mode_changed)

    def switch_to(self, mode: WorkspaceMode):
        """Go to ``mode``; reading and video resume what is open, or ask for a file."""
        if mode == self.mode_manager.current_mode:
            return
        # The position is only saved for the active mode, so save before leaving it.
        self.window._persist_session()
        if mode == WorkspaceMode.SCREEN:
            self.window.screen_workspace_controller.enter()
        elif mode == WorkspaceMode.LOOKUP:
            self.window.lookup_controller.enter()
        elif mode == WorkspaceMode.WELCOME:
            self.mode_manager.set_mode(mode)
        elif not self.mode_manager.can_enter(mode):
            self._open_file_for(mode)
        elif mode == WorkspaceMode.PDF:
            self._resume_document()
        else:
            self._resume_video()

    def _open_file_for(self, mode: WorkspaceMode):
        """Loading the file changes the mode; cancelling the dialog stays where we are."""
        in_screen = self.mode_manager.current_mode == WorkspaceMode.SCREEN
        parent = self.window.screen_workspace_controller.window if in_screen else self.window
        kind = "document" if mode == WorkspaceMode.PDF else "video"
        self.window.workspace_controller.open_content_dialog(kind, parent=parent)

    def _resume_document(self):
        window, controller = self.window, self.window.pdf_controller
        path, page = controller.current_pdf_path, controller.current_page_index
        self.mode_manager.set_mode(WorkspaceMode.PDF)
        window.usage_tracker.on_document_loaded(path)
        window.usage_tracker.set_pdf_page_index(page)
        self._show_source(path, f"Page {page + 1}", f"{window.pdf_service.doc.page_count} pages")
        # Re-renders if the theme changed meanwhile, and restores the page-level panels.
        controller.render_current_page()

    def _resume_video(self):
        window, controller = self.window, self.window.video_controller
        path, position = controller.current_video_path, window.media_player.position()
        self.mode_manager.set_mode(WorkspaceMode.VIDEO)
        window.usage_tracker.on_video_loaded(path)
        window.usage_tracker.set_video_position_ms(position)
        self._show_source(path, format_ms(position), "Video")

    def _show_source(self, path: str, location: str, subtitle: str):
        window = self.window
        window.current_source_name = Path(path).name
        window.current_source_location = location
        window.command_bar.set_title(Path(path).name, subtitle)
        window.command_bar.set_file_loaded(True)

    def _on_mode_changed(self, mode: WorkspaceMode):
        """Runs for every mode change, including opening a file from another mode."""
        # A word picked in one mode must not become a card with another mode's source.
        self.window._clear_selection_state()
        if mode != WorkspaceMode.VIDEO:
            self.window.video_controller.pause()
        if mode not in (WorkspaceMode.PDF, WorkspaceMode.VIDEO):
            # Time spent elsewhere is not study time on the file in the background.
            self.window.usage_tracker.finalize_current_session()
