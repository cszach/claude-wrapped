"""Ways for a slide to appear, and for its big text to appear."""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING

from . import font
from .backgrounds import (
    TURN_RAD,
    ease_both,
    get_inks,
    get_size_px,
    get_wave,
    make_table,
)
from .canvas import BLACK, clamp

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from .canvas import Canvas, Color
    from .slides import Palette


@dataclass(frozen=True)
class Opening:
    """A way for a slide to appear.

    Attributes:
        draw: Returns what covers the slide, as a byte per pixel. 0 is
            nothing. Takes the width, height in pixels, and progress.
        make_inks: Picks the colours of 1, 2 and so on.
        duration_sec: How long it takes.
        hold_sec: How long the slide's content waits for it.
    """

    draw: Callable[[int, int, float], bytes]
    make_inks: Callable[[Palette], Sequence[Color]]
    duration_sec: float
    hold_sec: float


@lru_cache(maxsize=8)
def make_spark_map(width: int, height_px: int) -> bytes:
    """Work out how soon each pixel is inside a growing starburst."""
    size_px = get_size_px(width, height_px)
    rays = 8
    values = []

    for y_px in range(height_px):
        y = (y_px - height_px / 2 + 0.5) / size_px

        for x_px in range(width):
            x = (x_px - width / 2 + 0.5) / size_px
            radius = math.hypot(x, y) + 0.01
            position = math.atan2(y, x) / TURN_RAD * rays
            position += 0.7 * math.log(radius)
            nearest = round(position)
            closeness = 1 - 2 * abs(position - nearest)
            length = 1.0 if nearest % 2 == 0 else 0.75
            edge = 0.34 + (length - 0.34) * closeness**1.5
            values.append(math.log(radius / edge))

    low = min(values)
    span = max(values) - low or 1.0

    return bytes(int((value - low) / span * 255) for value in values)


def cover_with_spark(width: int, height_px: int, progress: float) -> bytes:
    """Open a hole like a starburst, with two rings of colour."""
    # The map grows more slowly towards the edge than an eye expects.
    reach = 1.5 * progress**0.8

    def get_ink(place: float) -> int:
        if place < reach - 0.36:
            return 0

        if place < reach - 0.18:
            return 3

        return 2 if place < reach else 1

    return make_spark_map(width, height_px).translate(make_table(get_ink))


def cover_with_paper(width: int, height_px: int, progress: float) -> bytes:
    """Pull a ribbon off striped paper, then roll the paper open."""
    size_px = get_size_px(width, height_px)
    stripe_px = max(2, round(size_px / 8))
    ribbon_px = max(2, round(size_px / 9))
    pulled = clamp(progress / 0.4)
    opened = clamp((progress - 0.28) / 0.72)

    # Both start slowly, like something that has to come loose.

    pulled_px = pulled * pulled * (height_px + ribbon_px)
    edge_px = width / 2 * (1 - 1.25 * ease_both(opened))

    left = round(edge_px)
    roll = round(size_px * (0.03 + 0.16 * opened))
    shadow = min(roll, max(1, roll // 3))
    rolled = b"\x04" * (roll - shadow) + b"\x05" * shadow
    middle = width // 2
    half = width - middle
    ribbon_left = max(0, middle - ribbon_px // 2)
    pixels = bytearray()

    for y_px in range(height_px):
        stripes = bytes(
            1 + ((x + y_px) // stripe_px) % 2 for x in range(half + 1)
        )
        row = bytearray(stripes[half:0:-1] + stripes[: width - half])

        # One ribbon goes across and the other goes down.

        if not pulled and -ribbon_px <= 2 * y_px - height_px < ribbon_px:
            row[:] = b"\x03" * width

        if y_px >= pulled_px - ribbon_px:
            row[ribbon_left : ribbon_left + ribbon_px] = b"\x03" * ribbon_px

        if opened > 0:
            side = row[: max(0, left)] + rolled[max(0, -left) :]
            side = side[:middle]
            row = side + bytes(width - 2 * len(side)) + side[::-1]

        pixels += row[:width]

    return bytes(pixels)


UNWRAP = Opening(
    cover_with_paper, get_inks("b1", "b2", "a", "g1", "b0"), 1.2, 0.55
)
SPARK = Opening(cover_with_spark, get_inks("b0", "a", "b2"), 0.9, 0.25)


def draw_opening(
    canvas: Canvas, opening: Opening, palette: Palette, elapsed_sec: float
) -> None:
    """Draw what covers a slide as it appears.

    Args:
        canvas: Where to draw, with the slide on it.
        opening: The way it appears.
        palette: The slide's colours.
        elapsed_sec: Time since the slide appeared.
    """
    if not 0 <= elapsed_sec < opening.duration_sec:
        return

    width = canvas.width
    progress = elapsed_sec / opening.duration_sec
    pixels = opening.draw(width, 2 * canvas.height, progress)
    colors = (BLACK, *opening.make_inks(palette))

    for y in range(canvas.height):
        start = 2 * y * width
        upper_row = pixels[start : start + width]
        lower_row = pixels[start + width : start + 2 * width]

        for x, (upper, lower) in enumerate(zip(upper_row, lower_row)):
            if not (upper or lower):
                continue

            if canvas.is_mono:
                canvas.put(x, y, "·" if x % 2 == y % 2 == 0 else " ")
                continue

            below = canvas.get_background(x, y)
            top = colors[upper] if upper else below
            bottom = colors[lower] if lower else below
            char = " " if upper == lower else "▀"
            canvas.put(x, y, char, top, bottom)


# How long text takes to appear, and how long each letter waits for the
# one before.

ROLL_SEC = 1.5
LETTER_GAP_SEC = 0.12
BOUNCE_SEC = 0.55

# When letters stop dancing, and how long they take to slow down.

DANCE_END_SEC = 30.0
DANCE_STOP_SEC = 4.0


def get_rolled_rows(
    char: str, scale: int, progress: float
) -> list[list[bool]]:
    """Return what a wheel of characters shows as it rolls to one.

    Args:
        char: The character it stops at.
        scale: Size of the text.
        progress: How far it has rolled, from 0 to 1.

    Returns:
        Rows of pixels.
    """
    if not char.isdigit():
        return font.make_pixels(char, scale)

    # A digit's wheel starts a few digits before it.
    digits = [str((int(char) - 2 + step) % 10) for step in range(3)]
    width_px = len(font.make_pixels(char, scale)[0])
    strip: list[list[bool]] = []

    for digit in digits:
        for row in font.make_pixels(digit, scale):
            # "1" is thinner than other digits.
            side = (width_px - len(row)) // 2
            wide = [False] * max(0, side) + row[max(0, -side) :]
            wide += [False] * width_px
            strip.append(wide[:width_px])

        strip.extend([False] * width_px for _ in range(scale))

    height_px = font.ROWS_PX * scale
    start = round(progress * (len(strip) - scale - height_px))

    return strip[start : start + height_px]


def make_rolled_pixels(
    text: str, scale: int, elapsed_sec: float
) -> list[list[bool]]:
    """Draw text whose digits roll like an old counter.

    Args:
        text: The text.
        scale: Size of the text.
        elapsed_sec: Time since it appeared.

    Returns:
        Rows of pixels.
    """
    rows: list[list[bool]] = [[] for _ in range(font.ROWS_PX * scale)]

    for index, char in enumerate(font.normalize(text)):
        waited_sec = elapsed_sec - index * LETTER_GAP_SEC
        progress = ease_both(waited_sec / ROLL_SEC)
        rolled = get_rolled_rows(char, scale, progress)

        for row, part in zip(rows, rolled):
            if index > 0:
                row.extend([False] * scale)

            row.extend(part)

    return rows


def make_bounced_pixels(
    text: str, scale: int, elapsed_sec: float
) -> list[list[bool]]:
    """Draw text whose letters jump up, then dance like a sound wave.

    Args:
        text: The text.
        scale: Size of the text.
        elapsed_sec: Time since it appeared.

    Returns:
        Rows of pixels, with two spare ones above and below.
    """
    height_px = font.ROWS_PX * scale
    rows: list[list[bool]] = [[] for _ in range(height_px + 4)]

    # Small text looks broken when it dances.
    dance_px = 0.9 if scale >= 2 else 0.0

    for index, char in enumerate(font.normalize(text)):
        shown_sec = max(0.0, elapsed_sec - index * LETTER_GAP_SEC * 0.5)
        glyph = font.make_pixels(char, scale)
        width_px = len(glyph[0])

        # A spring that starts below and overshoots a little.
        swing = math.exp(-shown_sec / 0.11) * math.cos(shown_sec * 11)

        settled = clamp((shown_sec - BOUNCE_SEC) / 0.5)
        settled *= clamp((DANCE_END_SEC - elapsed_sec) / DANCE_STOP_SEC)
        beat = get_wave(elapsed_sec * 0.75 - index * 0.14)
        offset_px = swing * (height_px + 2) + settled * dance_px * beat
        shift = round(clamp(offset_px, -2, height_px + 2)) + 2

        for y_px, row in enumerate(rows):
            if index > 0:
                row.extend([False] * scale)

            inner = y_px - shift

            if 0 <= inner < height_px:
                row.extend(glyph[inner])
            else:
                row.extend([False] * width_px)

    return rows


def draw_revealed(
    canvas: Canvas,
    left: int,
    top: int,
    text: str,
    scale: int,
    get_color: Callable[[int, int, int], Color],
    elapsed_sec: float,
    reveal: str,
) -> None:
    """Draw one line of big text as it appears.

    Args:
        canvas: Where to draw.
        left: First column.
        top: First row.
        text: The text.
        scale: Size of the text.
        get_color: Takes a column and row of the text, and its number of
            columns. Returns the colour there.
        elapsed_sec: Time since the text appeared.
        reveal: "roll" or "bounce".
    """
    if reveal == "roll":
        pixels = make_rolled_pixels(text, scale, elapsed_sec)
    else:
        pixels = make_bounced_pixels(text, scale, elapsed_sec)
        top -= 1

    has_shadow = scale >= 2 and not canvas.is_mono
    layers = font.make_layers(pixels, has_shadow)
    alpha = clamp(elapsed_sec / 0.15)
    font.draw_layers(canvas, left, top, layers, get_color, alpha)
