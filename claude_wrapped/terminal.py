"""A full-screen terminal session that always cleans up after itself."""

from __future__ import annotations

import os
import shutil
import signal
import sys
from typing import TYPE_CHECKING, Final

from .canvas import RESET

if sys.platform == "win32":
    from . import windows as system
else:
    from . import unix as system

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import FrameType, TracebackType

ENTER_SCREEN = "\x1b[?1049h"
LEAVE_SCREEN = "\x1b[?1049l"
HIDE_CURSOR = "\x1b[?25l"
SHOW_CURSOR = "\x1b[?25h"
DISABLE_WRAP = "\x1b[?7l"
ENABLE_WRAP = "\x1b[?7h"
CLEAR = "\x1b[2J"

# Between these, the terminal waits and then shows everything at once.

BEGIN_FRAME = "\x1b[?2026h"
END_FRAME = "\x1b[?2026l"

# Sent to stop the program, or when its window closes. No system has all
# of them.
STOP_SIGNALS = [
    getattr(signal, name)
    for name in ("SIGTERM", "SIGHUP", "SIGBREAK")
    if hasattr(signal, name)
]

KEYS_BY_ACTION = {
    "next": (
        b"\x1b[C",
        b"\x1bOC",
        b"\x1b[B",
        b"\x1bOB",
        b"\x1b[6~",
        b"\r",
        b"\n",
        b"l",
        b"j",
        b"n",
    ),
    "prev": (
        b"\x1b[D",
        b"\x1bOD",
        b"\x1b[A",
        b"\x1bOA",
        b"\x1b[5~",
        b"h",
        b"k",
        b"p",
        b"\x7f",
        b"\x08",
    ),
    "first": (b"\x1b[H", b"\x1b[1~", b"g"),
    "last": (b"\x1b[F", b"\x1b[4~", b"G"),
    "replay": (b"r", b"R"),
    "pause": (b" ",),
    "music": (b"m", b"M"),
    "save": (b"s", b"S"),
    "quit": (b"q", b"Q", b"\x1b", b"\x03", b"\x04"),
}
ACTIONS = {
    key: action for action, keys in KEYS_BY_ACTION.items() for key in keys
}


def get_size() -> tuple[int, int]:
    """Return the terminal's number of columns and rows."""
    try:
        size = os.get_terminal_size(sys.stdout.fileno())
    except (OSError, ValueError):
        size = shutil.get_terminal_size((80, 24))

    return size.columns, size.lines


def get_action(data: bytes) -> str | None:
    """Return what a key press means, or None if it means nothing."""
    if data in ACTIONS:
        return ACTIONS[data]

    # Several keys can arrive at once. Act on the first.
    for length in (4, 3, 1):
        key = data[:length]

        # An unknown key can start with Escape, so that isn't quitting.
        if key in ACTIONS and key != b"\x1b":
            return ACTIONS[key]

    return None


def stop(signal_number: int, frame: FrameType | None) -> None:
    """Exit in a way that lets cleanup run."""
    raise SystemExit(128 + signal_number)


class Terminal:
    """Takes over the terminal inside a `with` block."""

    _keyboard: Final[system.Keyboard]
    _saved_handlers: Final[
        dict[int, Callable[[int, FrameType | None], object] | int | None]
    ]

    def __init__(self) -> None:
        """Remember how the terminal is set up."""
        self._keyboard = system.Keyboard()
        self._saved_handlers = {
            number: signal.getsignal(number) for number in STOP_SIGNALS
        }

    def __enter__(self) -> Terminal:
        """Switch to a blank screen and read keys as they're pressed."""
        for number in STOP_SIGNALS:
            signal.signal(number, stop)

        # Ctrl-C can come at any moment.
        try:
            self._keyboard.start()
            self._write(ENTER_SCREEN + HIDE_CURSOR + DISABLE_WRAP + CLEAR)
        except BaseException:
            self.__exit__(None, None, None)

            raise

        return self

    def __exit__(
        self,
        error_type: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Put the terminal back how it was."""
        try:
            self._write(RESET + ENABLE_WRAP + SHOW_CURSOR + LEAVE_SCREEN)
        finally:
            self._keyboard.stop()

            for number, handler in self._saved_handlers.items():
                signal.signal(number, handler)

    def show_frame(self, frame: str, should_clear: bool) -> None:
        """Show a frame all at once.

        Args:
            frame: The codes that draw it.
            should_clear: Whether to clear the screen first.
        """
        clear = CLEAR if should_clear else ""
        self._write(BEGIN_FRAME + clear + frame + END_FRAME)

    def wait_for_action(self, timeout_sec: float) -> str | None:
        """Wait for a key press, and return what it means, or None."""
        return get_action(self._keyboard.read(timeout_sec))

    def _write(self, text: str) -> None:
        sys.stdout.write(text)
        sys.stdout.flush()
