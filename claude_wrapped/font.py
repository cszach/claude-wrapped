"""Big text, drawn from a font that is 5 pixels tall.

Each cell holds two pixels, one above the other (▀ ▄ █). That makes
pixels roughly square, so the font can grow by whole numbers to fit any
width.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .canvas import BLACK, mix

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from .canvas import Canvas, Color

PATTERNS = {
    "A": ".###./#...#/#####/#...#/#...#",
    "B": "####./#...#/####./#...#/####.",
    "C": ".####/#..../#..../#..../.####",
    "D": "####./#...#/#...#/#...#/####.",
    "E": "#####/#..../####./#..../#####",
    "F": "#####/#..../####./#..../#....",
    "G": ".####/#..../#..##/#...#/.####",
    "H": "#...#/#...#/#####/#...#/#...#",
    "I": "###/.#./.#./.#./###",
    "J": "..###/...#./...#./#..#./.##..",
    "K": "#...#/#..#./###../#..#./#...#",
    "L": "#..../#..../#..../#..../#####",
    "M": "#...#/##.##/#.#.#/#...#/#...#",
    "N": "#...#/##..#/#.#.#/#..##/#...#",
    "O": ".###./#...#/#...#/#...#/.###.",
    "P": "####./#...#/####./#..../#....",
    "Q": ".###./#...#/#.#.#/#..#./.##.#",
    "R": "####./#...#/####./#..#./#...#",
    "S": ".####/#..../.###./....#/####.",
    "T": "#####/..#../..#../..#../..#..",
    "U": "#...#/#...#/#...#/#...#/.###.",
    "V": "#...#/#...#/#...#/.#.#./..#..",
    "W": "#...#/#...#/#.#.#/##.##/#...#",
    "X": "#...#/.#.#./..#../.#.#./#...#",
    "Y": "#...#/.#.#./..#../..#../..#..",
    "Z": "#####/...#./..#../.#.../#####",
    "0": ".###./#..##/#.#.#/##..#/.###.",
    "1": ".#./##./.#./.#./###",
    "2": "####./....#/.###./#..../#####",
    "3": "####./....#/.###./....#/####.",
    "4": "#..#./#..#./#####/...#./...#.",
    "5": "#####/#..../####./....#/####.",
    "6": ".###./#..../####./#...#/.###.",
    "7": "#####/....#/...#./..#../..#..",
    "8": ".###./#...#/.###./#...#/.###.",
    "9": ".###./#...#/.####/....#/.###.",
    " ": ".../.../.../.../...",
    ".": "././././#",
    ",": "../../../.#/#.",
    "!": "#/#/#/./#",
    "?": "###./...#/.##./..../.#..",
    "-": ".../.../###/.../...",
    "_": "..../..../..../..../####",
    "+": ".../.#./###/.#./...",
    ":": "./#/./#/.",
    "%": "##..#/##.#./..#../.#.##/#..##",
    "/": "....#/...#./..#../.#.../#....",
    "'": "#/#/././.",
    '"': "#.#/#.#/.../.../...",
    "#": ".#.#./#####/.#.#./#####/.#.#.",
}
GLYPHS = {char: rows.split("/") for char, rows in PATTERNS.items()}
ROWS_PX = 5

# What a pixel can hold.

EMPTY = 0
SHADOW = 1
INK = 2


def is_supported(text: str) -> bool:
    """Return whether the font has every character in some text."""
    return all(char in GLYPHS for char in text.upper())


def normalize(text: str) -> str:
    """Replace characters the font lacks with the closest it has."""
    chars = []

    for char in text.upper():
        if char in GLYPHS:
            chars.append(char)
        elif char in "–—~":
            chars.append("-")
        elif char in "@&*()[]{}<>=|\\`^$;":
            chars.append(" ")
        else:
            chars.append("?")

    return "".join(chars)


def get_unscaled_width_px(text: str) -> int:
    """Return the width of a line of text at scale 1."""
    normalized = normalize(text)
    glyphs_px = sum(len(GLYPHS[char][0]) for char in normalized)
    gaps_px = max(0, len(normalized) - 1)

    return glyphs_px + gaps_px


def get_width(text: str, scale: int) -> int:
    """Return how many columns text takes up, without its shadow."""
    return get_unscaled_width_px(text) * scale


def get_height(scale: int) -> int:
    """Return how many rows a line of text takes up, with its shadow."""
    shadow_px = 1 if scale >= 2 else 0

    return (ROWS_PX * scale + shadow_px + 1) // 2


def fit(
    lines: Sequence[str], max_width: int, max_height: int, max_scale: int = 4
) -> int:
    """Find the biggest size at which lines of text fit.

    Args:
        lines: The lines, which will have a blank row between them.
        max_width: Number of columns there's room for.
        max_height: Number of rows there's room for.
        max_scale: The biggest size allowed.

    Returns:
        The size, or 0 if none fits.
    """
    width_px = max(get_unscaled_width_px(line) for line in lines)

    for scale in range(max_scale, 0, -1):
        height = len(lines) * get_height(scale) + len(lines) - 1
        shadow_px = 1 if scale >= 2 else 0

        if width_px * scale + shadow_px <= max_width and height <= max_height:
            return scale

    return 0


def make_pixels(text: str, scale: int) -> list[list[bool]]:
    """Work out which pixels a line of text covers.

    Args:
        text: The text.
        scale: Size of the text.

    Returns:
        Rows of pixels.
    """
    rows: list[list[bool]] = [[] for _ in range(ROWS_PX)]

    for index, char in enumerate(normalize(text)):
        for row, pattern in zip(rows, GLYPHS[char]):
            if index > 0:
                row.append(False)

            row.extend(pixel == "#" for pixel in pattern)

    scaled = []

    for row in rows:
        wide = [pixel for pixel in row for _ in range(scale)]
        scaled.extend(list(wide) for _ in range(scale))

    return scaled


def make_layers(
    pixels: Sequence[Sequence[bool]], has_shadow: bool
) -> list[list[int]]:
    """Work out where some pixels have ink and shadow.

    Args:
        pixels: Rows of pixels.
        has_shadow: Whether to add a shadow below and to the right.

    Returns:
        Rows of EMPTY, SHADOW or INK. There's an even number of rows.
    """
    shadow_px = 1 if has_shadow else 0
    width_px = len(pixels[0]) + shadow_px
    height_px = len(pixels) + shadow_px
    height_px += height_px % 2
    layers = [[EMPTY] * width_px for _ in range(height_px)]

    if has_shadow:
        for y_px, row in enumerate(pixels):
            for x_px, is_ink in enumerate(row):
                if is_ink:
                    layers[y_px + 1][x_px + 1] = SHADOW

    for y_px, row in enumerate(pixels):
        for x_px, is_ink in enumerate(row):
            if is_ink:
                layers[y_px][x_px] = INK

    return layers


def draw(
    canvas: Canvas,
    left: int,
    top: int,
    text: str,
    scale: int,
    get_color: Callable[[int, int, int], Color],
    alpha: float = 1.0,
) -> None:
    """Draw one line of big text.

    Args:
        canvas: Where to draw.
        left: First column.
        top: First row.
        text: The text.
        scale: Size of the text.
        get_color: Takes a column and row of the text, and its number of
            columns. Returns the colour there.
        alpha: How solid the text is, from 0 to 1.
    """
    has_shadow = scale >= 2 and not canvas.is_mono
    layers = make_layers(make_pixels(text, scale), has_shadow)
    draw_layers(canvas, left, top, layers, get_color, alpha)


def draw_layers(
    canvas: Canvas,
    left: int,
    top: int,
    layers: Sequence[Sequence[int]],
    get_color: Callable[[int, int, int], Color],
    alpha: float = 1.0,
) -> None:
    """Draw ink and shadow, two pixels to a cell.

    Args:
        canvas: Where to draw.
        left: First column.
        top: First row.
        layers: Rows of EMPTY, SHADOW or INK.
        get_color: Takes a column and row, and the number of columns.
            Returns the colour there.
        alpha: How solid it is, from 0 to 1.
    """
    width = len(layers[0])

    for row in range(len(layers) // 2):
        pairs = zip(layers[2 * row], layers[2 * row + 1])

        for column, (upper, lower) in enumerate(pairs):
            x = left + column
            y = top + row

            if upper == lower == EMPTY or not canvas.contains(x, y):
                continue

            base = canvas.get_background(x, y)
            colors = {
                SHADOW: mix(base, mix(base, BLACK, 0.55), alpha),
                INK: mix(base, get_color(column, row, width), alpha),
            }

            if upper == lower:
                canvas.put(x, y, "█", colors[upper])
            elif lower == EMPTY:
                canvas.put(x, y, "▀", colors[upper])
            elif upper == EMPTY:
                canvas.put(x, y, "▄", colors[lower])
            else:
                canvas.put(x, y, "▀", colors[upper], colors[lower])
