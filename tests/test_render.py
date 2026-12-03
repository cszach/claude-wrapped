"""Tests for drawing slides at many terminal sizes."""

from __future__ import annotations

import unittest
from datetime import date
from typing import ClassVar

from claude_wrapped import font, slides, stats
from claude_wrapped.canvas import Canvas, get_text_width
from claude_wrapped.data import Raw, demo

LAST_DAY = date(2025, 12, 31)

# Columns and rows.
SIZES = [
    (20, 8),
    (30, 10),
    (38, 14),
    (50, 20),
    (80, 24),
    (100, 30),
    (120, 40),
    (200, 60),
    (300, 12),
    (24, 70),
]

# Long after every animation.
FINISHED_SEC = 1e3


def render_all(
    year_stats: stats.Stats,
    size: tuple[int, int],
    elapsed_sec: float = FINISHED_SEC,
    is_mono: bool = False,
) -> dict[str, Canvas]:
    """Draw every slide.

    Args:
        year_stats: The year's numbers.
        size: Number of columns and rows.
        elapsed_sec: Time since each slide appeared.
        is_mono: Whether to draw without colour.

    Returns:
        Frames by slide name.
    """
    deck = slides.get_deck(year_stats)
    frames = {}

    for index, slide in enumerate(deck):
        canvas = Canvas(*size, is_mono)
        slides.render(canvas, slide, year_stats, elapsed_sec, index, len(deck))
        frames[slide.name] = canvas

    return frames


class RenderTest(unittest.TestCase):
    """Draws slides and checks the frames."""

    stats: ClassVar[stats.Stats]

    @classmethod
    def setUpClass(cls) -> None:
        """Make the numbers once for all tests."""
        cls.stats = stats.compute(demo(2025), LAST_DAY)

    def test_every_slide_fits_every_size(self) -> None:
        """Fill the terminal exactly, whatever its size."""
        for size in SIZES:
            for elapsed_sec in (0.0, 0.2, 0.9, FINISHED_SEC):
                frames = render_all(self.stats, size, elapsed_sec)

                for name, canvas in frames.items():
                    with self.subTest(name, size=size, sec=elapsed_sec):
                        self.check_size(canvas, size)

                        for line in canvas.lines(24):
                            self.assertNotIn("\n", line)

    def test_headline_survives_small_terminals(self) -> None:
        """Always show the number of prompts on the summary."""
        for size in SIZES:
            for is_mono in (False, True):
                frames = render_all(self.stats, size, is_mono=is_mono)
                text = "\n".join(frames["summary"].plain())

                with self.subTest(size=size, is_mono=is_mono):
                    self.assertIn(f"{self.stats.total_prompts:,}", text)

    def test_sparse_data_skips_slides(self) -> None:
        """Leave out slides that there's no data for."""
        raw = Raw(2025)
        raw.summary_messages = {date(2025, 2, 1): 12}
        year_stats = stats.compute(raw, LAST_DAY)

        for size in SIZES:
            self.assertEqual(
                list(render_all(year_stats, size)),
                ["intro", "year", "persona", "summary"],
            )

    def test_odd_project_names(self) -> None:
        """Fit names that are wide, long or short."""
        raw = demo(2025)
        raw.projects.clear()
        raw.projects["日本語プロジェクト"] = 50
        raw.projects["a_very-long.project@name" * 4] = 40
        raw.projects["x"] = 1
        year_stats = stats.compute(raw, LAST_DAY)

        for size in SIZES:
            for canvas in render_all(year_stats, size).values():
                self.check_size(canvas, size)

    def test_diff_of_identical_frames_is_empty(self) -> None:
        """Print nothing when nothing changed."""
        size = (40, 10)
        first = render_all(self.stats, size)["intro"]
        second = render_all(self.stats, size)["intro"]
        self.assertEqual(second.diff(first, 24), "\x1b[0m\x1b[0m")
        self.assertIn("\x1b[1;1H", second.diff(None, 24))

    def test_bar_fills_up_with_time(self) -> None:
        """Fill the current slide's part of the bar, left to right."""
        filled = []

        for progress in (0.0, 0.5, 1.0):
            canvas = Canvas(112, 32, is_mono=True)
            slides.render(
                canvas,
                slides.SUMMARY,
                self.stats,
                FINISHED_SEC,
                index=1,
                count=4,
                progress=progress,
            )
            bar = canvas.plain()[0].split()
            self.assertEqual(set(bar[0]), {"━"})
            self.assertEqual(set(bar[2]), {"─"})
            filled.append(bar[1].count("━") / len(bar[1]))

        self.assertEqual(filled[0], 0.0)
        self.assertAlmostEqual(filled[1], 0.5, delta=0.05)
        self.assertEqual(filled[2], 1.0)

    def test_year_shows_every_day(self) -> None:
        """Draw each active day once, in big and small heatmaps."""
        levels = self.stats.levels.values()
        expected = sum(level > 0 for level in levels)

        for size in ((58, 14), (80, 24), (111, 30), (120, 40)):
            frames = render_all(self.stats, size, is_mono=True)
            text = "".join(frames["year"].plain())
            days = sum(text.count(char) for char in "░▒▓▀▄")

            # In a small heatmap, a full block is two days.
            days += text.count("█") * (2 if size[0] < 112 else 1)
            self.assertEqual(days, expected, size)

    def test_hints_fit(self) -> None:
        """Show as many keys as there's room for."""
        keys = ["space pause", "m music", "r replay"]

        for width in range(20, 120):
            hints = slides.get_hints(width, keys)
            self.assertLessEqual(len(hints), width)
            self.assertTrue(hints.endswith("q quit"))

        wide = "← back   → next   space pause   m music   r replay   q quit"
        self.assertEqual(slides.get_hints(80, keys), wide)
        small = "← → · space pause · m music · q quit"
        self.assertEqual(slides.get_hints(42, keys), small)

    def test_summary_card_prints_at_any_width(self) -> None:
        """Fill the width exactly when printing the card."""
        for width in (20, 40, 60, 84):
            canvas = slides.summary_canvas(self.stats, width, is_mono=True)
            self.check_size(canvas, (width, canvas.height))

    def check_size(self, canvas: Canvas, size: tuple[int, int]) -> None:
        """Check that a frame's text has a size.

        Args:
            canvas: The frame.
            size: Number of columns and rows.
        """
        width, height = size
        rows = canvas.plain()
        self.assertEqual(len(rows), height)

        for row in rows:
            self.assertEqual(get_text_width(row), width)


class FontTest(unittest.TestCase):
    """Tests big text."""

    def test_glyphs_are_rectangular(self) -> None:
        """Give every row of a character the same width."""
        for char, rows in font.GLYPHS.items():
            widths = {len(row) for row in rows}
            self.assertEqual(len(rows), font.ROWS_PX, char)
            self.assertEqual(len(widths), 1, char)

    def test_fit_picks_largest_scale(self) -> None:
        """Pick the biggest size that fits."""
        self.assertEqual(font.fit(["HI"], 200, 40), 4)
        self.assertEqual(font.fit(["HI"], 12, 40), 1)
        self.assertEqual(font.fit(["HI"], 5, 40), 0)
        self.assertEqual(font.fit(["HI"], 200, 3), 1)

    def test_control_characters(self) -> None:
        """Keep codes in names from reaching the terminal."""
        canvas = Canvas(40, 1)
        canvas.text(0, 0, "ev\x1b]0;x\x07il\x7f\x85\u2028\nname")
        self.assertTrue(canvas.plain()[0].isprintable())
        self.assertIn("name", canvas.plain()[0])


if __name__ == "__main__":
    unittest.main()
