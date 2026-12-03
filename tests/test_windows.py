"""Tests for Windows, most of which work on any system."""

from __future__ import annotations

import ctypes
import errno
import importlib
import io
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from claude_wrapped import canvas, cli, music, terminal, windows_install

MODULE = "claude_wrapped.windows"
WAIT_TIMED_OUT = 0x102


class FakeKernel:
    """Acts like the part of Windows that runs consoles.

    Attributes:
        events: What happens to the console. Each is an event's kind,
            whether a key is down, the key, and the letter it types.
        is_console: Whether files are consoles.
        can_set_mode: Whether consoles can be changed.
        modes: The settings that consoles were given.
    """

    events: list[tuple[int, bool, int, str]]
    is_console: bool
    can_set_mode: bool
    modes: list[int]

    def __init__(self) -> None:
        """Make a console where nothing has happened."""
        self.events = []
        self.is_console = True
        self.can_set_mode = True
        self.modes = []

    def GetConsoleMode(  # noqa: N802
        self, handle: object, mode: object
    ) -> bool:
        """Give a console's settings."""
        mode._obj.value = 0x2

        return self.is_console

    def SetConsoleMode(self, handle: object, mode: object) -> bool:  # noqa: N802
        """Change a console's settings."""
        self.modes.append(mode.value)

        return self.can_set_mode

    def WaitForSingleObject(  # noqa: N802
        self, handle: object, timeout_ms: object
    ) -> int:
        """Say whether anything has happened."""
        return 0 if self.events else WAIT_TIMED_OUT

    def ReadConsoleInputW(  # noqa: N802
        self, handle: object, record: object, size: int, count: object
    ) -> bool:
        """Give the first thing that happened."""
        kind, is_down, key, char = self.events.pop(0)
        record._obj.kind = kind
        record._obj.key_event.is_down = is_down
        record._obj.key_event.key = key
        record._obj.key_event.char = ord(char) if char else 0

        return True


class FakeFile(io.StringIO):
    """A file that Windows knows about."""

    def fileno(self) -> int:
        """Return the file's number."""
        return 0


def load_windows(test: unittest.TestCase) -> types.ModuleType:
    """Load the Windows code with a fake Windows.

    Args:
        test: The test that needs it.

    Returns:
        The module.
    """
    fake = types.ModuleType("msvcrt")
    fake.get_osfhandle = lambda number: 1
    loader = mock.Mock(side_effect=lambda name: FakeKernel())
    original = sys.modules.pop(MODULE, None)

    with (
        mock.patch.dict(sys.modules, {"msvcrt": fake}),
        mock.patch.object(ctypes, "WinDLL", loader, create=True),
    ):
        module = importlib.import_module(MODULE)

    def restore() -> None:
        sys.modules.pop(MODULE, None)

        if original is not None:
            sys.modules[MODULE] = original

    test.addCleanup(restore)

    return module


class ConsoleTest(unittest.TestCase):
    """Tests consoles."""

    def setUp(self) -> None:
        """Make a fake console."""
        self.windows = load_windows(self)

        for name in ("stdin", "stdout", "stderr"):
            patch = mock.patch.object(sys, name, FakeFile())
            patch.start()
            self.addCleanup(patch.stop)

    def press(self, *events: tuple[int, bool, int, str]) -> str | None:
        """Return what some events mean."""
        self.windows.KERNEL.events = list(events)

        return terminal.get_action(self.windows.Keyboard().read(0.01))

    def test_sizes(self) -> None:
        """Lay events out the way Windows does."""
        self.assertEqual(ctypes.sizeof(self.windows.KeyEvent), 16)
        self.assertEqual(ctypes.sizeof(self.windows.InputRecord), 20)
        self.assertEqual(self.windows.InputRecord.key_event.offset, 4)

    def test_keys(self) -> None:
        """Understand every key that does something."""
        for key, char, action in (
            (0x25, "", "prev"),
            (0x26, "", "prev"),
            (0x27, "", "next"),
            (0x28, "", "next"),
            (0x21, "", "prev"),
            (0x22, "", "next"),
            (0x23, "", "last"),
            (0x24, "", "first"),
            (0x0D, "\r", "next"),
            (0x08, "\x08", "prev"),
            (0x20, " ", "pause"),
            (0x1B, "\x1b", "quit"),
            (0x4D, "m", "music"),
            (0x53, "S", "save"),
        ):
            self.assertEqual(self.press((1, True, key, char)), action, key)

    def test_other_events(self) -> None:
        """Ignore everything else, without giving up on the next key."""
        for event in (
            (1, False, 0x51, "q"),
            (1, True, 0x10, ""),
            (2, True, 0x51, "q"),
            (16, True, 0x51, "q"),
        ):
            self.assertIsNone(self.press(event))
            self.assertEqual(self.press(event, (1, True, 0x52, "r")), "replay")

        for char in ("é", "\ud83d", "\ude00"):
            self.assertIsNone(self.press((1, True, 0xE7, char)))

    def test_waiting(self) -> None:
        """Return when nothing is pressed."""
        self.assertIsNone(self.press())
        self.windows.KERNEL.WaitForSingleObject = lambda *_: -1

        with self.assertRaises(SystemExit):
            self.windows.Keyboard().read(0.01)

    def test_codes(self) -> None:
        """Turn colours on, and keep the other settings."""
        self.assertTrue(self.windows.enable_codes())
        self.assertEqual(self.windows.KERNEL.modes, [0x7, 0x7])
        self.windows.KERNEL.can_set_mode = False
        self.assertFalse(self.windows.enable_codes())

    def test_files(self) -> None:
        """Don't run the show in a file or NUL."""
        self.assertTrue(self.windows.is_terminal())
        self.windows.KERNEL.is_console = False
        self.assertFalse(self.windows.is_terminal())
        self.assertTrue(self.windows.enable_codes())
        self.windows.KERNEL.is_console = True

        for file in (None, io.StringIO()):
            with mock.patch.object(sys, "stdout", file):
                self.assertFalse(self.windows.is_terminal())


class SystemTest(unittest.TestCase):
    """Tests what's different about the rest of the system."""

    def setUp(self) -> None:
        """Pretend to be on Windows."""
        patch = mock.patch.object(sys, "platform", "win32")
        patch.start()
        self.addCleanup(patch.stop)

    def test_colors(self) -> None:
        """Show every colour, unless asked not to."""
        stream = mock.Mock()

        for variables, depth in (
            ({}, 24),
            ({"TERM": "xterm-256color"}, 24),
            ({"TERM": "dumb"}, 0),
            ({"NO_COLOR": "1"}, 0),
        ):
            with mock.patch.dict(os.environ, variables, clear=True):
                self.assertEqual(canvas.get_color_depth(stream), depth)

        stream.isatty.return_value = False

        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(canvas.get_color_depth(stream), 0)

    def test_broken_pipe(self) -> None:
        """Notice that nobody reads, but not mistake other errors."""
        self.assertTrue(cli.is_broken_pipe(BrokenPipeError()))
        self.assertTrue(cli.is_broken_pipe(OSError(errno.EINVAL, "")))
        self.assertFalse(cli.is_broken_pipe(OSError(errno.ENOSPC, "")))
        self.assertFalse(cli.is_broken_pipe(OSError(errno.EINVAL, "", "a")))

    def test_player(self) -> None:
        """Play with Python, with code that it understands."""
        ((python, *_, code),) = music.find_players()
        self.assertEqual(python, sys.executable)
        compile(code, "player", "exec")


class InstallTest(unittest.TestCase):
    """Tests the `claude-wrapped` command."""

    def setUp(self) -> None:
        """Make a home folder with an awkward name."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(os.path.realpath(folder.name)) / "me (é) & you"
        self.share = self.root / ".local" / "share" / "claude-wrapped"
        self.bin_folder = self.root / ".local" / "bin"

    def install(self, encoding: str) -> Path:
        """Install the app."""
        source = Path(windows_install.__file__).parent

        return windows_install.install(source, self.root, encoding)

    def test_files(self) -> None:
        """Copy everything, and replace what was there."""
        leftover = self.share / "claude_wrapped" / "old.py"
        leftover.parent.mkdir(parents=True)
        leftover.touch()
        command = self.install("utf-8")
        self.assertFalse(leftover.exists())
        self.assertTrue((self.share / "claude_wrapped" / "cli.py").exists())
        self.assertFalse(
            list((self.share / "claude_wrapped").rglob("__pycache__"))
        )
        text = command.read_bytes().decode()
        self.assertNotIn("é", text.replace(sys.executable, ""))
        self.assertEqual(text.count("\r\n"), text.count("\n"))

        result = subprocess.run(
            [sys.executable, "-B", self.share / "launch.py", "--version"],
            capture_output=True,
            check=False,
        )
        self.assertNotIn(b"Traceback", result.stderr)

    def test_percent_signs(self) -> None:
        """Keep percent signs in paths from being variables."""
        text = windows_install.make_command("100%/python")
        self.assertIn("100%%/python", text)

    def test_path(self) -> None:
        """Notice whether the command can be run by name."""
        for names, is_found in (
            (("a", f"{self.bin_folder}{os.sep}"), True),
            (("a", f'"{self.bin_folder}"'), True),
            (("a", "", str(self.root)), False),
        ):
            variables = {"PATH": os.pathsep.join(names)}

            with mock.patch.dict(os.environ, variables):
                self.assertEqual(
                    windows_install.is_on_path(self.bin_folder), is_found
                )

    @unittest.skipUnless(os.name == "nt", "needs Windows")
    def test_command(self) -> None:
        """Run the command, and then have it remove itself."""
        command = self.install("oem")
        cache = self.root / ".cache" / "claude-wrapped"
        cache.mkdir(parents=True)
        variables = {
            **os.environ,
            "PYTHONIOENCODING": "utf-8",
            "USERPROFILE": str(self.root),
        }
        variables.pop("XDG_CACHE_HOME", None)

        def run(*arguments: str) -> subprocess.CompletedProcess[bytes]:
            return subprocess.run(
                [command, *arguments],
                capture_output=True,
                env=variables,
                check=False,
            )

        result = run("--demo", "--print")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"PERSONA", result.stdout)
        self.assertEqual(run("--year", "soon").returncode, 2)

        result = run("--uninstall")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr.strip(), b"claude-wrapped: removed.")
        self.assertFalse(cache.exists())
        self.assertFalse(command.exists())
        self.assertFalse(self.share.exists())


@unittest.skipUnless(os.name == "nt", "needs Windows")
class RealConsoleTest(unittest.TestCase):
    """Tests Windows itself."""

    def test_imports(self) -> None:
        """Load the real thing, and see that a file isn't a console."""
        windows = importlib.import_module(MODULE)

        with (
            tempfile.TemporaryFile("w") as file,
            mock.patch.object(sys, "stdout", file),
            mock.patch.object(sys, "stderr", file),
        ):
            self.assertFalse(windows.is_terminal())
            self.assertTrue(windows.enable_codes())


if __name__ == "__main__":
    unittest.main()
