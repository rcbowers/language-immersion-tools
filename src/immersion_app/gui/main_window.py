"""Unified sentence mining workspace."""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

from PySide6.QtCore import QEvent, Qt, QThreadPool, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QMainWindow,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from immersion_app.core.language_profiles import activate_profiles
from immersion_app.core.reading_layout import ReadingLayout, set_current_layout
from immersion_app.core.saved_places import SavedPlaces
from immersion_app.core.activity_analytics import ActivityAnalyticsManager
from immersion_app.core.anki_analytics import AnkiAnalyticsManager
from immersion_app.core.anki_service import AnkiService
from immersion_app.core.appearance_manager import AppearanceManager, AppearanceMode
from immersion_app.core.bookmarks import Bookmarks
from immersion_app.core.completion_tracker import CompletionTracker
from immersion_app.core.content_browser_manager import ContentBrowserManager
from immersion_app.core.preview_generator import PreviewGenerator
from immersion_app.core.main_thread_monitor import MainThreadBlockDetector
from immersion_app.core.usage_time_tracker import UsageTimeTracker
from immersion_app.core.language_config import (
    DEFAULT_LEARNING_LANGUAGE,
    DEFAULT_NATIVE_LANGUAGE,
    get_language_label,
    list_language_codes,
)
from immersion_app.core.known_words_state import KnownWordsState
from immersion_app.core.lookup_state import LookupState
from immersion_app.core.mode import WorkspaceMode, ModeManager
from immersion_app.core.logging_config import log_startup
from immersion_app.core.perf import perf_timed
from immersion_app.core.pdf_service import PDFService
from immersion_app.core.selection_state import SelectionState
from immersion_app.core.shortcuts import ShortcutManager
from immersion_app.core.status_state import StatusState
from immersion_app.core.translation_service import TranslationService
from immersion_app.core.video_service import VideoService
from immersion_app.core.paths import DATA_ROOT, PREVIEW_DIR
from immersion_app.core.user_data import flush_user_data, load_user_data, save_user_data, take_recovery
from immersion_app.gui.controllers import (
    AnalyticsController,
    LookupController,
    MiningController,
    PDFController,
    VideoController,
    WorkspaceController,
)
from immersion_app.gui.controllers.anki_setup_controller import AnkiSetupController
from immersion_app.gui.controllers.backup_controller import BackupController
from immersion_app.gui.controllers.feedback_controller import FeedbackController
from immersion_app.gui.controllers.generate_content_controller import GenerateContentController
from immersion_app.gui.controllers.player_controller import PlayerController
from immersion_app.gui.controllers.popover_controller import PopoverController
from immersion_app.gui.controllers.queue_controller import QueueController
from immersion_app.gui.controllers.immersion_log_controller import ImmersionLogController
from immersion_app.gui.controllers.language_controller import LanguageController
from immersion_app.gui.controllers.reading_controller import ReadingController
from immersion_app.gui.controllers.settings_controller import SettingsController
from immersion_app.gui.controllers.help_controller import HelpController
from immersion_app.gui.controllers.support_controller import SupportController
from immersion_app.gui.controllers.shortcut_controller import ShortcutController
from immersion_app.gui.widgets.keyboard_focus import KeyboardFocus
from immersion_app.gui.controllers.screen_workspace_controller import ScreenWorkspaceController
from immersion_app.gui.controllers.subtitle_generation_controller import SubtitleGenerationController
from immersion_app.gui.controllers.translation_setup_controller import TranslationSetupController
from immersion_app.gui.controllers.file_drop_controller import FileDropController
from immersion_app.gui.controllers.welcome_controller import WelcomeController
from immersion_app.gui.controllers.word_highlight_controller import WordHighlightController
from immersion_app.gui.controllers.words_controller import WordsController
from immersion_app.gui.activity_monitor import UserActivityMonitor
from immersion_app.gui.widgets.lookup_panel import LookupPanel
from immersion_app.gui.controllers.mode_switch_controller import ModeSwitchController
from immersion_app.gui.widgets.command_bar import CommandBar
from immersion_app.gui.widgets.translation_popover import TranslationPopover
from immersion_app.gui.controllers.find_controller import FindController
from immersion_app.gui.widgets.pdf_page import PdfPage
from immersion_app.gui.widgets.startup_overlay import StartupOverlay
from immersion_app.gui.widgets.video_page import VideoPage
from immersion_app.gui.widgets.welcome_page import WelcomePage
from immersion_app.gui.theme import Theme
from immersion_app.gui.title_bars import match_title_bars
from immersion_app.media.subtitle_parser import SUBTITLE_SUFFIXES

SUBTITLE_FILE_FILTER = f"Subtitles ({' '.join('*' + suffix for suffix in SUBTITLE_SUFFIXES)})"


class UnifiedSentenceMinerWindow(QMainWindow):
    restart_requested = False
    SUPPORTED_CONTENT_FILTER = "Content Files (*.pdf *.epub *.mp4 *.mkv *.avi *.mov *.webm)"

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Language Immersion Tools")
        self.resize(1680, 980)

        self.thread_pool = QThreadPool.globalInstance()
        self.user_data = load_user_data()
        activate_profiles(self.user_data)
        self.appearance_manager = AppearanceManager(
            self.user_data["preferences"].get("theme_mode", AppearanceMode.LIGHT.value)
        )
        Theme.apply_mode(self.appearance_manager.mode_string())
        self.anki_analytics = AnkiAnalyticsManager(self.user_data)
        self.word_highlights = WordHighlightController(self, self.anki_analytics)
        log_startup(self.user_data)

        # Mode management
        self.mode_manager = ModeManager()
        self.selection = SelectionState()
        self.lookup_state = LookupState(self)
        self.status_state = StatusState(self)
        self.shortcut_manager = ShortcutManager()
        self.anki_service = AnkiService(thread_pool=self.thread_pool, parent=self)
        self._close_when_anki_idle = False
        self.anki_service.idle.connect(self._on_anki_idle)
        self.translation_service = TranslationService(
            learning_language=self.user_data["preferences"].get("learning_language", DEFAULT_LEARNING_LANGUAGE),
            native_language=self.user_data["preferences"].get("native_language", DEFAULT_NATIVE_LANGUAGE),
            mode=self.user_data["preferences"].get("translation_mode", "auto"),
            thread_pool=self.thread_pool,
            parent=self,
        )
        self.pdf_service = PDFService(parent=self)
        self.video_service = VideoService(
            subtitle_offset_ms=int(self.user_data["last_session"].get("subtitle_offset_ms") or 0),
            parent=self,
        )
        self.completion_tracker = CompletionTracker(self.user_data)
        self.bookmarks = Bookmarks(self.user_data)
        self.known_words = KnownWordsState(self.user_data, parent=self)
        set_current_layout(ReadingLayout.from_preferences(self.user_data["preferences"]))
        self.content_browser_manager = ContentBrowserManager(self.user_data)
        self.preview_generator = PreviewGenerator(PREVIEW_DIR)

        # Initialize usage time tracker and connect to service signals
        self._block_detector = MainThreadBlockDetector(parent=self)
        self._block_detector.start()
        self.usage_tracker = UsageTimeTracker(self.user_data)
        self.activity_analytics = ActivityAnalyticsManager(self.user_data, anki_analytics=self.anki_analytics, parent=self)
        self.pdf_service.document_loaded.connect(self.usage_tracker.on_document_loaded)
        self.pdf_service.document_closed.connect(self.usage_tracker.on_document_closed)
        # Only real user input and user-visible translations count as activity.
        # (Selection clears and background prefetch translations must not.)
        self.translation_service.translation_ready.connect(
            lambda _request_id, _text, _translation, visible: visible and self.usage_tracker.record_activity()
        )
        self.activity_monitor = UserActivityMonitor(parent=self)
        self.activity_monitor.activity.connect(self.usage_tracker.record_activity)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self.activity_monitor)
            # Focus = any Language Immersion Tools window (main window, dialogs, popovers) is active.
            app.applicationStateChanged.connect(self._on_application_state_changed)
            self.usage_tracker.set_window_focused(
                app.applicationState() == Qt.ApplicationState.ApplicationActive
            )
        self.usage_tracker.session_ended.connect(lambda *_: self.activity_analytics.refresh())

        self.current_source_name = ""
        self.current_source_location = ""
        self.learning_language = self.user_data["preferences"].get("learning_language", DEFAULT_LEARNING_LANGUAGE)
        self.native_language = self.user_data["preferences"].get("native_language", DEFAULT_NATIVE_LANGUAGE)

        self.current_pdf_path = ""
        self.current_page_index = 0
        self.media_player = None
        self.audio_output = None
        self.current_video_path = ""
        self.current_srt_path = ""
        self._initial_layout_pending = True

        self._build_ui()
        # Before any controller connects: they expect the window to have changed its page already.
        self.mode_manager.mode_changed.connect(self._on_mode_changed_internal)
        self.mode_manager.mode_transition_failed.connect(self._on_mode_transition_failed)
        self.mining_controller = MiningController(
            self,
            self.selection,
            self.translation_service,
            self.anki_service,
            self.anki_analytics,
            parent=self,
        )
        self.pdf_controller = PDFController(
            self, self.pdf_service, self.selection, self.mining_controller, self.content_browser_manager,
            SavedPlaces(self.user_data, self.completion_tracker, self.bookmarks))
        self.reading_controller = ReadingController(
            self, self.pdf_controller, self.bookmarks, self.completion_tracker)
        self.find_controller = FindController(self, self.pdf_service, self.pdf_controller, self.find_bar)
        self.video_controller = VideoController(self, self.video_service, self.mining_controller, self.content_browser_manager)
        self.player_controller = PlayerController(self, self.video_page, self.video_controller)
        self.subtitle_generation_controller = SubtitleGenerationController(self, self.video_controller, self.thread_pool)
        self.mining_controller.editing_started.connect(self.video_controller.pause_for_editing)
        self.mining_controller.editing_finished.connect(self.video_controller.resume_after_editing)
        self.workspace_controller = WorkspaceController(self, self.pdf_controller, self.video_controller)
        self.generate_content_controller = GenerateContentController(self, self.pdf_controller, self.thread_pool)
        self.lookup_controller = LookupController(
            self, self.lookup_state, self.anki_service, thread_pool=self.thread_pool, parent=self)
        self.analytics_controller = AnalyticsController(self, self.activity_analytics)
        self.backup_controller = BackupController(self, self.user_data, self.thread_pool)
        self.settings_controller = SettingsController(self, self.user_data, self.anki_service, thread_pool=self.thread_pool, parent=self)
        self.appearance_manager.appearance_changed.connect(self._on_appearance_changed)
        self.screen_workspace_controller = ScreenWorkspaceController(self)
        self.mode_switch_controller = ModeSwitchController(self)
        self.immersion_log_controller = ImmersionLogController(self, self.thread_pool)
        self.anki_setup_controller = AnkiSetupController(self, self.anki_service, self.thread_pool)
        self.anki_setup_controller.settings_requested.connect(lambda: self._open_settings("anki"))
        self.queue_controller = QueueController(self, self.anki_service, self.anki_setup_controller)
        self.queue_controller.count_changed.connect(self._on_queue_count_changed)
        self.feedback_controller.undo_requested.connect(self.anki_service.undo_card_async)
        self.anki_service.auto_send_queue = self.user_data["preferences"].get("auto_send_queue", True)
        self.anki_setup_controller.guide_changed.connect(self._on_anki_guide_changed)
        self.word_highlights.start(self.anki_service)
        self.anki_analytics.stats_changed.connect(self.activity_analytics.refresh)
        self.translation_setup_controller = TranslationSetupController(self, self.translation_service, self.thread_pool)
        self.words_controller = WordsController(self, self.known_words, self.thread_pool)
        self.welcome_controller = WelcomeController(self, self.welcome_page)
        self.file_drop_controller = FileDropController(self)
        self.language_controller = LanguageController(self)
        self._connect_widgets()
        self._show_translation_backend(self.translation_service.translation_mode)
        self.translation_service.check_availability_async()
        self.anki_service.refresh_connection()
        self.anki_service.start_watching()
        self._apply_theme(refresh_pdf=False)
        self.transport_bar.set_generation_note(self.subtitle_generation_controller.explain_missing())
        self.video_controller.apply_playback_preferences()
        self.video_controller.set_language(self.learning_language)
        self._startup_overlay = StartupOverlay(self)
        self._startup_overlay.show()
        QTimer.singleShot(0, self._deferred_startup)

    @perf_timed("main_window.deferred_startup")
    def _deferred_startup(self):
        self.workspace_controller.remember_last_session()
        self.command_bar.set_current_mode(self.mode_manager.current_mode)
        self.command_bar.set_welcome_mode(self.mode_manager.current_mode == WorkspaceMode.WELCOME)
        self.welcome_controller.refresh()
        self.queue_controller.refresh()
        self._update_command_bar_stats()
        self._startup_overlay.deleteLater()
        self._startup_overlay = None
        if recovery := take_recovery():
            self.backup_controller.tell_about_recovery(recovery)
        self.support_controller.check_for_update()

    @property
    def analytics_vocabulary(self) -> set[str]:
        """The words that are on a card."""
        return self.word_highlights.words

    @property
    def doc(self):
        """The open PDF document (owned by ``PDFService``), or None."""
        return self.pdf_service.doc

    def _build_ui(self):
        """Create every widget. Controllers come next, then ``_connect_widgets``."""
        main_container = QWidget()
        main_layout = QVBoxLayout(main_container)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.command_bar = CommandBar(self.user_data)
        self.command_bar.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        main_layout.addWidget(self.command_bar, stretch=0)
        self.help_controller = HelpController(self)
        self.support_controller = SupportController(self, self.command_bar.tools_button)
        self.keyboard_focus = KeyboardFocus(self)

        self.workspace_stack = QStackedWidget()
        self.workspace_stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.workspace_stack.setMinimumHeight(400)
        languages = [(code, get_language_label(code)) for code in list_language_codes()]
        self.welcome_page = WelcomePage(self.user_data, languages, self.content_browser_manager, self.preview_generator)
        self.pdf_page = PdfPage()
        self.video_page = VideoPage()
        self.lookup_page = LookupPanel(self.lookup_state)
        for page in (self.welcome_page, self.pdf_page, self.video_page, self.lookup_page):
            self.workspace_stack.addWidget(page)
        main_layout.addWidget(self.workspace_stack, stretch=1)
        self.setCentralWidget(main_container)

        # The parts of the pages that controllers work with.
        self.pdf_label = self.pdf_page.label
        self.scroll_area = self.pdf_page.scroll_area
        self.find_bar = self.pdf_page.find_bar
        self.pdf_status_bar = self.pdf_page.status_bar
        self.subtitle_label = self.video_page.subtitle_label
        self.transport_bar = self.video_page.transport_bar

        self.translation_popover = TranslationPopover(self)
        self.popover_controller = PopoverController(self, self.translation_popover, self.selection)
        self.feedback_controller = FeedbackController(self, self.status_state)

    def _connect_widgets(self):
        """Connect the widgets' signals to the controllers (no logic lives here)."""
        self._connect_command_bar()
        self._connect_reading()
        self._connect_video()
        self._connect_lookup()

        popover = self.translation_popover
        popover.add_requested.connect(self._add_now)
        popover.edit_requested.connect(self._edit_card)
        popover.retry_requested.connect(self.mining_controller.retry_translation)
        popover.closed.connect(self.video_controller.resume_after_lookup)
        popover.known_clicked.connect(self.word_highlights.toggle_known)
        popover.alternative_chosen.connect(self.mining_controller.choose_translation)

        self.translation_service.set_prefetch_enabled(self.user_data["preferences"].get("prefetch_enabled", True))
        self.translation_service.backend_changed.connect(self._show_translation_backend)
        self.translation_service.availability_changed.connect(self._on_translation_availability_changed)
        self.usage_tracker.active_status_changed.connect(self.pdf_status_bar.set_usage_tracking_active)
        self.usage_tracker.active_status_changed.connect(self.transport_bar.set_usage_tracking_active)
        self.shortcuts = ShortcutController(
            self, self.shortcut_manager, self.user_data["preferences"].get("shortcuts", {}))

    def _connect_command_bar(self):
        bar, tools = self.command_bar, self.command_bar.tools_button
        bar.open_requested.connect(self._open_content_dialog)
        bar.close_requested.connect(self._close_current_file)
        bar.analytics_requested.connect(self.analytics_controller.show_dialog)
        bar.help_requested.connect(self.help_controller.show)
        bar.settings_requested.connect(lambda: self._open_settings())
        bar.previous_page_requested.connect(self.pdf_controller.prev_page)
        bar.next_page_requested.connect(self.pdf_controller.next_page)
        bar.page_jump_requested.connect(self.pdf_controller.jump_to_page)
        bar.recent_file_selected.connect(self.workspace_controller.on_recent_file_selected)
        tools.space_sentences_requested.connect(self.generate_content_controller.space_out_sentences)
        tools.words_requested.connect(self.words_controller.open_current)
        tools.queue_requested.connect(self.queue_controller.show)
        tools.log_requested.connect(self.immersion_log_controller.open)
        tools.theme_toggle_requested.connect(self.appearance_manager.toggle_mode)

    def _connect_reading(self):
        page, controller, bar = self.pdf_page, self.pdf_controller, self.pdf_status_bar
        page.label.clicked.connect(self._on_pdf_click)
        page.label.hovered.connect(controller.hover_at)
        page.margin_pressed.connect(controller.click_outside_page)
        page.scrolled.connect(self.popover_controller.place)
        touch = page.page_touch
        touch.tapped.connect(self._on_pdf_tap)
        touch.selection_started.connect(controller.begin_drag_selection)
        touch.selection_moved.connect(controller.extend_drag_selection)
        touch.selection_finished.connect(controller.finish_drag_selection)
        page.margin_touch.tapped.connect(lambda _point: controller.click_outside_page())
        for gestures in (touch, page.margin_touch):
            gestures.pinch_moved.connect(controller.preview_zoom)
            gestures.pinch_finished.connect(lambda scale, center: controller.set_zoom(
                controller.zoom_factor * scale, anchor=self.pdf_label.mapFromGlobal(center)))
        bar.zoom_in_clicked.connect(controller.zoom_in)
        bar.zoom_out_clicked.connect(controller.zoom_out)
        bar.fit_width_clicked.connect(controller.fit_width)
        bar.reset_zoom_clicked.connect(controller.reset_zoom)
        bar.anki_status_clicked.connect(self.anki_setup_controller.fix)

    def _connect_video(self):
        controller, bar = self.video_controller, self.transport_bar
        self.video_page.picture_pressed.connect(self._clear_selection_state)
        self.subtitle_label.clicked.connect(lambda _word, index, modifiers: controller.on_subtitle_click(index, modifiers))
        self.subtitle_label.background_clicked.connect(lambda _modifiers: self._clear_selection_state())
        bar.play_pause_clicked.connect(controller.toggle_play_pause)
        bar.replay_clicked.connect(controller.replay_subtitle)
        bar.subtitle_step_requested.connect(controller.go_to_subtitle)
        bar.speed_changed.connect(controller.set_speed)
        bar.volume_slider.valueChanged.connect(controller.set_volume)
        bar.load_subtitles_requested.connect(self._open_subtitle_dialog)
        bar.generate_subtitles_requested.connect(self.subtitle_generation_controller.open)

    def _connect_lookup(self):
        panel, controller = self.lookup_page, self.lookup_controller
        panel.source_submitted.connect(controller.load_source)
        panel.word_submitted.connect(controller.submit_word)
        panel.add_requested.connect(controller.add)
        panel.step_requested.connect(controller.step_candidate)
        panel.window_adjust_requested.connect(controller.adjust_window)
        panel.back_requested.connect(controller.leave)
        panel.cancel_requested.connect(controller.cancel)
        panel.clear_source_requested.connect(controller.clear_source)
        panel.context_translation_requested.connect(controller.translate_context)
        panel.page_translation_requested.connect(controller.translate_page)
        panel.browse_context_requested.connect(controller.browse_context)
        controller.card_added.connect(panel.reset_for_next_word)
        controller.sources_changed.connect(lambda: panel.set_recent_sources(controller.recent_sources()))

    def _on_prefetch_toggled(self, enabled: bool):
        self.translation_service.set_prefetch_enabled(enabled)
        self.user_data["preferences"]["prefetch_enabled"] = enabled
        save_user_data(self.user_data)

    def _on_appearance_changed(self, mode: str):
        logger.info(f"Appearance changed to {mode}")
        Theme.apply_mode(mode)
        self.user_data["preferences"]["theme_mode"] = mode
        save_user_data(self.user_data)
        self._apply_theme(refresh_pdf=True)

    def _apply_theme(self, refresh_pdf: bool = True):
        match_title_bars()
        self.setStyleSheet(f"QMainWindow {{ background-color: {Theme.BG}; }}")
        for part in (
            self.command_bar, self.translation_popover, self.pdf_page, self.video_page, self.welcome_page, self.lookup_page,
            self.feedback_controller, self.reading_controller, self.queue_controller, self.words_controller,
        ):
            part.refresh_theme()
        self.find_controller.refresh_highlights()
        self.analytics_controller.refresh()
        if self.doc and refresh_pdf:
            self.pdf_controller.render_current_page()

    def resizeEvent(self, event):
        """Handle window resize - update layouts and reposition overlays."""
        super().resizeEvent(event)
        self._reposition_overlays()

    def _toggle_fullscreen(self):
        if self.isFullScreen():
            self.showMaximized()
        else:
            self.showFullScreen()

    def changeEvent(self, event):
        """Handle window state changes (maximize/minimize/fullscreen)."""
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self.command_bar.setVisible(not self.isFullScreen())
            # 50ms delay allows Qt to complete state transition
            QTimer.singleShot(50, self._reposition_overlays)

    def _on_application_state_changed(self, state):
        """Track app focus for usage time (any Language Immersion Tools window counts as focused)."""
        self.usage_tracker.set_window_focused(state == Qt.ApplicationState.ApplicationActive)

    def _reposition_overlays(self):
        """Reposition all floating overlays based on current window geometry."""
        self.feedback_controller.reposition()
        self.popover_controller.place()

    def _on_mode_changed_internal(self, mode: WorkspaceMode):
        """
        Internal mode change handler - SINGLE PLACE for mode changes.
        """
        logger.info(f"Mode changed to {mode}")
        if mode != WorkspaceMode.WELCOME:
            self.user_data.setdefault("onboarding", {})["started_immersion"] = True
            save_user_data(self.user_data)
        if mode != WorkspaceMode.PDF:
            self.find_controller.close()
        if mode == WorkspaceMode.SCREEN:
            self.feedback_controller.hide_all()  # this window is hidden; Screen Miner has its own status line
        # Update workspace stack
        self.command_bar.set_current_mode(mode)
        self.command_bar.set_welcome_mode(mode == WorkspaceMode.WELCOME)
        if mode == WorkspaceMode.WELCOME:
            self.workspace_stack.setCurrentWidget(self.welcome_page)
            self.command_bar.set_title("No document loaded")
            self.command_bar.set_file_loaded(False)
            self.command_bar.set_page_info(0, 0)
            self.welcome_controller.refresh()
        elif mode == WorkspaceMode.PDF:
            self.workspace_stack.setCurrentWidget(self.pdf_page)
            if self.doc:
                self.command_bar.set_page_info(self.current_page_index + 1, self.doc.page_count)
        elif mode == WorkspaceMode.VIDEO:
            self.workspace_stack.setCurrentWidget(self.video_page)
            self.command_bar.set_page_info(0, 0)
        elif mode == WorkspaceMode.LOOKUP:
            self.workspace_stack.setCurrentWidget(self.lookup_page)
            self.command_bar.set_title("Lookup")
            self.command_bar.set_file_loaded(False)
            self.command_bar.set_page_info(0, 0)
            self.lookup_page.set_recent_sources(self.lookup_controller.recent_sources())
            self.lookup_page.focus_word()

        # Update keyboard shortcuts
        self.shortcut_manager.update_for_mode(mode)
        logger.debug(f"Keyboard shortcuts updated for mode {mode}")

    def _on_mode_transition_failed(self, mode_name: str, reason: str):
        """Handle failed mode transition."""
        self._set_status(f"Cannot switch to {mode_name}: {reason}", "warning")

    def showEvent(self, event):
        super().showEvent(event)
        if self._initial_layout_pending:
            self._initial_layout_pending = False
            self._reposition_overlays()

    def _open_settings(self, page: str = ""):
        self.settings_controller.show_dialog(page)

    def _set_status(self, message, level="info", timeout_ms=None):
        self.status_state.show(message, level, timeout_ms)

    def _show_card_feedback(self, title: str, payload: dict, variant: str, reason: str = "", undo: bool = False):
        self.feedback_controller.show_card(title, payload, variant, reason, undo=undo)

    def _open_data_folder(self):
        DATA_ROOT.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(DATA_ROOT)))

    def _on_queue_count_changed(self, count: int):
        self.welcome_page.launcher.set_queue_count(count)
        self.command_bar.tools_button.set_queue_count(count)

    def _on_translation_availability_changed(self, availability: dict):
        if not any(availability.values()):
            self._set_status("Translation isn't available: there is no internet connection, and the offline language pack isn't downloaded.", "warning")

    def _show_translation_backend(self, backend: str):
        label = self.translation_setup_controller.backend_label(backend)
        self.pdf_status_bar.set_translation_mode(label)
        self.command_bar.set_translation_backend(label)

    def _set_appearance_mode(self, mode: str):
        self.appearance_manager.set_mode(mode)

    # ---- called by controllers -------------------------------------------
    def _update_selection_panel(self):
        self.popover_controller.update()

    def _show_translation_popover(self):
        self.popover_controller.show()

    def _close_popover(self):
        self.popover_controller.close()

    def _reset_pdf_scroll_position(self):
        self.pdf_page.scroll_to_top()

    def _ensure_media_player(self):
        self.player_controller.ensure_player()

    def _record_successful_card_add(self, word_text: str):
        self.word_highlights.record_card_added(word_text)

    def _open_content_dialog(self):
        self.workspace_controller.open_content_dialog()

    def _close_current_file(self):
        self.workspace_controller.close_current_file()

    def _on_pdf_click(self, point, modifiers):
        self.scroll_area.setFocus()  # take the keyboard back from the find box
        self.pdf_controller.click_at(point, modifiers)

    def _on_pdf_tap(self, point):
        self.scroll_area.setFocus()
        self.pdf_controller.tap_at(point)

    def _clear_selection_state(self):
        had_pdf_selection = not self.selection.pdf.is_empty()

        self.selection.clear_all()

        self.subtitle_label.highlight_word_range(None, None)

        if had_pdf_selection and self.pdf_service.doc and self.mode_manager.current_mode == WorkspaceMode.PDF:
            self.pdf_controller.refresh_highlights()
        self._close_popover()

    def _edit_card(self):
        if self.mode_manager.current_mode in (WorkspaceMode.PDF, WorkspaceMode.VIDEO):
            self.mining_controller.edit_card()

    def _on_escape(self):
        """Close the popover first, then the find bar, then leave fullscreen."""
        if self.translation_popover.isVisible():
            self._close_popover()
        elif not self.find_bar.isHidden():
            self.find_controller.close()
        elif self.isFullScreen():
            self._toggle_fullscreen()
        elif self.mode_manager.current_mode == WorkspaceMode.LOOKUP:
            self.lookup_controller.cancel()

    def _update_command_bar_stats(self):
        """Update the stats chip in the command bar."""
        today_count = self.anki_analytics.today_count()
        total_count = self.anki_analytics.total_vocabulary_count()
        self.command_bar.set_stats(today_count, total_count)

    def _on_anki_guide_changed(self, guide):
        self.pdf_status_bar.set_anki_status(guide.label, guide.detail, clickable=guide.action is not None)

    def _add_now(self):
        if self.mode_manager.current_mode == WorkspaceMode.LOOKUP:
            self.lookup_page.request_add()
            return
        self.mining_controller.add_now()

    def _open_subtitle_dialog(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load subtitles", "", SUBTITLE_FILE_FILTER)
        if not path:
            return
        self.video_controller.load_subtitles(path)

    def _persist_session(self):
        self.workspace_controller.persist_session()

    def _on_anki_idle(self):
        if self._close_when_anki_idle:
            QTimer.singleShot(0, self.close)

    def restart(self):
        """Close as usual; ``app.main`` starts the app again once everything is saved."""
        self.restart_requested = True
        self.close()

    def bring_forward(self):
        """Show whichever window the current mode uses, in front."""
        if self.mode_manager.current_mode == WorkspaceMode.SCREEN:
            self.screen_workspace_controller.bring_forward()
            return
        self.setWindowState((self.windowState() & ~Qt.WindowState.WindowMinimized) | Qt.WindowState.WindowActive)
        self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        if self.mode_manager.current_mode == WorkspaceMode.SCREEN:
            self.screen_workspace_controller.window.close()
        if self.anki_service.busy:
            self._close_when_anki_idle = True
            self._set_status("Finishing with Anki before closing…", timeout_ms=0)
            event.ignore()
            return
        self.anki_service.stop_watching()
        # Finalize usage time session before closing
        self.usage_tracker.finalize_current_session()
        self.immersion_log_controller.flush()
        self._persist_session()
        self.generate_content_controller.cancel()
        self.words_controller.shutdown()
        self.subtitle_generation_controller.cancel()
        self.translation_setup_controller.cancel_download()
        # Drop queued background work (prefetch translations etc.) and give running tasks a moment.
        self.thread_pool.clear()
        self.translation_service.shutdown(timeout_ms=1500)
        self.thread_pool.waitForDone(1500)
        # Write the final state synchronously so nothing is lost on exit.
        flush_user_data(self.user_data)
        super().closeEvent(event)
