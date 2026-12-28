"""PDF status bar widget for word-state legend and compact controls."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QWidget

from immersion_app.gui.theme import Theme
from immersion_app.gui.widgets.shortcut_tip import set_tip


class ClickableStatusLabel(QLabel):
    """Small helper label that can act like a button when enabled."""

    clicked = Signal()

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self._clickable = False

    def set_clickable(self, clickable: bool):
        self._clickable = clickable
        self.setCursor(
            Qt.CursorShape.PointingHandCursor if clickable else Qt.CursorShape.ArrowCursor
        )
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus if clickable else Qt.FocusPolicy.NoFocus)

    def activate(self):
        self.clicked.emit()

    def mousePressEvent(self, event):
        if self._clickable and (event is None or event.button() == Qt.MouseButton.LeftButton):
            self.clicked.emit()
        if event is not None:
            super().mousePressEvent(event)


class PDFStatusBar(QWidget):
    """
    Floating status bar for PDF mode.

    Shows legend for word highlighting states and compact controls.
    """

    zoom_out_clicked = Signal()
    zoom_in_clicked = Signal()
    fit_width_clicked = Signal()
    reset_zoom_clicked = Signal()
    anki_status_clicked = Signal()
    translation_mode_clicked = Signal()
    contents_clicked = Signal()
    bookmark_clicked = Signal()
    text_options_clicked = Signal()
    complete_toggled = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setFixedHeight(Theme.STATUS_BAR_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._legend_boxes = []
        self._legend_labels = []
        self._build_ui()

    def set_highlight(self, name: str) -> None:
        """What the highlighted words are; empty when none are highlighted."""
        self._legend_labels[0].setText(name)
        for part in (self._legend_labels[0], self._legend_boxes[0][0]):
            part.setVisible(bool(name))

    def _build_ui(self):
        """Build the status bar UI."""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 2, 12, 2)
        layout.setSpacing(10)

        left_region = QWidget()
        left_layout = QHBoxLayout(left_region)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(6)
        self.contents_button = QPushButton("Contents")
        set_tip(self.contents_button, "Contents and bookmarks ({contents})")
        self.contents_button.clicked.connect(lambda: self.contents_clicked.emit())
        self.bookmark_button = QPushButton("☆")
        set_tip(self.bookmark_button, "Bookmark this page ({bookmark})")
        self.bookmark_button.clicked.connect(lambda: self.bookmark_clicked.emit())
        self.text_button = QPushButton("Aa")
        self.text_button.setToolTip("Text size, font, spacing and width")
        self.text_button.setAccessibleName("Text options")
        self.text_button.clicked.connect(lambda: self.text_options_clicked.emit())
        self.complete_checkbox = QCheckBox("Page complete")
        set_tip(self.complete_checkbox, "Marks this page and all before it ({complete-page})")
        self.complete_checkbox.clicked.connect(self.complete_toggled)
        for control in (self.contents_button, self.bookmark_button, self.text_button, self.complete_checkbox):
            left_layout.addWidget(control, alignment=Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(left_region)

        center_region = QWidget()
        center_region.setMinimumWidth(0)
        center_region.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        center_layout = QHBoxLayout(center_region)
        center_layout.setContentsMargins(0, 0, 0, 0)
        center_layout.setSpacing(16)
        center_layout.addStretch()
        self.legend = QWidget()
        legend_layout = QHBoxLayout(self.legend)
        legend_layout.setContentsMargins(0, 0, 0, 0)
        legend_layout.setSpacing(6)
        legend_items = [
            (Theme.HL_SEEN, ""),  # see set_highlight()
            (Theme.HL_SELECTED, "Selected"),
        ]

        for color, label in legend_items:
            color_box = QLabel()
            color_box.setFixedSize(16, 16)
            color_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
            legend_layout.addWidget(color_box, alignment=Qt.AlignmentFlag.AlignVCenter)
            self._legend_boxes.append((color_box, color))

            text_label = QLabel(label)
            legend_layout.addWidget(text_label, alignment=Qt.AlignmentFlag.AlignVCenter)
            self._legend_labels.append(text_label)

        self.legend.setToolTip("Choose which words are highlighted in Settings → Reading")
        center_layout.addWidget(self.legend)
        self.instruction_label = QLabel(
            "Click a word to translate it · Shift+click for a phrase"
        )
        self.instruction_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.instruction_label.setStyleSheet(f"""
            QLabel {{
                color: {Theme.TEXT_MUTED};
                font-family: {Theme.FONT_FAMILY}, {Theme.FONT_FALLBACK};
                font-size: 11px;
                font-weight: {Theme.FONT_WEIGHT_REGULAR};
            }}
        """)
        center_layout.addWidget(self.instruction_label)
        center_layout.addStretch()
        layout.addWidget(center_region, stretch=1)
        self._center_region = center_region

        right_region = QWidget()
        right_layout = QHBoxLayout(right_region)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)

        self.usage_tracking_label = QLabel("○")
        self.usage_tracking_label.setToolTip("Study time: paused (no input for 2 minutes, or Language Immersion Tools is not focused)")
        self.usage_tracking_label.setStyleSheet(self._get_usage_tracking_style(active=False))
        right_layout.addWidget(self.usage_tracking_label, alignment=Qt.AlignmentFlag.AlignVCenter)

        self.translation_mode_label = ClickableStatusLabel("Translation: Offline")
        self.translation_mode_label.set_clickable(False)
        self.translation_mode_label.setToolTip("Choose how to translate in Settings")
        self.translation_mode_label.clicked.connect(self.translation_mode_clicked.emit)
        self.translation_mode_label.setStyleSheet(self._get_clickable_badge_style())
        right_layout.addWidget(self.translation_mode_label, alignment=Qt.AlignmentFlag.AlignVCenter)

        self.anki_status_label = ClickableStatusLabel("Anki: Checking...")
        self.anki_status_label.setStyleSheet(self._get_badge_style())
        
        self.anki_status_label.clicked.connect(self.anki_status_clicked.emit)
        right_layout.addWidget(self.anki_status_label, alignment=Qt.AlignmentFlag.AlignVCenter)

        zoom_container = QWidget()
        zoom_layout = QHBoxLayout(zoom_container)
        zoom_layout.setContentsMargins(0, 0, 0, 0)
        zoom_layout.setSpacing(4)

        self.zoom_label = QLabel("200%")
        self.zoom_label.setStyleSheet(f"""
            QLabel {{
                color: {Theme.TEXT_SOFT};
                font-family: {Theme.FONT_FAMILY}, {Theme.FONT_FALLBACK};
                font-size: 12px;
                font-weight: {Theme.FONT_WEIGHT_MEDIUM};
                padding: 4px 8px;
                border-radius: 4px;
                background-color: transparent;
            }}
            QLabel:hover {{
                background-color: {Theme.SURFACE_ALT};
            }}
        """)
        self.zoom_label.setCursor(Qt.CursorShape.PointingHandCursor)
        self.zoom_label.mousePressEvent = lambda e: self.reset_zoom_clicked.emit()
        self.zoom_label.setToolTip("Click to reset zoom to 200%")
        zoom_layout.addWidget(self.zoom_label)

        zoom_out_btn = QPushButton("-")
        zoom_out_btn.setFixedSize(Theme.TOUCH_TARGET, Theme.TOUCH_TARGET)
        zoom_out_btn.setStyleSheet(self._get_zoom_button_style())
        set_tip(zoom_out_btn, "Zoom out ({zoom-out})")
        zoom_out_btn.clicked.connect(self.zoom_out_clicked.emit)
        zoom_layout.addWidget(zoom_out_btn)

        zoom_in_btn = QPushButton("+")
        zoom_in_btn.setFixedSize(Theme.TOUCH_TARGET, Theme.TOUCH_TARGET)
        zoom_in_btn.setStyleSheet(self._get_zoom_button_style())
        set_tip(zoom_in_btn, "Zoom in ({zoom-in})")
        zoom_in_btn.clicked.connect(self.zoom_in_clicked.emit)
        zoom_layout.addWidget(zoom_in_btn)

        fit_width_btn = QPushButton("⤢")
        fit_width_btn.setFixedSize(Theme.TOUCH_TARGET, Theme.TOUCH_TARGET)
        fit_width_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: transparent;
                color: {Theme.TEXT_SOFT};
                border: none;
                border-radius: 8px;
                font-size: 22px;
            }}
            QPushButton:hover {{
                background-color: {Theme.SURFACE_ALT};
            }}
        """)
        set_tip(fit_width_btn, "Fit to width ({fit-width})")
        fit_width_btn.clicked.connect(self.fit_width_clicked.emit)
        zoom_layout.addWidget(fit_width_btn)
        self.fit_width_button = fit_width_btn
        self.zoom_out_button = zoom_out_btn
        self.zoom_in_button = zoom_in_btn

        right_layout.addWidget(zoom_container, alignment=Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(right_region)

        self.set_anki_status("Checking…")
        self.refresh_theme()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_center()

    def showEvent(self, event):
        super().showEvent(event)
        self._fit_center()

    def _fit_center(self) -> None:
        """Show the hint, then the legend, only where they fit completely."""
        outer = self.layout()
        margins = outer.contentsMargins()
        sides = sum(outer.itemAt(index).widget().sizeHint().width() for index in (0, 2))
        room = self.width() - margins.left() - margins.right() - 2 * outer.spacing() - sides
        legend, hint = self.legend.sizeHint().width(), self.instruction_label.sizeHint().width()
        self.legend.setVisible(room >= legend)
        self.instruction_label.setVisible(room >= legend + hint + self._center_region.layout().spacing())

    def set_page_state(self, *, bookmarked: bool, complete: bool, has_text_options: bool) -> None:
        self.bookmark_button.setText("★" if bookmarked else "☆")
        set_tip(self.bookmark_button, "Remove the bookmark ({bookmark})" if bookmarked else "Bookmark this page ({bookmark})")
        self.complete_checkbox.setChecked(complete)
        self.text_button.setVisible(has_text_options)
        self._fit_center()

    def _get_badge_style(self) -> str:
        return f"""
            QLabel {{
                color: {Theme.TEXT_SOFT};
                font-family: {Theme.FONT_FAMILY}, {Theme.FONT_FALLBACK};
                font-size: 11px;
                font-weight: {Theme.FONT_WEIGHT_MEDIUM};
                padding: 3px 8px;
                border-radius: 4px;
                background-color: {Theme.SURFACE_ALT};
            }}
        """

    def _get_clickable_badge_style(self) -> str:
        return f"""
            QLabel {{
                color: {Theme.TEXT_SOFT};
                font-family: {Theme.FONT_FAMILY}, {Theme.FONT_FALLBACK};
                font-size: 11px;
                font-weight: {Theme.FONT_WEIGHT_MEDIUM};
                padding: 3px 8px;
                border-radius: 4px;
                background-color: {Theme.SURFACE_ALT};
            }}
            QLabel:hover {{
                background-color: {Theme.BORDER};
            }}
        """

    def _get_usage_tracking_style(self, active: bool) -> str:
        """Get style for usage tracking indicator."""
        color = Theme.SUCCESS if active else Theme.TEXT_MUTED  # Green when active, muted when idle
        return f"""
            QLabel {{
                color: {color};
                font-family: {Theme.FONT_FAMILY}, {Theme.FONT_FALLBACK};
                font-size: 14px;
                font-weight: {Theme.FONT_WEIGHT_BOLD};
                padding: 2px 6px;
                border-radius: 4px;
                background-color: transparent;
            }}
        """

    def _get_zoom_button_style(self) -> str:
        return f"""
            QPushButton {{
                background-color: transparent;
                color: {Theme.TEXT_SOFT};
                border: none;
                border-radius: 8px;
                font-size: 24px;
                font-weight: {Theme.FONT_WEIGHT_BOLD};
            }}
            QPushButton:hover {{
                background-color: {Theme.SURFACE_ALT};
            }}
        """

    def refresh_theme(self):
        self.setStyleSheet(f"""
            QWidget {{
                background-color: {Theme.SURFACE_OVERLAY};
                border-top: 1px solid {Theme.BORDER};
            }}
        """)
        for button in (self.contents_button, self.bookmark_button, self.text_button):
            button.setStyleSheet(Theme.get_button_style("ghost"))
        self.complete_checkbox.setStyleSheet(Theme.get_checkbox_style())
        for color_box, color in self._legend_boxes:
            color_box.setStyleSheet(f"""
                QLabel {{
                    background-color: {color};
                    border: 1px solid {Theme.BORDER_STRONG};
                    border-radius: 3px;
                }}
            """)
        for text_label in self._legend_labels:
            text_label.setStyleSheet(f"""
                QLabel {{
                    color: {Theme.TEXT_SOFT};
                    font-family: {Theme.FONT_FAMILY}, {Theme.FONT_FALLBACK};
                    font-size: 12px;
                    font-weight: {Theme.FONT_WEIGHT_MEDIUM};
                }}
            """)
        self.instruction_label.setStyleSheet(f"""
            QLabel {{
                color: {Theme.TEXT_MUTED};
                font-family: {Theme.FONT_FAMILY}, {Theme.FONT_FALLBACK};
                font-size: 11px;
                font-weight: {Theme.FONT_WEIGHT_REGULAR};
            }}
        """)
        self.translation_mode_label.setStyleSheet(self._get_clickable_badge_style())
        self.anki_status_label.setStyleSheet(self._get_badge_style())
        # Usage tracking indicator gets its own style
        is_active = self.usage_tracking_label.text() == "●"
        self.usage_tracking_label.setStyleSheet(self._get_usage_tracking_style(is_active))
        self.zoom_label.setStyleSheet(f"""
            QLabel {{
                color: {Theme.TEXT_SOFT};
                font-family: {Theme.FONT_FAMILY}, {Theme.FONT_FALLBACK};
                font-size: 12px;
                font-weight: {Theme.FONT_WEIGHT_MEDIUM};
                padding: 4px 8px;
                border-radius: 4px;
                background-color: transparent;
            }}
            QLabel:hover {{
                background-color: {Theme.SURFACE_ALT};
            }}
        """)
        self.zoom_out_button.setStyleSheet(self._get_zoom_button_style())
        self.zoom_in_button.setStyleSheet(self._get_zoom_button_style())
        self.fit_width_button.setStyleSheet(f"""
            QPushButton {{
                background-color: transparent;
                color: {Theme.TEXT_SOFT};
                border: none;
                border-radius: 8px;
                font-size: 22px;
            }}
            QPushButton:hover {{
                background-color: {Theme.SURFACE_ALT};
            }}
        """)

    def set_zoom_level(self, zoom_factor: float):
        """Update the zoom percentage display."""
        percentage = int(zoom_factor * 100)
        self.zoom_label.setText(f"{percentage}%")

    def set_translation_mode(self, label: str):
        """Show how text is translated, e.g. "Offline"."""
        self.translation_mode_label.setText(f"Translation: {label}")

    def set_anki_status(self, label: str, detail: str = "", clickable: bool = False):
        """``clickable``: there is something a click can fix."""
        self.anki_status_label.setText(f"Anki: {label}")
        self.anki_status_label.setToolTip(detail)
        self.anki_status_label.set_clickable(clickable)

    def set_usage_tracking_active(self, active: bool):
        """Update usage tracking indicator."""
        if active:
            self.usage_tracking_label.setText("●")
            self.usage_tracking_label.setToolTip("Study time: recording")
        else:
            self.usage_tracking_label.setText("○")
            self.usage_tracking_label.setToolTip("Study time: paused (no input for 2 minutes, or Language Immersion Tools is not focused)")
        self.usage_tracking_label.setStyleSheet(self._get_usage_tracking_style(active))
