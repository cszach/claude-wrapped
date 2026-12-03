"""Tests for the pictures to share."""

from __future__ import annotations

import struct
import tempfile
import unittest
import zlib
from datetime import date
from pathlib import Path
from unittest import mock

from claude_wrapped import posters, show, slides, stats
from claude_wrapped.data import Raw, demo

LAST_DAY = date(2025, 12, 31)


class PostersTest(unittest.TestCase):
    """Makes pictures and checks them."""

    def test_png_is_valid(self) -> None:
        """Make files that hold every pixel of a story."""
        year_stats = stats.compute(demo(2025), LAST_DAY)

        for slide in slides.get_deck(year_stats)[1:]:
            content = posters.draw_slide(slide, year_stats).encode()
            self.assertEqual(content[:8], b"\x89PNG\r\n\x1a\n")
            size = struct.unpack(">II", content[16:24])
            self.assertEqual(size, (1080, 1920))

            start = content.index(b"IDAT")
            (length,) = struct.unpack(">I", content[start - 4 : start])
            rows = zlib.decompress(content[start + 4 : start + 4 + length])
            self.assertEqual(len(rows), 1920 * (1 + 1080 * 3))

    def test_sparse_year(self) -> None:
        """Draw a year with almost nothing in it."""
        raw = Raw(2025, prompts={date(2025, 3, 1): 1})
        year_stats = stats.compute(raw, LAST_DAY)

        for slide in slides.get_deck(year_stats)[1:]:
            posters.draw_slide(slide, year_stats)

    def test_everything_fits(self) -> None:
        """Keep long names and huge numbers inside the picture."""
        year_stats = stats.compute(demo(2025), LAST_DAY)
        year_stats.projects = [
            ("a-project-with-an-awfully-long-name-" * 3, 10**9),
            ("short", 5),
        ]
        year_stats.tools = [("supercalifragilistic" * 4, 10**12), ("b", 1)]
        year_stats.longest_project = "supercalifragilistic" * 5
        year_stats.phrases = [("w" * 14 + " " + "m" * 14, 10**6), ("a b", 9)]
        year_stats.total_prompts = 10**12
        year_stats.lines_added = 10**12
        year_stats.token_note = "from Jan 1 to Feb 3, and others " * 3

        for slide in slides.get_deck(year_stats)[1:-1]:
            context = slides.Context(
                posters.CONTEXT_WIDTH,
                posters.CONTEXT_ROWS,
                posters.CONTEXT_ROWS,
                year_stats,
                slide.palette,
            )
            parts = posters.make_parts(slide.build(context))
            height = sum(part.height for part in parts)
            self.assertLessEqual(
                height, posters.BODY_BOTTOM - posters.BODY_TOP, slide.name
            )
            picture = posters.draw_slide(slide, year_stats)
            widths = {len(row) for row in picture.pixels}
            self.assertEqual((widths, len(picture.pixels)), ({216}, 384))

    def test_text_is_not_lost(self) -> None:
        """Keep every word when making lines even."""
        words = slides.parse_words("You used *some big project name*, twice.")
        part = posters.TextPart(words, 2, (0, 0, 0), (1, 1, 1))
        lines = ["".join(text for text, _ in line) for line in part._lines]
        self.assertGreater(len(lines), 1)
        self.assertEqual(
            " ".join(lines), "You used some big project name, twice."
        )

    def test_letters(self) -> None:
        """Simplify letters, and refuse ones that can't be written."""
        self.assertEqual(posters.clean("“Café…” ✦"), '"Cafe..."')
        self.assertTrue(posters.is_writable("it's 5% & more"))
        self.assertFalse(posters.is_writable("你好"))

        year_stats = stats.compute(demo(2025), LAST_DAY)
        year_stats.projects = [("项目", 5), ("moonbase", 3)]
        year_stats.longest_project = "项目"
        deck = {slide.name: slide for slide in slides.get_deck(year_stats)}

        with self.assertRaises(posters.UnsupportedTextError):
            posters.draw_slide(deck["projects"], year_stats)

        self.assertIn(
            "letters", show.save_picture(deck["projects"], year_stats)
        )
        posters.draw_slide(deck["shipped"], year_stats)

    def test_overview_has_nothing_private(self) -> None:
        """Leave projects and phrases out of the picture of the year."""
        year_stats = stats.compute(demo(2025), LAST_DAY)

        # Leave room for every other fact.

        year_stats.tokens_total = year_stats.lines_added = 0
        year_stats.models = []

        text = str(posters.get_public_facts(year_stats)).lower()
        names = [name for name, _ in year_stats.projects]
        names += [phrase for phrase, _ in year_stats.phrases]
        self.assertFalse([name for name in names if name in text])

    def test_save(self) -> None:
        """Save in the pictures folder if there is one, by slide."""
        real = stats.compute(
            Raw(2025, prompts={date(2025, 3, 1): 1}), LAST_DAY
        )
        made_up = stats.compute(demo(2025), LAST_DAY)
        prompts = slides.get_deck(made_up)[1]
        summary = slides.SUMMARY

        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)

            with mock.patch.object(Path, "home", return_value=home):
                path = posters.save(summary, real)
                self.assertEqual(path, home / "claude-wrapped-2025.png")
                (home / "Pictures").mkdir()
                paths = [
                    posters.save(slide, year_stats)
                    for slide in (summary, prompts)
                    for year_stats in (real, made_up)
                ]

            self.assertEqual(
                [path.name for path in paths],
                [
                    "claude-wrapped-2025.png",
                    "claude-wrapped-2025-demo.png",
                    "claude-wrapped-2025-prompts.png",
                    "claude-wrapped-2025-demo-prompts.png",
                ],
            )
            self.assertEqual(
                {path.parent for path in paths}, {home / "Pictures"}
            )
            self.assertTrue(path.read_bytes().startswith(b"\x89PNG"))


if __name__ == "__main__":
    unittest.main()
