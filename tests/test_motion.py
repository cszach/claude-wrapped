"""Tests for moving backgrounds and for how things appear."""

from __future__ import annotations

import os
import unittest
from datetime import date
from typing import TYPE_CHECKING, ClassVar
from unittest import mock

from claude_wrapped import backgrounds, entrances, font, slides, stats
from claude_wrapped.canvas import Canvas
from claude_wrapped.data import Raw, demo

if TYPE_CHECKING:
    from claude_wrapped.backgrounds import Extent
    from claude_wrapped.slides import Slide

LAST_DAY = date(2025, 12, 31)

# Columns and rows.
SIZES = [(1, 1), (2, 1), (20, 8), (33, 11), (80, 24), (250, 9), (24, 70)]

ALL_BACKGROUNDS = {
    name: value
    for name, value in vars(backgrounds).items()
    if isinstance(value, backgrounds.Background)
}

# The most flashes a second that are safe for everyone.
MAX_FLASHES = 3

# A change of brightness that counts as half of a flash.
FLASH_CHANGE = 0.1


def count_flashes(values: list[float], frames_per_sec: int) -> int:
    """Count how often something flashes in its busiest second.

    Args:
        values: How bright it is in each frame.
        frames_per_sec: Number of frames a second.

    Returns:
        The number of flashes, each of which is two opposite changes.
    """
    changes = []
    turn = values[0]
    direction = 0

    for frame, value in enumerate(values):
        change = value - turn

        if change * direction > 0:
            turn = value
        elif abs(change) >= FLASH_CHANGE:
            changes.append(frame)
            direction = 1 if change > 0 else -1
            turn = value

    return max(
        (
            sum(0 <= other - frame < frames_per_sec for other in changes) // 2
            for frame in changes
        ),
        default=0,
    )


class BackgroundsTest(unittest.TestCase):
    """Draws backgrounds and checks them."""

    stats: ClassVar[stats.Stats]
    deck: ClassVar[list[Slide]]

    @classmethod
    def setUpClass(cls) -> None:
        """Make the numbers once for all tests."""
        cls.stats = stats.compute(demo(2025), LAST_DAY)
        cls.deck = slides.get_deck(cls.stats)
        note = "from Jan 1 to Feb 3"
        cls.stats.token_note = note
        cls.stats.log_note = note
        cls.stats.prompt_note = note

    def test_every_pixel_has_an_ink(self) -> None:
        """Fill screens of any size, even tiny ones."""
        for name, background in ALL_BACKGROUNDS.items():
            for width, height in SIZES:
                for phase in (0.0, 0.37, 0.99):
                    scene = backgrounds.Scene(width, 2 * height, phase)
                    pixels = background.draw(scene)

                    with self.subTest(name, width=width, height=height):
                        self.assertEqual(len(pixels), 2 * width * height)
                        self.assertLess(max(pixels), backgrounds.INKS)

    def test_backgrounds_move_and_repeat(self) -> None:
        """Change over time, and start over without a jump."""
        for name, background in ALL_BACKGROUNDS.items():
            first, middle, last = (
                backgrounds.get_phase(background, elapsed_sec, "CLAUDE")
                for elapsed_sec in (
                    0.0,
                    0.4 * background.loop_sec,
                    background.loop_sec,
                )
            )
            self.assertEqual(first, last, name)
            frames = [
                background.draw(backgrounds.Scene(60, 40, phase))
                for phase in (first, middle, 1.0)
            ]
            self.assertNotEqual(frames[0], frames[1], name)
            self.assertEqual(frames[0], frames[2], name)

    def test_text_is_readable(self) -> None:
        """Keep text easy to read on every slide and at every size."""
        for size in ((20, 9), (40, 50), (80, 24), (200, 60)):
            for index, slide in enumerate(self.deck):
                for elapsed_sec in (7.1, 8.3, 9.9, 11.2):
                    canvas = Canvas(*size)
                    slides.render(
                        canvas,
                        slide,
                        self.stats,
                        elapsed_sec,
                        index,
                        len(self.deck),
                    )

                    with self.subTest(slide.name, size=size):
                        self.assertGreaterEqual(get_contrast(canvas), 4.5)

    def test_backgrounds_do_not_flash(self) -> None:
        """Stay safe for people who are sensitive to flashing."""
        width, height = 60, 20

        for index, slide in enumerate(self.deck):
            frames_per_sec = slide.look.background.steps_per_sec
            frames = []

            for frame in range(3 * frames_per_sec):
                canvas = Canvas(width, height)
                slides.render(
                    canvas,
                    slide,
                    self.stats,
                    7 + frame / frames_per_sec,
                    index,
                    len(self.deck),
                )
                frames.append(
                    [
                        backgrounds.get_luminance(canvas.get_background(x, y))
                        for y in range(height)
                        for x in range(width)
                    ]
                )

            most = max(
                count_flashes(list(values), frames_per_sec)
                for values in zip(*frames)
            )
            self.assertLessEqual(most, MAX_FLASHES, slide.name)

    def test_nothing_is_behind_text(self) -> None:
        """Fade to nothing behind text, and to full colour far away."""
        extents = (None,) * 30 + ((30, 60),) * 4 + (None,) * 30
        fade = backgrounds.make_fade(extents, 90)
        last = backgrounds.INKS * (backgrounds.FADE_LEVELS - 1)

        for y in range(30, 34):
            self.assertEqual(set(fade[90 * y + 30 : 90 * y + 60]), {last})

        self.assertEqual(fade[0], 0)

    def test_long_phrases_do_not_flash(self) -> None:
        """Slide long text past slowly enough to be safe."""
        width, height_px = 70, 40
        frames_per_sec = backgrounds.ECHO.steps_per_sec
        inks = backgrounds.ECHO.make_inks(slides.SUMMARY.palette)
        brightness = [backgrounds.get_luminance(ink) for ink in inks]

        for words in ("GO", "LOOKS GOOD", "WHY IS THIS STILL FAILING"):
            frames = []

            for frame in range(3 * frames_per_sec):
                phase = backgrounds.get_phase(
                    backgrounds.ECHO, frame / frames_per_sec, words
                )
                scene = backgrounds.Scene(width, height_px, phase, 1, words)
                pixels = backgrounds.ECHO.draw(scene)
                frames.append([brightness[pixel] for pixel in pixels])

            most = max(
                count_flashes(list(values), frames_per_sec)
                for values in zip(*frames)
            )
            self.assertLessEqual(most, MAX_FLASHES, words)

    def test_remote_backgrounds_send_less(self) -> None:
        """Redraw less often over a remote connection."""
        for env, expected in (({}, 24), ({"SSH_CONNECTION": "x"}, 12)):
            with mock.patch.dict(os.environ, env, clear=True):
                steps_per_sec = backgrounds.get_steps_per_sec(
                    backgrounds.BURST
                )

            self.assertEqual(steps_per_sec, expected)

    def test_phrases_slide_shows_the_phrase(self) -> None:
        """Draw the phrase, or something else if the font can't."""
        deck = {slide.name: slide for slide in self.deck}
        year_stats = stats.compute(demo(2025), LAST_DAY)
        year_stats.phrases = [("make it faster", 3)]
        words = slides.get_words(deck["phrases"], year_stats)
        self.assertEqual(words, "MAKE IT FASTER")

        year_stats.phrases = [("你好", 3)]
        words = slides.get_words(deck["phrases"], year_stats)
        self.assertEqual(words, "HEY CLAUDE")

    def test_new_numbers_move_the_fade(self) -> None:
        """Fade around the text of the numbers that are shown."""
        raw = Raw(2025, prompts={date(2025, 3, 1): 1})
        small = stats.compute(raw, LAST_DAY)

        def find(year_stats: stats.Stats) -> tuple[Extent, ...]:
            palette = slides.SUMMARY.palette
            context = slides.Context(80, 24, 21, year_stats, palette)
            blocks = slides.SUMMARY.build(context)

            return slides.get_extents(slides.SUMMARY, context, blocks, 2)

        for year_stats in (self.stats, small, self.stats):
            found = [find(year_stats), find(year_stats)]
            slides.extents_by_layout.clear()
            fresh = find(year_stats)
            self.assertEqual(found, [fresh, fresh])

    def test_pictures_keep_their_text(self) -> None:
        """Draw art behind a picture without covering anything."""
        palette = slides.SUMMARY.palette
        empty = backgrounds.get_empty_color(palette)
        extents = (None,) * 40 + ((20, 40),) * 10 + (None,) * 40
        rows = backgrounds.draw_still(
            backgrounds.FIRE, palette, 60, 1, "CLAUDE", (), extents
        )
        self.assertEqual({len(row) for row in rows}, {60})
        self.assertEqual(len(rows), 90)
        self.assertGreater(len(set(rows[80])), 1)

        for row in rows[40:50]:
            self.assertEqual(set(row[20:40]), {empty})


def get_contrast(canvas: Canvas) -> float:
    """Return the lowest contrast of any letter, from 1 to 21."""
    contrasts = []

    for y, row in enumerate(canvas.chars):
        for x, char in enumerate(row):
            color = canvas.foregrounds[y][x]

            if char.isalnum() and color is not None:
                behind = canvas.get_background(x, y)
                low, high = sorted(
                    map(backgrounds.get_luminance, (color, behind))
                )
                contrasts.append((high + 0.05) / (low + 0.05))

    return min(contrasts)


class EntrancesTest(unittest.TestCase):
    """Checks openings, and text that moves in."""

    def test_openings_uncover_everything(self) -> None:
        """Cover the whole slide at first, and nothing at the end."""
        for opening in (entrances.UNWRAP, entrances.SPARK):
            for width, height in SIZES:
                covered = [
                    opening.draw(width, 2 * height, progress)
                    for progress in (0.0, 0.5, 1.0)
                ]

                with self.subTest(width=width, height=height):
                    for pixels in covered:
                        self.assertEqual(len(pixels), 2 * width * height)

                    self.assertNotIn(0, covered[0])

                    # The very corners can wait for the last frame.
                    self.assertLess(
                        sum(pixel > 0 for pixel in covered[2]),
                        max(3, 0.02 * len(covered[2])),
                    )

    def test_text_ends_up_right(self) -> None:
        """Show the right text once it has stopped moving."""
        for text in ("4,166", "1.9B", "100%", "MOONBASE", "007"):
            for scale in (1, 2, 4):
                expected = font.make_pixels(text, scale)
                rolled = entrances.make_rolled_pixels(text, scale, 1e3)
                bounced = entrances.make_bounced_pixels(text, scale, 1e3)

                with self.subTest(text, scale=scale):
                    self.assertEqual(rolled, expected)
                    self.assertEqual(bounced[2:-2], expected)


if __name__ == "__main__":
    unittest.main()
