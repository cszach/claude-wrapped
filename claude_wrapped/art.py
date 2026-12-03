"""Decoration: starbursts, confetti and backdrops."""

from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

from .canvas import mix, sample_gradient

if TYPE_CHECKING:
    from collections.abc import Sequence

    from .canvas import Canvas, Color


GRADIENT_STEPS = 48
CONFETTI_SEC = 3.0
CONFETTI_SEED = 104729
CONFETTI_CHARS = "▪●◆▴✦*▬"
CONFETTI_COLORS = [
    (255, 94, 138),
    (255, 209, 102),
    (61, 245, 255),
    (200, 255, 61),
    (255, 138, 61),
    (190, 140, 255),
    (255, 255, 255),
]


def draw_backdrop(canvas: Canvas, colors: Sequence[Color]) -> None:
    """Draw a gradient that mostly runs from top to bottom.

    It has few steps, so that cells in a row often share a colour.

    Args:
        canvas: Where to draw.
        colors: The gradient's colours.
    """
    last_step = GRADIENT_STEPS - 1
    steps = [
        sample_gradient(colors, index / last_step)
        for index in range(GRADIENT_STEPS)
    ]

    for y, row in enumerate(canvas.backgrounds):
        y_share = y / max(1, canvas.height - 1)

        for x in range(canvas.width):
            x_share = x / max(1, canvas.width - 1)
            position = y_share * 0.72 + x_share * 0.28
            row[x] = steps[min(last_step, int(position * GRADIENT_STEPS))]


def draw_confetti(canvas: Canvas) -> None:
    """Scatter confetti, which has fallen and swayed for a while."""
    width = canvas.width
    height = canvas.height
    rng = random.Random(CONFETTI_SEED + width * 17 + height)

    for _ in range(max(6, width * height // 45)):
        x = rng.uniform(0, width)
        y = rng.random() * height + rng.uniform(2.0, 7.0) * CONFETTI_SEC
        x += math.sin(CONFETTI_SEC * 1.3 + rng.uniform(0, 6.28)) * 2.0
        char = rng.choice(CONFETTI_CHARS)
        color = rng.choice(CONFETTI_COLORS)
        canvas.put(int(x) % width, int(y % height), char, color, alpha=0.85)


def make_spark(
    radius_px: int, elapsed_sec: float, rays: int
) -> list[list[float]]:
    """Work out which pixels a starburst covers.

    Args:
        radius_px: Distance from its centre to its longest tips.
        elapsed_sec: Time since the slide appeared.
        rays: Number of rays.

    Returns:
        The brightness of every pixel. Empty pixels are 0.
    """
    size_px = 2 * radius_px + 1
    thickness_px = max(0.7, radius_px * 0.1)
    ray_angle_rad = 2 * math.pi / rays
    pixels = [[0.0] * size_px for _ in range(size_px + 1)]

    for y_px in range(-radius_px, radius_px + 1):
        for x_px in range(-radius_px, radius_px + 1):
            distance_px = math.hypot(x_px, y_px)

            if distance_px > radius_px + 0.3:
                continue

            position = math.atan2(y_px, x_px) / (2 * math.pi) * rays
            nearest = round(position)
            is_short = nearest % rays % 2 == 1
            offset_rad = abs(position - nearest) * ray_angle_rad

            # Short and long rays take turns growing and shrinking.

            phase_rad = math.pi if is_short else 0.0
            growth = 0.92 + 0.08 * math.sin(elapsed_sec * 1.6 + phase_rad)
            length_px = radius_px * (0.68 if is_short else 1.0) * growth

            is_core = distance_px < radius_px * 0.2
            spread_px = distance_px * math.sin(min(offset_rad, 1.5))
            is_ray = distance_px <= length_px and spread_px <= thickness_px

            if is_core or is_ray:
                brightness = 1.0 - 0.55 * distance_px / max(1, radius_px)
                pixels[y_px + radius_px][x_px + radius_px] = brightness

    return pixels


def draw_spark(
    canvas: Canvas,
    left: int,
    top: int,
    radius_px: int,
    elapsed_sec: float,
    colors: Sequence[Color],
    alpha: float,
) -> None:
    """Draw Claude's starburst, two pixels to a cell.

    Args:
        canvas: Where to draw.
        left: First column.
        top: First row.
        radius_px: Distance from its centre to its longest tips.
        elapsed_sec: Time since the slide appeared.
        colors: Gradient from the centre out.
        alpha: How solid it is, from 0 to 1.
    """
    pixels = make_spark(radius_px, elapsed_sec, 8)

    for y, rows in enumerate(zip(pixels[::2], pixels[1::2]), top):
        for x, (upper, lower) in enumerate(zip(*rows), left):
            if not (upper or lower) or not canvas.contains(x, y):
                continue

            if upper and lower:
                char = "█"
                brightness = (upper + lower) / 2
            elif upper:
                char = "▀"
                brightness = upper
            else:
                char = "▄"
                brightness = lower

            color = sample_gradient(colors, 1 - brightness)
            blend = mix(canvas.get_background(x, y), color, alpha)
            canvas.put(x, y, char, blend)
