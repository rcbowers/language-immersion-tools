"""Own the floating Screen Miner lifecycle inside the main workspace."""

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QMessageBox

from immersion_app.core.mode import WorkspaceMode
from immersion_app.core.screen_miner_settings import ScreenMinerSettings
from immersion_app.core.screen_miner_state import ScreenMinerState
from immersion_app.gui.controllers.global_hotkey import GlobalHotkey
from immersion_app.gui.controllers.screen_miner_controller import ScreenMinerController
from immersion_app.gui.controllers.screen_miner_settings_controller import ScreenMinerSettingsController
from immersion_app.gui.widgets.screen_miner_window import SHORTCUT_HELP, ScreenMinerWindow
from immersion_app.integrations.ocr_backends import TesseractOcr


class ScreenWorkspaceController(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.main_window = window
        self._active = False
        self.settings = ScreenMinerSettings.load()
        self.state = ScreenMinerState(self)
        self.window = ScreenMinerWindow(self.state)
        self.controller = ScreenMinerController(
            self.window, self.state, ocr=TesseractOcr(),
            translator=window.translation_service, anki_service=window.anki_service,
            preferences=lambda: window.user_data["preferences"],
            thread_pool=window.thread_pool, parent=self,
        )
        self.settings_controller = ScreenMinerSettingsController(
            self.window, window.user_data, window.anki_service, self.settings,
            shared_controller=window.settings_controller, thread_pool=window.thread_pool, parent=self,
        )
        self.hotkey = GlobalHotkey(self)
        self.hotkey.triggered.connect(self.controller.start_lasso)
        self.window.settings_requested.connect(self.settings_controller.show_dialog)
        self.window.help_requested.connect(self.show_help)
        self.window.quit_requested.connect(self.window.close)
        self.window.closing.connect(self.leave)
        self.settings_controller.settings_applied.connect(self.apply_settings)
        window.mode_manager.mode_changed.connect(self._on_mode_changed)
        window.translation_service.backend_changed.connect(self._on_backend_changed)
        window.appearance_manager.appearance_changed.connect(self._on_theme_changed)

    def enter(self):
        self.main_window.mode_manager.set_mode(WorkspaceMode.SCREEN)
        self._active = True
        if self.settings.geometry:
            self.window.setGeometry(*self.settings.geometry)
        self.window.apply_theme()
        self.window.set_invisible(self.settings.invisible)
        self.window.show()
        self.main_window.hide()
        self.apply_settings()

    def apply_settings(self):
        self.controller.clear_line()
        error = self.hotkey.start(self.settings.hotkey)
        self.window.set_hotkey("" if error else self.settings.hotkey)
        if error:
            self.state.set_status(f"Global hotkey unavailable: {error}. Use Lasso or paste text.", "warning")

    def leave(self):
        if self.main_window.mode_manager.current_mode == WorkspaceMode.SCREEN:
            self.main_window.mode_manager.set_mode(WorkspaceMode.WELCOME)

    def _on_mode_changed(self, mode):
        """Put the main window back whichever way Screen Miner mode ends."""
        if not self._active or mode == WorkspaceMode.SCREEN:
            return
        self._active = False
        geometry = self.window.geometry()
        self.settings.geometry = [geometry.x(), geometry.y(), geometry.width(), geometry.height()]
        self.settings.save()
        self.hotkey.stop()
        self.controller.deactivate()
        # Show before hiding, so the app never has zero visible windows.
        self.main_window.show()
        self.window.hide()
        self.main_window.raise_()
        self.main_window.activateWindow()

    def _on_backend_changed(self, backend):
        label = {"auto": "Automatic", "offline": "MarianMT", "online": "Google Translate fallback"}[backend]
        self.window.setWindowTitle(f"Screen Miner · {label}")

    def _on_theme_changed(self, _mode):
        self.window.apply_theme()

    def show_help(self):
        rows = "".join(
            f"<tr><td><b>{keys.format(hotkey=self.settings.hotkey)}</b>&nbsp;&nbsp;</td><td>{what}</td></tr>"
            for keys, what in SHORTCUT_HELP
        )
        QMessageBox.information(self.window, "Screen Miner shortcuts", f"<table>{rows}</table>")
