"""The bar below a book: contents, bookmarks, text options and completed pages."""

from __future__ import annotations

from PySide6.QtCore import QObject

from immersion_app.core.mode import WorkspaceMode
from immersion_app.core.reading_layout import ReadingLayout, current_layout
from immersion_app.core.user_data import save_user_data
from immersion_app.gui.widgets.contents_popup import ContentsPopup
from immersion_app.gui.widgets.text_options import TextOptionsPopup


class ReadingController(QObject):
    def __init__(self, window, pdf_controller, bookmarks, completion_tracker):
        super().__init__(window)
        self.window = window
        self.pdf_controller = pdf_controller
        self.pdf_service = pdf_controller.pdf_service
        self.bookmarks = bookmarks
        self.completion = completion_tracker
        self.bar = window.pdf_status_bar
        self.contents = ContentsPopup(window)
        self.text_options = TextOptionsPopup(window)
        self.bar.contents_clicked.connect(self.show_contents)
        self.bar.bookmark_clicked.connect(self.toggle_bookmark)
        self.bar.text_options_clicked.connect(self.show_text_options)
        self.bar.complete_toggled.connect(self.set_complete)
        self.contents.page_requested.connect(lambda page: self.pdf_controller.jump_to_page(page + 1))
        self.contents.remove_bookmark_requested.connect(self._remove_bookmark)
        self.text_options.options.changed.connect(self.set_layout)
        self.bookmarks.changed.connect(self.refresh)

    @property
    def _path(self) -> str:
        return self.pdf_controller.current_pdf_path

    @property
    def _page(self) -> int:
        return self.pdf_controller.current_page_index

    def refresh(self) -> None:
        """Show the state of the current page."""
        if self._path:
            self.bar.set_page_state(
                bookmarked=self.bookmarks.has(self._path, self._page),
                complete=self.completion.is_page_complete(self._path, self._page),
                has_text_options=self.pdf_service.is_reflowable,
            )

    def refresh_theme(self) -> None:
        self.contents.refresh_theme()
        self.text_options.refresh_theme()

    def show_contents(self) -> None:
        self.contents.set_contents(self.pdf_service.get_toc(), self._page)
        self.contents.set_bookmarks(self.bookmarks.entries(self._path))
        self.contents.show_above(self.bar.contents_button)

    def toggle_bookmark(self) -> None:
        if self.bookmarks.has(self._path, self._page):
            self.bookmarks.remove(self._path, self._page)
        else:
            self.bookmarks.add(self._path, self._page, self.pdf_service.first_words(self._page),
                               self.pdf_service.place_of(self._page))
            self.window._set_status(f"Page {self._page + 1} is bookmarked. Contents lists your bookmarks.")

    def _remove_bookmark(self, page: int) -> None:
        self.bookmarks.remove(self._path, page)
        self.contents.set_bookmarks(self.bookmarks.entries(self._path))

    # ---- completed pages ---------------------------------------------------
    def toggle_complete(self) -> None:
        self.set_complete(not self.completion.is_page_complete(self._path, self._page))

    def set_complete(self, complete: bool) -> None:
        if complete:
            self.completion.mark_complete_up_to(self._path, self._page)
            self.window._set_status(f"Pages 1 to {self._page + 1} are marked complete.")
        else:
            self.completion.unmark_page_complete(self._path, self._page)
        self.refresh()

    # ---- text of EPUBs -----------------------------------------------------
    def show_text_options(self) -> None:
        self.text_options.options.set_layout_choice(current_layout())
        self.text_options.show_above(self.bar.text_button)

    def set_layout(self, layout: ReadingLayout) -> None:
        if layout == current_layout():
            return
        self.window.user_data["preferences"].update(layout.to_preferences())
        self.pdf_controller.change_layout(layout)
        save_user_data(self.window.user_data)
        if self.pdf_service.is_reflowable and self.window.mode_manager.current_mode == WorkspaceMode.PDF:
            self.window._set_status("Your place, bookmarks and completed pages stay the same.")
