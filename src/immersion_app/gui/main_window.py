"""Unified sentence mining workspace."""

from __future__ import annotations

import logging
import os
import subprocess
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QRunnable, Qt, QThreadPool, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QFrame,
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from immersion_app.core.anki import AnkiSettings, configure_anki, find_anki_executable, get_anki_settings
from immersion_app.core.activity_analytics import ActivityAnalyticsManager
from immersion_app.core.anki_analytics import AnkiAnalyticsManager
from immersion_app.core.anki_service import AnkiService
from immersion_app.core.anki_snapshot import load_snapshot, save_snapshot
from immersion_app.core.appearance_manager import AppearanceManager, AppearanceMode
from immersion_app.core.completion_tracker import CompletionTracker
from immersion_app.core.content_browser_manager import ContentBrowserManager
from immersion_app.core.preview_generator import PreviewGenerator
from immersion_app.core.main_thread_monitor import MainThreadBlockDetector
from immersion_app.core.usage_time_tracker import UsageTimeTracker
from immersion_app.core.language_config import (
    DEFAULT_LEARNING_LANGUAGE,
    DEFAULT_NATIVE_LANGUAGE,
    get_language_label,
    normalize_language_code,
)
from immersion_app.core.lookup_state import LookupState
from immersion_app.core.mode import WorkspaceMode, ModeManager
from immersion_app.core.perf import perf_timed
from immersion_app.core.pdf_service import PDFService
from immersion_app.core.selection_state import SelectionState
from immersion_app.core.shortcuts import ShortcutManager
from immersion_app.core.translation_service import TranslationService
from immersion_app.core.video_service import VideoService
from immersion_app.core.paths import DATA_ROOT, PREVIEW_DIR, PROCESSED_LOG_PATH, QUEUE_JSON_PATH
from immersion_app.core.queue_store import load_queue_entries, queue_count
from immersion_app.core.user_data import flush_user_data, load_user_data, save_user_data
from immersion_app.gui.controllers import (
    AnalyticsController,
    LookupController,
    MiningController,
    PDFController,
    VideoController,
    WorkspaceController,
)
from immersion_app.gui.controllers.generate_content_controller import GenerateContentController
from immersion_app.gui.controllers.settings_controller import SettingsController
from immersion_app.gui.controllers.screen_workspace_controller import ScreenWorkspaceController
from immersion_app.gui.activity_monitor import UserActivityMonitor
from immersion_app.gui.widgets.card_feedback_toast import CardFeedbackToast
from immersion_app.gui.widgets.getting_started_panel import GettingStartedPanel
from immersion_app.gui.widgets.lookup_panel import LookupPanel
from immersion_app.gui.widgets.immersion_launcher import ImmersionLauncher
from immersion_app.gui.widgets.pdf_clickable_label import ClickablePdfLabel as PdfClickableLabelWidget
from immersion_app.gui.widgets.queue_dialog import QueueDialog as QueueDialogWidget
from immersion_app.gui.widgets.subtitle_widget import ClickableSubtitleLabel
from immersion_app.gui.controllers.mode_switch_controller import ModeSwitchController
from immersion_app.gui.widgets.command_bar import CommandBar
from immersion_app.gui.widgets.mode_switch_button import MODE_CHOICES
from immersion_app.gui.widgets.translation_popover import TranslationPopover
from immersion_app.gui.widgets.touch_gestures import TouchGestures, TouchScroller, enable_touch_scrolling
from immersion_app.gui.widgets.find_bar import FindBar
from immersion_app.gui.controllers.find_controller import FindController
from immersion_app.gui.widgets.pdf_status_bar import PDFStatusBar
from immersion_app.gui.widgets.shortcut_panel import ShortcutPanel
from immersion_app.gui.widgets.transport_bar import TransportBar
from immersion_app.gui.theme import Theme
from immersion_app.integrations.subtitle_generation import generate_srt_from_video



class SubtitleGenerationSignals(QObject):
    progress = Signal(str)
    finished = Signal(str)
    failed = Signal(str)


class SubtitleGeneratorWorker(QRunnable):
    def __init__(self, video_path, model_size, language):
        super().__init__()
        self.video_path = video_path
        self.model_size = model_size
        self.language = language
        self.signals = SubtitleGenerationSignals()

    def run(self):
        try:
            path = generate_srt_from_video(
                self.video_path,
                output_path=str(Path(self.video_path).with_suffix(".srt")),
                model_size=self.model_size,
                language=self.language,
                progress_callback=lambda msg: self.signals.progress.emit(msg),
            )
            try:
                self.signals.finished.emit(path)
            except RuntimeError:
                return
        except Exception as exc:
            logger.error(f"Subtitle generation worker failed for {self.video_path}: {exc}", exc_info=True)
            try:
                self.signals.failed.emit(str(exc))
            except RuntimeError:
                return


class _StartupOverlay(QWidget):
    """Full-window overlay that blocks interaction while the session restores."""
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("StartupOverlay")
        self.setStyleSheet("background: rgba(0,0,0,0.45);")
        label = QLabel("Restoring session…", self)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setStyleSheet("color: white; font-size: 18px; background: transparent;")
        layout = QVBoxLayout(self)
        layout.addWidget(label, alignment=Qt.AlignmentFlag.AlignCenter)
        self._resize_to_parent()
        self.raise_()

    def _resize_to_parent(self):
        if self.parent():
            self.setGeometry(self.parent().rect())

    def resizeEvent(self, event):
        self._resize_to_parent()

    def mousePressEvent(self, event): event.accept()
    def mouseReleaseEvent(self, event): event.accept()
    def keyPressEvent(self, event): event.accept()


class UnifiedSentenceMinerWindow(QMainWindow):
    _popover_active = False  # stays True while the popover is only scrolled out of view
    SUPPORTED_CONTENT_FILTER = "Content Files (*.pdf *.epub *.mp4 *.mkv *.avi *.mov *.webm)"

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Language Immersion Tools")
        self.resize(1680, 980)

        self.thread_pool = QThreadPool.globalInstance()
        self._subtitle_thread_pool = QThreadPool.globalInstance()
        self.user_data = load_user_data()
        configure_anki(AnkiSettings.from_dict(self.user_data.get("anki")))
        self.appearance_manager = AppearanceManager(
            self.user_data["preferences"].get("theme_mode", AppearanceMode.LIGHT.value)
        )
        Theme.apply_mode(self.appearance_manager.mode_string())
        snapshot_words = load_snapshot()
        self.anki_analytics = AnkiAnalyticsManager(self.user_data, snapshot_words=snapshot_words)
        self.analytics_vocabulary = set(self.anki_analytics.vocabulary_seen)
        logger.info(f"Analytics vocabulary initialized with {len(self.analytics_vocabulary)} words ({len(snapshot_words)} from snapshot)")

        # Log startup configuration
        logger.info("=" * 60)
        logger.info("Language Immersion Tools - Application Startup")
        logger.info("=" * 60)
        logger.info(f"Learning Language: {self.user_data['preferences']['learning_language']}")
        logger.info(f"Native Language: {self.user_data['preferences']['native_language']}")
        logger.info(f"Translation Mode: {self.user_data['preferences']['translation_mode']}")
        logger.info(f"Theme Mode: {self.user_data['preferences'].get('theme_mode', 'light')}")
        logger.info(f"Video Playback Speed: {self.user_data['preferences']['video_playback_speed']}x")
        logger.info(f"Recent Files: {len(self.user_data['recent_files'])} file(s)")
        logger.info(f"Total Cards Added: {self.user_data['analytics']['cards_added_total']}")
        logger.info(f"Vocabulary Seen: {len(self.user_data['analytics'].get('vocabulary_seen', []))} words")
        logger.info("-" * 60)
        last_session = self.user_data['last_session']
        if last_session.get('content_type'):
            logger.info(f"Last Session Type: {last_session['content_type']}")
            if last_session.get('pdf_path'):
                logger.info(f"  PDF: {last_session['pdf_path']}")
                logger.info(f"  Page: {last_session.get('page_index', 0) + 1}")
            if last_session.get('video_path'):
                logger.info(f"  Video: {last_session['video_path']}")
                logger.info(f"  Position: {last_session.get('video_position_ms', 0) / 1000:.1f}s")
                if last_session.get('srt_path'):
                    logger.info(f"  Subtitles: {last_session['srt_path']}")
                    logger.info(f"  Subtitle Offset: {last_session.get('subtitle_offset_ms', 0)}ms")
        else:
            logger.info("Last Session: None (starting fresh)")
        logger.info("=" * 60)

        # Mode management
        self.mode_manager = ModeManager()
        self.selection = SelectionState()
        self.lookup_state = LookupState(self)
        self.shortcut_manager = ShortcutManager()
        self.anki_service = AnkiService(thread_pool=self.thread_pool, parent=self)
        self._close_when_anki_idle = False
        self.anki_service.idle.connect(self._on_anki_idle)
        self.translation_service = TranslationService(
            learning_language=self.user_data["preferences"].get("learning_language", DEFAULT_LEARNING_LANGUAGE),
            native_language=self.user_data["preferences"].get("native_language", DEFAULT_NATIVE_LANGUAGE),
            mode="auto",
            thread_pool=self.thread_pool,
            parent=self,
        )
        self.pdf_service = PDFService(parent=self)
        self.video_service = VideoService(
            subtitle_offset_ms=int(self.user_data["last_session"].get("subtitle_offset_ms") or 0),
            parent=self,
        )
        self.completion_tracker = CompletionTracker(self.user_data)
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
        self.usage_tracker.active_status_changed.connect(self._on_usage_tracking_status_changed)
        self.usage_tracker.session_ended.connect(lambda *_: self.activity_analytics.refresh())

        self.current_source_name = ""
        self.current_source_location = ""
        self.is_anki_connected = False
        self.translation_mode = "auto"
        self.learning_language = self.user_data["preferences"].get("learning_language", DEFAULT_LEARNING_LANGUAGE)
        self.native_language = self.user_data["preferences"].get("native_language", DEFAULT_NATIVE_LANGUAGE)
        self.anki_process = None

        self.current_pdf_path = ""
        self.current_page_index = 0
        self.zoom_factor = 2.0
        self.page_words = []
        self.page_line_words = {}
        self.page_word_order = []
        self.page_word_index = {}

        self.media_player = None
        self.audio_output = None
        self.current_video_path = ""
        self.current_srt_path = ""
        self.subtitle_parser = None
        self.current_subtitle = None
        self.subtitle_offset_ms = int(self.user_data["last_session"].get("subtitle_offset_ms") or 0)
        self.video_ui_scale = 1.0
        self._is_slider_dragging = False
        self._initial_layout_pending = True

        self.queue_dialog = None

        self._build_ui()
        self.mining_controller = MiningController(
            self,
            self.selection,
            self.translation_service,
            self.anki_service,
            self.anki_analytics,
            parent=self,
        )
        self.pdf_controller = PDFController(self, self.pdf_service, self.selection, self.mining_controller, self.content_browser_manager)
        self.find_controller = FindController(self, self.pdf_service, self.pdf_controller, self.find_bar)
        self.video_controller = VideoController(self, self.video_service, self.mining_controller, self.content_browser_manager)
        self.workspace_controller = WorkspaceController(self, self.pdf_controller, self.video_controller)
        self.generate_content_controller = GenerateContentController(self, self.pdf_controller, self.thread_pool)
        self._wire_lookup_mode()
        self.analytics_controller = AnalyticsController(self, self.activity_analytics)
        self.settings_controller = SettingsController(self, self.user_data, self.anki_service, thread_pool=self.thread_pool, parent=self)
        self.appearance_manager.appearance_changed.connect(self._on_appearance_changed)
        self.screen_workspace_controller = ScreenWorkspaceController(self)
        self.mode_switch_controller = ModeSwitchController(self)
        self._bind_anki_service()
        self.anki_analytics.stats_changed.connect(self._on_anki_analytics_changed)
        self.anki_analytics.stats_changed.connect(self.activity_analytics.refresh)
        self._determine_translation_mode()
        self._refresh_anki_status()
        self._apply_theme(refresh_pdf=False)
        self._startup_overlay = _StartupOverlay(self)
        self._startup_overlay.show()
        QTimer.singleShot(0, self._deferred_startup)

    @perf_timed("main_window.deferred_startup")
    def _deferred_startup(self):
        self.workspace_controller.remember_last_session()
        self.command_bar.set_current_mode(self.mode_manager.current_mode)
        self.command_bar.set_welcome_mode(self.mode_manager.current_mode == WorkspaceMode.WELCOME)
        self._update_getting_started()
        self._refresh_queue_summary()
        self._update_command_bar_stats()
        self._startup_overlay.deleteLater()
        self._startup_overlay = None

    @property
    def doc(self):
        """The open PDF document (owned by ``PDFService``), or None."""
        return self.pdf_service.doc

    def _ensure_media_player(self):
        """Lazily create QMediaPlayer the first time a video is loaded."""
        if self.media_player is not None:
            return
        logger.info("Creating QMediaPlayer (QT_MEDIA_BACKEND=%s)", os.environ.get("QT_MEDIA_BACKEND", "not set"))
        self.media_player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.media_player.setAudioOutput(self.audio_output)
        self.media_player.setVideoOutput(self.video_widget)
        self.media_player.positionChanged.connect(self._on_position_changed)
        self.media_player.durationChanged.connect(self._on_duration_changed)
        self.media_player.playbackStateChanged.connect(self._on_playback_state_changed)
        self.media_player.errorOccurred.connect(self._on_media_error)
        self.media_player.mediaStatusChanged.connect(self._on_media_status_changed)

    def _build_ui(self):
        # Create main container
        main_container = QWidget()
        main_layout = QVBoxLayout(main_container)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        self._main_container = main_container
        self._main_layout = main_layout

        # Command bar at top
        self.command_bar = CommandBar(self.user_data)
        self.command_bar.open_requested.connect(self._open_content_dialog)
        self.command_bar.close_requested.connect(self._close_current_file)
        self.command_bar.analytics_requested.connect(self._show_activity_analytics)
        self.command_bar.settings_requested.connect(self._open_settings)
        self.command_bar.previous_page_requested.connect(self._prev_page)
        self.command_bar.next_page_requested.connect(self._next_page)
        self.command_bar.page_jump_requested.connect(self._jump_to_page)
        self.command_bar.recent_file_selected.connect(self._on_recent_file_selected)
        self.command_bar.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        main_layout.addWidget(self.command_bar, stretch=0)

        # Workspace stack (Welcome/PDF/Video pages)
        self.workspace_stack = QStackedWidget()
        self.workspace_stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.workspace_stack.setMinimumHeight(400)
        self.welcome_page = self._build_welcome_page()
        self.pdf_page = self._build_pdf_page()
        self.video_page = self._build_video_page()
        self.workspace_stack.addWidget(self.welcome_page)
        self.workspace_stack.addWidget(self.pdf_page)
        self.workspace_stack.addWidget(self.video_page)
        self.lookup_page = LookupPanel(self.lookup_state)
        self.workspace_stack.addWidget(self.lookup_page)
        main_layout.addWidget(self.workspace_stack, stretch=1)

        self.setCentralWidget(main_container)

        # Apply background theme
        self.setStyleSheet(f"QMainWindow {{ background-color: {Theme.BG}; }}")

        # Initialize legacy widgets (temporary, will be removed with popover)
        self._init_legacy_widgets()

        # Create translation popover
        self.translation_popover = TranslationPopover(self)
        self.translation_popover.add_requested.connect(self._add_now)
        self.translation_popover.edit_requested.connect(self._on_popover_edit_requested)
        self.translation_popover.closed.connect(self._on_popover_closed)
        self.translation_popover.alternative_chosen.connect(self._on_alternative_chosen)
        self.card_feedback_toast = CardFeedbackToast(self)

        # Create shortcut panel
        self.shortcut_panel = ShortcutPanel(
            self.mode_manager,
            self.completion_tracker,
            parent=self
        )
        self.shortcut_panel.hide()  # Start hidden

        # Connect panel signals
        self.shortcut_panel.page_completed.connect(self._on_page_completion_toggled)
        self.shortcut_panel.quick_add_requested.connect(self._add_now)
        self.shortcut_panel.queue_requested.connect(self._show_queue_dialog)
        self.shortcut_panel.theme_toggle_requested.connect(
            self.appearance_manager.toggle_mode
        )
        self.shortcut_panel.prefetch_toggle_requested.connect(self._on_prefetch_toggled)

        # Load and apply saved prefetch preference
        prefetch_enabled = self.user_data.get("preferences", {}).get("prefetch_enabled", True)
        self.translation_service.set_prefetch_enabled(prefetch_enabled)
        self.shortcut_panel.set_prefetch_enabled(prefetch_enabled)

        # Connect tracker signals to panel
        self.completion_tracker.completion_changed.connect(
            self._on_completion_changed_from_tracker
        )

        # Connect mode changes to panel visibility
        self.mode_manager.mode_changed.connect(self._update_shortcut_panel_visibility)

        # Connect appearance changes to panel
        self.appearance_manager.appearance_changed.connect(
            self.shortcut_panel.refresh_theme
        )

        # Setup keyboard shortcuts
        self._setup_keyboard_shortcuts()

        # Connect mode manager signals
        self.mode_manager.mode_changed.connect(self._on_mode_changed_internal)
        self.mode_manager.mode_transition_failed.connect(self._on_mode_transition_failed)

    def _on_prefetch_toggled(self, enabled: bool):
        self.translation_service.set_prefetch_enabled(enabled)
        self.shortcut_panel.set_prefetch_enabled(enabled)
        self.user_data["preferences"]["prefetch_enabled"] = enabled
        save_user_data(self.user_data)

    def _on_appearance_changed(self, mode: str):
        logger.info(f"Appearance changed to {mode}")
        Theme.apply_mode(mode)
        self.user_data["preferences"]["theme_mode"] = mode
        save_user_data(self.user_data)
        self._apply_theme(refresh_pdf=True)

    def _apply_theme(self, refresh_pdf: bool = True):
        self.setStyleSheet(f"QMainWindow {{ background-color: {Theme.BG}; }}")
        if hasattr(self, "command_bar"):
            self.command_bar.refresh_theme()
        if hasattr(self, "translation_popover"):
            self.translation_popover.refresh_theme()
        if hasattr(self, "find_bar"):
            self.find_bar.refresh_theme()
        if getattr(self, "find_controller", None) is not None:
            self.find_controller.refresh_highlights()
        if hasattr(self, "card_feedback_toast"):
            self.card_feedback_toast.refresh_theme()
        if hasattr(self, "shortcut_panel"):
            self.shortcut_panel.refresh_theme()
        if hasattr(self, "welcome_page"):
            self._refresh_welcome_page_theme()
        if hasattr(self, "lookup_page"):
            self.lookup_page.refresh_theme()
        if hasattr(self, "pdf_page"):
            self._refresh_pdf_page_theme()
        if hasattr(self, "video_page"):
            self._refresh_video_page_theme()
        if hasattr(self, "analytics_controller"):
            self.analytics_controller.refresh()
        if self.queue_dialog is not None:
            self.queue_dialog.refresh_theme()
        if self.doc and refresh_pdf:
            self._render_current_page()

    def _refresh_welcome_page_theme(self):
        self.welcome_page.setStyleSheet(f"QWidget {{ background-color: {Theme.BG}; }}")
        self.welcome_title_label.setStyleSheet(f"""
            QLabel {{
                color: {Theme.TEXT};
                font-family: {Theme.FONT_FAMILY}, {Theme.FONT_FALLBACK};
                font-size: {Theme.FONT_SIZE_TITLE};
                font-weight: {Theme.FONT_WEIGHT_SEMIBOLD};
                margin-bottom: 12px;
            }}
        """)
        self.welcome_subtitle_label.setStyleSheet(f"""
            QLabel {{
                color: {Theme.TEXT_SOFT};
                font-family: {Theme.FONT_FAMILY}, {Theme.FONT_FALLBACK};
                font-size: 15px;
                font-weight: {Theme.FONT_WEIGHT_REGULAR};
                margin-bottom: 8px;
            }}
        """)
        self.welcome_recent_heading.setStyleSheet(f"""
            QLabel {{
                color: {Theme.TEXT_MUTED};
                font-family: {Theme.FONT_FAMILY}, {Theme.FONT_FALLBACK};
                font-size: 11px;
                font-weight: {Theme.FONT_WEIGHT_MEDIUM};
                text-transform: uppercase;
                letter-spacing: 0.5px;
                margin-bottom: 8px;
            }}
        """)
        self.welcome_recent_files_list.refresh()
        self.welcome_recent_files_list.refresh_theme()
        self.getting_started_panel.refresh_theme()
        self.welcome_browser_heading.setStyleSheet(f"""
            QLabel {{
                color: {Theme.TEXT_MUTED};
                font-family: {Theme.FONT_FAMILY}, {Theme.FONT_FALLBACK};
                font-size: 11px;
                font-weight: {Theme.FONT_WEIGHT_MEDIUM};
                text-transform: uppercase;
                letter-spacing: 0.5px;
                margin-bottom: 8px;
            }}
        """)
        self.content_browser_grid.refresh_theme()
        self.launcher.refresh_theme()
        self.welcome_shortcuts_label.setStyleSheet(f"""
            QLabel {{
                color: {Theme.TEXT_MUTED};
                font-family: {Theme.FONT_FAMILY}, {Theme.FONT_FALLBACK};
                font-size: 12px;
                font-weight: {Theme.FONT_WEIGHT_REGULAR};
                margin-top: 4px;
            }}
        """)

    def _refresh_pdf_page_theme(self):
        self.pdf_page.setStyleSheet(f"QWidget {{ background-color: {Theme.BG}; }}")
        self.scroll_area.setStyleSheet(f"""
            QScrollArea {{
                border: none;
                background-color: {Theme.BG};
            }}
            {Theme.get_scrollbar_style()}
        """)
        self.pdf_status_bar.refresh_theme()

    def _refresh_video_page_theme(self):
        self.video_page.setStyleSheet("QWidget { background-color: black; }")
        self.subtitle_label.setStyleSheet("""
            ClickableSubtitleLabel {
                background-color: transparent;
            }
        """)
        self.transport_bar.refresh_theme()

    def _bind_anki_service(self):
        """Bind Anki service state changes into window UI updates."""
        self.anki_service.status_check_started.connect(self._on_anki_status_check_started)
        self.anki_service.connection_changed.connect(self._on_anki_connection_changed)
        self.anki_service.setup_status_changed.connect(self._on_anki_setup_status_changed)
        self.anki_service.vocabulary_loaded.connect(self._on_anki_vocabulary_loaded)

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
            if hasattr(self, 'command_bar'):
                self.command_bar.setVisible(not self.isFullScreen())
            # 50ms delay allows Qt to complete state transition
            QTimer.singleShot(50, self._reposition_overlays)

    def _on_application_state_changed(self, state):
        """Track app focus for usage time (any Language Immersion Tools window counts as focused)."""
        self.usage_tracker.set_window_focused(state == Qt.ApplicationState.ApplicationActive)

    def _reposition_overlays(self):
        """Reposition all floating overlays based on current window geometry."""
        self._position_card_feedback_toast()
        self._place_popover()
        if hasattr(self, 'shortcut_panel') and self.shortcut_panel.isVisible():
            self.shortcut_panel.position_on_parent()

    def _setup_keyboard_shortcuts(self):
        """Setup mode-aware keyboard shortcuts."""
        # GLOBAL: File operations
        self._sc_settings = QAction("Settings", self)
        self._sc_settings.setShortcut(QKeySequence("Ctrl+,"))
        self._sc_settings.triggered.connect(self._open_settings)
        self.addAction(self._sc_settings)

        self._sc_open = QAction("Open source", self)
        self._sc_open.setShortcut(QKeySequence("Ctrl+O"))
        self._sc_open.triggered.connect(self._open_content_dialog)
        self.addAction(self._sc_open)
        self.shortcut_manager.add_shortcut('global', self._sc_open)

        # GLOBAL: Mode switching
        for mode, label, keys in MODE_CHOICES:
            if not keys:
                continue
            switch_action = QAction(f"Switch to {label}", self)
            switch_action.setShortcut(QKeySequence(keys))
            switch_action.triggered.connect(
                lambda _checked=False, mode=mode: self.mode_switch_controller.switch_to(mode)
            )
            self.addAction(switch_action)
            self.shortcut_manager.add_shortcut('global', switch_action)

        self._sc_load_subs = QAction("Load subtitles", self)
        self._sc_load_subs.setShortcut(QKeySequence("Ctrl+L"))
        self._sc_load_subs.triggered.connect(self._open_subtitle_dialog)
        self.addAction(self._sc_load_subs)
        self.shortcut_manager.add_shortcut('global', self._sc_load_subs)

        # GLOBAL: Study actions
        self._sc_add_now = QAction("Add now", self)
        self._sc_add_now.setShortcut(QKeySequence("Ctrl+Return"))
        self._sc_add_now.triggered.connect(self._add_now)
        self.addAction(self._sc_add_now)
        self.shortcut_manager.add_shortcut('global', self._sc_add_now)

        self._sc_add_queue = QAction("Add to queue", self)
        self._sc_add_queue.setShortcut(QKeySequence("Ctrl+Shift+Return"))
        self._sc_add_queue.triggered.connect(self._add_to_queue)
        self.addAction(self._sc_add_queue)
        self.shortcut_manager.add_shortcut('global', self._sc_add_queue)

        # PDF: Quick add to Anki
        quick_add_action = QAction("Quick Add to Anki", self)
        quick_add_action.setShortcut(QKeySequence("Ctrl+Space"))
        quick_add_action.triggered.connect(self._add_now)
        self.addAction(quick_add_action)
        self.shortcut_manager.add_shortcut('pdf', quick_add_action)

        # GLOBAL: Close popover
        escape_action = QAction("Close Popover", self)
        escape_action.setShortcut(QKeySequence(Qt.Key.Key_Escape))
        escape_action.triggered.connect(self._on_escape)
        self.addAction(escape_action)
        self.shortcut_manager.add_shortcut('global', escape_action)

        # VIDEO: Playback
        play_action = QAction("Play/Pause", self)
        play_action.setShortcut(QKeySequence(Qt.Key.Key_Space))
        play_action.triggered.connect(self._toggle_play_pause)
        self.addAction(play_action)
        self.shortcut_manager.add_shortcut('video', play_action)

        # VIDEO: Seek ±5 seconds
        seek_back_action = QAction("Seek Back 5s", self)
        seek_back_action.setShortcut(QKeySequence(Qt.Key.Key_Left))
        seek_back_action.triggered.connect(lambda: self._seek_relative(-5000))
        self.addAction(seek_back_action)
        self.shortcut_manager.add_shortcut('video', seek_back_action)

        seek_fwd_action = QAction("Seek Forward 5s", self)
        seek_fwd_action.setShortcut(QKeySequence(Qt.Key.Key_Right))
        seek_fwd_action.triggered.connect(lambda: self._seek_relative(5000))
        self.addAction(seek_fwd_action)
        self.shortcut_manager.add_shortcut('video', seek_fwd_action)

        # VIDEO: Subtitle offset (Ctrl+Left/Right = ±500ms)
        sub_offset_back_action = QAction("Subtitle Offset -500ms", self)
        sub_offset_back_action.setShortcut(QKeySequence("Ctrl+Left"))
        sub_offset_back_action.triggered.connect(lambda: self._adjust_subtitle_offset(-500))
        self.addAction(sub_offset_back_action)
        self.shortcut_manager.add_shortcut('video', sub_offset_back_action)

        sub_offset_fwd_action = QAction("Subtitle Offset +500ms", self)
        sub_offset_fwd_action.setShortcut(QKeySequence("Ctrl+Right"))
        sub_offset_fwd_action.triggered.connect(lambda: self._adjust_subtitle_offset(500))
        self.addAction(sub_offset_fwd_action)
        self.shortcut_manager.add_shortcut('video', sub_offset_fwd_action)

        # VIDEO: UI scale (Ctrl+=/Ctrl+- mirror the PDF zoom shortcuts but in the video group)
        video_scale_up_action = QAction("UI Scale Up", self)
        video_scale_up_action.setShortcut(QKeySequence("Ctrl+="))
        video_scale_up_action.triggered.connect(self._zoom_in)
        self.addAction(video_scale_up_action)
        self.shortcut_manager.add_shortcut('video', video_scale_up_action)

        video_scale_down_action = QAction("UI Scale Down", self)
        video_scale_down_action.setShortcut(QKeySequence("Ctrl+-"))
        video_scale_down_action.triggered.connect(self._zoom_out)
        self.addAction(video_scale_down_action)
        self.shortcut_manager.add_shortcut('video', video_scale_down_action)

        # PDF: Navigation
        prev_page_action = QAction("Previous Page", self)
        prev_page_action.setShortcut(QKeySequence(Qt.Key.Key_Left))
        prev_page_action.triggered.connect(self._prev_page)
        self.addAction(prev_page_action)
        self.shortcut_manager.add_shortcut('pdf', prev_page_action)

        next_page_action = QAction("Next Page", self)
        next_page_action.setShortcut(QKeySequence(Qt.Key.Key_Right))
        next_page_action.triggered.connect(self._next_page)
        self.addAction(next_page_action)
        self.shortcut_manager.add_shortcut('pdf', next_page_action)

        # PDF: Zoom
        self._sc_zoom_in = QAction("Zoom In", self)
        self._sc_zoom_in.setShortcut(QKeySequence("Ctrl+="))
        self._sc_zoom_in.triggered.connect(self._zoom_in)
        self.addAction(self._sc_zoom_in)
        self.shortcut_manager.add_shortcut('pdf', self._sc_zoom_in)

        self._sc_zoom_out = QAction("Zoom Out", self)
        self._sc_zoom_out.setShortcut(QKeySequence("Ctrl+-"))
        self._sc_zoom_out.triggered.connect(self._zoom_out)
        self.addAction(self._sc_zoom_out)
        self.shortcut_manager.add_shortcut('pdf', self._sc_zoom_out)

        self._sc_fit_width = QAction("Fit to Width", self)
        self._sc_fit_width.setShortcut(QKeySequence("Ctrl+0"))
        self._sc_fit_width.triggered.connect(self._fit_width)
        self.addAction(self._sc_fit_width)
        self.shortcut_manager.add_shortcut('pdf', self._sc_fit_width)

        # PDF: Find in document
        self._sc_find = QAction("Find", self)
        self._sc_find.setShortcut(QKeySequence("Ctrl+F"))
        self._sc_find.triggered.connect(lambda: self.find_controller.open())
        self.addAction(self._sc_find)
        self.shortcut_manager.add_shortcut('pdf', self._sc_find)

        # GLOBAL: Fullscreen toggle
        self._sc_fullscreen = QAction("Toggle Fullscreen", self)
        self._sc_fullscreen.setShortcut(QKeySequence(Qt.Key.Key_F11))
        self._sc_fullscreen.triggered.connect(self._toggle_fullscreen)
        self.addAction(self._sc_fullscreen)
        self.shortcut_manager.add_shortcut('global', self._sc_fullscreen)

        self._sc_fullscreen_f = QAction("Toggle Fullscreen (F)", self)
        self._sc_fullscreen_f.setShortcut(QKeySequence(Qt.Key.Key_F))
        self._sc_fullscreen_f.triggered.connect(self._toggle_fullscreen)
        self.addAction(self._sc_fullscreen_f)
        self.shortcut_manager.add_shortcut('global', self._sc_fullscreen_f)

    def _on_recent_file_selected(self, file_path: str, file_type: str):
        self.workspace_controller.on_recent_file_selected(file_path, file_type)

    def _on_browser_content_selected(self, file_path: str):
        self.workspace_controller.open_library_item(file_path)

    def _wire_lookup_mode(self):
        """Connect the Lookup panel's signals to its controller (no logic lives here)."""
        self.lookup_controller = LookupController(
            self, self.lookup_state, self.anki_service, thread_pool=self.thread_pool, parent=self
        )
        panel = self.lookup_page
        panel.source_submitted.connect(self.lookup_controller.load_source)
        panel.word_submitted.connect(self.lookup_controller.submit_word)
        panel.add_requested.connect(self.lookup_controller.add)
        panel.step_requested.connect(self.lookup_controller.step_candidate)
        panel.window_adjust_requested.connect(self.lookup_controller.adjust_window)
        panel.back_requested.connect(self.lookup_controller.leave)
        panel.cancel_requested.connect(self.lookup_controller.cancel)
        panel.clear_source_requested.connect(self.lookup_controller.clear_source)
        panel.context_translation_requested.connect(self.lookup_controller.translate_context)
        panel.page_translation_requested.connect(self.lookup_controller.translate_page)
        panel.browse_context_requested.connect(self.lookup_controller.browse_context)
        self.lookup_controller.card_added.connect(panel.reset_for_next_word)
        self.lookup_controller.sources_changed.connect(
            lambda: panel.set_recent_sources(self.lookup_controller.recent_sources())
        )

    def _open_lookup_mode(self):
        self.lookup_controller.enter()

    def _on_mode_changed_internal(self, mode: WorkspaceMode):
        """
        Internal mode change handler - SINGLE PLACE for mode changes.
        """
        logger.info(f"Mode changed to {mode}")
        if mode != WorkspaceMode.WELCOME:
            self.user_data.setdefault("onboarding", {})["started_immersion"] = True
            save_user_data(self.user_data)
        if mode != WorkspaceMode.PDF and getattr(self, "find_controller", None) is not None:
            self.find_controller.close()
        # Update workspace stack
        self.command_bar.set_current_mode(mode)
        self.command_bar.set_welcome_mode(mode == WorkspaceMode.WELCOME)
        if mode == WorkspaceMode.WELCOME:
            self.workspace_stack.setCurrentWidget(self.welcome_page)
            self.welcome_recent_files_list.refresh()
            self.command_bar.set_title("No document loaded")
            self.command_bar.set_file_loaded(False)
            self.command_bar.set_page_info(0, 0)
            self._update_getting_started()
        elif mode == WorkspaceMode.PDF:
            self.workspace_stack.setCurrentWidget(self.pdf_page)
            if self.doc:
                self.command_bar.set_page_info(self.current_page_index + 1, self.doc.page_count)
        elif mode == WorkspaceMode.VIDEO:
            self.workspace_stack.setCurrentWidget(self.video_page)
            self.command_bar.set_page_info(0, 0)
        elif mode == WorkspaceMode.LOOKUP:
            self.workspace_stack.setCurrentWidget(self.lookup_page)
            self.command_bar.set_title("Lookup Mode")
            self.command_bar.set_file_loaded(False)
            self.command_bar.set_page_info(0, 0)
            self.lookup_page.set_recent_sources(self.lookup_controller.recent_sources())
            self.lookup_page.focus_word()

        # Update keyboard shortcuts
        self.shortcut_manager.update_for_mode(mode)
        logger.debug(f"Keyboard shortcuts updated for mode {mode}")

    def _on_mode_transition_failed(self, mode_name: str, reason: str):
        """Handle failed mode transition."""
        self._set_status(f"Cannot switch to {mode_name}: {reason}")

    def _mode_to_string(self, mode: WorkspaceMode) -> str:
        """Convert WorkspaceMode to string for backward compatibility."""
        if mode == WorkspaceMode.PDF:
            return "pdf"
        elif mode == WorkspaceMode.VIDEO:
            return "video"
        return ""

    def showEvent(self, event):
        super().showEvent(event)
        if self._initial_layout_pending:
            self._initial_layout_pending = False
            self._reposition_overlays()

    def _open_settings(self):
        self.settings_controller.show_dialog()

    # ---- first-run checklist ---------------------------------------------
    def _dismiss_getting_started(self):
        self.user_data.setdefault("onboarding", {})["dismissed"] = True
        save_user_data(self.user_data)
        self._update_getting_started()

    def _on_anki_setup_status_changed(self, status):
        self._update_getting_started(status)

    def _update_getting_started(self, status=None):
        panel = self.getting_started_panel
        status = status if status is not None else self.anki_service.setup_status
        settings = get_anki_settings()
        if status is None:
            panel.set_anki_state("checking", "Checking for Anki…")
        elif status.ok:
            panel.set_anki_state("ok", f"Cards go to the '{settings.deck_name}' deck.")
        elif not status.connected:
            panel.set_anki_state(
                "error",
                "Not reachable. Open Anki with AnkiConnect (add-on 2055492159).",
                needs_start=find_anki_executable() is not None,
            )
        else:
            panel.set_anki_state("warning", f"Anki is running, but {status.message}. Pick a deck in Settings.")
        panel.set_languages(
            f"Learning {get_language_label(self.learning_language)}, translating into {get_language_label(self.native_language)}."
        )
        has_recent = bool(self.user_data.get("recent_files"))
        panel.set_has_opened_content(has_recent or bool(self.user_data.get("onboarding", {}).get("started_immersion")))
        self.welcome_recent_container.setVisible(has_recent)
        dismissed = bool(self.user_data.get("onboarding", {}).get("dismissed"))
        panel.setVisible(not dismissed and not panel.is_complete())

    def _build_welcome_page(self):
        """Build modern welcome page with themed styling."""
        page = QWidget()
        page.setStyleSheet(f"QWidget {{ background-color: {Theme.BG}; }}")

        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)

        # Title
        self.welcome_title_label = QLabel("How do you want to immerse?")
        self.welcome_title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.welcome_title_label)

        # Subtitle
        self.welcome_subtitle_label = QLabel("Choose your content and start mining vocabulary")
        self.welcome_subtitle_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.welcome_subtitle_label)

        layout.addSpacing(8)
        self.launcher = ImmersionLauncher()
        self.launcher.video_requested.connect(lambda: self.workspace_controller.open_content_dialog("video"))
        self.launcher.document_requested.connect(lambda: self.workspace_controller.open_content_dialog("document"))
        self.launcher.screen_requested.connect(lambda: self.screen_workspace_controller.enter())
        self.launcher.lookup_requested.connect(self._open_lookup_mode)
        self.launcher.queue_requested.connect(self._show_queue_dialog)
        self.launcher.space_sentences_requested.connect(lambda: self.generate_content_controller.space_out_sentences())
        self.welcome_lookup_button = self.launcher.lookup_button
        layout.addWidget(self.launcher, alignment=Qt.AlignmentFlag.AlignHCenter)

        # Keyboard shortcuts hint
        self.welcome_shortcuts_label = QLabel("Ctrl+O to open · Ctrl+, for Settings")
        self.welcome_shortcuts_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.welcome_shortcuts_label)


        # First-run checklist (hidden once complete or dismissed)
        self.getting_started_panel = GettingStartedPanel()
        self.getting_started_panel.settings_requested.connect(self._open_settings)
        self.getting_started_panel.start_anki_requested.connect(self._start_anki)
        self.getting_started_panel.open_requested.connect(self._open_content_dialog)
        self.getting_started_panel.dismissed.connect(self._dismiss_getting_started)
        layout.addWidget(self.getting_started_panel, alignment=Qt.AlignmentFlag.AlignHCenter)

        layout.addSpacing(12)

        # Recent files section (hidden until something has been opened)
        from immersion_app.gui.widgets.welcome_recent_files import WelcomeRecentFilesList
        recent_container = QWidget()
        self.welcome_recent_container = recent_container
        recent_layout = QVBoxLayout(recent_container)
        recent_layout.setContentsMargins(0, 0, 0, 0)
        recent_layout.setSpacing(4)

        # Section heading
        self.welcome_recent_heading = QLabel("Recent")
        self.welcome_recent_heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        recent_layout.addWidget(self.welcome_recent_heading)

        # Recent files list widget
        self.welcome_recent_files_list = WelcomeRecentFilesList(self.user_data)
        self.welcome_recent_files_list.file_selected.connect(self._on_recent_file_selected)
        recent_layout.addWidget(self.welcome_recent_files_list)

        layout.addWidget(recent_container)
        layout.addSpacing(16)

        # Content browser section
        from immersion_app.gui.widgets.content_browser_grid import ContentBrowserGrid
        browser_container = QWidget()
        browser_layout = QVBoxLayout(browser_container)
        browser_layout.setContentsMargins(0, 0, 0, 0)
        browser_layout.setSpacing(4)

        # Section heading
        self.welcome_browser_heading = QLabel("Library")
        self.welcome_browser_heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        browser_layout.addWidget(self.welcome_browser_heading)

        # Content browser grid widget
        self.content_browser_grid = ContentBrowserGrid(
            self.content_browser_manager,
            self.preview_generator
        )
        self.content_browser_grid.content_selected.connect(self._on_browser_content_selected)
        browser_layout.addWidget(self.content_browser_grid, stretch=1)

        layout.addWidget(browser_container, stretch=2)
        # Leftover height goes to the bottom, not between the sections.
        layout.addStretch(1)

        layout.addSpacing(8)

        # Scroll rather than squash when the window is short.
        scroll = QScrollArea()
        enable_touch_scrolling(scroll)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(page)
        return scroll

    def _init_legacy_widgets(self):
        """
        Create stub widgets that were previously in dock panels and status bar.
        These are kept temporarily to avoid breaking existing code.
        Will be removed once popover is fully integrated.
        """
        # Legacy widgets from source dock (hidden)
        self.source_summary_label = QLabel("No source loaded")
        self.queue_summary_label = QLabel()
        self.status_summary_label = QLabel()

        # Legacy widgets from inspector dock (hidden)
        self.source_header_label = QLabel("Nothing selected")
        self.word_value = QLineEdit()
        self.sentence_value = QTextEdit()
        self.translation_value = QTextEdit()
        self.add_now_button = QPushButton("Add Now")
        self.add_queue_button = QPushButton("Add to Queue")
        self.process_queue_button = QPushButton("Process Queue")
        self.mode_indicator_label = QLabel()
        self.subtitle_offset_label = QLabel("Subtitle Offset: 0.00s")
        self.health_label = QLabel()

        # Legacy widgets from status bar (hidden)
        self.translation_status_label = QLabel("Translation: checking...")
        self.anki_status_label = QLabel("Anki: checking...")

        # Connect legacy button signals (will be replaced by popover)
        self.add_now_button.clicked.connect(self._add_now)
        self.add_queue_button.clicked.connect(self._add_to_queue)
        self.process_queue_button.clicked.connect(self._process_queue)
        self.word_value.returnPressed.connect(self._translate_word_field_input)

    def _build_pdf_page(self):
        """Build PDF page with centered reading column layout."""
        page = QWidget()
        page.setStyleSheet(f"QWidget {{ background-color: {Theme.BG}; }}")

        # Overall layout: vertical stack
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.setSpacing(0)

        # Main horizontal layout: spacer | reading column | spacer | chapter rail
        main_layout = QHBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Central reading column
        reading_column = QWidget()
        reading_column.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        column_layout = QVBoxLayout(reading_column)
        column_layout.setContentsMargins(8, 4, 8, 4)
        column_layout.setSpacing(0)

        # PDF scroll area
        self.pdf_label = PdfClickableLabelWidget()
        self.pdf_label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.pdf_label.clicked.connect(self._on_pdf_click)
        self.pdf_label.hovered.connect(self._on_pdf_hover)
        self.pdf_label.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding
        )
        self.pdf_label.setMinimumSize(400, 400)  # Prevent collapse
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(False)
        self.scroll_area.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.scroll_area.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.scroll_area.setFocusPolicy(Qt.FocusPolicy.WheelFocus)
        self.scroll_area.setWidget(self.pdf_label)
        self.scroll_area.setStyleSheet(f"""
            QScrollArea {{
                border: none;
                background-color: {Theme.BG};
            }}
            {Theme.get_scrollbar_style()}
        """)
        self._wire_pdf_touch()
        for scroll_bar in (self.scroll_area.verticalScrollBar(), self.scroll_area.horizontalScrollBar()):
            scroll_bar.valueChanged.connect(lambda _value: self._place_popover())
        self.find_bar = FindBar()
        column_layout.addWidget(self.find_bar)
        column_layout.addWidget(self.scroll_area, stretch=1)
        # Clicks on the blank space around the page dismiss the translation popup.
        self.reading_column = reading_column
        reading_column.installEventFilter(self)
        self.scroll_area.viewport().installEventFilter(self)

        main_layout.addWidget(reading_column, stretch=1)
        page_layout.addLayout(main_layout, stretch=1)

        # Status bar at bottom
        self.pdf_status_bar = PDFStatusBar()
        self.pdf_status_bar.zoom_in_clicked.connect(self._zoom_in)
        self.pdf_status_bar.zoom_out_clicked.connect(self._zoom_out)
        self.pdf_status_bar.fit_width_clicked.connect(self._fit_width)
        self.pdf_status_bar.reset_zoom_clicked.connect(self._reset_zoom)
        self.pdf_status_bar.anki_status_clicked.connect(self._refresh_anki_status)
        page_layout.addWidget(self.pdf_status_bar)

        return page

    def _wire_pdf_touch(self):
        """Finger input on the page and the blank margins around it."""
        scroller = TouchScroller(self.scroll_area)
        page = TouchGestures(self.pdf_label, stop_motion=scroller.stop)
        margins = TouchGestures(self.scroll_area.viewport(), stop_motion=scroller.stop)
        for gestures in (page, margins):
            scroller.attach(gestures)
            gestures.pinch_moved.connect(lambda scale: self.pdf_controller.preview_zoom(scale))
            gestures.pinch_finished.connect(self._on_pdf_pinch_finished)
        page.tapped.connect(self._on_pdf_tap)
        page.selection_started.connect(lambda point: self.pdf_controller.begin_drag_selection(point))
        page.selection_moved.connect(lambda point: self.pdf_controller.extend_drag_selection(point))
        page.selection_finished.connect(lambda: self.pdf_controller.finish_drag_selection())
        margins.tapped.connect(lambda _point: self.pdf_controller.click_outside_page())

    def _on_pdf_tap(self, point):
        self.scroll_area.setFocus()  # take the keyboard back from the find box
        self.pdf_controller.tap_at(point)

    def _on_pdf_pinch_finished(self, scale: float, center):
        controller = self.pdf_controller
        controller.set_zoom(controller.zoom_factor * scale, anchor=self.pdf_label.mapFromGlobal(center))

    def _build_video_page(self):
        """Build video page with full-bleed layout and overlay subtitles."""
        page = QWidget()
        page.setStyleSheet(f"QWidget {{ background-color: black; }}")

        # Use absolute positioning for overlays
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Full-bleed video widget
        self.video_widget = QVideoWidget(page)
        self.video_widget.setMinimumHeight(480)
        self.video_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.video_widget.installEventFilter(self)
        layout.addWidget(self.video_widget, stretch=1)

        # Subtitle overlay (positioned at bottom, above transport bar)
        self.subtitle_label = ClickableSubtitleLabel(page, vocabulary_seen=self.analytics_vocabulary)
        self.subtitle_label.setFixedHeight(80)
        self.subtitle_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.subtitle_label.clicked.connect(self._on_subtitle_click)
        self.subtitle_label.background_clicked.connect(lambda _mods: self._clear_selection_state())
        self.subtitle_label.setStyleSheet("""
            ClickableSubtitleLabel {
                background-color: transparent;
            }
        """)
        layout.addWidget(self.subtitle_label, stretch=0)

        # Subtitle offset display
        self.video_offset_label = QLabel(self._fmt_offset(getattr(self, 'subtitle_offset_ms', 0)))
        self.video_offset_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.video_offset_label.setStyleSheet(
            "QLabel { color: rgba(255,255,255,160); font-size: 17px; background: transparent; padding: 2px 0; }"
        )
        layout.addWidget(self.video_offset_label, stretch=0)
        self.video_offset_label.hide()

        self._offset_hide_timer = QTimer(self)
        self._offset_hide_timer.setSingleShot(True)
        self._offset_hide_timer.timeout.connect(self.video_offset_label.hide)

        # Transport bar with full controls
        self.transport_bar = TransportBar()
        self.transport_bar.play_pause_clicked.connect(self._toggle_play_pause)
        self.transport_bar.replay_clicked.connect(self._replay_subtitle)
        self.transport_bar.slider_pressed.connect(self._on_slider_pressed)
        self.transport_bar.slider_released.connect(self._on_slider_released)
        self.transport_bar.slider_moved.connect(self._on_slider_moved)
        self.transport_bar.speed_changed.connect(self._on_speed_changed)
        self.transport_bar.load_subtitles_requested.connect(self._open_subtitle_dialog)
        self.transport_bar.generate_subtitles_requested.connect(self._generate_subtitles_interactive)
        self.transport_bar.volume_slider.valueChanged.connect(self._on_volume_changed)
        layout.addWidget(self.transport_bar, stretch=0)

        # Keep references for backward compatibility
        self.play_pause_button = self.transport_bar.play_pause_button
        self.position_slider = self.transport_bar.position_slider
        self.time_label = self.transport_bar.time_label

        return page

    def _set_status(self, message, timeout_ms=4000):
        """Update status message (legacy method)."""
        self.status_summary_label.setText(message)

    def create_subtitle_generation_worker(self, video_path: str, model_size: str, language: str):
        return SubtitleGeneratorWorker(video_path, model_size, language)

    def _position_card_feedback_toast(self):
        if not hasattr(self, "card_feedback_toast"):
            return
        toast = self.card_feedback_toast
        margin = 20
        top = self.command_bar.height() + margin
        x = max(margin, self.width() - toast.width() - margin)
        toast.move(x, top)

    def _build_card_feedback_body(self, sentence: str, note_id=None, reason: str = ""):
        lines = [
            f"Target word: {self.selection.word}",
            f"Translation: {self.selection.translation}",
            f"Card text: {sentence}",
        ]
        if self.current_source_name:
            lines.append(f"Source: {self.current_source_name}")
        if self.current_source_location:
            lines.append(f"Location: {self.current_source_location}")
        if note_id is not None:
            lines.append(f"Note ID: {note_id}")
        if reason:
            lines.append(f"Reason: {reason}")
        return "\n".join(lines)

    def _show_card_feedback(self, title: str, sentence: str, variant: str, note_id=None, reason: str = ""):
        self._set_status(title)
        self.card_feedback_toast.show_message(
            title=title,
            body=self._build_card_feedback_body(sentence, note_id=note_id, reason=reason),
            variant=variant,
        )
        self._position_card_feedback_toast()

    def _open_data_folder(self):
        DATA_ROOT.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(DATA_ROOT)))

    def _show_queue_dialog(self):
        entries = load_queue_entries()
        if self.queue_dialog is None:
            self.queue_dialog = QueueDialogWidget(self)
            self.queue_dialog.process_button.clicked.connect(self._process_queue_from_dialog)
        self.queue_dialog.refresh(entries)
        self.queue_dialog.show()
        self.queue_dialog.raise_()
        self.queue_dialog.activateWindow()

    def _show_activity_analytics(self):
        if hasattr(self, "analytics_controller"):
            self.analytics_controller.show_dialog()

    def _on_page_completion_toggled(self, file_path: str, page: int, is_checked: bool):
        """Handle page completion toggle from shortcut panel."""
        if is_checked:
            # Mark this page and all previous pages complete
            for page_index in range(page + 1):
                self.completion_tracker.mark_page_complete(file_path, page_index)
        else:
            self.completion_tracker.unmark_page_complete(file_path, page)

    def _on_completion_changed_from_tracker(self, file_path: str, page: int, is_complete: bool):
        """Handle completion state changes from tracker (for feedback)."""
        if is_complete:
            # Show success toast
            self.card_feedback_toast.show_message(
                title="Page marked complete!",
                body=f"Page {page + 1} completed on {datetime.now().strftime('%b %d, %Y')}",
                variant="added"
            )

    def _update_shortcut_panel_visibility(self, mode: WorkspaceMode):
        """Show/hide shortcut panel based on mode."""
        if mode in (WorkspaceMode.PDF, WorkspaceMode.VIDEO):
            self.shortcut_panel.show()
            self.shortcut_panel.position_on_parent()
            if mode == WorkspaceMode.VIDEO:
                self.shortcut_panel.set_current_context("", 0, WorkspaceMode.VIDEO)
        else:
            self.shortcut_panel.hide()

    def _process_queue_from_dialog(self):
        # The dialog is refreshed when the background worker finishes.
        self._process_queue()

    def _refresh_queue_summary(self):
        count = queue_count()
        self.queue_summary_label.setText(
            f"Queued cards: {count}\nStructured queue: {QUEUE_JSON_PATH}\nProcessed log: {PROCESSED_LOG_PATH}"
        )

    def _determine_translation_mode(self):
        self._update_translation_status_label("auto")
        self.translation_service.backend_changed.connect(self._update_translation_status_label)
        self.translation_service.availability_changed.connect(self._on_translation_availability_changed)
        self.translation_service.check_availability_async()

    def _on_translation_availability_changed(self, availability: dict):
        if not any(availability.values()):
            self._set_status("No translation backend is available. Check your internet connection or install offline translation.")

    def _update_translation_status_label(self, backend="auto"):
        label = {"auto": "Automatic", "offline": "Offline (MarianMT)", "online": "Online fallback"}[backend]
        self.translation_status_label.setText(f"Translation: {label}")
        self.mode_indicator_label.setText(f"Translation: {label}")
        self.pdf_status_bar.set_translation_mode(backend)
        self.command_bar.set_translation_backend(label)
        self.health_label.setText(f"Anki: {'ready' if self.is_anki_connected else 'not connected'}\nTranslation: {label}")

    def _set_appearance_mode(self, mode: str):
        self.appearance_manager.set_mode(mode)

    def _set_learning_language(self, code):
        self.learning_language = normalize_language_code(code, DEFAULT_LEARNING_LANGUAGE)
        self.lookup_controller.invalidate_translations()
        self.mining_controller.clear_selection()
        self.screen_workspace_controller.controller.clear_line()
        self.mining_controller.set_languages(self.learning_language, self.native_language)
        self.user_data["preferences"]["learning_language"] = self.learning_language
        save_user_data(self.user_data)
        self._set_status(f"Learning language: {get_language_label(self.learning_language)}")
        self._update_getting_started()

    def _set_native_language(self, code):
        self.native_language = normalize_language_code(code, DEFAULT_NATIVE_LANGUAGE)
        self.lookup_controller.invalidate_translations()
        self.mining_controller.clear_selection()
        self.screen_workspace_controller.controller.clear_line()
        self.mining_controller.set_languages(self.learning_language, self.native_language)
        self.user_data["preferences"]["native_language"] = self.native_language
        save_user_data(self.user_data)
        self._set_status(f"Native language: {get_language_label(self.native_language)}")
        self._update_getting_started()

    def _reset_translation_cache(self):
        self.translation_service.clear_cache()

    def _request_translation(self, text):
        self.mining_controller.request_translation(text)

    def _prefetch_translations(self, texts):
        self.mining_controller.prefetch_translations(list(texts))

    def _iter_unique_clean_words(self, values):
        seen = set()
        for value in values:
            cleaned = self._clean_word(value)
            if not cleaned:
                continue
            if cleaned in seen:
                continue
            seen.add(cleaned)
            yield cleaned

    def _translate_word_field_input(self):
        self.mining_controller.submit_manual_word(self.word_value.text())

    def _update_selection_panel(self):
        """Update legacy selection panel and show translation popover."""
        # Update legacy widgets (for backward compatibility)
        if self.word_value.text() != self.selection.word:
            self.word_value.setText(self.selection.word)
        self.sentence_value.setText(self.selection.sentence)
        self.translation_value.setText(self.selection.translation)
        if self.current_source_name:
            self.source_header_label.setText(
                f"{self.current_source_name} | {self.current_source_location or 'location unavailable'}"
            )
        else:
            self.source_header_label.setText("Nothing selected")

        should_show_overlay = bool(
            self.selection.word
            and self.selection.translation
            and not self.selection.translation.startswith("Translation error:")
        )
        if should_show_overlay:
            self._show_translation_popover()
        else:
            self._close_popover()

    def _update_action_buttons(self):
        has_selection = bool(self.selection.word)
        has_translation = bool(
            self.selection.translation
            and self.selection.translation != "translating..."
            and not self.selection.translation.startswith("Translation error:")
        )
        self.add_now_button.setEnabled(has_selection and has_translation)
        self.add_queue_button.setEnabled(has_selection and has_translation)

    def _clear_selection_state(self):
        had_pdf_selection = not self.selection.pdf.is_empty()

        self.selection.clear_all()

        if hasattr(self, "subtitle_label"):
            self.subtitle_label.highlight_word_range(None, None)

        if had_pdf_selection and self.pdf_service.doc and self.mode_manager.current_mode == WorkspaceMode.PDF:
            self.pdf_controller.refresh_highlights()
        self._close_popover()

    def eventFilter(self, obj, event):
        if hasattr(self, "video_widget") and obj is self.video_widget and event.type() == QEvent.Type.MouseButtonPress:
            self._clear_selection_state()
        elif event.type() == QEvent.Type.MouseButtonPress and self._is_blank_pdf_area(obj, event):
            self.pdf_controller.click_outside_page()
        return super().eventFilter(obj, event)

    def _is_blank_pdf_area(self, obj, event) -> bool:
        """True for a press on the margins around the page (presses on the page propagate here too)."""
        if not hasattr(self, "scroll_area"):
            return False
        if obj is self.scroll_area.viewport():
            return not self.pdf_label.geometry().contains(event.position().toPoint())
        if obj is self.reading_column:
            position = event.position().toPoint()
            # A hidden widget keeps a stale geometry, so only a shown find bar counts.
            on_find_bar = not self.find_bar.isHidden() and self.find_bar.geometry().contains(position)
            return not (on_find_bar or self.scroll_area.geometry().contains(position))
        return False

    def _show_translation_popover(self):
        """Show the translation overlay for the selected span."""
        if not self.selection.translation or self.selection.translation.startswith("Translation error:"):
            return

        self.translation_popover.set_content(
            word=self.selection.word,
            meaning=self.selection.translation,
            sentence=self.selection.sentence,
            sentence_translation="",
            metadata="",
            alternatives=[
                text for text in self.selection.alternatives
                if text.casefold() != self.selection.translation.strip().rstrip(".,;:").casefold()
            ],
        )

        if self._current_selection_anchor_rect().isNull():
            self._close_popover()
            return
        self._popover_active = True
        self._place_popover()

    def _place_popover(self):
        """Position the popover for the current layout; hide it while its word is scrolled out of view."""
        if not self._popover_active:
            return
        anchor = self._current_selection_anchor_rect()
        if anchor.isNull():
            self._close_popover()
            return
        word_rect = QRect(self.mapToGlobal(anchor.topLeft()), anchor.size())
        if self.mode_manager.current_mode == WorkspaceMode.PDF:
            viewport = self.scroll_area.viewport()
            bounds = QRect(viewport.mapToGlobal(QPoint(0, 0)), viewport.size())
            if not bounds.intersects(word_rect):
                self.translation_popover.hide()
                return
            page = QRect(self.pdf_label.mapToGlobal(QPoint(0, 0)), self.pdf_label.size())
            self.translation_popover.position_beside_page(
                word_rect, page, bounds,
                avoid=self.shortcut_panel.geometry() if self.shortcut_panel.isVisible() else None,
            )
        else:
            self.translation_popover.position_near_word(word_rect)
        self.translation_popover.show_animated()

    def _on_alternative_chosen(self, translation: str):
        self.mining_controller.choose_translation(translation)

    def _on_popover_edit_requested(self):
        """Handle edit request from popover."""
        # TODO: Implement edit flow - expand popover or show edit dialog
        pass

    def _on_popover_closed(self):
        """Handle popover close event."""
        pass

    def _on_escape(self):
        """Close the popover first, then the find bar."""
        if self.translation_popover.isVisible():
            self._close_popover()
        elif not self.find_bar.isHidden():
            self.find_controller.close()
        elif self.mode_manager.current_mode == WorkspaceMode.LOOKUP:
            self.lookup_controller.cancel()

    def _close_popover(self):
        """Close the translation popover if visible."""
        self._popover_active = False
        if self.translation_popover.isVisible():
            self.translation_popover.close()

    def _current_selection_anchor_rect(self):
        if self.mode_manager.current_mode == WorkspaceMode.VIDEO:
            return self._subtitle_selection_anchor_rect()
        if self.mode_manager.current_mode == WorkspaceMode.PDF:
            return self._pdf_selection_anchor_rect()
        return QRect()

    def _subtitle_selection_anchor_rect(self):
        if not self.selection.video.selected_indices:
            return QRect()

        local_rect = self.subtitle_label.selection_anchor_rect(
            self.selection.video.selected_indices[0],
            self.selection.video.selected_indices[-1],
        )
        if local_rect.isNull():
            return QRect()

        top_left = self.subtitle_label.mapTo(self, local_rect.topLeft())
        return QRect(top_left, local_rect.size())

    def _pdf_selection_anchor_rect(self):
        return self.pdf_controller.selection_anchor_rect()

    def _update_command_bar_stats(self):
        """Update the stats chip in the command bar."""
        today_count = self.anki_analytics.today_count()
        total_count = self.anki_analytics.total_vocabulary_count()
        self.command_bar.set_stats(today_count, total_count)

    def _on_anki_analytics_changed(self, today_count: int, total_count: int):
        """Refresh UI when Anki analytics change."""
        self.analytics_vocabulary = set(self.anki_analytics.vocabulary_seen)
        self.command_bar.set_stats(today_count, total_count)
        self._refresh_word_highlights()

    def _on_usage_tracking_status_changed(self, is_active: bool):
        """Update status bars when usage tracking active status changes."""
        if hasattr(self, 'pdf_status_bar'):
            self.pdf_status_bar.set_usage_tracking_active(is_active)
        if hasattr(self, 'transport_bar'):
            self.transport_bar.set_usage_tracking_active(is_active)

    def _jump_to_page(self, page_number: int):
        self.pdf_controller.jump_to_page(page_number)

    def _reset_pdf_scroll_position(self):
        if not hasattr(self, "scroll_area") or self.scroll_area is None:
            return
        self.scroll_area.verticalScrollBar().setValue(0)

    def _replay_subtitle(self):
        self.video_controller.replay_subtitle()

    def _on_speed_changed(self, speed: float):
        """Handle playback speed change."""
        if self.media_player:
            self.media_player.setPlaybackRate(speed)

    def _on_volume_changed(self, value: int):
        """Handle volume change (0-100)."""
        if self.audio_output:
            self.audio_output.setVolume(value / 100.0)

    def _clean_word(self, value):
        start = 0
        end = len(value)
        while start < end and not (value[start].isalpha() or value[start].isdigit() or value[start] == "_"):
            start += 1
        while end > start and not (value[end - 1].isalpha() or value[end - 1].isdigit() or value[end - 1] == "_"):
            end -= 1
        return value[start:end].strip()

    def _refresh_anki_status(self):
        self.anki_service.refresh_connection()

    def _on_anki_status_check_started(self, request_id):
        logger.info(f"Refreshing Anki connection state (request_id={request_id})")
        self.anki_status_label.setText("Anki: checking...")
        if hasattr(self, "pdf_status_bar"):
            self.pdf_status_bar.set_anki_status(connected=False, checking=True)

    def _on_anki_connection_changed(self, connected):
        self.is_anki_connected = connected
        self.anki_status_label.setText("Anki: connected" if connected else "Anki: not connected")
        self.health_label.setText(
            f"Anki: {'ready' if connected else 'not connected'}\nTranslation backend: {self.translation_service.active_backend or 'automatic'}"
        )
        if hasattr(self, "pdf_status_bar"):
            self.pdf_status_bar.set_anki_status(connected=connected, checking=False)

    def _on_anki_vocabulary_loaded(self, words):
        save_snapshot(words)
        self.anki_analytics.set_snapshot_words(words)
        self.analytics_vocabulary = set(self.anki_analytics.vocabulary_seen)
        logger.debug(f"Updated analytics vocabulary: {len(self.analytics_vocabulary)} words total")
        self._refresh_word_highlights()

    def _refresh_word_highlights(self):
        if self.doc and self.current_pdf_path:
            self.pdf_controller.refresh_word_highlights()
        if hasattr(self, "subtitle_label"):
            self.subtitle_label.set_vocabulary_seen(self.analytics_vocabulary)

    def _start_anki(self):
        executable = find_anki_executable()
        if executable is None:
            logger.warning("Anki executable not found")
            QMessageBox.warning(
                self,
                "Anki Not Found",
                "Couldn't find the Anki desktop app.\n\n"
                "Install it from https://apps.ankiweb.net, or set the ANKI_PATH environment variable "
                "to your anki executable, then try again.",
            )
            return
        try:
            logger.info(f"Starting Anki process: {executable}")
            self.anki_process = subprocess.Popen([executable], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as exc:
            logger.error(f"Failed to start Anki: {exc}", exc_info=True)
            QMessageBox.critical(self, "Start Anki Failed", str(exc))
            return
        self._set_status("Anki started. Checking connection...")
        QTimer.singleShot(3500, self._refresh_anki_status)

    def _record_successful_card_add(self, word_text):
        self.anki_analytics.record_successful_card_add(word_text)
        self.analytics_vocabulary = set(self.anki_analytics.vocabulary_seen)
        logger.info(
            f"Recorded card add for '{word_text}' "
            f"(total cards: {self.anki_analytics.total_cards_added()}, vocabulary: {len(self.analytics_vocabulary)} words)"
        )

    def _add_now(self):
        if self.mode_manager.current_mode == WorkspaceMode.LOOKUP:
            self.lookup_page.request_add()
            return
        self.mining_controller.add_now()

    def _add_to_queue(self):
        self.mining_controller.add_to_queue()

    def _process_queue(self):
        self.mining_controller.process_queue()

    def _open_content_dialog(self):
        self.workspace_controller.open_content_dialog()

    def _close_current_file(self):
        self.workspace_controller.close_current_file()

    def _load_pdf(self, path, initial_page_index=0):
        self.pdf_controller.load_pdf(path, initial_page_index=initial_page_index)
        self.current_pdf_path = self.pdf_controller.current_pdf_path
        self.current_page_index = self.pdf_controller.current_page_index

    def _render_current_page(self):
        self.pdf_controller.render_current_page()
        self.page_words = self.pdf_controller.page_words
        self.page_word_order = self.pdf_controller.page_word_order
        self.page_word_index = self.pdf_controller.page_word_index
        self.page_line_words = self.pdf_controller.page_line_words
        self.current_page_index = self.pdf_controller.current_page_index
        self.zoom_factor = self.pdf_controller.zoom_factor

    def _build_line_index(self, words):
        line_map = {}
        for word in words:
            key = (int(word[5]), int(word[6]))
            line_map.setdefault(key, []).append(word)
        for key in line_map:
            line_map[key].sort(key=lambda item: item[0])
        return line_map

    def _word_key(self, word):
        return (
            float(word[0]),
            float(word[1]),
            float(word[2]),
            float(word[3]),
            str(word[4]),
            int(word[5]),
            int(word[6]),
            int(word[7]),
        )

    def _on_pdf_click(self, point, modifiers):
        self.scroll_area.setFocus()  # take the keyboard back from the find box
        self.pdf_controller.click_at(point, modifiers)

    def _on_pdf_hover(self, point, modifiers):
        self.pdf_controller.hover_at(point, modifiers)

    def _resolve_selected_words(self, hit_word, shift_pressed):
        hit_key = self._word_key(hit_word)
        if not shift_pressed or self.selection.pdf.anchor_key is None:
            self.selection.pdf.anchor_key = hit_key
            return [hit_word]
        anchor_index = self.page_word_index.get(self.selection.pdf.anchor_key)
        hit_index = self.page_word_index.get(hit_key)
        if anchor_index is None or hit_index is None:
            self.selection.pdf.anchor_key = hit_key
            return [hit_word]
        start_idx = min(anchor_index, hit_index)
        end_idx = max(anchor_index, hit_index)
        return self.page_word_order[start_idx : end_idx + 1]

    def _extract_context_for_selection(self, selected_words):
        if not selected_words:
            return ""
        line_key = (int(selected_words[0][5]), int(selected_words[0][6]))
        line_words = self.page_line_words.get(line_key, [selected_words[0]])
        return " ".join(item[4] for item in line_words)

    def _prev_page(self):
        self.pdf_controller.prev_page()

    def _next_page(self):
        self.pdf_controller.next_page()

    def _zoom_in(self):
        if self.mode_manager.current_mode == WorkspaceMode.VIDEO:
            self.video_ui_scale = min(2.0, self.video_ui_scale + 0.1)
            self._apply_video_ui_scale()
            return
        self.pdf_controller.zoom_in()

    def _zoom_out(self):
        if self.mode_manager.current_mode == WorkspaceMode.VIDEO:
            self.video_ui_scale = max(0.7, self.video_ui_scale - 0.1)
            self._apply_video_ui_scale()
            return
        self.pdf_controller.zoom_out()

    @staticmethod
    def _fmt_offset(ms: int) -> str:
        secs = abs(ms / 1000.0)
        if ms > 0:
            return f"Subtitle Offset: {secs:.2f}s ahead"
        if ms < 0:
            return f"Subtitle Offset: {secs:.2f}s behind"
        return "Subtitle Offset: 0.00s"

    def _apply_video_ui_scale(self):
        s = self.video_ui_scale
        self.transport_bar.set_scale(s)
        self.subtitle_label.set_preferred_point_size(20.0 * s)
        self.subtitle_label.setFixedHeight(int(80 * s))
        self.video_offset_label.setStyleSheet(
            f"QLabel {{ color: rgba(255,255,255,160); font-size: {int(17 * s)}px; background: transparent; padding: 2px 0; }}"
        )

    def _reset_zoom(self):
        self.pdf_controller.reset_zoom()

    def _fit_width(self):
        self.pdf_controller.fit_width()

    def _open_subtitle_dialog(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load subtitles", "", "SRT Files (*.srt)")
        if not path:
            return
        self._load_subtitles(path)

    def _load_video(self, path, restore_position_ms=0):
        self.video_controller.load_video(path, restore_position_ms=restore_position_ms)
        self.current_video_path = self.video_controller.current_video_path

    def _load_subtitles(self, srt_path):
        self.video_controller.load_subtitles(srt_path)
        self.subtitle_parser = self.video_service.subtitle_parser
        self.current_srt_path = self.video_service.current_srt_path

    def _generate_subtitles_interactive(self):
        self.video_controller.generate_subtitles_interactive()

    def _on_subtitle_generation_finished(self, dialog, srt_path):
        dialog.status_label.setText("Finished")
        self._load_subtitles(srt_path)
        self._set_status(f"Generated subtitles: {Path(srt_path).name}")

    def _on_subtitle_click(self, word, token_index, modifiers):
        self.video_controller.on_subtitle_click(token_index, modifiers)

    def _resolve_selected_subtitle_indices(self, token_index, shift_pressed, token_count):
        subtitle_index = self.current_subtitle.index if self.current_subtitle else -1
        if (
            not shift_pressed
            or self.selection.video.anchor is None
            or self.selection.video.anchor[0] != subtitle_index
        ):
            self.selection.video.anchor = (subtitle_index, token_index)
            return [token_index]
        anchor_index = max(0, min(self.selection.video.anchor[1], token_count - 1))
        start = min(anchor_index, token_index)
        end = max(anchor_index, token_index)
        return list(range(start, end + 1))

    def _on_position_changed(self, position):
        self.video_controller.on_position_changed(position)

    def _refresh_subtitle_for_position(self, position):
        self.video_controller.refresh_subtitle_for_position(position)
        self.current_subtitle = self.video_controller.current_subtitle

    def _on_duration_changed(self, duration):
        self.transport_bar.set_duration(max(0, duration))
        self.transport_bar.set_time(0, duration)

    def _on_playback_state_changed(self, state):
        is_playing = self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        self.transport_bar.set_play_state(is_playing)

    def _toggle_play_pause(self):
        if self.workspace_stack.currentWidget() != self.video_page:
            return
        self.video_controller.toggle_play_pause()

    def _seek_relative(self, delta_ms):
        current = self.media_player.position()
        target = max(0, min(self.media_player.duration(), current + delta_ms))
        self.media_player.setPosition(target)

    def _adjust_subtitle_offset(self, delta_ms):
        self.video_service.set_offset(self.video_service.subtitle_offset_ms + delta_ms)
        self.subtitle_offset_ms = self.video_service.subtitle_offset_ms
        offset_text = self._fmt_offset(self.subtitle_offset_ms)
        self.subtitle_offset_label.setText(offset_text)
        self.video_offset_label.setText(offset_text)
        self.video_offset_label.show()
        self._offset_hide_timer.start(5000)
        self._refresh_subtitle_for_position(self.media_player.position())
        self._persist_session()

    def _on_slider_pressed(self):
        self._is_slider_dragging = True

    def _on_slider_released(self):
        self._is_slider_dragging = False
        self.media_player.setPosition(self.position_slider.value())

    def _on_slider_moved(self, value):
        self.time_label.setText(f"{self._fmt_ms(value)} / {self._fmt_ms(self.media_player.duration())}")

    def _on_media_error(self, error, error_string):
        """Handle QMediaPlayer errors with user-friendly messages."""
        if error == QMediaPlayer.Error.NoError:
            return

        # Guard: the errorOccurred signal can fire many times for the same failure.
        # Only show one dialog per (file, error-type) pair.
        error_key = (self.current_video_path, error)
        if error_key == getattr(self, '_last_error_shown', None):
            return
        self._last_error_shown = error_key

        logger.error(f"Media player error: {error}, error_string='{error_string}', file='{self.current_video_path}'")

        error_messages = {
            QMediaPlayer.Error.ResourceError: "Could not access the video file. Check the file path and permissions.",
            QMediaPlayer.Error.FormatError: "Video format or codec not supported.",
            QMediaPlayer.Error.NetworkError: "Network error occurred while loading the video.",
            QMediaPlayer.Error.AccessDeniedError: "Permission denied. Cannot access this video file.",
        }

        user_message = error_messages.get(error, "Unknown video playback error")
        file_name = Path(self.current_video_path).name if self.current_video_path else "Unknown"
        detailed_message = f"{user_message}\n\nFile: {file_name}"

        if error == QMediaPlayer.Error.FormatError:
            detailed_message += "\n\nThe video codec may not be supported by this system."

        QMessageBox.critical(self, "Video Playback Error", detailed_message)
        self._set_status(f"Failed to load video: {user_message}")

    def _on_media_status_changed(self, status):
        """Monitor media loading status and detect issues early."""
        logger.debug(f"Media status changed: {status}")

        if status == QMediaPlayer.MediaStatus.InvalidMedia:
            file_name = Path(self.current_video_path).name if self.current_video_path else "Unknown"
            logger.error(f"Invalid media detected: {self.current_video_path}")

            # Guard: only show one dialog per file load attempt
            if self.current_video_path == getattr(self, '_last_invalid_shown', None):
                return
            self._last_invalid_shown = self.current_video_path

            QMessageBox.warning(
                self,
                "Invalid Video",
                f"The video file could not be loaded: {file_name}\n\n"
                "This may be due to:\n"
                "• Corrupted or incomplete file\n"
                "• Unsupported codec on this system"
            )
            self._set_status("Invalid video file")
        elif status == QMediaPlayer.MediaStatus.LoadedMedia:
            self._set_status(f"Video ready: {Path(self.current_video_path).name}")

    def _fmt_ms(self, ms):
        total_sec = max(0, int(ms // 1000))
        m, s = divmod(total_sec, 60)
        h, m = divmod(m, 60)
        if h:
            return f"{h:02}:{m:02}:{s:02}"
        return f"{m:02}:{s:02}"

    def _update_source_summary(self):
        if not self.current_source_name:
            self.source_summary_label.setText("No source loaded")
            return
        subtitle_state = Path(self.current_srt_path).name if self.current_srt_path else "No subtitles"
        self.source_summary_label.setText(
            f"Source: {self.current_source_name}\n"
            f"Type: {self.mode_manager.mode_string() or 'none'}\n"
            f"Location: {self.current_source_location or 'n/a'}\n"
            f"Subtitles: {subtitle_state}"
        )

    def _persist_session(self):
        self.workspace_controller.persist_session()

    def _restore_last_session(self):
        self.workspace_controller.restore_last_session()

    def _on_anki_idle(self):
        if self._close_when_anki_idle:
            QTimer.singleShot(0, self.close)

    def closeEvent(self, event):
        if self.mode_manager.current_mode == WorkspaceMode.SCREEN:
            self.screen_workspace_controller.window.close()
        if self.anki_service.busy:
            self._close_when_anki_idle = True
            self._set_status("Finishing Anki and queue operations before closing…")
            event.ignore()
            return
        # Finalize usage time session before closing
        self.usage_tracker.finalize_current_session()
        self._persist_session()
        self.generate_content_controller.cancel()
        # Drop queued background work (prefetch translations etc.) and give running tasks a moment.
        self.thread_pool.clear()
        self.translation_service.shutdown(timeout_ms=1500)
        self.thread_pool.waitForDone(1500)
        # Write the final state synchronously so nothing is lost on exit.
        flush_user_data(self.user_data)
        super().closeEvent(event)
