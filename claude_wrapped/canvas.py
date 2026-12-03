"""A grid of coloured cells, and the ANSI codes that show it."""

from __future__ import annotations

import os
import sys
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Sequence
    from typing import TextIO

Color = tuple[int, int, int]


@dataclass
class Style:
    """How the next character will look."""

    foreground: Color | None = None
    background: Color | None = None
    is_bold: bool = False


BLACK: Color = (0, 0, 0)
WHITE: Color = (255, 255, 255)
RESET = "\x1b[0m"


def parse_hex(text: str) -> Color:
    """Return the colour for text like #ff8a5c."""
    digits = text.lstrip("#")

    return int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16)


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    """Return the nearest value that is from low to high."""
    return max(low, min(high, value))


def mix(start: Color, end: Color, amount: float) -> Color:
    """Blend two colours.

    Args:
        start: The colour at 0.
        end: The colour at 1.
        amount: How far to go from start to end.

    Returns:
        The blend.
    """
    amount = clamp(amount)
    r_start, g_start, b_start = start
    r_end, g_end, b_end = end

    return (
        int(r_start + (r_end - r_start) * amount),
        int(g_start + (g_end - g_start) * amount),
        int(b_start + (b_end - b_start) * amount),
    )


def sample_gradient(colors: Sequence[Color], position: float) -> Color:
    """Return a colour from a gradient.

    Args:
        colors: The gradient's colours, evenly spaced.
        position: Where to look, from 0 to 1.

    Returns:
        The colour.
    """
    if len(colors) == 1:
        return colors[0]

    scaled = clamp(position) * (len(colors) - 1)
    index = min(int(scaled), len(colors) - 2)

    return mix(colors[index], colors[index + 1], scaled - index)


def triangle_wave(value: float) -> float:
    """Go from 0 to 1 and back, once per whole number.

    This makes gradients loop without a visible seam.
    """
    phase = value % 1.0

    return 2 * phase if phase < 0.5 else 2 - 2 * phase


def ease(progress: float) -> float:
    """Return progress that starts fast and slows down, from 0 to 1."""
    return 1 - (1 - clamp(progress)) ** 3


def get_char_width(char: str) -> int:
    """Return how many cells a character takes up."""
    # Everything before the first combining accent is one cell wide.
    if char < "\u0300":
        return 1

    is_mark = unicodedata.category(char) in ("Mn", "Me", "Cf")

    if is_mark or unicodedata.combining(char):
        return 0

    return 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1


def get_text_width(text: str) -> int:
    """Return how many cells some text takes up."""
    return sum(get_char_width(char) for char in text)


def truncate(text: str, max_width: int) -> str:
    """Shorten text to fit, ending it with an ellipsis.

    Args:
        text: The text.
        max_width: How many cells it may take up.

    Returns:
        Text that fits.
    """
    if get_text_width(text) <= max_width:
        return text

    kept = []
    width = 0

    for char in text:
        char_width = get_char_width(char)

        if width + char_width > max(0, max_width - 1):
            break

        kept.append(char)
        width += char_width

    return "".join(kept) + ("…" if max_width > 0 else "")


def get_color_depth(stream: TextIO) -> int:
    """Return how many bits of colour a stream can show.

    Args:
        stream: Where the colours would go.

    Returns:
        24 (every colour), 8 (256 colours), 4 (16 colours), or 0 (none).
    """
    env = os.environ

    if env.get("NO_COLOR"):
        return 0

    is_forced = env.get("FORCE_COLOR") not in (None, "", "0")

    if not is_forced and not stream.isatty():
        return 0

    term = env.get("TERM", "")

    if term == "dumb" and not is_forced:
        return 0

    # Windows consoles don't say, but they can show every colour.
    if sys.platform == "win32":
        return 24

    if env.get("COLORTERM", "").lower() in ("truecolor", "24bit"):
        return 24

    if is_forced or any(name in term for name in ("256", "kitty", "direct")):
        return 8

    return 4


def get_cube_level(channel: int) -> int:
    """Return a channel's place in the 256-colour cube, from 0 to 5."""
    if channel < 48:
        return 0

    if channel < 115:
        return 1

    return min(5, (channel - 35) // 40)


def get_256_index(color: Color) -> int:
    """Return the closest of the 256 standard terminal colours."""
    r, g, b = color

    if abs(r - g) < 10 and abs(g - b) < 10 and 8 <= r <= 238:
        return 232 + min(23, (r - 8) // 10)

    return (
        16 + 36 * get_cube_level(r) + 6 * get_cube_level(g) + get_cube_level(b)
    )


@lru_cache(maxsize=8192)
def get_color_code(color: Color, depth: int, is_background: bool) -> str:
    """Return the ANSI code for a colour.

    Args:
        color: The colour.
        depth: The terminal's colour depth.
        is_background: Whether to colour the background.

    Returns:
        The code, without its start and end.
    """
    target = 48 if is_background else 38
    r, g, b = color

    if depth == 24:
        return f"{target};2;{r};{g};{b}"

    if depth == 8:
        return f"{target};5;{get_256_index(color)}"

    brightest = max(color)
    index = sum(
        bit
        for bit, channel in zip((1, 2, 4), color)
        if channel > brightest * 0.6 and brightest > 60
    )

    if is_background:
        return str(40 + index)

    return str((90 if brightest > 190 else 30) + index)


class Canvas:
    """A frame to draw into. Positions and sizes are in cells.

    Attributes:
        width: Number of columns.
        height: Number of rows.
        is_mono: Whether to draw without colour.
        chars: Each cell's character. Empty for the right half of a wide
            character.
        foregrounds: Each cell's text colour.
        backgrounds: Each cell's background colour.
        bolds: Whether each cell is bold.
    """

    width: Final[int]
    height: Final[int]
    is_mono: Final[bool]
    chars: Final[list[list[str]]]
    foregrounds: Final[list[list[Color | None]]]
    backgrounds: Final[list[list[Color | None]]]
    bolds: Final[list[list[bool]]]

    def __init__(self, width: int, height: int, is_mono: bool = False) -> None:
        """Make a blank frame."""
        self.width = max(1, width)
        self.height = max(1, height)
        self.is_mono = is_mono

        rows = range(self.height)
        self.chars = [[" "] * self.width for _ in rows]
        self.foregrounds = [[None] * self.width for _ in rows]
        self.backgrounds = [[None] * self.width for _ in rows]
        self.bolds = [[False] * self.width for _ in rows]

    def contains(self, x: int, y: int) -> bool:
        """Return whether a cell is inside the frame."""
        return 0 <= x < self.width and 0 <= y < self.height

    def has_same_size(self, other: Canvas) -> bool:
        """Return whether another frame is just as big."""
        return self.width == other.width and self.height == other.height

    def get_background(self, x: int, y: int) -> Color:
        """Return a cell's background colour. Unset cells are black."""
        return self.backgrounds[y][x] or BLACK

    def put(
        self,
        x: int,
        y: int,
        char: str,
        color: Color | None = None,
        background: Color | None = None,
        is_bold: bool = False,
        alpha: float = 1.0,
    ) -> None:
        """Draw one character. Does nothing outside the frame.

        Args:
            x: Column.
            y: Row.
            char: The character.
            color: Text colour.
            background: Background colour. Unchanged if None.
            is_bold: Whether the character is bold.
            alpha: How solid the text colour is, from 0 to 1.
        """
        if not self.contains(x, y):
            return

        if background is not None:
            self.backgrounds[y][x] = background

        if color is not None and alpha < 1.0:
            color = mix(self.get_background(x, y), color, alpha)

        row = self.chars[y]

        # Drawing over one half of a wide character removes the other.

        if row[x] == "" and x > 0 and char != "":
            row[x - 1] = " "

        if char != "" and x + 1 < self.width and row[x + 1] == "":
            row[x + 1] = " "

        row[x] = char
        self.foregrounds[y][x] = color
        self.bolds[y][x] = is_bold

    def text(
        self,
        x: int,
        y: int,
        text: str,
        color: Color | None = None,
        background: Color | None = None,
        is_bold: bool = False,
        alpha: float = 1.0,
    ) -> int:
        """Draw a line of text.

        Args:
            x: Column of the first character.
            y: Row.
            text: The text.
            color: Text colour.
            background: Background colour. Unchanged if None.
            is_bold: Whether the text is bold.
            alpha: How solid the text colour is, from 0 to 1.

        Returns:
            The column after the last character.
        """
        for char in text:
            char_width = get_char_width(char)

            # Names from logs could have codes that the terminal obeys.
            if not char.isprintable():
                char = " "

            if char_width == 2 and x + 1 < self.width:
                self.put(x, y, char, color, background, is_bold, alpha)
                self.put(x + 1, y, "", color, background, is_bold, alpha)
            elif char_width == 1:
                self.put(x, y, char, color, background, is_bold, alpha)

            x += char_width

        return x

    def center(
        self,
        y: int,
        text: str,
        color: Color | None = None,
        alpha: float = 1.0,
    ) -> None:
        """Draw a line of text in the middle of a row.

        Args:
            y: Row.
            text: The text.
            color: Text colour.
            alpha: How solid the text colour is, from 0 to 1.
        """
        x = (self.width - get_text_width(text)) // 2
        self.text(x, y, text, color, alpha=alpha)

    def diff(self, previous: Canvas | None, depth: int) -> str:
        """Return the codes that update the screen to this frame.

        Args:
            previous: The frame on screen, or None to draw everything.
            depth: The terminal's colour depth.

        Returns:
            Text ready to print.
        """
        if previous is not None and not self.has_same_size(previous):
            previous = None

        style = Style()
        output = [RESET]

        for y in range(self.height):
            # The cursor is only where we need it after a drawn cell.
            next_x = -1

            for x, char in enumerate(self.chars[y]):
                if char == "" or (
                    previous is not None
                    and self._has_same_cell(previous, x, y)
                ):
                    continue

                if x != next_x:
                    output.append(f"\x1b[{y + 1};{x + 1}H")

                output.append(self._update_style(x, y, depth, style))
                output.append(char)
                next_x = x + get_char_width(char)

        output.append(RESET)

        return "".join(output)

    def lines(self, depth: int) -> list[str]:
        """Return the frame as lines to print normally.

        Args:
            depth: The terminal's colour depth.

        Returns:
            One line per row.
        """
        if not depth:
            return [row.rstrip() for row in self.plain()]

        return [self._get_line(y, depth) for y in range(self.height)]

    def plain(self) -> list[str]:
        """Return the frame's text, without any colour."""
        return ["".join(row) for row in self.chars]

    def _get_line(self, y: int, depth: int) -> str:
        row = self.chars[y]
        end = self.width

        # Spaces at the end only matter if they have a background.
        if all(color is None for color in self.backgrounds[y]):
            while end > 0 and row[end - 1] == " ":
                end -= 1

        style = Style()
        output = []

        for x, char in enumerate(row[:end]):
            if char != "":
                output.append(self._update_style(x, y, depth, style))
                output.append(char)

        if style != Style():
            output.append(RESET)

        return "".join(output)

    def _has_same_cell(self, other: Canvas, x: int, y: int) -> bool:
        char = self.chars[y][x]

        if (
            char != other.chars[y][x]
            or self.backgrounds[y][x] != other.backgrounds[y][x]
        ):
            return False

        return char == " " or (
            self.foregrounds[y][x] == other.foregrounds[y][x]
            and self.bolds[y][x] == other.bolds[y][x]
        )

    def _update_style(self, x: int, y: int, depth: int, style: Style) -> str:
        """Switch to a cell's style.

        Args:
            x: Column.
            y: Row.
            depth: The terminal's colour depth.
            style: The current style. Changed to match the cell.

        Returns:
            The ANSI code that makes the switch.
        """
        foreground = self.foregrounds[y][x] if depth else None
        background = self.backgrounds[y][x] if depth else None
        is_bold = self.bolds[y][x]

        # Text style doesn't show on a blank cell, so leave it alone.
        if self.chars[y][x] == " ":
            foreground = style.foreground
            is_bold = style.is_bold

        target = Style(foreground, background, is_bold)

        if target == style:
            return ""

        codes = []

        if (
            is_bold != style.is_bold
            or (foreground is None and style.foreground is not None)
            or (background is None and style.background is not None)
        ):
            codes.append("0")
            style.foreground = None
            style.background = None

            if is_bold:
                codes.append("1")

        if foreground is not None and foreground != style.foreground:
            codes.append(get_color_code(foreground, depth, False))

        if background is not None and background != style.background:
            codes.append(get_color_code(background, depth, True))

        style.foreground = foreground
        style.background = background
        style.is_bold = is_bold

        return f"\x1b[{';'.join(codes)}m"
