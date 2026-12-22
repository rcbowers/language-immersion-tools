"""Find-in-document orchestration for PDF/EPUB mode."""

from __future__ import annotations

from PySide6.QtCore import QObject, QTimer

from immersion_app.core.find_state import FindState
from immersion_app.gui.theme import Theme

SEARCH_DEBOUNCE_MS = 200


class FindController(QObject):
    def __init__(self, window, pdf_service, pdf_controller, find_bar, state: FindState | None = None):
        super().__init__(window)
        self.window = window
        self.pdf_service = pdf_service
        self.pdf_controller = pdf_controller
        self.bar = find_bar
        self.state = state or FindState(self)
        self._request_id = 0
        self._scroll_to_match = False

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(SEARCH_DEBOUNCE_MS)
        self._debounce.timeout.connect(self.search_now)

        find_bar.query_changed.connect(self._on_query_changed)
        find_bar.next_requested.connect(self.next)
        find_bar.previous_requested.connect(self.previous)
        find_bar.close_requested.connect(self.close)
        self.state.changed.connect(self._update_view)
        pdf_service.search_finished.connect(self._on_search_finished)
        pdf_service.document_loaded.connect(self._on_document_changed)
        pdf_service.document_closed.connect(self._on_document_changed)

    def open(self):
        if self.pdf_service.doc is None:
            return
        self.bar.show()
        self.bar.focus_input()
        if self.bar.query().strip() and not self.state.query:
            self.search_now()

    def close(self):
        self._debounce.stop()
        self._request_id += 1
        self.bar.hide()
        self.state.clear()
        self.window.scroll_area.setFocus()

    def _on_document_changed(self, *_args):
        self.close()

    def _on_query_changed(self, _text):
        self._request_id += 1  # stop the search for the old text
        self.state.clear()
        self._debounce.start()

    def search_now(self):
        self._debounce.stop()
        query = self.bar.query().strip()
        self._request_id += 1
        self.state.start(query)
        if not query or self.pdf_service.doc is None:
            return
        request_id = self._request_id
        self.pdf_service.search_async(query, request_id, lambda: request_id != self._request_id)

    def _on_search_finished(self, request_id, matches):
        if request_id != self._request_id:
            return
        self.state.set_matches(matches, self.pdf_controller.current_page_index)
        self._show_current()

    def next(self):
        self._step(1)

    def previous(self):
        self._step(-1)

    def _step(self, delta: int):
        if self._debounce.isActive():  # Enter pressed before the debounce fired
            self.search_now()
            return
        self.state.step(delta)
        self._show_current()

    def _show_current(self):
        match = self.state.current
        if match is None:
            return
        self._scroll_to_match = True
        if match[0] != self.pdf_controller.current_page_index:
            self.pdf_controller.jump_to_page(match[0] + 1)
        self.refresh_highlights()

    def _update_view(self):
        if not self.state.query:
            text = ""
        elif self.state.searching:
            text = "Searching..."
        elif not self.state.matches:
            text = "No matches"
        else:
            text = f"{self.state.index + 1} of {len(self.state.matches)}"
        self.bar.set_count_text(text)
        self.refresh_highlights()

    def refresh_highlights(self):
        """Paint the matches of the page on screen; also called after every page render."""
        label = self.window.pdf_label
        if self.pdf_controller.render_pending:  # the old page is still showing
            label.set_find_rects([], None)
            return
        zoom = self.pdf_controller.zoom_factor
        page = self.pdf_controller.current_page_index
        current = self.state.current
        current_rect = None
        rects = []
        for x0, y0, x1, y1 in self.state.rects_on_page(page):
            rect = self.pdf_controller._zoomed_rect(x0, y0, x1, y1)
            if current == (page, (x0, y0, x1, y1)):
                current_rect = rect
            else:
                rects.append(rect)
        label.set_find_rects(
            rects, current_rect, Theme.to_qcolor(Theme.HL_FIND), Theme.to_qcolor(Theme.HL_FIND_CURRENT)
        )
        if current_rect is not None and self._scroll_to_match:
            self._scroll_to_match = False
            # Deferred: a page jump resets the scroll position after rendering.
            QTimer.singleShot(0, lambda: self._ensure_visible(current_rect))

    def _ensure_visible(self, rect):
        center = rect.center()
        self.window.scroll_area.ensureVisible(center.x(), center.y(), 50, 120)
