"""Draws pixel art, and turns it into an image file."""

from __future__ import annotations

import struct
import zlib
from typing import TYPE_CHECKING, Final

from . import font
from .canvas import BLACK, mix, sample_gradient

if TYPE_CHECKING:
    from collections.abc import Sequence

    from .backgrounds import Extent
    from .canvas import Color

# Pixels of the pixel art, each of which is a square of real pixels. The
# real size is 1080 by 1920, like a story on Instagram and other apps.

WIDTH = 216
HEIGHT = 384
PIXEL_SIZE = 5


class Picture:
    """Pixel art, drawn in memory.

    Attributes:
        pixels: Rows of colours.
    """

    pixels: Final[list[list[Color]]]

    def __init__(self, color: Color) -> None:
        """Fill the picture with one colour."""
        self.pixels = [[color] * WIDTH for _ in range(HEIGHT)]

    def get_extents(self, color: Color) -> tuple[Extent, ...]:
        """Find where each row has something on it.

        Args:
            color: The colour of nothing.

        Returns:
            The first column with something and the column after the
            last, or None, for each row.
        """
        extents = []

        for row in self.pixels:
            columns = [x for x, pixel in enumerate(row) if pixel != color]
            extents.append((columns[0], columns[-1] + 1) if columns else None)

        return tuple(extents)

    def put_behind(
        self, rows: Sequence[Sequence[Color]], color: Color
    ) -> None:
        """Draw behind everything that is on the picture.

        Args:
            rows: What to draw.
            color: The colour of nothing.
        """
        self.pixels[:] = [
            [
                below if pixel == color else pixel
                for pixel, below in zip(row, below_row)
            ]
            for row, below_row in zip(self.pixels, rows)
        ]

    def fill(
        self, left: int, top: int, width: int, height: int, color: Color
    ) -> None:
        """Draw a rectangle."""
        for row in self.pixels[top : top + height]:
            row[left : left + width] = [color] * width

    def shade(self, left: int, top: int, width: int, height: int) -> None:
        """Darken a rectangle."""
        for row in self.pixels[top : top + height]:
            row[left : left + width] = [
                mix(color, BLACK, 0.42) for color in row[left : left + width]
            ]

    def text(
        self,
        left: int,
        top: int,
        text: str,
        scale: int,
        colors: Sequence[Color],
    ) -> None:
        """Draw a line of text.

        Args:
            left: First column.
            top: First row.
            text: The text.
            scale: Size of the text.
            colors: Gradient from left to right.
        """
        layers = font.make_layers(font.make_pixels(text, scale), scale >= 2)
        width = len(layers[0])

        for y, row in enumerate(layers, top):
            for index, layer in enumerate(row):
                x = left + index

                if not (0 <= x < WIDTH and 0 <= y < HEIGHT):
                    continue

                if layer == font.SHADOW:
                    self.pixels[y][x] = mix(self.pixels[y][x], BLACK, 0.55)
                elif layer == font.INK:
                    color = sample_gradient(colors, index / width)
                    self.pixels[y][x] = color

    def center(
        self, top: int, text: str, scale: int, colors: Sequence[Color]
    ) -> None:
        """Draw a line of text in the middle.

        Args:
            top: First row.
            text: The text.
            scale: Size of the text.
            colors: Gradient from left to right.
        """
        left = (WIDTH - font.get_width(text, scale)) // 2
        self.text(left, top, text, scale, colors)

    def encode(self) -> bytes:
        """Return the picture as a PNG file."""
        rows = []

        for row in self.pixels:
            # Each row starts with its filter, which is none.
            line = b"\0" + b"".join(bytes(color) * PIXEL_SIZE for color in row)
            rows.append(line * PIXEL_SIZE)

        header = struct.pack(
            ">IIBBBBB", WIDTH * PIXEL_SIZE, HEIGHT * PIXEL_SIZE, 8, 2, 0, 0, 0
        )

        return (
            b"\x89PNG\r\n\x1a\n"
            + make_chunk(b"IHDR", header)
            + make_chunk(b"IDAT", zlib.compress(b"".join(rows), 9))
            + make_chunk(b"IEND", b"")
        )


def make_chunk(kind: bytes, content: bytes) -> bytes:
    """Return a piece of a PNG file, with its length and checksum."""
    checksum = zlib.crc32(kind + content)

    return (
        struct.pack(">I", len(content))
        + kind
        + content
        + struct.pack(">I", checksum)
    )
