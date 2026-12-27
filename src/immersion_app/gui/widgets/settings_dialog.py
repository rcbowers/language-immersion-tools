"""Settings dialog: Anki, languages, translation, appearance and data folder.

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
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from immersion_app import __version__
from immersion_app.core.appearance_manager import available_themes
from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.no_scroll_combo import NoScrollComboBox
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

        layout = QVBoxLayout(self)
        layout.setContentsMargins(Theme.DIALOG_MARGIN, Theme.DIALOG_MARGIN, Theme.DIALOG_MARGIN, Theme.DIALOG_MARGIN)
        layout.setSpacing(Theme.DIALOG_SPACING)

        # Scroll the groups on a small screen, and keep Save/Cancel visible.
        self._groups = QWidget()
        self.groups_layout = QVBoxLayout(self._groups)
        self.groups_layout.setContentsMargins(0, 0, 0, 0)
        self.groups_layout.setSpacing(Theme.DIALOG_SPACING)
        self.groups_layout.addWidget(self._build_anki_group())
        self.groups_layout.addWidget(self._build_language_group())
        self.groups_layout.addWidget(self._build_translation_group())
        self.groups_layout.addWidget(self._build_general_group(data_folder))
        self._scroll = QScrollArea()
        enable_touch_scrolling(self._scroll)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setWidget(self._groups)
        # Both would otherwise paint the platform's light background over dark themes.
        self._groups.setAutoFillBackground(False)
        self._scroll.viewport().setAutoFillBackground(False)
        self._style(self._scroll, lambda: "QScrollArea { background: transparent; }" + Theme.get_scrollbar_style())
        layout.addWidget(self._scroll, 1)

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
        self.fit_height()

    def fit_height(self) -> None:
        """As tall as the settings need, but never taller than the screen."""
        wanted = (self._groups.sizeHint().height() + self.button_box.sizeHint().height()
                  + Theme.DIALOG_SPACING + 2 * Theme.DIALOG_MARGIN)
        self.resize(self.minimumWidth(), min(wanted, int(self.screen().availableGeometry().height() * 0.85)))

    # ---- construction -------------------------------------------------
    def _style(self, widget: QWidget, get_style: Callable[[], str]) -> None:
        """Style a widget now and again on every :meth:`refresh_theme`."""
        self._styled.append((widget, get_style))
        widget.setStyleSheet(get_style())

    def refresh_theme(self) -> None:
        for widget, get_style in self._styled:
            widget.setStyleSheet(get_style())

    def _combo(self, editable: bool = False) -> QComboBox:
        combo = NoScrollComboBox()
        combo.setEditable(editable)
        self._style(combo, Theme.get_combo_style)
        combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        return combo

    def _build_anki_group(self) -> QGroupBox:
        group = QGroupBox("Anki")
        form = QFormLayout(group)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        intro = QLabel(
            "Language Immersion Tools adds cards through the AnkiConnect add-on (code 2055492159). "
            "Keep Anki open while you mine."
        )
        intro.setWordWrap(True)
        self._style(intro, lambda: Theme.get_label_style("caption"))
        form.addRow(intro)

        url_row = QHBoxLayout()
        self.url_edit = QLineEdit()
        self._style(self.url_edit, Theme.get_input_style)
        self.refresh_button = QPushButton("Load from Anki")
        self._style(self.refresh_button, lambda: Theme.get_button_style("secondary"))
        self.refresh_button.clicked.connect(lambda: self.refresh_anki_requested.emit(self.connect_url()))
        self.start_anki_button = QPushButton("Start Anki")
        self._style(self.start_anki_button, lambda: Theme.get_button_style("ghost"))
        self.start_anki_button.clicked.connect(self.start_anki_requested.emit)
        url_row.addWidget(self.url_edit, 1)
        url_row.addWidget(self.refresh_button)
        url_row.addWidget(self.start_anki_button)
        form.addRow("AnkiConnect URL", url_row)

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
        self.auto_send_checkbox.setToolTip("Cards you queue yourself (Ctrl+Shift+Enter) always wait for you to send them")
        form.addRow("", self.auto_send_checkbox)

        self.anki_status_label = QLabel("")
        self.anki_status_label.setWordWrap(True)
        self._style(self.anki_status_label, lambda: Theme.get_status_text_style(self._anki_status_state))
        form.addRow(self.anki_status_label)
        return group

    def _build_language_group(self) -> QGroupBox:
        group = QGroupBox("Languages")
        form = QFormLayout(group)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self.learning_combo = self._combo()
        self.native_combo = self._combo()
        for code, label in self._languages:
            self.learning_combo.addItem(label, code)
            self.native_combo.addItem(label, code)
        form.addRow("I'm learning", self.learning_combo)
        form.addRow("Translate into", self.native_combo)
        for combo in (self.learning_combo, self.native_combo):
            combo.currentIndexChanged.connect(lambda _index: self.languages_edited.emit())
        return group

    def _build_translation_group(self) -> QGroupBox:
        group = QGroupBox("Translation")
        form = QFormLayout(group)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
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
        form.addRow("DeepL key", self.deepl_edit)

        self.prefetch_checkbox = QCheckBox("Pre-translate words on each page in the background")
        form.addRow("", self.prefetch_checkbox)
        return group

    def _build_general_group(self, data_folder: str) -> QGroupBox:
        group = QGroupBox("Appearance and data")
        form = QFormLayout(group)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.pause_checkbox = QCheckBox("Pause the video while a translation is open")
        form.addRow("", self.pause_checkbox)

        self.theme_combo = self._combo()
        for theme_id, theme_label in available_themes():
            self.theme_combo.addItem(theme_label, theme_id)
        form.addRow("Appearance", self.theme_combo)

        data_row = QHBoxLayout()
        self.data_folder_label = QLabel(data_folder)
        self._style(self.data_folder_label, lambda: Theme.get_label_style("caption"))
        self.data_folder_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.data_folder_label.setWordWrap(True)
        open_button = QPushButton("Open data folder")
        self._style(open_button, lambda: Theme.get_button_style("secondary"))
        open_button.clicked.connect(self.open_data_folder_requested.emit)
        data_row.addWidget(self.data_folder_label, 1)
        data_row.addWidget(open_button)
        form.addRow("Data folder", data_row)

        self.backup_row = QWidget()
        backup_layout = QHBoxLayout(self.backup_row)
        backup_layout.setContentsMargins(0, 0, 0, 0)
        for text, tip, signal in (
            ("Export backup…", "Save settings, history, places and waiting cards to one file", self.export_backup_requested),
            ("Restore backup…", "Replace them with those from a backup file", self.restore_backup_requested),
        ):
            button = QPushButton(text)
            button.setToolTip(tip)
            button.setAutoDefault(False)
            self._style(button, lambda: Theme.get_button_style("secondary"))
            button.clicked.connect(signal.emit)
            backup_layout.addWidget(button)
        backup_layout.addStretch()
        form.addRow("Backup", self.backup_row)
        self._general_form = form

        version_label = QLabel(__version__)
        self._style(version_label, lambda: Theme.get_label_style("caption"))
        form.addRow("Version", version_label)
        return group

    # ---- population ---------------------------------------------------
    def set_values(self, values: dict) -> None:
        anki = values.get("anki", {})
        self.url_edit.setText(anki.get("connect_url", ""))
        self._set_combo_text(self.deck_combo, anki.get("deck_name", ""))
        self._set_combo_text(self.note_type_combo, anki.get("note_type", ""))
        self._set_combo_text(self.sentence_field_combo, anki.get("sentence_field", ""))
        self._set_combo_text(self.translation_field_combo, anki.get("translation_field", ""))
        self.tags_edit.setText(" ".join(anki.get("tags", [])))
        self._select_data(self.learning_combo, values.get("learning_language"))
        self._select_data(self.native_combo, values.get("native_language"))
        self._select_data(self.mode_combo, values.get("translation_mode", "auto"))
        self.deepl_edit.setText(values.get("deepl_key", ""))
        self.prefetch_checkbox.setChecked(bool(values.get("prefetch_enabled", True)))
        self.auto_send_checkbox.setChecked(bool(values.get("auto_send_queue", True)))
        self.pause_checkbox.setChecked(bool(values.get("pause_on_click", True)))
        self._select_data(self.theme_combo, values.get("theme_mode"))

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

    def values(self) -> dict:
        return {
            "anki": {
                "connect_url": self.connect_url(),
                "deck_name": self.deck_combo.currentText().strip(),
                "note_type": self.note_type_combo.currentText().strip(),
                "sentence_field": self.sentence_field_combo.currentText().strip(),
                "translation_field": self.translation_field_combo.currentText().strip(),
                "tags": self.tags_edit.text().replace(",", " ").split(),
            },
            "learning_language": self.learning_combo.currentData(),
            "native_language": self.native_combo.currentData(),
            "translation_mode": self.mode_combo.currentData(),
            "deepl_key": self.deepl_edit.text().strip(),
            "prefetch_enabled": self.prefetch_checkbox.isChecked(),
            "auto_send_queue": self.auto_send_checkbox.isChecked(),
            "pause_on_click": self.pause_checkbox.isChecked(),
            "theme_mode": self.theme_combo.currentData(),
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
