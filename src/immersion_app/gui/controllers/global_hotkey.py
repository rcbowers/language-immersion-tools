"""A system-wide hotkey (X11) delivered as a Qt signal."""

from __future__ import annotations

import logging

from PySide6.QtCore import QObject, QSocketNotifier, Signal

from immersion_app.core.screen_miner_settings import parse_hotkey

logger = logging.getLogger(__name__)


class GlobalHotkey(QObject):
    """``triggered`` fires even while another window (the video player) has focus.

    The combination is grabbed, so that window never receives it: Ctrl+Shift+Space
    won't also pause the video.
    """

    triggered = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._display = None
        self._notifier: QSocketNotifier | None = None

    def start(self, hotkey: str) -> str:
        """(Re)register *hotkey*. Returns "" on success, otherwise why it isn't active."""
        self.stop()
        try:
            modifiers, key = parse_hotkey(hotkey)
            self._grab(modifiers, key)
        except Exception as exc:  # bad hotkey, python-xlib missing, no X display, key taken
            logger.warning("Global hotkey %r unavailable: %s", hotkey, exc)
            self.stop()
            return str(exc)
        return ""

    def _grab(self, modifiers: tuple[str, ...], key: str) -> None:
        from Xlib import XK, X, display, error

        self._display = display.Display()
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
            raise RuntimeError("another program already uses it")
        self._notifier = QSocketNotifier(self._display.fileno(), QSocketNotifier.Type.Read, self)
        self._notifier.activated.connect(self._read_events)

    def _read_events(self, *_args) -> None:
        from Xlib import X

        released = False
        while self._display is not None and self._display.pending_events():
            # Act on release: X holds the keyboard until then, and the lasso overlay needs it.
            released = self._display.next_event().type == X.KeyRelease or released
        if released:
            self.triggered.emit()

    def stop(self) -> None:
        if self._notifier is not None:
            self._notifier.setEnabled(False)
            self._notifier.deleteLater()
            self._notifier = None
        if self._display is not None:
            self._display.close()  # releases the grabs
            self._display = None
