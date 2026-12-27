from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QMessageBox

from immersion_app.core.mode import WorkspaceMode
from immersion_app.core.perf import perf_timed
from immersion_app.core.recent_files import add_recent_file, get_recent_files, remove_recent_file
from immersion_app.core.user_data import save_user_data


DOCUMENT_SUFFIXES = (".pdf", ".epub")
VIDEO_SUFFIXES = (".mp4", ".mkv", ".avi", ".mov", ".webm")


def _pattern(suffixes) -> str:
    return " ".join(f"*{suffix}" for suffix in suffixes)


def _entry_location(entry: dict | None) -> tuple[int, int] | None:
    """``(chapter, chapter_page)`` stored for EPUB positions, if present."""
    if entry and entry.get("chapter") is not None and entry.get("chapter_page") is not None:
        return int(entry["chapter"]), int(entry["chapter_page"])
    return None


class WorkspaceController:
    def __init__(self, window, pdf_controller, video_controller):
        self.window = window
        self.pdf_controller = pdf_controller
        self.video_controller = video_controller

    def open_content_dialog(self, kind=None, parent=None):
        filters = {
            "video": f"Video files ({_pattern(VIDEO_SUFFIXES)})",
            "document": f"Documents ({_pattern(DOCUMENT_SUFFIXES)})",
        }
        path, _ = QFileDialog.getOpenFileName(parent or self.window, "Open source", "", filters.get(kind, self.window.SUPPORTED_CONTENT_FILTER))
        if path:
            self.open_path(path)

    def open_path(self, path: str) -> None:
        """Open a document or video, where it was left if it was open before."""
        file_type = "pdf" if Path(path).suffix.lower() in DOCUMENT_SUFFIXES else "video"
        normalized = os.path.normcase(os.path.abspath(path))
        if any(os.path.normcase(os.path.abspath(entry.get("path", ""))) == normalized
               for entry in get_recent_files(self.window.user_data, validate_exists=False)):
            self.on_recent_file_selected(path, file_type)
        elif file_type == "pdf":
            self.pdf_controller.load_pdf(path)
        else:
            self.video_controller.video_service.set_offset(0)
            self.video_controller.load_video(path)

    def close_current_file(self):
        self.window._persist_session()
        self.video_controller.reset_playback_state()
        if self.window.media_player:
            self.window.media_player.stop()
        if (
            self.window.mode_manager.current_mode == WorkspaceMode.VIDEO
            and getattr(self.window, "current_video_path", "")
            and hasattr(self.window, "usage_tracker")
        ):
            self.window.usage_tracker.on_video_closed()
        self.pdf_controller.pdf_service.close_document()
        self.pdf_controller.reset_render_state()
        self.video_controller.video_service.clear_subtitles()
        self.pdf_controller.current_pdf_path = ""
        self.video_controller.current_video_path = ""
        self.video_controller.current_subtitle = None
        self.window.current_source_name = ""
        self.window.current_source_location = ""
        self.window.current_pdf_path = ""
        self.window.current_video_path = ""
        self.window.current_srt_path = ""
        self.window._clear_selection_state()
        self.window.command_bar.set_title("No document loaded")
        self.window.command_bar.set_file_loaded(False)
        self.window.command_bar.set_page_info(0, 0)
        self.window.mode_manager.set_pdf_loaded(False)
        self.window.mode_manager.set_video_loaded(False)
        self.window.mode_manager.set_mode(WorkspaceMode.WELCOME, force=True)
        self.window._persist_session()

    def on_recent_file_selected(self, file_path: str, file_type: str):
        path = Path(file_path)
        if not path.exists():
            QMessageBox.critical(
                self.window,
                "File Not Found",
                f"The file no longer exists:\n{file_path}\n\nIt may have been moved or deleted.",
            )
            remove_recent_file(self.window.user_data, file_path)
            save_user_data(self.window.user_data)
            self.window.welcome_controller.refresh()
            return
        recent_files = get_recent_files(self.window.user_data, validate_exists=False)
        file_entry = None
        normalized_path = os.path.normcase(os.path.abspath(file_path))
        for entry in recent_files:
            entry_path = os.path.normcase(os.path.abspath(entry.get("path", "")))
            if entry_path == normalized_path:
                file_entry = entry
                break
        if file_type in ("pdf", "epub"):
            self.pdf_controller.load_pdf(
                str(path),
                initial_page_index=file_entry.get("page_index", 0) if file_entry else 0,
                initial_location=_entry_location(file_entry),
            )
        else:
            self.open_saved_video(str(path), file_entry or {})

    def open_saved_video(self, path, position):
        self.video_controller.video_service.set_offset(int(position.get("subtitle_offset_ms") or 0))
        if self.video_controller.load_video(path, restore_position_ms=position.get("video_position_ms", 0)) is False:
            return
        srt_path = position.get("srt_path")
        if srt_path and Path(srt_path).exists():
            self.video_controller.load_subtitles(srt_path)

    def persist_session(self):
        """Save the active media position, including manually selected subtitles."""
        window = self.window
        session = window.user_data["last_session"]
        mode = window.mode_manager.current_mode
        video_position = self.video_controller.position_snapshot()
        session.update({
            "content_type": window.mode_manager.mode_string(),
            "pdf_path": window.current_pdf_path,
            "page_index": int(window.current_page_index),
            "chapter": None,
            "chapter_page": None,
            "video_path": window.current_video_path,
            **video_position,
        })
        window.user_data["workspace"]["current_view"] = window.mode_manager.mode_string() or "welcome"
        if mode == WorkspaceMode.PDF and window.current_pdf_path:
            position = self.pdf_controller.position_snapshot()
            session.update(chapter=position.get("chapter"), chapter_page=position.get("chapter_page"))
            add_recent_file(window.user_data, window.current_pdf_path, self.pdf_controller.pdf_service.doc_kind, position)
        elif mode == WorkspaceMode.VIDEO and window.current_video_path:
            add_recent_file(window.user_data, window.current_video_path, "video", video_position)
            window.content_browser_manager.update_last_position(window.current_video_path, video_position)
        save_user_data(window.user_data)

    def open_library_item(self, path: str):
        item = self.window.content_browser_manager.get_content_by_path(path)
        if not item:
            return
        kind = item.get("type")
        position = item.get("last_position", {})
        if kind in ("pdf", "epub"):
            self.pdf_controller.load_pdf(path, initial_page_index=position.get("page_index", 0),
                                         initial_location=_entry_location(position))
        elif kind == "video":
            self.open_saved_video(path, position)

    def remember_last_session(self):
        """Expose the previous session on the launcher without reopening media."""
        data = self.window.user_data
        session = data["last_session"]
        kind = session.get("content_type")
        path = session.get("pdf_path") if kind == "pdf" else session.get("video_path") if kind == "video" else ""
        if not path or not Path(path).exists():
            return
        file_type = Path(path).suffix.lower().lstrip(".") if kind == "pdf" else "video"
        position = dict(session)
        for entry in get_recent_files(data, validate_exists=False):
            if entry.get("path") == path:
                position = {**session, **entry}
                break
        add_recent_file(data, path, file_type, position)
        if kind == "video":
            keys = ("video_position_ms", "srt_path", "subtitle_offset_ms")
            self.window.content_browser_manager.update_last_position(path, {key: position[key] for key in keys if key in position})
        save_user_data(data)
        self.window.welcome_controller.refresh()

    @perf_timed("workspace_controller.restore_last_session")
    def restore_last_session(self):
        session = self.window.user_data["last_session"]
        content_type = str(session.get("content_type") or "")
        pdf_path = str(session.get("pdf_path") or "")
        video_path = str(session.get("video_path") or "")

        def _try_video():
            if video_path and Path(video_path).exists():
                self.video_controller.video_service.set_offset(int(session.get("subtitle_offset_ms") or 0))
                self.video_controller.load_video(video_path, restore_position_ms=int(session.get("video_position_ms") or 0))
                srt_path = str(session.get("srt_path") or "")
                if srt_path and Path(srt_path).exists():
                    self.video_controller.load_subtitles(srt_path)
                return True
            return False

        def _try_pdf():
            if pdf_path and Path(pdf_path).exists():
                self.pdf_controller.load_pdf(
                    pdf_path,
                    initial_page_index=int(session.get("page_index") or 0),
                    initial_location=_entry_location(session),
                )
                return True
            return False

        if content_type == "pdf":
            if _try_pdf() or _try_video():
                return
        else:
            if _try_video() or _try_pdf():
                return
