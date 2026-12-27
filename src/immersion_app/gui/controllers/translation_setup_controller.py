"""How text gets translated: the mode, offline language packs, the DeepL key and the note about Google."""

from __future__ import annotations

import logging
import threading

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal
from PySide6.QtWidgets import QMessageBox

from immersion_app.core.deepl_key import read_deepl_key, write_deepl_key
from immersion_app.core.language_config import get_language_label
from immersion_app.core.language_pack_state import LanguagePackState
from immersion_app.core.signals import safe_emit
from immersion_app.core.user_data import save_user_data
from immersion_app.core.user_messages import is_busy_error
from immersion_app.integrations.language_packs import (
    DownloadCancelled, LanguagePack, PackError, download_pack, find_pack, is_installed,
)

logger = logging.getLogger(__name__)


class PackDownloadSignals(QObject):
    progress = Signal(float)
    finished = Signal(str)  # what went wrong, or ""


class PackDownloadTask(QRunnable):
    def __init__(self, pack: LanguagePack):
        super().__init__()
        self._pack = pack
        self._cancel = threading.Event()
        self.signals = PackDownloadSignals()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        problem = ""
        try:
            download_pack(self._pack, lambda share: safe_emit(self.signals.progress, share), self._cancel.is_set)
        except DownloadCancelled:
            problem = "Cancelled."
        except PackError as exc:
            problem = str(exc)
        except Exception as exc:
            logger.error("Language pack download failed", exc_info=True)
            problem = f"The download failed: {exc}"
        safe_emit(self.signals.finished, problem)


class TranslationSetupController(QObject):
    def __init__(self, window, translation_service, thread_pool: QThreadPool | None = None):
        super().__init__(window if isinstance(window, QObject) else None)
        self.window = window
        self.service = translation_service
        self._thread_pool = thread_pool or QThreadPool.globalInstance()
        self.packs = LanguagePackState(self)
        self.packs.changed.connect(self._refresh_dialogs)
        self._dialogs: list = []
        self._task: PackDownloadTask | None = None
        self._notice: QMessageBox | None = None
        self.service.set_deepl_key(read_deepl_key())
        # Nothing is sent in the background before the user has been told.
        self.service.online_prefetcher.set_allowed(self._preferences.get("google_notice_shown", False))
        self.service.backend_changed.connect(self._on_backend_changed)
        self.service.translation_failed.connect(self._on_translation_failed)

    @property
    def _preferences(self) -> dict:
        return self.window.user_data.setdefault("preferences", {})

    # ---- mode and DeepL --------------------------------------------------
    def set_mode(self, mode: str) -> None:
        self._preferences["translation_mode"] = mode
        self.service.set_mode(mode)

    def set_deepl_key(self, key: str) -> None:
        write_deepl_key(key)
        self.service.set_deepl_key(key.strip())

    def backend_label(self, backend: str) -> str:
        return {
            "offline": "Offline",
            "online": "Online (Google)" if self.service.uses_google else "Online (DeepL)",
        }.get(backend, "Automatic")

    # ---- the note about Google -------------------------------------------
    def _on_backend_changed(self, backend: str) -> None:
        # ``active_backend`` is set by a translation, not by choosing a mode.
        if backend == "online" and self.service.active_backend == "online" and self.service.uses_google:
            self._tell_about_google()

    def _on_translation_failed(self, _request_id: int, _text: str, message: str, visible: bool) -> None:
        if visible and self.service.uses_google and is_busy_error(message):
            self._tell_about_google()  # it was sent, though refused; the pack is the way out

    def _tell_about_google(self) -> None:
        if self._notice is not None or self._preferences.get("google_notice_shown", False):
            return
        parent = self.window
        if not parent.isVisible():  # only Screen Miner's window is open
            parent = self.window.screen_workspace_controller.window
            if parent is None or not parent.isVisible():
                return
        pair = self.service.learning_language, self.service.native_language
        box = QMessageBox(QMessageBox.Icon.Information, "Translating with Google", (
            "The app uses Google Translate when it can't translate offline. The words and sentences you translate "
            "are then sent to Google, and so are the new words of a page you open, so they are ready when you click them."
        ), parent=parent)
        offline = find_pack(*pair) is not None and not is_installed(*pair)
        if offline:
            box.setInformativeText("To keep everything on this computer, download the offline language pack.")
            download = box.addButton("Download offline pack", QMessageBox.ButtonRole.ActionRole)
            download.clicked.connect(lambda: self.download(*pair))
        else:
            box.setInformativeText("You can turn off translating pages ahead, or all online translation, in Settings.")
        box.setDefaultButton(box.addButton("OK", QMessageBox.ButtonRole.AcceptRole))
        box.finished.connect(self._on_notice_closed)
        self._notice = box
        box.open()

    def _on_notice_closed(self, _result: int) -> None:
        self._notice.deleteLater()
        self._notice = None
        self.google_was_explained()

    def google_was_explained(self) -> None:
        self._preferences["google_notice_shown"] = True
        save_user_data(self.window.user_data)
        self.service.online_prefetcher.set_allowed(True)

    # ---- language packs --------------------------------------------------
    def bind(self, dialog) -> None:
        """Connect the translation part of an open Settings dialog."""
        self._dialogs.append(dialog)
        dialog.languages_edited.connect(self._refresh_dialogs)
        dialog.pack_download_requested.connect(self.download)
        dialog.pack_cancel_requested.connect(self.cancel_download)
        dialog.finished.connect(lambda _result: self._dialogs.remove(dialog))
        self._refresh_dialogs()

    def _refresh_dialogs(self) -> None:
        for dialog in self._dialogs:
            dialog.set_pack_status(*self.pack_status(*dialog.language_pair()))

    def pack_status(self, source: str, target: str) -> tuple[str, str]:
        """(text, what the button does: "download", "cancel" or "" for no button)."""
        name = f"{get_language_label(source)} → {get_language_label(target)}"
        if self.packs.pair == (source, target):
            return f"{name}: downloading, {round(self.packs.share * 100)}%", "cancel"
        if source == target:
            return "Choose two different languages.", ""
        if is_installed(source, target):
            return f"{name}: ready. Works without internet.", ""
        pack = find_pack(source, target)
        if pack is None:
            return f"{name}: there is no offline pack for this pair; it is translated online.", ""
        if self.packs.pair is not None:
            return f"{name}: another pack is being downloaded.", ""
        text = f"{name}: not downloaded ({round(pack.size / 1e6)} MB)"
        if self.packs.problem and self.packs.problem[0] == (source, target):
            text += f". {self.packs.problem[1]}"
        return text, "download"

    def download(self, source: str, target: str) -> None:
        pack = find_pack(source, target)
        if pack is None or self._task is not None:
            return
        self._task = PackDownloadTask(pack)
        self._task.signals.progress.connect(self.packs.progress)
        self._task.signals.finished.connect(self._on_download_finished)
        self.packs.start((source, target))
        self.window._set_status("Downloading the offline language pack. Settings shows how far it is.")
        self._thread_pool.start(self._task)

    def cancel_download(self) -> None:
        if self._task is not None:
            self._task.cancel()

    def _on_download_finished(self, problem: str) -> None:
        self._task = None
        source, target = self.packs.pair
        self.packs.finish(problem)
        if problem:
            self.window._set_status(f"Offline language pack: {problem}", "warning")
            return
        self.service.clear_cache()  # forget that offline translation didn't work
        self.service.check_availability_async()
        self.window._set_status(
            f"{get_language_label(source)} → {get_language_label(target)} is now translated without internet.")
