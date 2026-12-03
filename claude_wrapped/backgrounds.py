"""Moving backgrounds, which fade out near text so it stays readable.

Every background is a pure function that returns one byte per pixel:
the index of a flat colour, called an ink. Pixels are square, and two
share a cell. Most of the work is done once per screen size. A frame
then only slides, swaps or joins whole strings of bytes, which is fast
in Python.
"""

from __future__ import annotations

import math
import os
import random
from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING

from . import font
from .canvas import BLACK, clamp, mix, sample_gradient

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from .canvas import Canvas, Color
    from .slides import Palette

    # The first pixel with text and the one after the last, if any.
    Extent = tuple[int, int] | None


@dataclass(frozen=True)
class Scene:
    """What a background needs to know.

    Attributes:
        width: Number of columns, which is also the width in pixels.
        height_px: Height in pixels, two to a row.
        phase: How far the loop is, from 0 up to 1.
        seed: The same seed gives the same picture.
        words: Text that some backgrounds draw.
        weights: Numbers that shape some backgrounds, from 0 to 1.
    """

    width: int
    height_px: int
    phase: float
    seed: int = 1
    words: str = "CLAUDE"
    weights: tuple[float, ...] = ()


@dataclass(frozen=True)
class Background:
    """A moving background.

    Attributes:
        draw: Returns an ink for every pixel, row by row.
        make_inks: Picks inks from a slide's palette.
        loop_sec: How long until it repeats.
        loop_letters: How many letters of text it can draw in that time,
            if it draws text. With more, it takes longer.
        steps_per_sec: How often it's redrawn.
    """

    draw: Callable[[Scene], bytes]
    make_inks: Callable[[Palette], tuple[Color, ...]]
    loop_sec: float = 8.0
    loop_letters: int = 0
    steps_per_sec: int = 24


# A pixel's byte is its ink, plus its level of fading times the number
# of inks. The last level is empty, for the rows with the timer and
# keys.

INKS = 8
FADE_LEVELS = 16
EMPTY_LEVEL = FADE_LEVELS

# Where the fade starts and ends, in pixels from text. These are for a
# small screen, and grow with it.

FADE_START_PX = 2.0
FADE_END_PX = 13.0

# How light and how bright art is halfway through its fade. 0 is the
# first colour of the slide's background and 2 is the last.

TONE_LIGHTNESS = 1.75
TONE_LUMINANCE = 0.085

# How bright nothing is, which is right behind text.
EMPTY_LUMINANCE = 0.02

# The lowest contrast between text and art halfway through its fade.
MIN_CONTRAST = 4.6

TURN_RAD = 2 * math.pi

# How often backgrounds are redrawn over a remote connection.
REMOTE_STEPS_PER_SEC = 12

# The moment that pictures show.
STILL_SEC = 5.3


def get_size_px(width: int, height_px: int) -> float:
    """Return a length that suits both wide and tall screens."""
    return min(width / 1.6, height_px)


def get_wave(turns: float) -> float:
    """Return a wave that goes from -1 to 1, once per whole number."""
    return math.sin(turns * TURN_RAD)


def ease_both(progress: float) -> float:
    """Return progress that starts and ends slowly, from 0 to 1."""
    share = clamp(progress)

    return share * share * (3 - 2 * share)


def get_luminance(color: Color) -> float:
    """Return how bright a colour looks, from 0 to 1."""
    r, g, b = ((channel / 255) ** 2.2 for channel in color)

    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def darken(color: Color, max_luminance: float) -> Color:
    """Return a colour that is no brighter than some limit."""
    luminance = get_luminance(color)

    if luminance <= max_luminance:
        return color

    share = (max_luminance / luminance) ** (1 / 2.2)

    return mix(BLACK, color, share)


def get_empty_color(palette: Palette) -> Color:
    """Return the colour behind text, where there's no art."""
    return darken(palette.background[0], EMPTY_LUMINANCE)


def make_tones(inks: Sequence[Color], palette: Palette) -> list[Color]:
    """Turn inks into dark tones of the slide's own colours.

    Args:
        inks: A background's colours.
        palette: The slide's colours.

    Returns:
        A tone for each ink. Text is readable on all of them.
    """
    text_luminance = min(map(get_luminance, (palette.accent, *palette.big)))
    max_luminance = min(
        TONE_LUMINANCE, (text_luminance + 0.05) / MIN_CONTRAST - 0.05
    )
    lightness = [get_luminance(ink) ** 0.4 for ink in inks]
    darkest = min(lightness)
    span = max(lightness) - darkest or 1.0
    shares = [(value - darkest) / span for value in lightness]

    return [
        darken(
            sample_gradient(palette.background, share * TONE_LIGHTNESS / 2),
            max_luminance * (0.1 + 0.9 * share),
        )
        for share in shares
    ]


@lru_cache(maxsize=32)
def make_colors(background: Background, palette: Palette) -> list[Color]:
    """Work out the colour of every byte a pixel can have.

    Colours fade through the slide's own tones. Straight to black,
    yellow would turn into a muddy green.

    Args:
        background: The background.
        palette: The slide's colours.

    Returns:
        Every ink at every level of fading.
    """
    empty = get_empty_color(palette)
    inks = background.make_inks(palette)
    tones = make_tones(inks, palette)
    colors = []

    for level in range(FADE_LEVELS):
        share = level / (FADE_LEVELS - 1)

        for ink, tone in zip(inks, tones):
            color = mix(ink, tone, min(1.0, 1.5 * share))
            colors.append(mix(color, empty, share**1.5))

    return colors + [empty] * INKS


def combine(*layers: bytes) -> bytes:
    """Join layers that use different bits of each byte."""
    total = 0

    for layer in layers:
        total ^= int.from_bytes(layer, "big")

    return total.to_bytes(len(layers[0]), "big")


def make_table(get_ink: Callable[[float], int]) -> bytes:
    """Make a table that turns a position into an ink.

    Args:
        get_ink: Takes a position from 0 up to 1 and returns an ink.

    Returns:
        A table for `bytes.translate`.
    """
    return bytes(get_ink(index / 256) for index in range(256))


def to_byte(turns: float) -> int:
    """Return where in its cycle a number is, from 0 to 255."""
    return int(turns * 256) & 255


def fill_row(
    pixels: bytearray, width: int, y: int, left: float, right: float, ink: int
) -> None:
    """Draw a horizontal line. Does nothing outside the picture.

    Args:
        pixels: Where to draw.
        width: Number of columns.
        y: Row of pixels.
        left: First column.
        right: Column after the last.
        ink: What to draw with.
    """
    start = max(0, int(left))
    end = min(width, int(right))

    if start < end:
        row = y * width
        pixels[row + start : row + end] = bytes((ink,)) * (end - start)


def find_edges(bands: bytes, width: int) -> bytes:
    """Find pixels that differ from the one to the left or above.

    Args:
        bands: A number for every pixel.
        width: Number of columns.

    Returns:
        4 for pixels on an edge, and 0 for others.
    """
    whole = int.from_bytes(bands, "big")
    changes = (whole ^ (whole >> 8)) | (whole ^ (whole >> (8 * width)))
    edges = bytearray(
        changes.to_bytes(len(bands), "big").translate(b"\0" + b"\x04" * 255)
    )

    # The first row and column have nothing to compare with.

    edges[0::width] = edges[1::width] if width > 1 else edges[0::width]
    edges[:width] = edges[width : 2 * width]

    return bytes(edges)


@lru_cache(maxsize=8)
def make_burst_map(width: int, height_px: int) -> bytes:
    """Work out each pixel's place between nested starbursts."""
    size_px = get_size_px(width, height_px)
    rays = 8
    pixels = bytearray()

    for y_px in range(height_px):
        y = (y_px - height_px / 2 + 0.5) / size_px

        for x_px in range(width):
            x = (x_px - width / 2 + 0.5) / size_px
            radius = math.hypot(x, y) + 1e-4
            turns = math.atan2(y, x) / TURN_RAD + 0.05 * math.log(radius)
            position = turns * rays
            nearest = round(position)
            closeness = 1 - 2 * abs(position - nearest)
            length = 1.0 if nearest % 2 == 0 else 0.8
            edge = 0.52 + (length - 0.52) * closeness**1.4
            pixels.append(to_byte(math.log(radius / edge) * 0.85))

    return bytes(pixels)


def draw_burst(scene: Scene) -> bytes:
    """Draw Claude's starburst inside itself, growing forever."""
    cuts = (0.0, 0.22, 0.4, 0.62, 0.74, 0.88)

    def get_ink(position: float) -> int:
        place = (position - scene.phase) % 1.0

        return sum(place >= cut for cut in cuts) - 1

    table = make_table(get_ink)

    return make_burst_map(scene.width, scene.height_px).translate(table)


@lru_cache(maxsize=32)
def make_type_rows(words: str, scale: int, min_width: int) -> list[bytes]:
    """Draw a line of text over and over, side by side.

    Args:
        words: The text.
        scale: How many pixels wide each of the font's pixels is.
        min_width: How wide the result must at least be.

    Returns:
        Rows of 0 (empty) and 1 (text), with empty rows around them.
    """
    rows = font.make_pixels(words + "  ", 1)
    repeat_px = len(rows[0]) * scale
    repeats = min_width // repeat_px + 2
    empty = bytes(repeat_px * repeats)
    drawn = [
        b"".join(bytes((pixel,)) * scale for pixel in row) * repeats
        for row in rows
    ]

    return [empty, *drawn, empty]


def draw_echo(scene: Scene) -> bytes:
    """Draw rows of huge text that slide, sway and stretch."""
    width = scene.width
    height_px = scene.height_px
    bands = 4 if height_px < 40 else 5 if height_px < 90 else 6
    scale = max(1, round(height_px / bands / 5.5))
    words = scene.words
    repeat_px = font.get_unscaled_width_px(words + "  ") * scale
    rows = make_type_rows(words, scale, width + 8 * scale)
    sway_px = 0.8 * scale

    # Rows take turns being tall, like the bars of an equaliser.

    stretches = [
        1 + 0.42 * get_wave(scene.phase * 3 + band * 0.31)
        for band in range(bands)
    ]
    total = sum(stretches)
    pixels = bytearray()
    edge = 0.0

    for band, stretch in enumerate(stretches):
        top_px = round(edge)
        edge += stretch / total * height_px
        bottom_px = round(edge)
        slide = scene.phase if band % 2 == 0 else 1 - scene.phase
        start = round((slide + band * 0.37) % 1.0 * repeat_px)
        table = bytes((2 * (band % 3), 2 * (band % 3) + 1))
        table += bytes(254)

        for y_px in range(top_px, bottom_px):
            share = (y_px - top_px + 0.5) / max(1, bottom_px - top_px)
            row = rows[min(6, int(share * 7))]
            sway = get_wave(y_px / height_px + scene.phase * 2)
            left = start + round(sway_px * (1 + sway))
            pixels += row[left : left + width].translate(table)

    return bytes(pixels[: width * height_px])


@lru_cache(maxsize=8)
def make_hills(
    width: int, height_px: int, seed: int, weights: tuple[float, ...]
) -> bytes:
    """Work out how high a landscape is, with a hill per weight."""
    rng = random.Random(seed)
    values = weights or tuple(rng.random() for _ in range(12))
    hills = []

    for index, value in enumerate(values):
        x = (index + 0.5) / len(values) + rng.uniform(-0.03, 0.03)
        y = 0.5 + (0.38 if index % 2 else -0.38) * rng.uniform(0.5, 1.1)
        hills.append((x, y, 0.35 + 1.1 * value, rng.uniform(0.09, 0.15)))

    # Each part is a share for every column, and one for every row. They
    # multiply, which is much faster than working out every pixel.

    aspect = height_px / width
    columns = [(x + 0.5) / width for x in range(width)]
    rows = [(y + 0.5) / height_px for y in range(height_px)]
    parts = []

    for hill_x, hill_y, top, reach in hills:
        across = [math.exp(-(((x - hill_x) / reach) ** 2)) for x in columns]
        down = [
            top * math.exp(-(((y - hill_y) * aspect / reach) ** 2))
            for y in rows
        ]
        parts.append((across, down))

    for _ in range(3):
        x_rad = rng.uniform(-9, 9)
        y_rad = rng.uniform(-9, 9) * aspect
        start_rad = rng.uniform(0, TURN_RAD)

        for wave_x, wave_y in ((math.sin, math.cos), (math.cos, math.sin)):
            across = [wave_x(x * x_rad) for x in columns]
            down = [0.12 * wave_y(y * y_rad + start_rad) for y in rows]
            parts.append((across, down))

    pixels = bytearray()

    for y_px in range(height_px):
        total = [0.0] * width

        for across, down in parts:
            share = down[y_px]

            if abs(share) > 0.002:
                total = [
                    value + share * part for value, part in zip(total, across)
                ]

        pixels += bytes([int(value * 141) & 255 for value in total])

    return bytes(pixels)


def draw_contours(scene: Scene) -> bytes:
    """Draw a map whose contour lines flow down from the hills."""
    hills = make_hills(scene.width, scene.height_px, scene.seed, scene.weights)

    def get_band(position: float) -> int:
        return int((position + scene.phase) % 1.0 * 6)

    bands = hills.translate(make_table(get_band))
    tints = bands.translate(bytes((0, 1, 2, 3, 2, 1)) + bytes(250))

    return combine(tints, find_edges(bands, scene.width))


@dataclass(frozen=True)
class Flame:
    """One flame of a layer of fire.

    Attributes:
        x: Where it is, as a share of the screen.
        reach: How wide it is, as a share of the gap between flames.
        height: How tall it is, as a share of its layer.
        start: Where its sway and flicker start.
        beats: How often it flickers in a loop.
    """

    x: float
    reach: float
    height: float
    start: float
    beats: int


@lru_cache(maxsize=32)
def make_flames(seed: int, count: int) -> list[Flame]:
    """Spread flames along the bottom of the screen."""
    rng = random.Random(seed)

    return [
        Flame(
            (index + rng.uniform(0.3, 0.7)) / count,
            rng.uniform(0.75, 1.1),
            rng.uniform(0.6, 1.0),
            rng.random(),
            rng.choice((1, 2, 3)),
        )
        for index in range(-1, count + 1)
    ]


# Each layer of fire: its height as a share of the screen, and how many
# flames there are across it, from back to front.
FIRE_LAYERS = ((0.98, 5), (0.78, 6), (0.57, 7), (0.37, 8))


def draw_fire(scene: Scene) -> bytes:
    """Draw layers of flames that look cut from paper."""
    width = scene.width
    height_px = scene.height_px
    pixels = bytearray(width * height_px)
    stretch = clamp(width / height_px / 1.6, 0.5, 2.0)
    phase = scene.phase

    for layer, (share, base_count) in enumerate(FIRE_LAYERS):
        count = max(3, round(base_count * stretch))

        for flame in make_flames(scene.seed * 31 + layer, count):
            flicker = get_wave(phase * flame.beats + flame.start)

            # Flames are taller at the sides, around the text.
            side = min(1.0, abs(2 * flame.x - 1))
            tall_px = flame.height * share * (0.86 + 0.14 * flicker)
            tall_px *= height_px * (0.68 + 0.5 * side * side)
            half_px = flame.reach * width / count * 0.62
            first = max(0, int(height_px - tall_px))

            for y_px in range(first, height_px):
                rise = min(1.0, (height_px - y_px) / tall_px)

                # Round at the foot, with a long curl at the tip.
                body = math.sin(math.pi * (1 - rise) ** 0.62 * 0.72)
                half = half_px * body * (0.55 + 0.45 * (1 - rise))
                bend = get_wave(rise * 0.9 - 2 * phase + flame.start)
                x = flame.x * width + half_px * 0.75 * rise * bend

                if half >= 0.5:
                    fill_row(
                        pixels,
                        width,
                        y_px,
                        round(x - half),
                        round(x + half),
                        layer + 1,
                    )

        foot_px = round(share * height_px * 0.1)

        for y_px in range(height_px - foot_px, height_px):
            fill_row(pixels, width, y_px, 0, width, layer + 1)

    rng = random.Random(scene.seed)

    for _ in range(max(8, width // 5)):
        x = rng.random()
        rise = (rng.random() + phase * rng.choice((1, 2))) % 1.0
        left = (x + 0.012 * get_wave(rise * 2 + x)) * width
        y_px = int((1 - rise) * height_px)
        fill_row(pixels, width, y_px, left, left + 1 + (rise < 0.4), 5)

    return bytes(pixels)


def fill_disc(
    pixels: bytearray,
    width: int,
    rows: range,
    center: tuple[float, float],
    radius_px: float,
    ink: int,
    right: float = 1.0,
) -> None:
    """Draw a disc or a crescent, inside some rows.

    Args:
        pixels: Where to draw.
        width: Number of columns.
        rows: The rows of pixels it can cover.
        center: Its column and row.
        radius_px: Its size.
        ink: What to draw with.
        right: Where its right edge is, from -1 for where its left edge
            is to 1 for a whole disc.
    """
    x, y = center
    first = max(rows.start, int(y - radius_px))
    last = min(rows.stop, int(y + radius_px) + 1)

    for row in range(first, last):
        squared = radius_px * radius_px - (row - y) ** 2

        if squared > 0:
            half_px = math.sqrt(squared)
            fill_row(
                pixels,
                width,
                row,
                round(x - half_px),
                round(x + right * half_px),
                ink,
            )


def draw_orbit(scene: Scene) -> bytes:
    """Draw the sun and the moon chasing each other over the sea."""
    width = scene.width
    height_px = scene.height_px
    size_px = get_size_px(width, height_px)
    horizon = int(height_px * 0.74)
    sky = range(horizon)
    pixels = bytearray(width * height_px)
    rng = random.Random(scene.seed)

    for _ in range(max(6, width * horizon // 60)):
        x = rng.randrange(width)
        y_px = rng.randrange(max(1, horizon))
        is_lit = get_wave(scene.phase * rng.choice((2, 3)) + rng.random())
        fill_row(pixels, width, y_px, x, x + 1, 7 if is_lit > 0 else 0)

    turn = scene.phase + 0.1

    def get_place(turns: float) -> tuple[float, float]:
        angle_rad = turns * TURN_RAD

        return (
            width * (0.5 - 0.45 * math.cos(angle_rad)),
            horizon - horizon * 0.8 * math.sin(angle_rad),
        )

    sun = get_place(turn)
    moon = get_place(turn + 0.5)

    fill_disc(pixels, width, sky, moon, 0.6 * size_px, 1)
    fill_disc(pixels, width, sky, moon, 0.36 * size_px, 2)

    for radius, ink in ((1.3, 1), (0.9, 2), (0.6, 3), (0.36, 4), (0.2, 5)):
        fill_disc(pixels, width, sky, sun, radius * size_px, ink)

    fill_disc(pixels, width, sky, moon, 0.24 * size_px, 7, right=-0.5)

    sea_rows = height_px - horizon

    for row in range(sea_rows):
        depth = row / max(1, sea_rows)
        y_px = horizon + row
        fill_row(pixels, width, y_px, 0, width, 6 if row % 4 < 3 else 0)
        ripple = 0.55 + 0.45 * get_wave(row * 0.37 + scene.phase * 4)

        for (x, y), ink in ((sun, 4), (moon, 7)):
            shine = clamp((horizon + 0.1 * size_px - y) / (0.3 * size_px))
            half_px = size_px * (0.12 + 0.2 * depth) * ripple * shine

            if half_px >= 1 and row % 2 == 0:
                fill_row(pixels, width, y_px, x - half_px, x + half_px, ink)

    return bytes(pixels)


# Widths of words on each line of made-up code, and how far it is
# indented, all in units.
CODE_LINES = (
    (0, (5, 11, 5)),
    (2, (4, 8, 6)),
    (4, (6, 12)),
    (4, (9, 4, 5)),
    (2, (7, 5)),
    (0, (3,)),
    (0, (6, 8, 6)),
    (2, (3, 12, 3)),
    (2, (9, 6)),
    (0, (5, 4)),
)


def draw_code(scene: Scene) -> bytes:
    """Draw panes of code that type themselves and scroll up."""
    width = scene.width
    height_px = scene.height_px
    unit_px = max(1, round(get_size_px(width, height_px) / 44))
    bar_px = 2 * unit_px + unit_px // 2
    line_px = bar_px + 2 * unit_px
    panes = max(2, math.ceil(width / (27 * unit_px)))
    pixels = bytearray(width * height_px)
    count = len(CODE_LINES)

    for pane in range(panes):
        left = pane * width // panes + 2 * unit_px
        right = (pane + 1) * width // panes - unit_px
        speed = 1 + pane % 2
        scrolled = (scene.phase * speed + pane * 0.37) * count * line_px

        for index in range(height_px // line_px + 2):
            line = int(scrolled // line_px) + index
            y_px = int(line * line_px - scrolled)
            indent, words = CODE_LINES[(line + pane * 7) % count]

            # Lines are typed while they're near the bottom.
            risen = (height_px - y_px) / (line_px * 3.2)
            typed_px = clamp(risen) * 30 * unit_px
            x = left + indent * unit_px
            is_new = risen < 1

            for place, word in enumerate(words):
                length_px = min(word * unit_px, left + typed_px - x)
                ink = 5 if is_new else 1 + (place + line % count + pane) % 4

                for row in range(max(0, y_px), min(height_px, y_px + bar_px)):
                    fill_row(
                        pixels, width, row, x, min(right, x + length_px), ink
                    )

                x += (word + 1) * unit_px

    return bytes(pixels)


@lru_cache(maxsize=8)
def make_mirror_maps(width: int, height_px: int) -> tuple[bytes, bytes, bytes]:
    """Fold the screen into a kaleidoscope.

    Returns:
        Each pixel's column and row after folding, and its distance from
        the middle.
    """
    size_px = get_size_px(width, height_px)
    wedge_rad = TURN_RAD / 8
    columns = bytearray()
    rows = bytearray()
    rings = bytearray()

    for y_px in range(height_px):
        y = (y_px - height_px / 2 + 0.5) / size_px

        for x_px in range(width):
            x = (x_px - width / 2 + 0.5) / size_px
            radius = math.hypot(x, y)
            angle_rad = math.atan2(y, x) % wedge_rad
            angle_rad = abs(angle_rad - wedge_rad / 2) + 0.35
            columns.append(to_byte(radius * math.cos(angle_rad) * 1.9))
            rows.append(to_byte(radius * math.sin(angle_rad) * 2.4))
            rings.append(to_byte(radius * 1.15))

    return bytes(columns), bytes(rows), bytes(rings)


def draw_kaleidoscope(scene: Scene) -> bytes:
    """Draw mirrored shapes that slide through each other."""
    columns, rows, rings = make_mirror_maps(scene.width, scene.height_px)
    phase = scene.phase
    wide = 0.5 + 0.12 * get_wave(phase)

    return combine(
        columns.translate(
            make_table(lambda place: int((place - phase) % 1.0 < wide))
        ),
        rows.translate(
            make_table(lambda place: 2 * int((place + phase) % 1.0 < 0.42))
        ),
        rings.translate(
            make_table(lambda place: 4 * int((place - phase) % 1.0 < 0.17))
        ),
    )


@lru_cache(maxsize=8)
def make_cube_maps(width: int, height_px: int) -> tuple[bytes, bytes]:
    """Cover the screen with cubes.

    Returns:
        Where each pixel's cube is in a wave, and which side of the cube
        the pixel is on.
    """
    size_px = get_size_px(width, height_px)
    half_px = 2 * max(2, round(size_px / 16))
    quarter_px = half_px // 2
    places = bytearray()
    sides = bytearray()

    for y_px in range(height_px):
        for x_px in range(width):
            x = x_px - width / 2 + half_px * 40.5
            y = y_px - height_px / 2 + quarter_px * 200
            row = int(y // (3 * quarter_px))
            shifted = x - (row % 2) * half_px
            column = int(shifted // (2 * half_px))
            inner_x = shifted - column * 2 * half_px - half_px
            inner_y = y - row * 3 * quarter_px
            slope = abs(inner_x) / 2

            # The top corner of a row belongs to cubes of the row above.
            if inner_y < slope:
                row -= 1
                step = -1 if row % 2 else 0
                column += step + (inner_x > 0)
                inner_x += -half_px if inner_x > 0 else half_px
                inner_y += 3 * quarter_px
                slope = abs(inner_x) / 2

            is_top = inner_y < 2 * quarter_px - slope
            side = 0 if is_top else 1 if inner_x < 0 else 2
            center = column * 2 + row % 2
            spread = math.hypot(center - 40.5, (row - 66.7) * 1.5)
            places.append(to_byte(spread * 0.17))
            sides.append(side)

    return bytes(places), bytes(sides)


def draw_cubes(scene: Scene) -> bytes:
    """Draw stacked cubes that light up in waves."""
    places, sides = make_cube_maps(scene.width, scene.height_px)
    lights = (0, 1, 2, 1)
    waves = places.translate(
        make_table(
            lambda place: 4 * lights[int((place - scene.phase * 2) % 1 * 4)]
        )
    )
    table = bytearray(256)

    for light in range(3):
        for side in range(3):
            # Tops are the brightest and right sides the darkest.
            table[light * 4 + side] = min(6, light * 2 + 2 - side)

    return combine(waves, sides).translate(bytes(table))


def get_inks(*names: str) -> Callable[[Palette], tuple[Color, ...]]:
    """Return a function that looks up inks in a palette.

    Args:
        names: Where each ink comes from: "b0" to "b2" for the
            background, "g0" to "g2" for big text, or "a" for the
            accent. Two can be mixed, like "b1+a", which is mostly the
            first.

    Returns:
        The function.
    """

    def look_up(palette: Palette, name: str) -> Color:
        if name == "a":
            return palette.accent

        colors = palette.background if name[0] == "b" else palette.big

        return colors[int(name[1])]

    def make(palette: Palette) -> tuple[Color, ...]:
        inks = []

        for name in names:
            parts = [look_up(palette, part) for part in name.split("+")]
            inks.append(mix(parts[0], parts[-1], 0.35))

        return tuple(inks + inks[-1:] * (INKS - len(inks)))

    return make


BURST = Background(
    draw_burst, get_inks("b0", "b1", "b2", "a", "g2", "b1"), 4.0
)
ECHO = Background(
    draw_echo, get_inks("b0", "a", "b1", "g1", "b2", "b0"), 20.0, 10
)
CONTOURS = Background(
    draw_contours,
    get_inks("b0", "b0+b1", "b1", "b1+b2", "a", "a", "a", "a"),
    steps_per_sec=12,
)
FIRE = Background(
    draw_fire, get_inks("b0", "b1", "b1+b2", "b2", "a", "g1"), 4.0
)
ORBIT = Background(
    draw_orbit,
    get_inks("b0", "b1", "b2", "b2+g0", "g0", "g2", "b1+b0", "a"),
)
CODE = Background(draw_code, get_inks("b0", "b1", "b2", "a", "g2", "g1"))
KALEIDOSCOPE = Background(
    draw_kaleidoscope,
    get_inks("b0", "b1", "b2", "a", "b1", "g0", "b2+a", "b0"),
)
CUBES = Background(
    draw_cubes, get_inks("b0", "b1", "b0+b1", "b2", "b1+b2", "a", "a+g1"), 4.0
)


def fill_gaps(extents: Sequence[Extent]) -> list[Extent]:
    """Join up rows of text that have empty rows between them.

    Args:
        extents: Where each row has text.

    Returns:
        The same, where gaps are as wide as the narrower text around.
    """
    filled = list(extents)
    last_y = -1
    last = None

    for y, extent in enumerate(extents):
        if extent is None:
            continue

        if last is not None and last_y < y - 1:
            left = max(last[0], extent[0])
            right = min(last[1], extent[1])

            if left < right:
                gap = y - last_y - 1
                filled[last_y + 1 : y] = [(left, right)] * gap

        last_y = y
        last = extent

    return filled


def get_distances_px(starts: Sequence[Sequence[bool]]) -> list[list[float]]:
    """Work out how far each pixel is from the nearest chosen one.

    Args:
        starts: Rows that say which pixels are chosen.

    Returns:
        Rows of distances, which are big if none are chosen.
    """
    far = 999.0
    width = len(starts[0])
    distances = [
        [0.0 if is_start else far for is_start in row] for row in starts
    ]

    # Distances spread down the rows, and then back up.
    for rows in (distances, distances[::-1]):
        above = [far] * (width + 2)

        for row in rows:
            left = far

            for x, distance in enumerate(row):
                left = min(
                    distance,
                    left + 1,
                    above[x] + 1.4,
                    above[x + 1] + 1,
                    above[x + 2] + 1.4,
                )
                row[x] = left

            right = far

            for x in range(width - 1, -1, -1):
                right = min(row[x], right + 1)
                row[x] = right

            above = [far, *row, far]

    return distances


@lru_cache(maxsize=32)
def make_fade(extents: tuple[Extent, ...], width: int) -> bytes:
    """Work out how faded each pixel is, so that text is readable.

    Args:
        extents: Where each row of pixels has text.
        width: Number of columns.

    Returns:
        The level of fading of each pixel, times the number of inks.
    """
    height_px = len(extents)
    scale = clamp(get_size_px(width, height_px) / 48, 0.8, 3.0)
    is_text = [[False] * width for _ in extents]

    for row, extent in zip(is_text, fill_gaps(extents)):
        if extent is not None:
            left, right = extent
            row[left:right] = [True] * (right - left)

    start_px = FADE_START_PX * scale
    reach_px = (FADE_END_PX - FADE_START_PX) * scale
    last_level = FADE_LEVELS - 1

    return bytes(
        INKS
        * round(
            last_level * (1 - ease_both((distance_px - start_px) / reach_px))
        )
        for row in get_distances_px(is_text)
        for distance_px in row
    )


@lru_cache(maxsize=4)
def draw_scene(draw: Callable[[Scene], bytes], scene: Scene) -> bytes:
    """Draw a background, or reuse it if nothing has changed."""
    return draw(scene)


def get_steps_per_sec(background: Background) -> int:
    """Return how often to redraw a background.

    Over a remote connection, which can be slow, that's less often.
    """
    if os.environ.get("SSH_CONNECTION"):
        return min(background.steps_per_sec, REMOTE_STEPS_PER_SEC)

    return background.steps_per_sec


def get_phase(background: Background, elapsed_sec: float, words: str) -> float:
    """Return how far a background's loop is, in whole steps.

    Args:
        background: The background.
        elapsed_sec: Time since the slide appeared.
        words: Text that some backgrounds draw.

    Returns:
        The share of the loop, from 0 up to 1.
    """
    stretch = 1.0

    if background.loop_letters:
        stretch = max(1.0, len(words) / background.loop_letters)

    steps_per_sec = get_steps_per_sec(background)
    steps = round(background.loop_sec * stretch * steps_per_sec)

    return int(elapsed_sec * steps_per_sec) % steps / steps


def paint(canvas: Canvas, pixels: bytes, colors: Sequence[Color]) -> None:
    """Fill a frame with pixels, two to a cell.

    Args:
        canvas: Where to draw.
        pixels: A byte for every pixel, row by row.
        colors: The colour of every byte.
    """
    width = canvas.width
    get_color = colors.__getitem__

    for y in range(canvas.height):
        start = 2 * y * width
        upper = pixels[start : start + width]
        lower = pixels[start + width : start + 2 * width]
        canvas.backgrounds[y] = list(map(get_color, lower))

        if upper == lower:
            continue

        canvas.foregrounds[y][:] = map(get_color, upper)
        canvas.chars[y][:] = [
            " " if one == other else "▀" for one, other in zip(upper, lower)
        ]


def draw_dots(canvas: Canvas, pixels: bytes) -> None:
    """Hint at a background without colour, away from text.

    Args:
        canvas: Where to draw.
        pixels: A byte for every pixel, row by row.
    """
    width = canvas.width

    for y in range(0, canvas.height, 2):
        for x in range(y % 4, width, 4):
            value = pixels[2 * y * width + x]

            # Faded pixels are near text.
            if value < INKS and value % 4 >= 2:
                canvas.put(x, y, "·")


def draw(
    canvas: Canvas,
    background: Background,
    palette: Palette,
    elapsed_sec: float,
    seed: int,
    words: str,
    weights: tuple[float, ...],
    extents: Sequence[Extent],
    has_controls: bool,
) -> None:
    """Draw a moving background.

    Args:
        canvas: Where to draw.
        background: The background.
        palette: The slide's colours.
        elapsed_sec: Time since the slide appeared.
        seed: The same seed gives the same picture.
        words: Text that some backgrounds draw.
        weights: Numbers that shape some backgrounds.
        extents: Where each row of cells has text.
        has_controls: Whether the first and last rows have text too.
    """
    if canvas.is_mono:
        # Without colour, only slow dots move.
        elapsed_sec = math.floor(elapsed_sec * 2) / 2

    width = canvas.width
    phase = get_phase(background, max(0.0, elapsed_sec), words)
    scene = Scene(width, 2 * canvas.height, phase, seed, words, weights)
    fade = make_fade(tuple(e for e in extents for _ in range(2)), width)

    if has_controls:
        row = bytes((INKS * EMPTY_LEVEL,)) * (2 * width)
        fade = row + fade[2 * width : -2 * width] + row

    pixels = combine(draw_scene(background.draw, scene), fade)

    if canvas.is_mono:
        draw_dots(canvas, pixels)

        return

    paint(canvas, pixels, make_colors(background, palette))


def draw_still(
    background: Background,
    palette: Palette,
    width: int,
    seed: int,
    words: str,
    weights: tuple[float, ...],
    extents: tuple[Extent, ...],
) -> list[list[Color]]:
    """Draw a background that doesn't move, for a picture.

    Args:
        background: The background.
        palette: The picture's colours.
        width: Number of columns.
        seed: The same seed gives the same picture.
        words: Text that some backgrounds draw.
        weights: Numbers that shape some backgrounds.
        extents: Where each row of pixels has text.

    Returns:
        Rows of colours.
    """
    phase = get_phase(background, STILL_SEC, words)
    scene = Scene(width, len(extents), phase, seed, words, weights)
    pixels = combine(background.draw(scene), make_fade(extents, width))
    colors = make_colors(background, palette)

    return [
        [colors[value] for value in pixels[start : start + width]]
        for start in range(0, len(pixels), width)
    ]
