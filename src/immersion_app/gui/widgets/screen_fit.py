"""Windows no larger than the screen they open on."""

from PySide6.QtWidgets import QWidget

from immersion_app.gui.theme import Theme


def fitting_size(width: int, height: int, available) -> tuple[int, int]:
    """``available``: the QRect of the screen without its taskbar. Leaves room for the title bar and borders."""
    return (min(width, available.width() - Theme.WINDOW_FRAME_WIDTH),
            min(height, available.height() - Theme.WINDOW_FRAME_HEIGHT))


def resize_to_fit(window: QWidget, width: int, height: int) -> None:
    """``width`` x ``height``, or less on a small or strongly scaled screen."""
    parent = window.parentWidget()
    screen = (parent or window).screen()
    window.resize(*fitting_size(width, height, screen.availableGeometry()))
