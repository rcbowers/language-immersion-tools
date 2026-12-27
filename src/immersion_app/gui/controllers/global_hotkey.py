"""A system-wide hotkey (Windows, or Linux with X11) delivered as a Qt signal."""

from __future__ import annotations

import itertools
import logging
import sys

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QObject, QSocketNotifier, Signal

from immersion_app.core.screen_miner_settings import parse_hotkey

logger = logging.getLogger(__name__)

_TAKEN = "another program already uses it"


class GlobalHotkey(QObject):
    """``triggered`` fires even while another window (the video player) has focus.

    The combination is reserved, so that window never receives it: Ctrl+Shift+Space
    won't also pause the video.
    """

    triggered = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._grab = None

    def start(self, hotkey: str) -> str:
        """(Re)register *hotkey*. Returns "" on success, otherwise why it isn't active."""
        self.stop()
        try:
            modifiers, key = parse_hotkey(hotkey)
            grab = WindowsGrab if sys.platform == "win32" else X11Grab
            self._grab = grab(modifiers, key, self.triggered.emit)
        except Exception as exc:  # bad hotkey, python-xlib missing, no X display, key taken
            logger.warning("Global hotkey %r unavailable: %s", hotkey, exc)
            return str(exc)
        return ""

    def stop(self) -> None:
        if self._grab is not None:
            self._grab.release()
            self._grab = None


# ---- Windows ------------------------------------------------------------------
WM_HOTKEY = 0x0312
_MOD_NOREPEAT = 0x4000
_WINDOWS_MODIFIERS = {"alt": 0x1, "ctrl": 0x2, "shift": 0x4, "super": 0x8}
_ALREADY_REGISTERED = 1409
# X11 keysym name (what ``parse_hotkey`` returns) -> virtual-key code.
_VIRTUAL_KEYS = {
    "space": 0x20, "Return": 0x0D, "Tab": 0x09, "Insert": 0x2D, "Home": 0x24, "End": 0x23, "Prior": 0x21,
    "Next": 0x22, "Pause": 0x13, "Print": 0x2C, **{f"F{number}": 0x6F + number for number in range(1, 13)},
}
_hotkey_ids = itertools.count(1)


def windows_key(modifiers: tuple[str, ...], key: str) -> tuple[int, int]:
    """(modifier flags, virtual-key code) for ``RegisterHotKey``."""
    code = _VIRTUAL_KEYS.get(key) or ord(key.upper())  # letters and digits are their own codes
    return sum(_WINDOWS_MODIFIERS[name] for name in modifiers) | _MOD_NOREPEAT, code


class WindowsGrab(QAbstractNativeEventFilter):
    """Windows posts WM_HOTKEY to the thread that registered the key, which is Qt's main thread."""

    def __init__(self, modifiers: tuple[str, ...], key: str, on_press):
        super().__init__()
        import ctypes
        from ctypes import wintypes

        self._message_type = wintypes.MSG
        self._on_press = on_press
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._user32.RegisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT)
        self._user32.UnregisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int)
        self._id = next(_hotkey_ids)
        flags, code = windows_key(modifiers, key)
        if not self._user32.RegisterHotKey(None, self._id, flags, code):
            error = ctypes.get_last_error()
            raise RuntimeError(_TAKEN if error == _ALREADY_REGISTERED else f"Windows refused it (error {error})")
        QCoreApplication.instance().installNativeEventFilter(self)

    def nativeEventFilter(self, _kind, message):
        event = self._message_type.from_address(int(message))
        if event.message == WM_HOTKEY and event.wParam == self._id:
            self._on_press()
            return True, 0
        return False, 0

    def release(self) -> None:
        self._user32.UnregisterHotKey(None, self._id)
        if (app := QCoreApplication.instance()) is not None:
            app.removeNativeEventFilter(self)


# ---- Linux with X11 -----------------------------------------------------------
class X11Grab:
    def __init__(self, modifiers: tuple[str, ...], key: str, on_press):
        from Xlib import display

        self._on_press = on_press
        self._notifier: QSocketNotifier | None = None
        self._display = display.Display()
        try:
            self._grab(modifiers, key)
        except Exception:
            self.release()
            raise

    def _grab(self, modifiers: tuple[str, ...], key: str) -> None:
        from Xlib import XK, X, error

        keycode = self._display.keysym_to_keycode(XK.string_to_keysym(key))
        if not keycode:
            raise ValueError(f"This keyboard has no '{key}' key")
        masks = {"ctrl": X.ControlMask, "shift": X.ShiftMask, "alt": X.Mod1Mask, "super": X.Mod4Mask}
        mask = sum(masks[name] for name in modifiers)
        taken = error.CatchError(error.BadAccess)
        root = self._display.screen().root
        # A grab matches modifiers exactly, so also cover Caps Lock and Num Lock being on.
        for locks in (0, X.LockMask, X.Mod2Mask, X.LockMask | X.Mod2Mask):
            root.grab_key(keycode, mask | locks, False, X.GrabModeAsync, X.GrabModeAsync, onerror=taken)
        self._display.sync()
        if taken.get_error():
            raise RuntimeError(_TAKEN)
        self._notifier = QSocketNotifier(self._display.fileno(), QSocketNotifier.Type.Read)
        self._notifier.activated.connect(self._read_events)

    def _read_events(self, *_args) -> None:
        from Xlib import X

        released = False
        while self._display is not None and self._display.pending_events():
            # Act on release: X holds the keyboard until then, and the capture overlay needs it.
            released = self._display.next_event().type == X.KeyRelease or released
        if released:
            self._on_press()

    def release(self) -> None:
        if self._notifier is not None:
            self._notifier.setEnabled(False)
            self._notifier.deleteLater()
            self._notifier = None
        if self._display is not None:
            self._display.close()  # releases the grabs
            self._display = None
