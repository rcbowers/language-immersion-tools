"""Screen Miner controller flows and widgets, with fake OCR, translator and Anki."""

import pytest
from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QMouseEvent, QPixmap
from PySide6.QtWidgets import QApplication

from immersion_app.core.anki_service import AnkiService
from immersion_app.core.screen_miner_settings import ScreenMinerSettings
from immersion_app.core.screen_miner_state import ScreenMinerState
from immersion_app.gui.controllers.screen_miner_controller import ScreenMinerController, pixmap_to_png
from immersion_app.gui.widgets.screen_miner_window import ScreenMinerWindow
from immersion_app.gui.widgets.snip_overlay import SnipOverlay

LINE = "El niño corrió\na casa"


class HeldPool:
    """Holds tasks so a test decides when (and in what order) they finish."""

    def __init__(self):
        self.tasks = []

    def start(self, task):
        self.tasks.append(task)

    def run_next(self):
        self.tasks.pop(0).run()

    def drain(self):
        while self.tasks:
            self.run_next()


class FakeAnki(AnkiService):
    card_added = Signal(object)
    card_add_failed = Signal(object, str, bool)

    def __init__(self):
        super().__init__()
        self.added, self.queued = [], []
        self._is_connected = True

    def _start_add_task(self, task):
        self.added.append(task.payload)

    def report_queued(self, payload, reason):
        self.queued.append(payload["queue_payload"])
        self._on_card_queued(payload, reason)


class FakeOcr:
    text = LINE

    def recognize(self, _png, _language):
        return self.text


class FakeTranslator:
    def translate(self, text):
        return f"EN({text})"

    def translator(self):
        return self.translate

    def word_translator(self, blocks):
        self.word_blocks = blocks
        return self.translate

    def block_translator(self, blocks):
        return lambda: self.translate_blocks(blocks, "")

    def translate_blocks(self, blocks, _language):
        return "\n".join(" ".join(self.translate(part) for part in block) for block in blocks)


@pytest.fixture
def app_parts(qtbot):
    state = ScreenMinerState()
    window = ScreenMinerWindow(state)
    qtbot.addWidget(window)
    anki, pool, ocr = FakeAnki(), HeldPool(), FakeOcr()
    controller = ScreenMinerController(
        window, state, ocr=ocr, translator=FakeTranslator(), anki_service=anki,
        preferences=lambda: {"learning_language": "es"}, thread_pool=pool,
    )
    window.show()
    return window, state, controller, anki, pool, ocr


def test_original_line_shows_before_the_translation(app_parts):
    window, state, controller, _anki, pool, _ocr = app_parts
    controller.read_image(b"png")
    pool.run_next()
    assert state.line == LINE and state.translating
    assert window.translation_label.text() == "Translating…"
    pool.run_next()
    assert window.translation_label.text() == "EN(El niño corrió a casa)"


def test_selected_word_gets_a_gloss_and_a_highlighted_card(app_parts):
    window, state, controller, anki, pool, _ocr = app_parts
    controller.read_image(b"png")
    pool.drain()
    window.token_clicked.emit(2, False)
    pool.drain()
    assert state.gloss == "EN(corrió)"
    window.add_requested.emit()
    card = anki.added[0]
    assert (card["sentence"], card["word"], card["translation"]) == ("El niño corrió a casa", "corrió", "EN(corrió)")
    assert card["word_span"] == [8, 14] and card["tags"] == ["source:screen"]
    anki.card_added.emit({**card, "note_id": 1})
    assert state.status == "Added to Anki: corrió"


def test_add_waits_for_the_translation(app_parts):
    window, _state, controller, anki, pool, _ocr = app_parts
    controller.read_image(b"png")
    pool.run_next()  # OCR only
    window.add_requested.emit()
    assert anki.added == []
    pool.run_next()
    assert anki.added[0]["word"] == "" and anki.added[0]["translation"] == "EN(El niño corrió a casa)"


def test_anki_down_queues_and_rejection_does_not(app_parts):
    window, state, controller, anki, pool, _ocr = app_parts
    controller.read_image(b"png")
    pool.drain()
    window.add_requested.emit()
    anki.card_add_failed.emit(anki.added[0], "duplicate", False)
    assert anki.queued == [] and "already has this card" in state.status
    window.add_requested.emit()
    anki.report_queued(anki.added[1], "no connection")
    assert anki.queued[0]["translation"] == "EN(El niño corrió a casa)"


def test_results_for_an_older_capture_are_ignored(app_parts):
    _window, state, controller, _anki, pool, ocr = app_parts
    controller.read_image(b"one")
    pool.run_next()
    stale = pool.tasks.pop(0)
    ocr.text = "Otra cosa"
    controller.read_image(b"two")
    pool.run_next()
    stale.run()
    assert state.line == "Otra cosa" and state.translation == ""


def test_empty_ocr_result_is_reported(app_parts):
    _window, state, controller, _anki, pool, ocr = app_parts
    ocr.text = "  "
    controller.read_image(b"png")
    pool.drain()
    assert state.line == "" and "No text found" in state.status


def test_editing_fixes_the_line_and_retranslates(app_parts, qtbot):
    window, state, controller, _anki, pool, _ocr = app_parts
    controller.read_image(b"png")
    pool.drain()
    qtbot.keyClick(window, Qt.Key.Key_E)
    window.edit_requested.emit()
    assert state.editing and window.editor.toPlainText() == LINE
    window.editor.setPlainText("El nino")
    qtbot.keyClick(window.editor, Qt.Key.Key_Return)
    assert not state.editing and state.line == "El nino"
    pool.drain()
    assert state.translation == "EN(El nino)"


def test_pasted_text_becomes_the_line(app_parts, qtbot):
    window, state, _controller, _anki, pool, _ocr = app_parts
    QGuiApplication.clipboard().setText("  Hola mundo \n\n adiós \n")
    window.paste_requested.emit()
    assert state.line == "Hola mundo adiós" and state.translating
    pool.drain()
    assert state.translation == "EN(Hola mundo adiós)"
    QGuiApplication.clipboard().setText("   ")
    window.paste_requested.emit()
    assert state.line == "Hola mundo adiós" and "clipboard" in state.status


def test_typed_text_becomes_the_line(app_parts, qtbot):
    window, state, _controller, _anki, pool, _ocr = app_parts
    qtbot.keyClick(window, Qt.Key.Key_T)
    window.type_requested.emit()
    assert state.typing and window.editor.toPlainText() == ""
    assert window.placeholder.isHidden()
    window.editor.setPlainText("Hola mundo")
    qtbot.keyClick(window.editor, Qt.Key.Key_Return)
    assert not state.editing and state.line == "Hola mundo"
    pool.drain()
    assert state.translation == "EN(Hola mundo)"


def test_cancelled_typing_keeps_the_previous_line(app_parts):
    window, state, controller, _anki, pool, _ocr = app_parts
    controller.read_image(b"png")
    pool.drain()
    window.type_requested.emit()
    assert window.editor.toPlainText() == "" and window.translation_label.isHidden()
    window._on_escape()
    assert not state.editing and state.line == LINE
    assert not window.translation_label.isHidden()


def test_typing_is_not_overwritten_by_a_pending_capture(app_parts):
    window, state, controller, _anki, pool, _ocr = app_parts
    controller.read_image(b"png")
    window.type_requested.emit()
    pool.drain()
    assert state.typing and state.line == ""


def test_clear_empties_the_window_and_ignores_late_results(app_parts):
    window, state, controller, _anki, pool, _ocr = app_parts
    controller.read_image(b"png")
    pool.run_next()  # line shown, translation still running
    window.line_clear_requested.emit()
    pool.drain()
    assert (state.line, state.translation, state.status) == ("", "", "")
    assert not window.placeholder.isHidden() and window.ruby_line.isHidden()


def test_escape_clears_the_selection_then_the_line(app_parts, qtbot):
    window, state, controller, _anki, pool, _ocr = app_parts
    controller.read_image(b"png")
    pool.drain()
    window.token_clicked.emit(1, False)
    window._on_escape()
    assert state.selection is None and state.line == LINE
    window._on_escape()
    assert state.line == ""


def test_clicking_a_painted_word_emits_its_index(app_parts, qtbot):
    window, state, controller, _anki, pool, _ocr = app_parts
    controller.read_image(b"png")
    pool.drain()
    ruby = window.ruby_line
    rect = ruby.token_rect(1)
    with qtbot.waitSignal(window.token_clicked) as signal:
        qtbot.mouseClick(ruby, Qt.MouseButton.LeftButton, pos=rect.center().toPoint())
    assert signal.args == [1, False]
    assert state.selection == (1, 1)
    # The line break in the subtitle is kept on screen.
    assert ruby.token_rect(3).top() > ruby.token_rect(0).top()


def test_lasso_crop_accounts_for_display_scaling(qtbot):
    screenshot = QPixmap(800, 600)
    screenshot.fill(QColor("black"))
    overlay = SnipOverlay(screenshot)
    qtbot.addWidget(overlay)
    overlay.resize(400, 300)  # a 2x display
    overlay.show()
    with qtbot.waitSignal(overlay.selected) as signal:
        qtbot.mousePress(overlay, Qt.MouseButton.LeftButton, pos=QPoint(10, 20))
        qtbot.mouseMove(overlay, QPoint(110, 70))
        qtbot.mouseRelease(overlay, Qt.MouseButton.LeftButton, pos=QPoint(110, 70))
    cropped = signal.args[0]
    assert (cropped.width(), cropped.height()) == (202, 102)
    assert overlay.crop(QRect(0, 0, 1, 1)).width() == 2
    assert pixmap_to_png(cropped).startswith(b"\x89PNG")


def test_settings_save_only_shared_keys_and_the_hotkey(qtbot, monkeypatch):
    from immersion_app.gui.controllers import screen_miner_settings_controller as module

    saved = []
    monkeypatch.setattr(ScreenMinerSettings, "save", lambda self: None)
    state = ScreenMinerState()
    window = ScreenMinerWindow(state)
    qtbot.addWidget(window)
    user_data = {"preferences": {"learning_language": "es"}}
    settings = ScreenMinerSettings()
    from types import SimpleNamespace
    controller = module.ScreenMinerSettingsController(window, user_data, FakeAnki(), settings, shared_controller=SimpleNamespace(apply=saved.append))
    with qtbot.waitSignal(controller.settings_applied):
        controller.apply({"anki": {}, "learning_language": "ja", "translation_mode": "offline", "hotkey": "Alt+L"})
    assert saved[0]["learning_language"] == "ja"
    assert settings.hotkey == "Alt+L"
    controller.apply({"anki": {}, "hotkey": "L"})
    assert settings.hotkey == "Alt+L" and state.status_kind == "error"


def test_invisible_scheme_shows_only_the_lines_until_hovered(app_parts, qtbot):
    window, state = app_parts[0], app_parts[1]
    window.show()
    state.set_line("Hola", (), "es")
    state.set_translation("Hello")
    state.set_status("Added", "ok")
    lines = (window.ruby_line, window.translation_label)
    chrome = (window.lasso_button, window.mode_button, window.top_separator, window.status_label)
    positions = [w.pos() for w in lines]

    window.set_invisible(True)
    window._set_hovered(False)  # the test pointer may start over the window
    assert window.isVisible() and window.concealed
    assert window.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert all(w.isVisible() for w in lines)
    assert not any(w.isVisible() for w in chrome)
    assert [w.pos() for w in lines] == positions  # hidden controls keep their space

    window._set_hovered(True)
    assert not window.concealed
    assert all(w.isVisible() for w in lines + chrome)

    window._set_hovered(False)
    state.set_editing(True)  # never hide the box being typed in
    assert window.editor.isVisible() and window.lasso_button.isVisible()

    state.set_editing(False)
    window.set_invisible(False)
    assert not window.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert all(w.isVisible() for w in lines + chrome)


def test_invisible_setting_is_saved(tmp_path):
    path = tmp_path / "screen_miner.json"
    ScreenMinerSettings(invisible=True).save(path)
    assert ScreenMinerSettings.load(path).invisible is True


def test_background_is_painted_except_when_concealed(app_parts):
    window = app_parts[0]
    window.show()

    def corner_alpha():
        return window.grab().toImage().pixelColor(8, 8).alpha()

    assert corner_alpha() == 255
    window.set_invisible(True)
    window._set_hovered(False)
    assert corner_alpha() == 0
    window._set_hovered(True)
    assert corner_alpha() == 255


def test_invisible_scheme_says_it_is_waiting_when_there_is_no_line(app_parts):
    window = app_parts[0]
    window.show()
    window.set_invisible(True)
    window._set_hovered(False)
    assert window.placeholder.isVisible()
    assert window.placeholder.text() == "Waiting for text to translate"

    window._set_hovered(True)
    assert "Press Capture" in window.placeholder.text()


def test_switching_color_scheme_recreates_the_native_window_and_stays_on_top(qtbot):
    window = ScreenMinerWindow(ScreenMinerState())
    qtbot.addWidget(window)
    window.show()
    destroyed = []
    window.windowHandle().destroyed.connect(lambda *_: destroyed.append(True))

    window.set_invisible(True)

    assert destroyed
    assert window.isVisible()
    assert window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint


def test_concealing_resizes_the_native_window_to_what_qt_paints(qtbot, monkeypatch):
    window = ScreenMinerWindow(ScreenMinerState())
    qtbot.addWidget(window)
    window.set_invisible(True)
    window.show()
    window._set_hovered(True)
    size, resizes = window.size(), []
    original = window.resize
    monkeypatch.setattr(window, "resize", lambda *args: (resizes.append(args), original(*args)))

    window._set_hovered(False)

    assert len(resizes) >= 2  # away and back, so Qt reconfigures the native window
    assert window.size() == size


def test_invisible_window_is_resized_by_dragging_its_edges(app_parts, qtbot):
    window = app_parts[0]
    window.show()
    assert not any(handle.isVisible() for handle in window.resize_edges.handles)  # the title bar's border does it
    window.set_invisible(True)
    window.setGeometry(100, 100, window.minimumWidth() + 100, 400)
    window._set_hovered(True)
    handles = {handle.edges: handle for handle in window.resize_edges.handles}
    assert all(handle.isVisible() for handle in handles.values())

    def drag(handle, x, y, leave=False):
        def send(kind, point, button, buttons):
            QApplication.sendEvent(handle, QMouseEvent(
                kind, QPointF(handle.mapFromGlobal(point)), QPointF(point), button, buttons,
                Qt.KeyboardModifier.NoModifier))
        left, none = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton
        start = handle.mapToGlobal(handle.rect().center())
        send(QEvent.Type.MouseButtonPress, start, left, left)
        if leave:
            QApplication.sendEvent(window, QEvent(QEvent.Type.Leave))
            assert not window.concealed
        send(QEvent.Type.MouseMove, start + QPoint(x, y), none, left)
        send(QEvent.Type.MouseButtonRelease, start + QPoint(x, y), left, none)

    before = window.geometry()
    drag(handles[Qt.Edge.RightEdge | Qt.Edge.BottomEdge], 60, 40, leave=True)
    assert window.geometry() == before.adjusted(0, 0, 60, 40)

    before = window.geometry()
    drag(handles[Qt.Edge.LeftEdge], 5000, 0)
    assert window.width() == window.minimumWidth()
    assert window.geometry().right() == before.right()  # the other side stays put

    window.set_invisible(False)
    assert not any(handle.isVisible() for handle in handles.values())


def test_pasted_lines_are_joined(app_parts):
    window, state = app_parts[0], app_parts[1]
    QApplication.clipboard().setText("No creo que a nadie\nle importe eso.")
    window.paste_requested.emit()
    assert state.line == "No creo que a nadie le importe eso."
