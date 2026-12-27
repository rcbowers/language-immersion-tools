"""Hotkeys on Windows, and what is said where the screen can't be captured."""

from __future__ import annotations

import sys

import pytest

from immersion_app.core.capture_support import capture_problem
from immersion_app.core.screen_miner_settings import _NAMED_KEYS, parse_hotkey
from immersion_app.core.screen_miner_state import ScreenMinerState
from immersion_app.gui.controllers import global_hotkey
from immersion_app.gui.controllers.global_hotkey import GlobalHotkey, windows_key
from immersion_app.gui.widgets.immersion_launcher import ImmersionLauncher
from immersion_app.gui.widgets.screen_miner_window import ScreenMinerWindow


@pytest.mark.parametrize("hotkey, expected", [
    ("Ctrl+Shift+Space", (0x4006, 0x20)), ("Ctrl+Alt+V", (0x4003, 0x56)), ("F9", (0x4000, 0x78)), ("Super+7", (0x4008, 0x37)),
])
def test_windows_key_codes(hotkey, expected):
    assert windows_key(*parse_hotkey(hotkey)) == expected


def test_every_named_key_has_a_windows_code():
    assert set(_NAMED_KEYS.values()) == set(global_hotkey._VIRTUAL_KEYS)


def test_starting_again_releases_the_old_key_and_problems_are_reported(monkeypatch, qtbot):
    log = []

    class Grab:
        def __init__(self, _modifiers, key, on_press):
            if key == "x":
                raise RuntimeError("another program already uses it")
            self.key, self.press = key, on_press
            log.append(f"+{key}")

        def release(self):
            log.append(f"-{self.key}")

    monkeypatch.setattr(global_hotkey, "WindowsGrab", Grab)
    monkeypatch.setattr(global_hotkey, "X11Grab", Grab)
    hotkey = GlobalHotkey()
    assert hotkey.start("Ctrl+A") == "" and hotkey.start("Ctrl+B") == ""
    with qtbot.waitSignal(hotkey.triggered):
        hotkey._grab.press()
    assert "already uses it" in hotkey.start("Ctrl+X")
    hotkey.stop()
    assert log == ["+a", "+b", "-a", "-b"] or log == ["+a", "-a", "+b", "-b"]


@pytest.mark.skipif(sys.platform != "win32", reason="uses the real Windows hotkeys")
def test_a_real_windows_hotkey(qtbot):
    import ctypes

    first, second = GlobalHotkey(), GlobalHotkey()
    assert first.start("Ctrl+Alt+Shift+F11") == ""
    try:
        assert "already uses it" in second.start("Ctrl+Alt+Shift+F11")
        with qtbot.waitSignal(first.triggered, timeout=3000):
            thread = ctypes.windll.kernel32.GetCurrentThreadId()
            ctypes.windll.user32.PostThreadMessageW(thread, global_hotkey.WM_HOTKEY, first._grab._id, 0)
    finally:
        first.stop()
    assert second.start("Ctrl+Alt+Shift+F11") == ""
    second.stop()


@pytest.mark.parametrize("platform, environ, works", [
    ("win32", {}, True), ("linux", {"XDG_SESSION_TYPE": "x11", "WAYLAND_DISPLAY": "wayland-0"}, True), ("linux", {}, True),
    ("linux", {"XDG_SESSION_TYPE": "wayland"}, False), ("linux", {"WAYLAND_DISPLAY": "wayland-0"}, False), ("darwin", {}, False),
])
def test_where_capture_works(platform, environ, works):
    assert (capture_problem(platform, environ) == "") is works


def test_the_launcher_and_screen_miner_say_what_does_not_work(qtbot):
    launcher, window = ImmersionLauncher(), ScreenMinerWindow(ScreenMinerState())
    qtbot.addWidget(launcher)
    qtbot.addWidget(window)
    launcher.set_capture_problem("")
    assert "Copy or type" not in launcher.screen_button.description_label.text()
    launcher.set_capture_problem("It doesn't work on Wayland.")
    assert "Wayland" in launcher.screen_button.description_label.text()
    window.set_capture_problem("It doesn't work on Wayland.")
    assert not window.lasso_button.isEnabled()
    assert "Wayland" in window.placeholder.text() and "Paste" in window.placeholder.text()
