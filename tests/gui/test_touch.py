"""Touch input: the gesture recognizer, then reading mode and subtitles driven by touch events."""

from types import SimpleNamespace

import pymupdf
import pytest
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtGui import QTouchEvent

from immersion_app.gui.widgets.subtitle_widget import ClickableSubtitleLabel
from immersion_app.gui.widgets.touch_gestures import DOUBLE_TAP_SECONDS, TouchGestures

from .touch_helpers import Finger


@pytest.fixture
def pad(qtbot):
    """A plain widget that logs gesture signals; ``pad.now`` is the clock."""
    widget = QWidget()
    qtbot.addWidget(widget)
    widget.resize(600, 600)
    widget.show()
    pad = SimpleNamespace(widget=widget, finger=Finger(widget), log=[], now=0.0, flick=False)
    gestures = TouchGestures(widget, stop_motion=lambda: pad.flick, clock=lambda: pad.now)
    for name in ("tapped", "scroll_started", "scroll_moved", "scroll_finished", "selection_started",
                 "selection_moved", "selection_finished", "pinch_moved", "pinch_finished"):
        getattr(gestures, name).connect(lambda *args, name=name: pad.log.append((name, *args)))
    pad.names = lambda: [entry[0] for entry in pad.log]
    return pad


def test_tap_with_a_small_wobble(pad):
    pad.finger.press((100, 100))
    pad.finger.move((104, 103))
    pad.finger.release((104, 103))
    assert pad.names() == ["tapped"]
    assert pad.log[0][1].toPoint() == QPoint(100, 100)


def test_drag_scrolls_and_is_never_a_tap(pad):
    pad.finger.press((100, 300))
    pad.finger.move((100, 250))
    pad.finger.move((100, 200))
    pad.finger.release((100, 200))
    assert pad.names() == ["scroll_started", "scroll_moved", "scroll_moved", "scroll_finished"]


def test_double_tap_and_drag_selects(pad):
    pad.finger.tap((100, 100))
    pad.finger.press((102, 101))
    pad.finger.move((200, 100))
    pad.finger.release((200, 100))
    assert pad.names() == ["tapped", "selection_started", "selection_moved", "selection_finished"]
    assert pad.log[1][1].toPoint() == QPoint(102, 101)


def test_slow_or_distant_second_touch_scrolls(pad):
    pad.finger.tap((100, 100))
    pad.now += DOUBLE_TAP_SECONDS + 0.1
    pad.finger.press((100, 100))
    pad.finger.move((200, 100))
    pad.finger.release((200, 100))
    pad.finger.tap((100, 100))
    pad.finger.press((400, 400))
    pad.finger.move((500, 400))
    pad.finger.release((500, 400))
    assert "selection_started" not in pad.names()


def test_pinch_reports_scale_once_at_the_end(pad):
    pad.finger.press((200, 300), (300, 300))
    pad.finger.move((150, 300), (350, 300))
    pad.finger.release((150, 300), (350, 300))
    assert set(pad.names()) == {"pinch_moved", "pinch_finished"}
    assert pad.names().count("pinch_finished") == 1
    assert pad.log[-1][1] == pytest.approx(2.0)


def test_touch_that_stops_a_flick_is_not_a_tap(pad):
    pad.flick = True
    pad.finger.tap((100, 100))
    assert pad.log == []


def test_cancelled_touch_is_not_a_tap(pad):
    pad.finger.press((100, 100))
    QApplication.sendEvent(pad.widget, QTouchEvent(QEvent.Type.TouchCancel))
    assert pad.log == []


# ---- reading mode ---------------------------------------------------------


@pytest.fixture
def window(qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    from immersion_app.gui.main_window import UnifiedSentenceMinerWindow

    path = tmp_path / "book.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    for line in range(20):
        page.insert_text((72, 72 + line * 30), f"uno{line} dos{line} tres{line} cuatro{line}")
    doc.save(path)
    doc.close()

    win = UnifiedSentenceMinerWindow()
    qtbot.addWidget(win)
    win.mining_controller.prefetch_translations = lambda words: None
    win.requested = []
    win.mining_controller.request_translation = win.requested.append
    win.resize(1600, 800)
    win.show()
    win.pdf_controller.load_pdf(str(path))
    _settle(qtbot, win)
    return win


def _settle(qtbot, win):
    qtbot.waitUntil(lambda: bool(win.pdf_controller.page_words) and not win.pdf_controller.render_pending)
    qtbot.wait(100)


def _spot(win, text):
    word = next(w for w in win.pdf_controller.page_word_order if w[4] == text)
    zoom = win.pdf_controller.zoom_factor
    return int((word[0] + word[2]) / 2 * zoom), int((word[1] + word[3]) / 2 * zoom)


def test_tapping_a_word_translates_it_and_blank_space_clears(window):
    finger = Finger(window.pdf_label)
    x, y = _spot(window, "dos0")
    finger.tap((x, y))
    assert window.selection.word == "dos0"
    assert window.requested == ["dos0"]
    finger.tap((x, y - 90))
    assert window.selection.word == ""


def test_finger_drag_scrolls_without_selecting(window, qtbot):
    window.pdf_controller.set_zoom(2.0)  # at "fit width" a wide window pushes the word out of view
    _settle(qtbot, window)
    finger = Finger(window.pdf_label)
    bar = window.scroll_area.verticalScrollBar()
    assert bar.maximum() > 100 and bar.value() == 0
    start = window.pdf_label.mapToGlobal(QPoint(*_spot(window, "dos5")))
    finger.press(window.pdf_label.mapFromGlobal(start).toTuple())
    for step in range(1, 9):
        finger.move(window.pdf_label.mapFromGlobal(start - QPoint(0, 20 * step)).toTuple())
        qtbot.wait(20)
    assert bar.value() >= 100
    finger.release(window.pdf_label.mapFromGlobal(start - QPoint(0, 160)).toTuple())
    assert window.selection.word == "" and window.requested == []


def test_drag_on_the_blank_margin_scrolls_too(window, qtbot):
    finger = Finger(window.scroll_area.viewport())
    finger.press((5, 400))
    for y in range(380, 240, -20):
        finger.move((5, y))
        qtbot.wait(20)
    finger.release((5, 260))
    assert window.scroll_area.verticalScrollBar().value() >= 80


def test_double_tap_and_drag_translates_the_phrase_on_release(window):
    finger = Finger(window.pdf_label)
    finger.tap(_spot(window, "dos1"))
    window.requested.clear()
    finger.press(_spot(window, "dos1"))
    finger.move(_spot(window, "tres1"))
    finger.move(_spot(window, "cuatro1"))
    assert window.selection.word == "dos1 tres1 cuatro1"
    assert window.requested == []
    finger.release(_spot(window, "cuatro1"))
    assert window.requested == ["dos1 tres1 cuatro1"]


def test_pinch_zooms_within_limits(window, qtbot):
    controller = window.pdf_controller
    controller.set_zoom(1.0)
    _settle(qtbot, window)
    finger = Finger(window.pdf_label)
    finger.press((200, 200), (300, 200))
    finger.move((175, 200), (325, 200))
    assert controller.zoom_factor == 1.0  # rendered on release only
    assert window.pdf_status_bar.zoom_label.text() == "150%"
    finger.release((175, 200), (325, 200))
    _settle(qtbot, window)
    assert controller.zoom_factor == pytest.approx(1.5)
    controller.set_zoom(99)
    assert controller.zoom_factor == 4.0


# ---- subtitles --------------------------------------------------------------


def test_subtitle_tap_and_double_tap_drag(qtbot):
    label = ClickableSubtitleLabel()
    qtbot.addWidget(label)
    label.resize(600, 80)
    text = "uno dos tres"
    words = [SimpleNamespace(word=w, start=text.index(w), end=text.index(w) + len(w)) for w in text.split()]
    label.show()
    label.set_subtitle(SimpleNamespace(text=text, words=words))
    clicks = []
    label.clicked.connect(lambda word, index, modifiers: clicks.append((word, bool(modifiers & Qt.KeyboardModifier.ShiftModifier))))
    spots = [label._word_rects[i][0].center().toPoint().toTuple() for i in range(3)]
    finger = Finger(label)

    finger.tap(spots[0])
    assert clicks == [("uno", False)]
    finger.press(spots[0])
    finger.move(spots[2])
    assert label._highlighted_indices == {0, 1, 2}
    finger.release(spots[2])
    assert clicks[1:] == [("uno", False), ("tres", True)]
