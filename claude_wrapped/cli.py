"""claude-wrapped: your year with Claude Code, in the terminal."""

from __future__ import annotations

import argparse
import dataclasses
import errno
import io
import json
import os
import shutil
import sys
from datetime import date
from typing import TYPE_CHECKING

from . import data, show, slides, stats
from .canvas import get_color_depth, parse_hex, sample_gradient
from .terminal import system

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

BAR_WIDTH = 28
BAR_COLORS = (
    parse_hex("#ff8a5c"),
    parse_hex("#ff5e8a"),
    parse_hex("#b98cff"),
)
MAX_CARD_WIDTH = 84

MIN_YEAR = 2000
MAX_YEAR = 2999


def draw_bar(filled: int, depth: int) -> str:
    """Return a loading bar that is ready to print."""
    cells = []

    for x in range(BAR_WIDTH):
        cell = "█" if x < filled else "░"

        if depth == 24:
            r, g, b = sample_gradient(BAR_COLORS, x / (BAR_WIDTH - 1))
            cell = f"\x1b[38;2;{r};{g};{b}m{cell}"

        cells.append(cell)

    return "".join(cells)


def make_progress() -> Callable[[int, int], None] | None:
    """Make a loading bar to show while session logs are read.

    Returns:
        A function that takes the number of files done and in total, or
        None if there's no terminal to draw on.
    """
    # It's None if it was closed before this started.
    if sys.stderr is None or not sys.stderr.isatty():
        return None

    depth = get_color_depth(sys.stderr)
    last_filled = -1

    def update(done: int, total: int) -> None:
        nonlocal last_filled

        filled = int(BAR_WIDTH * done / total) if total else BAR_WIDTH

        if filled == last_filled and done != total:
            return

        last_filled = filled
        bar = draw_bar(filled, depth)
        sys.stderr.write(f"\r\x1b[K  ✦ unwrapping your year  {bar}\x1b[0m")

        if done >= total:
            sys.stderr.write("\r\x1b[K")

        sys.stderr.flush()

    return update


def to_json(year_stats: stats.Stats) -> str:
    """Return the year's numbers as JSON."""
    values = dataclasses.asdict(year_stats)

    for key in ("levels", "day_prompts"):
        values[key] = {
            day.isoformat(): count
            for day, count in sorted(values[key].items())
        }

    return json.dumps(values, indent=2, default=str, ensure_ascii=False)


def get_default_year() -> int:
    """Return the year to wrap if nobody says which."""
    today = date.today()

    # A year that has just begun has nothing to look back on yet.
    return today.year - 1 if today.month == 1 else today.year


def parse_year(text: str) -> int:
    """Return a year from the command line.

    Args:
        text: What was typed.

    Returns:
        The year.

    Raises:
        argparse.ArgumentTypeError: It isn't a year.
    """
    if not text.isdecimal() or not MIN_YEAR <= int(text) <= MAX_YEAR:
        raise argparse.ArgumentTypeError(f"{text} isn't a year")

    return int(text)


def make_parser() -> argparse.ArgumentParser:
    """Make the parser for command-line options."""
    parser = argparse.ArgumentParser(
        prog="claude-wrapped", description=__doc__
    )
    parser.add_argument(
        "--year",
        type=parse_year,
        default=get_default_year(),
        help="year to wrap (default: this year, or last year in January)",
    )
    parser.add_argument(
        "--claude-dir",
        metavar="PATH",
        help="Claude Code data folder (default: ~/.claude)",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="use made-up data instead of your own",
    )
    parser.add_argument(
        "--exclude",
        metavar="PROJECT",
        nargs="+",
        action="extend",
        default=[],
        help="leave out one or more projects",
    )
    parser.add_argument(
        "--no-quotes",
        action="store_true",
        help="don't show anything you typed",
    )
    parser.add_argument(
        "--print",
        dest="print_card",
        action="store_true",
        help="print the summary card instead of running the show",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print the computed stats as JSON",
    )
    parser.add_argument(
        "--no-timer",
        action="store_true",
        help="stay on each slide until a key is pressed",
    )
    parser.add_argument(
        "--no-anim",
        action="store_true",
        help="skip animations and the timer",
    )
    parser.add_argument(
        "--no-cache", action="store_true", help="re-read every session log"
    )

    return parser


def print_error(message: str) -> None:
    """Print an error message."""
    print(f"claude-wrapped: {message}", file=sys.stderr)


def wrap(options: argparse.Namespace) -> int:
    """Wrap a year, and return the exit code."""
    can_use_codes = system.enable_codes()
    depth = get_color_depth(sys.stdout) if can_use_codes else 0

    root = data.get_claude_dir(options.claude_dir)

    if not options.demo and not root.is_dir():
        print_error(f"no Claude Code data at {root}. Try --demo.")

        return 1

    try:
        if options.demo:
            raw = data.demo(options.year, options.exclude)
        else:
            raw = data.load(
                options.year,
                root,
                make_progress() if can_use_codes else None,
                not options.no_cache,
                options.exclude,
            )
    except data.UnknownProjectError as error:
        print_error(f"{error}.")

        return 1

    year_stats = stats.compute(raw, has_quotes=not options.no_quotes)

    if options.json:
        print(to_json(year_stats))

        return 0

    if not year_stats.active_days:
        print_error(f"nothing found for {options.year}. Try --year or --demo.")

        return 1

    can_show = can_use_codes and system.is_terminal()

    if can_show and not options.print_card:
        animate = not options.no_anim
        is_timed = animate and not options.no_timer
        show.run(year_stats, depth, animate, is_timed)

    terminal_width = shutil.get_terminal_size((80, 24)).columns
    width = min(terminal_width, MAX_CARD_WIDTH)
    card = slides.summary_canvas(year_stats, width, is_mono=depth == 0)

    for line in card.lines(depth):
        print(line)

    return 0


def is_broken_pipe(error: OSError) -> bool:
    """Return whether an error means that nobody reads the output."""
    if isinstance(error, BrokenPipeError):
        return True

    # Windows calls it this instead.
    return (
        sys.platform == "win32"
        and error.errno == errno.EINVAL
        and error.filename is None
    )


def main(arguments: Sequence[str] | None = None) -> int:
    """Run the command.

    Args:
        arguments: Command-line options. The real ones if None.

    Returns:
        The exit code.
    """
    options = make_parser().parse_args(arguments)

    # There's nowhere to show anything.
    if sys.stdout is None:
        return 1

    # Some terminals can't show every character.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="replace")

    try:
        exit_code = wrap(options)
        sys.stdout.flush()
    except KeyboardInterrupt:
        if sys.stderr is not None and sys.stderr.isatty():
            sys.stderr.write("\r\x1b[K")

        return 130
    except OSError as error:
        if not is_broken_pipe(error):
            raise

        # Nobody's reading, and Python would complain as it exits.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())

        return 1

    return exit_code
