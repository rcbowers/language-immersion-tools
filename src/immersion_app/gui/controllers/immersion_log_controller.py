"""Keeps the record for the immersion log and writes it into notes: *Tools → Log immersion* and its settings."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, QThreadPool
from PySide6.QtWidgets import QFileDialog

from immersion_app.core.immersion_log.activity import READING, SCREEN, VIDEO, ImmersionRecord, Material
from immersion_app.core.immersion_log.notes import LogError
from immersion_app.core.immersion_log.open_log import OpenLog
from immersion_app.core.immersion_log.target import target_for
from immersion_app.core.immersion_log.vault import Vault, find_vaults, write_log
from immersion_app.core.language_config import get_language_label
from immersion_app.core.lookup_tasks import LookupTask
from immersion_app.core.paths import STATE_DIR
from immersion_app.gui.widgets.immersion_log_dialog import ImmersionLogDialog

RECORD_PATH = STATE_DIR / "immersion_log.json"
_KINDS = {"video": VIDEO, "screen": SCREEN}


def _file_material(path: str, kind: str) -> Material:
    return Material(os.path.normcase(os.path.abspath(path)), Path(path).stem, kind)


class ImmersionLogController(QObject):
    def __init__(self, window, thread_pool: QThreadPool | None = None, record: ImmersionRecord | None = None):
        super().__init__(window)
        self.window = window
        self.tracker = window.usage_tracker
        self.record = record or ImmersionRecord(RECORD_PATH, parent=self)
        self._thread_pool = thread_pool or QThreadPool.globalInstance()
        self._log: OpenLog | None = None
        self._draft = None  # the one that is shown
        self._saving = False
        self._dialog: ImmersionLogDialog | None = None
        self._panel = None  # the page in the Settings dialog, while that is open
        self._waiting_for: dict[int, tuple] = {}  # what a request was about
        self._request = 0

        self.tracker.set_language(window.learning_language)
        self.tracker.time_recorded.connect(self._on_time_recorded)
        window.mining_controller.word_looked_up.connect(
            lambda words: self._add_translated(window.learning_language, self._material("viewer"), words))
        window.lookup_controller.word_looked_up.connect(
            lambda words: self._add_translated(window.learning_language, self._material("lookup"), words))
        window.screen_workspace_controller.controller.word_looked_up.connect(
            lambda words, language: self._add_translated(language, self._material("screen"), words))
        window.anki_service.card_added.connect(self._on_card_made)
        window.anki_service.card_queued.connect(lambda payload, _reason: self._on_card_made(payload))
        window.anki_service.card_removed.connect(self._on_card_removed)
        window.settings_controller.settings_applied.connect(self._on_settings_applied)
        self._apply_preferences()

    @property
    def _preferences(self) -> dict:
        return self.window.user_data["preferences"]

    @property
    def enabled(self) -> bool:
        return bool(self._preferences.get("log_enabled"))

    def _target(self, language: str):
        return target_for(self._preferences, language)

    def _apply_preferences(self) -> None:
        self.tracker.screen_idle_minutes = self._preferences.get("screen_idle_minutes", self.tracker.screen_idle_minutes)

    def flush(self) -> None:
        self.record.flush()

    # ---- what happens in the app -----------------------------------------
    def _material(self, origin: str) -> Material:
        if origin == "lookup":
            source = self.window.lookup_state.source
            if source is None:
                return Material("lookup", "")  # only the words are logged
            if source.source_type == "url":
                return Material(source.path, source.label, READING)
            return _file_material(source.path, VIDEO if source.source_type == "srt" else READING)
        source = self.tracker.current_source
        if source is None:
            return Material(origin, "")
        path, file_type, name = source
        if file_type == "screen":
            return Material(path, name, SCREEN)
        return _file_material(path, _KINDS.get(file_type, READING))

    def _on_time_recorded(self, session: dict, pages: list[int]) -> None:
        if not self.enabled:
            return
        kind = _KINDS.get(session["file_type"], READING)
        name = session["metadata"]["source_name"]
        material = Material(session["file_path"], name if kind == SCREEN else Path(name).stem, kind)
        day = datetime.fromisoformat(session["start_time"]).date()
        self.record.add_time(day, session.get("language", self.window.learning_language), material,
                             session["duration_seconds"], pages)

    def _add_translated(self, language: str, material: Material, words: str) -> None:
        if self.enabled and words.strip():
            self.record.add_translated(language, material, words.strip())

    @staticmethod
    def _word_of(payload: dict) -> str:
        """A card without a word is about the sentence."""
        card = payload.get("queue_payload") or payload
        return card.get("word") or card.get("sentence", "")

    def _on_card_made(self, payload: dict) -> None:
        origin = payload.get("origin")
        if self.enabled and origin in ("viewer", "lookup", "screen"):
            self.record.add_card(payload.get("language") or self.window.learning_language, self._material(origin), self._word_of(payload))

    def _on_card_removed(self, payload: dict) -> None:
        self.record.remove_card(payload.get("language") or self.window.learning_language, self._word_of(payload))

    # ---- the log ------------------------------------------------------------
    def open(self) -> None:
        """Draft a log of everything since the last one. Without a log yet, set it up."""
        if not self.enabled:
            self.window._open_settings("log")
            return
        if self._dialog is not None:
            self._dialog.raise_()
            return
        self.tracker.checkpoint()
        self._log = OpenLog(self.record.close(), self._target, get_language_label)
        language = self.window.learning_language
        self._draft = next((draft for draft in self._log.drafts if draft.language == language),
                           self._log.drafts[0] if self._log.drafts else None)
        dialog = self._dialog = ImmersionLogDialog(self.window)
        dialog.draft_chosen.connect(self._show_draft)
        dialog.save_requested.connect(self.save)
        dialog.settings_requested.connect(lambda: self.window.settings_controller.show_dialog("log", dialog))
        dialog.finished.connect(self._on_dialog_closed)
        self._show_log()
        dialog.open()

    def _show_draft(self, index: int) -> None:
        self._draft = self._log.drafts[index]
        self._show_log()

    def _show_log(self) -> None:
        drafts = self._log.drafts
        names = [f"{self._day_name(draft.day)} · {get_language_label(draft.language)}" for draft in drafts]
        self._dialog.show_log(names, drafts.index(self._draft) if self._draft else -1, self._draft)
        self._check_vault()

    @staticmethod
    def _day_name(day) -> str:
        days = (datetime.now().date() - day).days
        return {0: "Today", 1: "Yesterday"}.get(days) or f"{day:%A}"

    def _check_vault(self) -> None:
        """Say before anything is written that the folder is missing."""
        folder = self._preferences.get("log_vault", "")
        self._run(lambda: self._problem_of(lambda: Vault(folder).root()), self._on_vault_checked)

    @staticmethod
    def _problem_of(work) -> LogError | None:
        try:
            work()
        except LogError as problem:
            return problem
        return None

    def _on_vault_checked(self, _about, problem: LogError | None) -> None:
        if self._dialog is not None and not self._saving and problem:
            self._dialog.show_problem(str(problem), settings=True)

    def save(self) -> None:
        if self._saving or self._draft is None:
            return
        draft, target = self._draft, self._target(self._draft.language)
        vault = Vault(self._preferences.get("log_vault", ""))
        boxes = self._log.to_write(draft)
        texts = [(box.part, box.text.strip("\r\n")) for box in boxes]
        self._set_saving(True)

        def write() -> list[tuple[str, str, LogError | None]]:
            results = []
            for part, text in texts:
                try:
                    results.append((part, write_log(vault, target, part, text, draft.day) if text.strip() else "", None))
                except LogError as problem:
                    results.append((part, "", problem))
            return results

        self._run(write, self._on_saved, draft, target.parts())

    def _on_saved(self, about, results) -> None:
        draft, needed = about
        self._set_saving(False)
        ids, problems = self._log.ids(draft), []
        for part, name, problem in results:
            if problem:
                problems.append(problem)
                continue
            next(box for box in draft.boxes if box.part == part).saved_to = name
            self.record.mark_done(ids, part, set(needed))
        if problems:
            self._dialog.show_log_saved(draft)
            self._dialog.show_problem("\n".join(dict.fromkeys(map(str, problems))),
                                      settings=any(problem.fix for problem in problems))
            return
        for part in set(needed) - {box.part for box in draft.boxes}:
            self.record.mark_done(ids, part, set(needed))  # nothing to write there, now or later
        saved = list(dict.fromkeys(box.saved_to for box in draft.boxes if box.saved_to))
        if saved:
            self.window._set_status(f"Log added to {' and '.join(saved)}.")
        self._log.drafts.remove(draft)
        self._draft = self._log.drafts[0] if self._log.drafts else None
        if self._draft is None:
            self._dialog.accept()
        else:
            self._show_log()

    def _set_saving(self, saving: bool) -> None:
        self._saving = saving
        self._dialog.set_saving(saving)

    def _on_dialog_closed(self, _result) -> None:
        self._dialog.deleteLater()
        self._dialog = self._log = self._draft = None

    # ---- settings -------------------------------------------------------------
    def _on_settings_applied(self) -> None:
        self._apply_preferences()
        if self._dialog is None or self._saving:
            return
        key = self._draft.key if self._draft else None
        self._log.refresh()
        self._draft = next((draft for draft in self._log.drafts if draft.key == key),
                           self._log.drafts[0] if self._log.drafts else None)
        self._dialog.refresh_theme()
        self._show_log()

    def bind(self, panel) -> None:
        """Do for the settings page what needs the disk."""
        self._panel = panel
        panel.destroyed.connect(lambda: self._forget_panel(panel))
        panel.browse_vault_requested.connect(self._browse_vault)
        panel.browse_note_requested.connect(self._browse_note)
        self._run(find_vaults, self._on_vaults_found, panel)

    def _forget_panel(self, panel) -> None:
        if self._panel is panel:
            self._panel = None

    def _on_vaults_found(self, about, vaults: list[str]) -> None:
        if about[0] is self._panel:
            self._panel.set_known_vaults(vaults)

    def _browse_vault(self) -> None:
        folder = QFileDialog.getExistingDirectory(self._panel, "Vault folder", self._panel.vault_folder() or str(Path.home()))
        if folder:
            self._panel.set_vault_folder(folder)

    def _browse_note(self, part: str) -> None:
        """``part``: whose note, the log's own or that of one of its tables."""
        panel, vault = self._panel, Vault(self._panel.vault_folder())
        try:
            root = str(vault.root())
            path, _ = QFileDialog.getOpenFileName(panel, "Choose a note", root, "Notes (*.md)")
            if not path:
                return
            note = vault.relative(path)
        except LogError as problem:
            panel.show_problem(str(problem))
            return
        panel.show_problem("")
        if part == "note":
            panel.set_note(note)
            return

        def read():
            try:
                return vault.tables(note)
            except (LogError, OSError) as problem:
                return LogError(str(problem))

        self._run(read, self._on_tables_read, panel, part, note)

    def _on_tables_read(self, about, tables) -> None:
        panel, part, note = about
        if panel is not self._panel:
            return
        if isinstance(tables, LogError):
            panel.show_problem(str(tables))
        elif not tables:
            panel.show_problem(f"There are no tables in {note}.")
        else:
            panel.set_tables(part, note, tables)

    # ---- helpers ----------------------------------------------------------------
    def _run(self, work, done, *about) -> None:
        """Run ``work`` off the UI thread, then ``done(about, result)``."""
        self._request += 1
        self._waiting_for[self._request] = (done, about)
        task = LookupTask(self._request, work)
        task.signals.finished.connect(self._on_done)
        task.signals.failed.connect(self._on_failed)
        self._thread_pool.start(task)

    def _on_done(self, request: int, result) -> None:
        done, about = self._waiting_for.pop(request)
        done(about, result)

    def _on_failed(self, request: int, message: str) -> None:
        self._waiting_for.pop(request)
        if self._saving:
            self._set_saving(False)
        if self._dialog is not None:
            self._dialog.show_problem(f"That didn't work: {message}", settings=False)
