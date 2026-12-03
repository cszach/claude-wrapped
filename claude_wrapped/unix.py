"""What's different about terminals on Linux and macOS."""

from __future__ import annotations

import os
import select
import sys
import termios
import tty
from typing import Final


def is_terminal() -> bool:
    """Return whether a person is at both ends of the program."""
    # It's None if it was closed before this started.
    return sys.stdin is not None and sys.stdin.isatty() and sys.stdout.isatty()


def enable_codes() -> bool:
    """Make the terminal follow codes, like those for colours.

    Returns:
        Whether it does. Here, they all do.
    """
    return True


class Keyboard:
    """Reads keys as they're pressed."""

    _input: Final[int]
    _saved_settings: Final[list[int | list[bytes | int]]]

    def __init__(self) -> None:
        """Remember how the terminal is set up."""
        self._input = sys.stdin.fileno()
        self._saved_settings = termios.tcgetattr(self._input)

    def start(self) -> None:
        """Stop the terminal from waiting for Enter."""
        tty.setcbreak(self._input)
        self._disable_keys()

    def stop(self) -> None:
        """Put the terminal back how it was."""
        termios.tcsetattr(self._input, termios.TCSADRAIN, self._saved_settings)

    def read(self, timeout_sec: float) -> bytes:
        """Wait for a key press.

        Args:
            timeout_sec: How long to wait.

        Returns:
            What the key sent, or nothing if none was pressed.
        """
        ready, _, _ = select.select([self._input], [], [], timeout_sec)

        return os.read(self._input, 64) if ready else b""

    def _disable_keys(self) -> None:
        """Ignore keys that would leave the screen in a mess.

        They're Ctrl-Z, Ctrl-Backslash, and on macOS also Ctrl-Y.
        """
        settings = termios.tcgetattr(self._input)
        disabled = bytes([os.fpathconf(self._input, "PC_VDISABLE")])
        settings[6][termios.VSUSP] = disabled
        settings[6][termios.VQUIT] = disabled
        settings[3] &= ~termios.IEXTEN
        termios.tcsetattr(self._input, termios.TCSANOW, settings)
