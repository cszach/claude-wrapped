"""Adds a `claude-wrapped` command on Windows. Started by run.ps1."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

LAUNCHER = """\
import sys
from claude_wrapped.cli import main
sys.exit(main())
"""

# Finding the app from where the command is, with %~dp0, works for any
# user name. Windows would look for the next line of a script that has
# deleted itself, so a goto to nowhere ends the script first.
COMMAND = """\
@echo off
setlocal
set "APP=%~dp0..\\share\\claude-wrapped"
if "%~1"=="--uninstall" goto uninstall
set "PYTHON={python}"
if not exist "%PYTHON%" set "PYTHON=python"
"%PYTHON%" "%APP%\\launch.py" %*
exit /b %ERRORLEVEL%
:uninstall
set "CACHE=%XDG_CACHE_HOME%"
if not defined CACHE set "CACHE=%USERPROFILE%\\.cache"
set "CACHE=%CACHE%\\claude-wrapped"
if exist "%CACHE%" rmdir /s /q "%CACHE%"
if exist "%APP%" rmdir /s /q "%APP%"
>&2 echo claude-wrapped: removed.
(goto) 2>nul & del "%~f0" & cmd /c exit 0
"""


def get_python() -> str:
    """Return the Python that's running this.

    Not the one from a virtual environment, which might get deleted.
    """
    return getattr(sys, "_base_executable", "") or sys.executable


def make_command(python: str) -> str:
    """Return a script that starts the app."""
    # Windows would look for variables between percent signs.
    return COMMAND.format(python=python.replace("%", "%%"))


def is_on_path(folder: Path) -> bool:
    """Return whether commands in a folder can be run by name."""
    names = os.environ.get("PATH", "").split(os.pathsep)
    target = os.path.normcase(os.path.normpath(folder))

    return any(
        os.path.normcase(os.path.normpath(name.strip('"'))) == target
        for name in names
        if name
    )


def install(source: Path, home: Path, encoding: str) -> Path:
    """Copy the app and add the command.

    Args:
        source: The app's package.
        home: The user's folder. Windows gives some Pythons a private
            copy of the AppData folder, so this doesn't use that.
        encoding: How Windows reads scripts.

    Returns:
        The command's path.
    """
    share = home / ".local" / "share" / "claude-wrapped"
    bin_folder = home / ".local" / "bin"
    package = share / "claude_wrapped"

    if package.exists():
        shutil.rmtree(package)

    share.mkdir(parents=True, exist_ok=True)
    bin_folder.mkdir(parents=True, exist_ok=True)
    ignore = shutil.ignore_patterns("__pycache__")
    shutil.copytree(source, package, ignore=ignore)
    (share / "launch.py").write_text(LAUNCHER, encoding="utf-8")

    command = bin_folder / "claude-wrapped.cmd"
    text = make_command(get_python()).replace("\n", "\r\n")
    command.write_bytes(text.encode(encoding))

    return command


def say(message: str) -> None:
    """Print a message."""
    print(f"claude-wrapped: {message}", file=sys.stderr)


def main() -> int:
    """Install the app for the current user.

    Returns:
        The exit code.
    """
    try:
        command = install(Path(__file__).parent, Path.home(), "oem")
    except (OSError, UnicodeEncodeError) as error:
        say(f"couldn't install: {error}")

        return 1

    say("installed. Run it with: claude-wrapped")

    if not is_on_path(command.parent):
        say(f"{command.parent} isn't on your PATH yet.")
        say(f'Until it is, run: & "{command}"')

    return 0


if __name__ == "__main__":
    sys.exit(main())
