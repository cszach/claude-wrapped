"""What's different about terminals on Windows."""

from __future__ import annotations

import ctypes
import msvcrt
import sys
import time
from ctypes import wintypes
from typing import TYPE_CHECKING, Final, TextIO

if TYPE_CHECKING:
    from typing import ClassVar

KERNEL = ctypes.WinDLL("kernel32")

# Console settings that make it follow codes, and the basic ones.
OUTPUT_CODES = 0x0004 | 0x0001

KEY_EVENT = 0x0001
WAIT_SUCCEEDED = 0
WAIT_TIMED_OUT = 0x102

# What keys that don't type anything send everywhere else.
KEYS = {
    0x21: b"\x1b[5~",
    0x22: b"\x1b[6~",
    0x23: b"\x1b[F",
    0x24: b"\x1b[H",
    0x25: b"\x1b[D",
    0x26: b"\x1b[A",
    0x27: b"\x1b[C",
    0x28: b"\x1b[B",
}


class KeyEvent(ctypes.Structure):
    """A key going down or up, laid out the way Windows does it."""

    _fields_: ClassVar[list[tuple[str, type]]] = [
        ("is_down", ctypes.c_int32),
        ("repeat_count", ctypes.c_uint16),
        ("key", ctypes.c_uint16),
        ("scan_code", ctypes.c_uint16),
        ("char", ctypes.c_uint16),
        ("modifiers", ctypes.c_uint32),
    ]


class InputRecord(ctypes.Structure):
    """Something that happened to a console.

    Other kinds of events are as big as a key's, or smaller.
    """

    _fields_: ClassVar[list[tuple[str, type]]] = [
        ("kind", ctypes.c_uint16),
        ("key_event", KeyEvent),
    ]


def get_handle(file: TextIO) -> wintypes.HANDLE:
    """Return what Windows calls an open file."""
    return wintypes.HANDLE(msvcrt.get_osfhandle(file.fileno()))


def get_mode(file: TextIO | None) -> int | None:
    """Return a console's settings, or None if it isn't a console."""
    if file is None:
        return None

    mode = wintypes.DWORD()

    try:
        handle = get_handle(file)
    except (OSError, ValueError):
        return None

    is_console = KERNEL.GetConsoleMode(handle, ctypes.byref(mode))

    return mode.value if is_console else None


def is_terminal() -> bool:
    """Return whether a person is at both ends of the program.

    Windows says that NUL is a terminal too, so `isatty` isn't enough.
    """
    return get_mode(sys.stdin) is not None and get_mode(sys.stdout) is not None


def enable_codes() -> bool:
    """Make the console follow codes, like those for colours.

    Returns:
        Whether it does, if there is one. Very old ones can't.
    """
    can_use_codes = True

    for file in (sys.stdout, sys.stderr):
        mode = get_mode(file)

        if mode is not None and not KERNEL.SetConsoleMode(
            get_handle(file), wintypes.DWORD(mode | OUTPUT_CODES)
        ):
            can_use_codes = False

    return can_use_codes


class Keyboard:
    """Reads keys as they're pressed."""

    _input: Final[wintypes.HANDLE]

    def __init__(self) -> None:
        """Find the console."""
        self._input = get_handle(sys.stdin)

    def start(self) -> None:
        """Do nothing, because keys are always read one by one."""

    def stop(self) -> None:
        """Do nothing, because nothing was changed."""

    def read(self, timeout_sec: float) -> bytes:
        """Wait for a key press.

        Args:
            timeout_sec: How long to wait.

        Returns:
            What the key would send elsewhere, or nothing if none was
            pressed.
        """
        end_sec = time.monotonic() + timeout_sec

        while True:
            left_sec = max(0.0, end_sec - time.monotonic())

            # Ctrl-C has to wait for this, but it never takes long.
            result = KERNEL.WaitForSingleObject(
                self._input, wintypes.DWORD(round(left_sec * 1000))
            )

            if result == WAIT_TIMED_OUT:
                return b""

            if result != WAIT_SUCCEEDED:
                # The console is gone.
                raise SystemExit(1)

            key = self._read_event()

            if key or left_sec == 0:
                return key

    def _read_event(self) -> bytes:
        """Return what the next event's key sends, if it's a press."""
        record = InputRecord()
        count = wintypes.DWORD()

        if not KERNEL.ReadConsoleInputW(
            self._input, ctypes.byref(record), 1, ctypes.byref(count)
        ):
            # The console is gone.
            raise SystemExit(1)

        event = record.key_event

        if record.kind != KEY_EVENT or not event.is_down:
            return b""

        if event.key in KEYS:
            return KEYS[event.key]

        # Keys like Shift type nothing.
        return chr(event.char).encode(errors="replace") if event.char else b""
