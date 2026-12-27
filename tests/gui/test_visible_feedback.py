"""Failed translations, card editing and messages in the real window."""

from __future__ import annotations

from types import SimpleNamespace

import pymupdf
import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtMultimedia import QMediaPlayer

from immersion_app.core.mode import WorkspaceMode
from immersion_app.gui.controllers.video_controller import VideoController
from immersion_app.gui.widgets.card_edit_dialog import CardEditDialog
from immersion_app.gui.widgets.status_message import StatusMessage
from immersion_app.gui.widgets.translation_popover import TranslationPopover


class _Translator:
    """Stands in for the automatic backend."""

    error = "Offline translation failed (no model); online fallback failed ([Errno -2] Name or service not known)"

    def translate(self, text, *_codes):
        if self.error:
            raise RuntimeError(self.error)
        return "world"

    def translate_batch(self, texts, *_codes):
        raise RuntimeError("not used")

    def alternatives(self, *_args):
        return []


@pytest.fixture
def window(qtbot, tmp_path):
    from immersion_app.gui.main_window import UnifiedSentenceMinerWindow

    path = tmp_path / "book.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "hola mundo")
    doc.save(path)
    doc.close()
    win = UnifiedSentenceMinerWindow()
    qtbot.addWidget(win)
    win.mining_controller.prefetch_translations = lambda words: None
    win.translator = _Translator()
    win.translation_service._get_translation_backend = lambda: win.translator
    win.submitted = []

    def submit(card, *, origin, queue_only=False):
        win.submitted.append(card)
        return True

    win.anki_service.submit_card_async = submit
    win.resize(1600, 900)
    win.show()
    win.pdf_controller.load_pdf(str(path))
    qtbot.waitUntil(lambda: bool(win.pdf_controller.page_words) and not win.pdf_controller.render_pending)
    qtbot.wait(100)
    return win


def _click(window, index):
    x0, y0, x1, y1 = window.pdf_controller.page_word_order[index][:4]
    zoom = window.pdf_controller.zoom_factor
    window.pdf_controller.click_at(QPoint(int((x0 + x1) / 2 * zoom), int((y0 + y1) / 2 * zoom)),
                                   Qt.KeyboardModifier.NoModifier)


def test_failed_translation_keeps_the_popover_and_retry_works(window, qtbot):
    popover = window.translation_popover
    _click(window, 1)
    qtbot.waitUntil(lambda: popover.retry_button.isVisible())
    assert "Check your internet" in popover.translation_label.text()
    assert not popover.add_button.isVisible()

    window.translator.error = None
    qtbot.mouseClick(popover.retry_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: popover.translation_label.text() == "world")
    assert popover.add_button.isVisible() and popover.add_button.isEnabled()
    assert not popover.retry_button.isVisible()


def test_edit_changes_the_card_that_is_added(window, qtbot):
    window.translator.error = None
    _click(window, 1)
    qtbot.waitUntil(lambda: window.selection.translation == "world")
    qtbot.mouseClick(window.translation_popover.edit_button, Qt.MouseButton.LeftButton)
    dialog = window.mining_controller.edit_dialog
    assert dialog.translation_edit.toPlainText() == "world"
    assert not window.translation_popover.isVisible()
    window._edit_card()  # a second request changes nothing
    assert window.mining_controller.edit_dialog is dialog

    dialog.translation_edit.setPlainText("the world")
    dialog.sentence_edit.setPlainText("Hola, mundo.")
    dialog.save_button.click()
    card = window.submitted[-1]
    assert (card.word, card.sentence, card.translation) == ("mundo", "Hola, mundo.", "the world")
    assert card.location == "Page 1"
    assert window.mining_controller.edit_dialog is None


def test_cancelling_an_edit_adds_nothing_and_brings_the_translation_back(window, qtbot):
    window.translator.error = None
    _click(window, 1)
    qtbot.waitUntil(lambda: window.selection.translation == "world")
    window.shortcuts.actions["edit-card"].trigger()
    window.mining_controller.edit_dialog.reject()
    assert window.submitted == []
    assert window.translation_popover.isVisible()


def test_a_failed_translation_can_be_typed_in(window, qtbot):
    _click(window, 1)
    qtbot.waitUntil(lambda: window.translation_popover.retry_button.isVisible())
    window._edit_card()
    dialog = window.mining_controller.edit_dialog
    assert dialog.translation_edit.toPlainText() == "" and not dialog.save_button.isEnabled()
    dialog.translation_edit.setPlainText("world")
    dialog.save_button.click()
    assert window.submitted[-1].translation == "world"


def test_status_messages_are_visible_in_each_mode(window):
    message = window.feedback_controller.message
    for mode in (WorkspaceMode.WELCOME, WorkspaceMode.PDF, WorkspaceMode.LOOKUP, WorkspaceMode.VIDEO):
        window.mode_manager.set_mode(mode, force=True)
        window._set_status(f"Now in {mode.name}")
        assert message.isVisible() and message.label.text() == f"Now in {mode.name}"
        area = QRect(window.mapToGlobal(QPoint(0, 0)), window.size())
        assert area.contains(message.geometry())
    window.status_state.clear()
    assert not message.isVisible()


def test_nothing_floats_over_the_desktop_while_the_window_is_hidden(window):
    window.hide()
    window._set_status("Hidden")
    window._show_card_feedback("Added to Anki", {"word": "a", "translation": "b"}, "added")
    assert not window.feedback_controller.message.isVisible()
    assert not window.feedback_controller.toast.isVisible()


def test_card_message_replaces_the_progress_message(window):
    window._set_status("Adding to Anki…")
    window._show_card_feedback("Added to Anki", {"word": "mundo", "translation": "world"}, "added")
    toast = window.feedback_controller.toast
    assert toast.isVisible() and toast.body_label.text().startswith("mundo → world\nDeck: ")
    assert not window.feedback_controller.message.isVisible()


def test_long_status_message_wraps_inside_the_window(qtbot):
    message = StatusMessage()
    qtbot.addWidget(message)
    area = QRect(100, 100, 500, 400)
    message.show_message("word " * 60, "error", area, 20)
    assert area.contains(message.geometry())
    assert message.height() > 60


def test_popover_cannot_add_while_translating(qtbot):
    popover = TranslationPopover()
    qtbot.addWidget(popover)
    popover.set_content(word="hola", meaning="Translating…", pending=True)
    assert not popover.add_button.isEnabled() and not popover.edit_button.isEnabled()
    popover.set_content(word="hola", meaning="hello")
    assert popover.add_button.isEnabled() and popover.edit_button.isEnabled()


def test_edit_dialog_needs_both_texts(qtbot):
    dialog = CardEditDialog(word="hola", sentence="Hola.", translation="hello")
    qtbot.addWidget(dialog)
    saved = []
    dialog.save_requested.connect(lambda *args: saved.append(args))
    dialog.translation_edit.setPlainText("  ")
    assert not dialog.save_button.isEnabled()
    dialog.translation_edit.setPlainText(" hi ")
    dialog.save_button.click()
    assert saved == [("Hola.", "hi")]


@pytest.mark.parametrize("was_playing", [True, False])
def test_video_pauses_while_a_card_is_edited(qapp, was_playing):
    states = QMediaPlayer.PlaybackState
    player = SimpleNamespace(state=states.PlayingState if was_playing else states.PausedState)
    player.playbackState = lambda: player.state
    player.pause = lambda: setattr(player, "state", states.PausedState)
    player.play = lambda: setattr(player, "state", states.PlayingState)
    window = SimpleNamespace(media_player=player, mode_manager=SimpleNamespace(current_mode=WorkspaceMode.VIDEO),
                             translation_popover=SimpleNamespace(isVisible=lambda: False))
    controller = VideoController(window, None, None)
    controller.pause_for_editing()
    assert player.state == states.PausedState
    controller.resume_after_editing()
    assert (player.state == states.PlayingState) is was_playing
    assert controller._resume_after_edit is False
