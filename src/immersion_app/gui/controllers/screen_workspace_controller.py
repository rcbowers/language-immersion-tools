"""Own the floating Screen Miner lifecycle inside the main workspace."""

from PySide6.QtCore import QObject

from immersion_app.core.capture_support import capture_problem
from immersion_app.core.mode import WorkspaceMode
from immersion_app.core.screen_miner_settings import PASTE_HOTKEY, ScreenMinerSettings
from immersion_app.core.screen_miner_state import ScreenMinerState
from immersion_app.gui.controllers.global_hotkey import GlobalHotkey
from immersion_app.gui.controllers.screen_miner_controller import ScreenMinerController
from immersion_app.gui.controllers.screen_miner_settings_controller import ScreenMinerSettingsController
from immersion_app.gui.widgets.screen_miner_tab import ScreenMinerTab
from immersion_app.gui.widgets.screen_miner_window import ScreenMinerWindow
from immersion_app.integrations.ocr_backends import ScreenOcr


class ScreenWorkspaceController(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.main_window = window
        self._active = False
        self.settings = ScreenMinerSettings.load()
        self.state = ScreenMinerState(self)
        self.window = ScreenMinerWindow(self.state)
        self.tab = ScreenMinerTab()
        self._title = ""  # what the study time is counted for
        self._collapsed_geometry = None  # where to put the window back; set while collapsed
        self.controller = ScreenMinerController(
            self.window, self.state, ocr=ScreenOcr(),
            translator=window.translation_service, anki_service=window.anki_service,
            preferences=lambda: window.user_data["preferences"],
            thread_pool=window.thread_pool, parent=self,
        )
        self.settings_controller = ScreenMinerSettingsController(
            self.window, window.user_data, window.anki_service, self.settings,
            shared_controller=window.settings_controller, thread_pool=window.thread_pool, parent=self,
        )
        self.controller.line_requested.connect(window.usage_tracker.record_activity)
        self.hotkey = GlobalHotkey(self)
        self.hotkey.triggered.connect(self.controller.start_lasso)
        self.paste_hotkey = GlobalHotkey(self)
        self.paste_hotkey.triggered.connect(self.controller.paste_text)
        self.window.collapse_requested.connect(lambda: self.state.set_collapsed(True))
        self.tab.expand_requested.connect(lambda: self.state.set_collapsed(False))
        self.state.changed.connect(self._sync_collapsed)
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
        self.window.set_invisible(self.settings.invisible)  # before it is shown, or it would flicker
        self.window.show()
        self.main_window.hide()
        self._title = self.settings.title
        self.main_window.usage_tracker.on_screen_started(self._title)
        self.apply_settings()

    def apply_settings(self):
        if not self._active:  # changed in the main window; ``enter`` applies them
            return
        if self.settings.title != self._title:
            self._title = self.settings.title
            self.main_window.usage_tracker.on_screen_started(self._title)
        self.window.set_invisible(self.settings.invisible)
        self.controller.clear_line()
        problem = capture_problem()
        self.window.set_capture_problem(problem)
        if problem:  # the keys that work from any window can't work there either
            self.window.set_hotkey("")
            return
        error = self.hotkey.start(self.settings.hotkey)
        self.window.set_hotkey("" if error else self.settings.hotkey)
        paste_error = self.paste_hotkey.start(PASTE_HOTKEY)
        problems = []
        if error:
            problems.append(f"The capture key can't be used: {error}. Use the Capture button or paste text.")
        if paste_error:
            problems.append(f"{PASTE_HOTKEY} unavailable: {paste_error}. Use Ctrl+V in this window.")
        if problems:
            self.state.set_status(" ".join(problems), "warning")

    def leave(self):
        if self.main_window.mode_manager.current_mode == WorkspaceMode.SCREEN:
            self.main_window.mode_manager.set_mode(WorkspaceMode.WELCOME)

    def bring_forward(self):
        self.state.set_collapsed(False)
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def _on_mode_changed(self, mode):
        """Put the main window back whichever way Screen Miner mode ends."""
        if not self._active or mode == WorkspaceMode.SCREEN:
            return
        self._active = False
        geometry = self._collapsed_geometry or self.window.geometry()
        self._collapsed_geometry = None
        self.tab.hide()
        self.state.set_collapsed(False)
        self.settings.geometry = [geometry.x(), geometry.y(), geometry.width(), geometry.height()]
        self.settings.save()
        self.hotkey.stop()
        self.paste_hotkey.stop()
        self.controller.deactivate()
        # Show before hiding, so the app never has zero visible windows.
        self.main_window.show()
        self.window.hide()
        self.main_window.raise_()
        self.main_window.activateWindow()

    def _sync_collapsed(self):
        """Swap between the window and its edge tab to match the state."""
        if not self._active or self.state.collapsed == (self._collapsed_geometry is not None):
            return
        if self.state.collapsed:
            self._collapsed_geometry = self.window.geometry()
            self.tab.show_beside(self._collapsed_geometry)
            self.window.hide()
            # A new native window next time: Cinnamon can drop "always on top" for a re-shown one.
            self.window.destroy()
        else:
            geometry, self._collapsed_geometry = self._collapsed_geometry, None
            self.window.setGeometry(geometry)
            self.window.show()
            self.window.render_state()  # fits anything that arrived while it was hidden
            self.window.raise_()
            self.window.activateWindow()
            self.tab.hide()

    def _on_backend_changed(self, backend):
        label = self.main_window.translation_setup_controller.backend_label(backend)
        self.window.setWindowTitle(f"Screen Miner · {label}")

    def _on_theme_changed(self, _mode):
        self.window.apply_theme()

    def show_help(self):
        self.main_window.help_controller.show(parent=self.window, hotkey=self.settings.hotkey)
