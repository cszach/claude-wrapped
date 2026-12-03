"""Plays music with whichever sound player the computer has."""

from __future__ import annotations

import contextlib
import math
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path
from typing import TYPE_CHECKING, Final

from .synth import SAMPLE_RATE_HZ, make_loop

if TYPE_CHECKING:
    from array import array
    from collections.abc import Sequence
    from types import TracebackType

    from .synth import Tune

# Commands that play a file, best first. macOS comes with the first one.
PLAYERS = [
    ["afplay"],
    ["pw-play"],
    ["paplay"],
    ["aplay", "-q"],
    ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"],
    ["mpv", "--no-video", "--really-quiet"],
    ["play", "-q"],
]

# Windows comes with no such command, but its Python can play files.
WINDOWS_CODE = """
import sys, winsound
winsound.PlaySound(sys.argv[1], winsound.SND_FILENAME | winsound.SND_NODEFAULT)
"""

# How much music a file holds. Players start over after that.
FILE_SEC = 180

# Players that end sooner than this didn't work.
MIN_PLAY_SEC = 2.0

# Players that take longer than this to stop are forced to.
MAX_STOP_SEC = 0.2


def find_players() -> list[list[str]]:
    """Return the commands that this computer can play music with."""
    if sys.platform == "win32":
        return [[sys.executable, "-I", "-c", WINDOWS_CODE]]

    return [command for command in PLAYERS if shutil.which(command[0])]


class Music:
    """Plays music in the background inside a `with` block.

    Attributes:
        is_on: Whether the viewer wants music.
        players: Commands that might work. Read-only.
    """

    is_on: bool
    players: Final[list[list[str]]]

    _folder: Final[tempfile.TemporaryDirectory[str]]
    _loops: Final[dict[Tune, array[int]]]
    _tunes: Sequence[Tune]
    _loader: threading.Thread | None
    _process: subprocess.Popen[bytes] | None
    _started_sec: float
    _position_sec: float

    def __init__(self) -> None:
        """Get ready to play, without making any sound."""
        self.is_on = False
        self.players = find_players()
        self._folder = tempfile.TemporaryDirectory()
        self._loops = {}
        self._tunes = []
        self._loader = None
        self._process = None
        self._started_sec = 0.0
        self._position_sec = 0.0

    def __enter__(self) -> Music:
        """Do nothing, because music starts off."""
        return self

    def __exit__(
        self,
        error_type: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Stop the music and delete its file."""
        self._stop()

        # Windows can't delete files that something else is looking at.
        with contextlib.suppress(OSError):
            self._folder.cleanup()

    def select(self, tunes: Sequence[Tune]) -> None:
        """Change to another tune, from its start.

        Args:
            tunes: The tune, and any that might be needed soon.
        """
        self._stop()
        self._position_sec = 0.0
        self._tunes = tunes

    def update(self, is_paused: bool) -> None:
        """Start or stop the music if needed. Call this often.

        Args:
            is_paused: Whether the music should wait.
        """
        if not self.players:
            self.is_on = False

        if self.is_on:
            self._load_next()

        if not self.is_on or is_paused:
            self._stop()
        elif self._process is None:
            self._start()
        elif self._process.poll() is not None:
            self._restart()

    def _load_next(self) -> None:
        """Start making the next tune that isn't ready."""
        if self._loader is not None and self._loader.is_alive():
            return

        tune = next(
            (tune for tune in self._tunes if tune not in self._loops), None
        )

        if tune is None:
            return

        # Making a tune takes a moment, so it's done on the side to keep
        # the slides moving.

        self._loader = threading.Thread(
            target=self._load, args=[tune], daemon=True
        )
        self._loader.start()

    def _load(self, tune: Tune) -> None:
        self._loops[tune] = make_loop(tune)

    def _start(self) -> None:
        loop = self._loops.get(self._tunes[0])

        if loop is None:
            return

        path = Path(self._folder.name) / "music.wav"
        self._started_sec = time.monotonic()

        try:
            self._write_file(path, loop)
            self._process = subprocess.Popen(
                [*self.players[0], str(path)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            del self.players[0]

    def _write_file(self, path: Path, loop: array[int]) -> None:
        # Start where the music stopped last time.

        offset = int(self._position_sec * SAMPLE_RATE_HZ) % len(loop)
        samples = loop[offset:] + loop[:offset]

        if sys.byteorder == "big":
            samples.byteswap()

        repeats = math.ceil(FILE_SEC * SAMPLE_RATE_HZ / len(loop))

        with wave.open(str(path), "wb") as file:
            file.setnchannels(1)
            file.setsampwidth(2)
            file.setframerate(SAMPLE_RATE_HZ)
            file.writeframes(samples.tobytes() * repeats)

    def _stop(self) -> None:
        if self._process is None:
            return

        self._process.terminate()

        try:
            self._process.wait(MAX_STOP_SEC)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()

        self._process = None
        self._position_sec += time.monotonic() - self._started_sec

    def _restart(self) -> None:
        """Play again after a player ended by itself."""
        self._process = None

        if time.monotonic() - self._started_sec < MIN_PLAY_SEC:
            del self.players[0]
        else:
            # The file holds whole loops, so it ended where it started.
            self._start()
