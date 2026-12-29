"""Settings dialog: one page per subject, chosen from the list on the left.

Pure presentation: it shows values it is given, emits signals for actions that
need Anki (refresh lists, create deck), and returns the edited values from
:meth:`values`. The SettingsController does the I/O and applies changes.
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from immersion_app import __version__
from immersion_app.core.capture_support import capture_problem
from immersion_app.core.appearance_manager import available_themes
from immersion_app.core.reading_layout import ReadingLayout
from immersion_app.core.word_highlighter import HIGHLIGHTS, highlight_preferences
from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.known_choices_panel import LimitCombo
from immersion_app.core.immersion_log.target import DEFAULT_SCREEN_IDLE, SCREEN_IDLE_MINUTES
from immersion_app.gui.widgets.log_settings_panel import LogSettingsPanel
from immersion_app.gui.widgets.no_scroll_combo import NoScrollComboBox
from immersion_app.gui.widgets.shortcut_editor import ShortcutEditor
from immersion_app.gui.widgets.text_options import TextOptions
from immersion_app.gui.widgets.touch_gestures import enable_touch_scrolling


class SettingsDialog(QDialog):
    refresh_anki_requested = Signal(str)  # connect_url
    create_deck_requested = Signal(str, str)  # (connect_url, deck_name)
    open_data_folder_requested = Signal()
    start_anki_requested = Signal()
    export_backup_requested = Signal()
    restore_backup_requested = Signal()
    languages_edited = Signal()  # see language_pair()
    pack_download_requested = Signal(str, str)  # (from, to)
    pack_cancel_requested = Signal()
    apply_requested = Signal()  # save the values but keep the dialog open

    def __init__(self, parent: QWidget | None = None, *, languages: list[tuple[str, str]], data_folder: str):
        """``languages``: list of (code, label) pairs."""
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setMinimumWidth(Theme.SETTINGS_DIALOG_WIDTH)
        self._styled: list[tuple[QWidget, Callable[[], str]]] = []
        self._anki_status_state = "muted"
        self._style(self, Theme.get_dialog_style)
        self._fields_by_note_type: dict[str, list[str]] = {}
        self._languages = languages
        # The Anki page shows the settings of the language being learned; the others wait here.
        self._anki_profiles: dict[str, dict] = {}
        self._edited_profiles: dict[str, dict] = {}
        self._anki_language = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(Theme.DIALOG_MARGIN, Theme.DIALOG_MARGIN, Theme.DIALOG_MARGIN, Theme.DIALOG_MARGIN)
        layout.setSpacing(Theme.DIALOG_SPACING)

        self.page_list = QListWidget()
        self.page_list.setFixedWidth(Theme.SETTINGS_NAV_WIDTH)
        self.page_list.setAccessibleName("Settings pages")
        self._style(self.page_list, Theme.get_list_style)
        self._pages = QStackedWidget()
        self._page_names: list[str] = []
        self.page_list.currentRowChanged.connect(self._pages.setCurrentIndex)
        for name, title, build in (
            ("general", "General", self._build_general_page),
            ("languages", "Languages", self._build_languages_page),
            ("anki", "Anki", self._build_anki_page),
            ("translation", "Translation", self._build_translation_page),
            ("reading", "Reading", self._build_reading_page),
            ("video", "Video", self._build_video_page),
            ("screen-miner", "Screen Miner", self._build_screen_miner_page),
            ("log", "Immersion log", self._build_log_page),
            ("shortcuts", "Shortcuts", self._build_shortcuts_page),
            ("data", "Data", lambda form: self._build_data_page(form, data_folder)),
        ):
            self._add_page(name, title, build)
        self.page_list.setCurrentRow(0)
        body = QHBoxLayout()
        body.setSpacing(Theme.DIALOG_MARGIN)
        body.addWidget(self.page_list)
        body.addWidget(self._pages, 1)
        layout.addLayout(body, 1)

        buttons = QDialogButtonBox.StandardButton
        self.button_box = QDialogButtonBox(buttons.Save | buttons.Apply | buttons.Cancel)
        for button in self.button_box.buttons():
            button.setIcon(QIcon())  # some desktops add an icon to standard buttons
        self._style(self.button_box.button(buttons.Save), lambda: Theme.get_button_style("primary"))
        for kind in (buttons.Apply, buttons.Cancel):
            self._style(self.button_box.button(kind), lambda: Theme.get_button_style("secondary"))
        self.button_box.button(buttons.Apply).clicked.connect(self.apply_requested.emit)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        layout.addWidget(self.button_box)
        available = self.screen().availableGeometry()
        self.resize(Theme.SETTINGS_DIALOG_WIDTH, min(Theme.SETTINGS_DIALOG_HEIGHT, int(available.height() * 0.85)))

    # ---- pages ----------------------------------------------------------
    def _add_page(self, name: str, title: str, build: Callable[[QFormLayout], None]) -> None:
        page = QWidget()
        form = QFormLayout(page)
        form.setContentsMargins(0, 0, Theme.DIALOG_SPACING, 0)
        form.setVerticalSpacing(Theme.DIALOG_SPACING)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        heading = QLabel(title)
        self._style(heading, lambda: Theme.get_label_style("title"))
        form.addRow(heading)
        build(form)
        # Scroll the page on a small screen, and keep Save/Cancel visible.
        scroll = QScrollArea()
        enable_touch_scrolling(scroll)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(page)
        # Both would otherwise paint the platform's light background over dark themes.
        page.setAutoFillBackground(False)
        scroll.viewport().setAutoFillBackground(False)
        self._style(scroll, lambda: "QScrollArea { background: transparent; }" + Theme.get_scrollbar_style())
        self._pages.addWidget(scroll)
        self.page_list.addItem(title)
        self._page_names.append(name)

    def show_page(self, name: str) -> None:
        self.page_list.setCurrentRow(self._page_names.index(name))

    def hide_page(self, name: str) -> None:
        self.page_list.item(self._page_names.index(name)).setHidden(True)

    def _add_note(self, form: QFormLayout, text: str) -> QLabel:
        note = QLabel(text)
        note.setWordWrap(True)
        self._style(note, lambda: Theme.get_label_style("caption"))
        form.addRow(note)
        return note

    def _add_advanced(self, form: QFormLayout) -> QFormLayout:
        """A closed *Advanced* section for technical options; returns the form to put them in."""
        button = QPushButton("Advanced ▸")
        button.setCheckable(True)
        button.setAutoDefault(False)
        self._style(button, lambda: Theme.get_button_style("ghost"))
        section = QWidget()
        inner = QFormLayout(section)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        section.hide()

        def toggle(opened: bool) -> None:
            section.setVisible(opened)
            button.setText("Advanced ▾" if opened else "Advanced ▸")

        button.toggled.connect(toggle)
        row = QHBoxLayout()
        row.addWidget(button)
        row.addStretch()
        form.addRow(row)
        form.addRow(section)
        return inner

    # ---- construction -------------------------------------------------
    def _style(self, widget: QWidget, get_style: Callable[[], str]) -> None:
        """Style a widget now and again on every :meth:`refresh_theme`."""
        self._styled.append((widget, get_style))
        widget.setStyleSheet(get_style())

    def refresh_theme(self) -> None:
        for widget, get_style in self._styled:
            widget.setStyleSheet(get_style())
        self.shortcut_editor.refresh_theme()
        self.text_options.refresh_theme()
        self.log_panel.refresh_theme()

    def _combo(self, editable: bool = False) -> QComboBox:
        combo = NoScrollComboBox()
        combo.setEditable(editable)
        self._style(combo, Theme.get_combo_style)
        combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        return combo

    def _build_anki_page(self, form: QFormLayout) -> None:
        self.anki_note = self._add_note(form, "")

        deck_row = QHBoxLayout()
        self.deck_combo = self._combo(editable=True)
        self.create_deck_button = QPushButton("Create deck")
        self._style(self.create_deck_button, lambda: Theme.get_button_style("secondary"))
        self.create_deck_button.clicked.connect(
            lambda: self.create_deck_requested.emit(self.connect_url(), self.deck_combo.currentText().strip())
        )
        deck_row.addWidget(self.deck_combo, 1)
        deck_row.addWidget(self.create_deck_button)
        form.addRow("Deck", deck_row)

        self.note_type_combo = self._combo(editable=True)
        self.note_type_combo.currentTextChanged.connect(self._on_note_type_changed)
        form.addRow("Note type", self.note_type_combo)

        self.sentence_field_combo = self._combo(editable=True)
        form.addRow("Sentence field", self.sentence_field_combo)
        self.translation_field_combo = self._combo(editable=True)
        form.addRow("Translation field", self.translation_field_combo)

        self.tags_edit = QLineEdit()
        self._style(self.tags_edit, Theme.get_input_style)
        self.tags_edit.setPlaceholderText("space-separated, e.g. sentence-mining language-immersion-tools")
        form.addRow("Tags", self.tags_edit)

        self.auto_send_checkbox = QCheckBox("Send waiting cards when Anki opens")
        self.auto_send_checkbox.setToolTip("Cards you chose to keep for later always wait until you send them")
        form.addRow("", self.auto_send_checkbox)

        self.anki_status_label = QLabel("")
        self.anki_status_label.setWordWrap(True)
        self._style(self.anki_status_label, lambda: Theme.get_status_text_style(self._anki_status_state))
        form.addRow(self.anki_status_label)

        button_row = QHBoxLayout()
        self.refresh_button = QPushButton("Check again")
        self.refresh_button.setToolTip("Look up the decks and note types in Anki")
        self._style(self.refresh_button, lambda: Theme.get_button_style("secondary"))
        self.refresh_button.clicked.connect(lambda: self.refresh_anki_requested.emit(self.connect_url()))
        self.start_anki_button = QPushButton("Start Anki")
        self._style(self.start_anki_button, lambda: Theme.get_button_style("ghost"))
        self.start_anki_button.clicked.connect(self.start_anki_requested.emit)
        for button in (self.refresh_button, self.start_anki_button, self.create_deck_button):
            button.setAutoDefault(False)
        button_row.addWidget(self.refresh_button)
        button_row.addWidget(self.start_anki_button)
        button_row.addStretch()
        form.addRow(button_row)

        advanced = self._add_advanced(form)
        self.url_edit = QLineEdit()
        self.url_edit.setToolTip("Where the AnkiConnect add-on answers. The same for every language.")
        self._style(self.url_edit, Theme.get_input_style)
        advanced.addRow("AnkiConnect address", self.url_edit)

    def _build_languages_page(self, form: QFormLayout) -> None:
        self.learning_combo = self._combo()
        self.native_combo = self._combo()
        for code, label in self._languages:
            self.learning_combo.addItem(label, code)
            self.native_combo.addItem(label, code)
        form.addRow("I'm learning", self.learning_combo)
        form.addRow("Translate into", self.native_combo)
        for combo in (self.learning_combo, self.native_combo):
            combo.currentIndexChanged.connect(lambda _index: self.languages_edited.emit())
        self.learning_combo.currentIndexChanged.connect(lambda _index: self._on_learning_language_changed())
        self._add_note(form, "Each language you learn has its own Anki deck and card settings. "
                             "You can also switch language at the top of the main window.")

    def _build_translation_page(self, form: QFormLayout) -> None:
        self.mode_combo = self._combo()
        for mode, label in (
            ("auto", "Automatic: offline if possible, otherwise online"),
            ("offline", "Offline only: nothing leaves this computer"),
            ("online", "Online only"),
        ):
            self.mode_combo.addItem(label, mode)
        form.addRow("Translate", self.mode_combo)

        pack_row = QHBoxLayout()
        self.pack_label = QLabel("")
        self.pack_label.setWordWrap(True)
        self._style(self.pack_label, lambda: Theme.get_label_style("caption"))
        self.pack_button = QPushButton("Download")
        self.pack_button.setAutoDefault(False)
        self.pack_button.hide()
        self._pack_action = ""
        self._style(self.pack_button, lambda: Theme.get_button_style("secondary"))
        self.pack_button.clicked.connect(self._on_pack_button)
        pack_row.addWidget(self.pack_label, 1)
        pack_row.addWidget(self.pack_button)
        form.addRow("Offline pack", pack_row)

        self.deepl_edit = QLineEdit()
        self.deepl_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.deepl_edit.setPlaceholderText("Optional, used instead of Google Translate")
        self.deepl_edit.setToolTip("The API key from your DeepL account. With DeepL only what you click is translated, to save your monthly characters")
        self._style(self.deepl_edit, Theme.get_input_style)
        self._add_advanced(form).addRow("DeepL key", self.deepl_edit)

    def _build_general_page(self, form: QFormLayout) -> None:
        self.theme_combo = self._combo()
        for theme_id, theme_label in available_themes():
            self.theme_combo.addItem(theme_label, theme_id)
        form.addRow("Appearance", self.theme_combo)
        version_label = QLabel(__version__)
        self._style(version_label, lambda: Theme.get_label_style("caption"))
        form.addRow("Version", version_label)
        self.updates_checkbox = QCheckBox("Look for a new version when the app starts")
        self.updates_checkbox.setToolTip("Asks GitHub for the latest version number. Only in the installed app")
        form.addRow(self.updates_checkbox)

    def _build_reading_page(self, form: QFormLayout) -> None:
        self.prefetch_checkbox = QCheckBox("Translate the new words of a page ahead of time")
        self.prefetch_checkbox.setToolTip("They are then ready when you click them")
        form.addRow(self.prefetch_checkbox)
        self.highlight_combo = self._combo()
        for name, text, _short in HIGHLIGHTS:
            self.highlight_combo.addItem(text, name)
        form.addRow("Highlight", self.highlight_combo)
        self.skip_combo = LimitCombo("Highlight common words too", "Not the top {:,}")
        self.skip_combo.setToolTip("Leaves out the most common words of the language. They still count as they did")
        self._style(self.skip_combo, Theme.get_combo_style)
        form.addRow("Common words", self.skip_combo)
        self._add_note(form, "Highlighting is for books and subtitles. What counts as known is set in Tools → Words in a book or show.")
        self.text_options = TextOptions()
        form.addRow(self.text_options)
        self._add_note(form, "The text options are for EPUB books. A PDF always looks as it was made; zoom in to enlarge it.")

    def _build_video_page(self, form: QFormLayout) -> None:
        self.pause_checkbox = QCheckBox("Pause the video while a translation is open")
        form.addRow(self.pause_checkbox)

    def _build_screen_miner_page(self, form: QFormLayout) -> None:
        self.hotkey_edit = QLineEdit()
        self.hotkey_edit.setToolTip("Captures text on the screen from any window while Screen Miner is open")
        if problem := capture_problem():
            self.hotkey_edit.setEnabled(False)
            self.hotkey_edit.setToolTip(problem)
        self._style(self.hotkey_edit, Theme.get_input_style)
        form.addRow("Capture shortcut", self.hotkey_edit)
        self.scheme_combo = self._combo()
        self.scheme_combo.addItem("Like the app", False)
        self.scheme_combo.addItem("Invisible", True)
        form.addRow("Window", self.scheme_combo)
        self._add_note(form, "Invisible: a transparent window with only the original and translated lines. "
                             "Move the mouse over it for the controls; drag it to move it.")

        self.screen_title_edit = QLineEdit()
        self.screen_title_edit.setPlaceholderText("Such as the name of a game or a series")
        self.screen_title_edit.setToolTip("Your study time is counted under this name")
        self._style(self.screen_title_edit, Theme.get_input_style)
        form.addRow("Now playing or watching", self.screen_title_edit)
        self.screen_idle_combo = self._combo()
        for minutes in SCREEN_IDLE_MINUTES:
            self.screen_idle_combo.addItem(f"{minutes} minutes", minutes)
        form.addRow("Count study time for", self.screen_idle_combo)
        self._add_note(form, "After each capture or lookup, this much time counts as study time while Screen Miner is open. "
                             "The app can't see whether you are still playing or watching.")

    def _build_log_page(self, form: QFormLayout) -> None:
        self.log_panel = LogSettingsPanel()
        form.addRow(self.log_panel)

    def _build_shortcuts_page(self, form: QFormLayout) -> None:
        self.shortcut_editor = ShortcutEditor()
        self.shortcut_editor.changed.connect(self._on_shortcuts_changed)
        form.addRow(self.shortcut_editor)

    def _on_shortcuts_changed(self) -> None:
        item = self.page_list.item(self._page_names.index("shortcuts")) if "shortcuts" in self._page_names else None
        if item is not None:
            item.setText("Shortcuts ⚠" if self.shortcut_editor.has_conflicts else "Shortcuts")

    def _build_data_page(self, form: QFormLayout, data_folder: str) -> None:
        self.data_folder_label = QLabel(data_folder)
        self._style(self.data_folder_label, lambda: Theme.get_label_style("caption"))
        self.data_folder_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.data_folder_label.setWordWrap(True)
        form.addRow("Data folder", self.data_folder_label)
        for label, buttons in (
            ("", (("Open data folder", "Everything the app saves", self.open_data_folder_requested),)),
            ("Backup", (
                ("Export backup…", "Save settings, history, places and waiting cards to one file",
                 self.export_backup_requested),
                ("Restore backup…", "Replace them with those from a backup file", self.restore_backup_requested))),
        ):
            row = QHBoxLayout()
            for text, tip, signal in buttons:
                button = QPushButton(text)
                button.setToolTip(tip)
                button.setAutoDefault(False)
                self._style(button, lambda: Theme.get_button_style("secondary"))
                button.clicked.connect(signal.emit)
                row.addWidget(button)
            row.addStretch()
            form.addRow(label, row)

    # ---- population ---------------------------------------------------
    def set_values(self, values: dict) -> None:
        self._anki_profiles = dict(values.get("anki_profiles", {}))
        self._edited_profiles = {}
        self._select_data(self.learning_combo, values.get("learning_language"))
        self._select_data(self.native_combo, values.get("native_language"))
        self._anki_language = self.learning_combo.currentData()
        self.url_edit.setText(values.get("anki", {}).get("connect_url", ""))
        self._show_anki_profile(values.get("anki", {}))
        self._select_data(self.mode_combo, values.get("translation_mode", "auto"))
        self.deepl_edit.setText(values.get("deepl_key", ""))
        self.prefetch_checkbox.setChecked(bool(values.get("prefetch_enabled", True)))
        self.updates_checkbox.setChecked(bool(values.get("check_updates", True)))
        self.auto_send_checkbox.setChecked(bool(values.get("auto_send_queue", True)))
        self.pause_checkbox.setChecked(bool(values.get("pause_on_click", True)))
        self._select_data(self.theme_combo, values.get("theme_mode"))
        self.hotkey_edit.setText(values.get("hotkey", ""))
        self._select_data(self.scheme_combo, bool(values.get("invisible")))
        self.screen_title_edit.setText(values.get("screen_title", ""))
        self._select_data(self.screen_idle_combo, values.get("screen_idle_minutes", DEFAULT_SCREEN_IDLE))
        self.log_panel.set_values(values, self._anki_language, self.learning_combo.currentText())
        self.shortcut_editor.set_overrides(values.get("shortcuts", {}))
        self.text_options.set_layout_choice(ReadingLayout.from_preferences(values))
        highlights = highlight_preferences(values)
        self._select_data(self.highlight_combo, highlights["highlight_words"])
        self.skip_combo.set_limit(highlights["highlight_skip_common"])

    def _show_anki_profile(self, anki: dict) -> None:
        self._set_combo_text(self.deck_combo, anki.get("deck_name", ""))
        self._set_combo_text(self.note_type_combo, anki.get("note_type", ""))
        self._set_combo_text(self.sentence_field_combo, anki.get("sentence_field", ""))
        self._set_combo_text(self.translation_field_combo, anki.get("translation_field", ""))
        self.tags_edit.setText(" ".join(anki.get("tags", [])))
        self.anki_note.setText(
            f"Cards for {self.learning_combo.currentText()}. Other languages have their own deck and card settings. "
            "Keep Anki open while you read or watch; the AnkiConnect add-on (code 2055492159) lets the app add cards."
        )

    def _on_learning_language_changed(self) -> None:
        """Show the Anki settings of the newly chosen language and keep what was typed for the other."""
        language = self.learning_combo.currentData()
        if not self._anki_language or language == self._anki_language:
            return
        self._edited_profiles[self._anki_language] = self._anki_values()
        self._anki_language = language
        self.log_panel.set_language(language, self.learning_combo.currentText())
        self._show_anki_profile(self._edited_profiles.get(language) or self._anki_profiles.get(language) or self._anki_values())
        self.refresh_anki_requested.emit(self.connect_url())

    def set_anki_options(self, decks: list[str], fields_by_note_type: dict[str, list[str]]) -> None:
        """Fill the dropdowns with what exists in Anki, keeping the current choices."""
        self._fields_by_note_type = dict(fields_by_note_type)
        self._replace_items(self.deck_combo, decks)
        self._replace_items(self.note_type_combo, sorted(fields_by_note_type))
        self._on_note_type_changed(self.note_type_combo.currentText())

    def set_anki_status(self, message: str, state: str = "muted") -> None:
        """``state``: "ok", "warning", "error" or "muted"."""
        self.anki_status_label.setText(message)
        self._anki_status_state = state
        self.anki_status_label.setStyleSheet(Theme.get_status_text_style(state))

    def set_anki_busy(self, busy: bool) -> None:
        for button in (self.refresh_button, self.create_deck_button, self.start_anki_button):
            button.setEnabled(not busy)

    def language_pair(self) -> tuple[str, str]:
        return self.learning_combo.currentData(), self.native_combo.currentData()

    def set_pack_status(self, text: str, action: str) -> None:
        """``action``: what the button does, "download", "cancel" or "" for no button."""
        self.pack_label.setText(text)
        self._pack_action = action
        self.pack_button.setText("Cancel" if action == "cancel" else "Download")
        self.pack_button.setVisible(bool(action))

    def _on_pack_button(self) -> None:
        if self._pack_action == "cancel":
            self.pack_cancel_requested.emit()
        else:
            self.pack_download_requested.emit(*self.language_pair())

    # ---- results ------------------------------------------------------
    def connect_url(self) -> str:
        return self.url_edit.text().strip()

    def _anki_values(self) -> dict:
        return {
            "connect_url": self.connect_url(),
            "deck_name": self.deck_combo.currentText().strip(),
            "note_type": self.note_type_combo.currentText().strip(),
            "sentence_field": self.sentence_field_combo.currentText().strip(),
            "translation_field": self.translation_field_combo.currentText().strip(),
            "tags": self.tags_edit.text().replace(",", " ").split(),
        }

    def values(self) -> dict:
        return {
            "anki": self._anki_values(),
            # Only what was changed: a language that was just looked at gets no settings of its own.
            "anki_profiles": {code: profile for code, profile in self._edited_profiles.items()
                              if code != self._anki_language and profile != self._anki_profiles.get(code)},
            "learning_language": self.learning_combo.currentData(),
            "native_language": self.native_combo.currentData(),
            "translation_mode": self.mode_combo.currentData(),
            "deepl_key": self.deepl_edit.text().strip(),
            "prefetch_enabled": self.prefetch_checkbox.isChecked(),
            "check_updates": self.updates_checkbox.isChecked(),
            "auto_send_queue": self.auto_send_checkbox.isChecked(),
            "pause_on_click": self.pause_checkbox.isChecked(),
            "theme_mode": self.theme_combo.currentData(),
            "hotkey": self.hotkey_edit.text().strip(),
            "invisible": self.scheme_combo.currentData(),
            "screen_title": self.screen_title_edit.text().strip(),
            "screen_idle_minutes": self.screen_idle_combo.currentData(),
            **self.log_panel.values(),
            "shortcuts": self.shortcut_editor.overrides(),
            "highlight_words": self.highlight_combo.currentData(),
            "highlight_skip_common": self.skip_combo.currentData(),
            **self.text_options.layout_choice().to_preferences(),
        }

    # ---- helpers ------------------------------------------------------
    def _on_note_type_changed(self, note_type: str) -> None:
        fields = self._fields_by_note_type.get(note_type)
        if not fields:
            return
        self._replace_items(self.sentence_field_combo, fields, fallback_index=0)
        self._replace_items(self.translation_field_combo, fields, fallback_index=min(1, len(fields) - 1))

    @staticmethod
    def _set_combo_text(combo: QComboBox, text: str) -> None:
        index = combo.findText(text)
        if index >= 0:
            combo.setCurrentIndex(index)
        else:
            combo.setEditText(text)

    @staticmethod
    def _replace_items(combo: QComboBox, items: list[str], fallback_index: int | None = None) -> None:
        current = combo.currentText()
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(items)
        combo.blockSignals(False)
        index = combo.findText(current)
        if index >= 0:
            combo.setCurrentIndex(index)
        elif fallback_index is not None and items:
            combo.setCurrentIndex(fallback_index)
        else:
            combo.setEditText(current)

    @staticmethod
    def _select_data(combo: QComboBox, data) -> None:
        index = combo.findData(data)
        if index >= 0:
            combo.setCurrentIndex(index)
