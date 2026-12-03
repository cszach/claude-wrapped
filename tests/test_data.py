"""Tests for loading and stitching usage data."""

from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import ClassVar
from unittest import mock

from claude_wrapped import data, stats

FIXTURES = Path(__file__).parent / "fixtures"


class FixedDatetime(datetime):
    """Times in one time zone, no matter where the tests run."""

    @classmethod
    def fromtimestamp(cls, epoch_sec: float) -> datetime:
        """Return a moment as the time in that zone."""
        zone = timezone(timedelta(hours=-4))

        return datetime.fromtimestamp(epoch_sec, zone).replace(tzinfo=None)


class LoadTest(unittest.TestCase):
    """Loads a small folder of made-up usage data."""

    raw: ClassVar[data.Raw]
    stats: ClassVar[stats.Stats]

    @classmethod
    def setUpClass(cls) -> None:
        """Load the data once for all tests."""
        with mock.patch.object(data, "datetime", FixedDatetime):
            cls.raw = data.load(2025, FIXTURES, use_cache=False)

        cls.stats = stats.compute(cls.raw, date(2026, 1, 15))

    def test_prompts_take_richest_source_per_day(self) -> None:
        """Count a day's prompts from one source only."""
        prompts = self.raw.prompts

        # /clear isn't a prompt.
        self.assertEqual(prompts[date(2025, 3, 10)], 3)

        self.assertEqual(prompts[date(2025, 3, 11)], 1)

        # The session log wins over the history, and isn't added to it.
        self.assertEqual(prompts[date(2025, 6, 1)], 2)

        self.assertEqual(self.stats.total_prompts, 6)

    def test_summary_days_fill_gaps_only(self) -> None:
        """Use daily totals only for days without anything better."""
        self.assertEqual(
            set(self.raw.summary_messages),
            {date(2025, 1, 5), date(2025, 1, 6)},
        )
        self.assertEqual(self.stats.active_days, 5)
        self.assertEqual(self.stats.sessions, 4 + 3)

    def test_other_years_are_excluded(self) -> None:
        """Ignore prompts from other years."""
        self.assertTrue(all(day.year == 2025 for day in self.raw.prompts))

    def test_tokens_are_counted_once(self) -> None:
        """Count messages once, even if logs repeat them."""
        self.assertEqual(
            self.raw.tokens,
            data.TokenCounts(
                input=30,
                output=77,
                cache_read=3000,
                cache_write=300,
                other=1000,
            ),
        )

    def test_tools_and_lines(self) -> None:
        """Count tool calls, changed lines and pull requests."""
        self.assertEqual(
            dict(self.raw.tools), {"Write": 1, "Edit": 1, "Bash": 1}
        )
        self.assertEqual(self.raw.lines_added, 5)
        self.assertEqual(self.raw.lines_removed, 1)
        self.assertEqual(self.raw.pull_request_count, 1)

    def test_hours_and_projects(self) -> None:
        """Count prompts per hour and project."""
        self.assertEqual(self.raw.hours[14], 2)
        self.assertEqual(self.raw.hours[23], 1)
        self.assertEqual(
            dict(self.raw.projects), {"alpha": 2, "beta": 2, "demo": 2}
        )

    def test_notes_describe_partial_coverage(self) -> None:
        """Say which dates the numbers cover."""
        self.assertEqual(self.stats.prompt_note, "prompts counted from Mar 10")
        self.assertEqual(self.stats.log_note, "from session logs, Jun 1")

    def test_missing_folder_is_empty(self) -> None:
        """Load nothing from a folder that doesn't exist."""
        raw = data.load(2025, FIXTURES / "nope", use_cache=False)
        self.assertEqual(stats.compute(raw).active_days, 0)


class ExcludeTest(unittest.TestCase):
    """Leaves projects out."""

    def test_by_name(self) -> None:
        """Leave out everything from a project."""
        raw = data.load(2025, FIXTURES, use_cache=False, excludes=["demo"])
        self.assertEqual(dict(raw.projects), {"alpha": 2, "beta": 2})
        self.assertEqual(raw.tokens, data.TokenCounts())
        self.assertEqual(dict(raw.tools), {})
        self.assertEqual(raw.lines_added, 0)
        self.assertEqual(raw.pull_request_count, 0)
        self.assertEqual(raw.active_sec, 0)
        self.assertIsNone(raw.longest)
        self.assertNotIn(date(2025, 6, 1), raw.prompts)
        self.assertNotIn("faster", str(raw.typed))

    def test_daily_totals_are_left_out(self) -> None:
        """Ignore totals that could include the project."""
        raw = data.load(2025, FIXTURES, use_cache=False, excludes=["alpha"])
        self.assertEqual(raw.summary_messages, {})
        self.assertEqual(raw.tokens.other, 0)

    def test_several(self) -> None:
        """Leave out more than one project, using wildcards."""
        excludes = ["AL*", "beta"]
        raw = data.load(2025, FIXTURES, use_cache=False, excludes=excludes)
        self.assertEqual(dict(raw.projects), {"demo": 2})

    def test_unknown(self) -> None:
        """Stop if nothing has the name, which might be a typo."""
        for name in ("typo", "/home/me/nope"):
            with self.assertRaises(data.UnknownProjectError):
                data.load(2025, FIXTURES, use_cache=False, excludes=[name])

    def test_folders(self) -> None:
        """Leave out folders inside a folder, but not similar names."""
        directory = "/home/me/work/secret/api"

        for pattern in ("secret", "/home/me/work", "api", "SECRET", "sec*"):
            self.assertTrue(data.is_excluded(directory, pattern), pattern)

        for pattern in ("sec", "/home/me/wor", "ap"):
            self.assertFalse(data.is_excluded(directory, pattern), pattern)

        # Paths from Windows work on other systems too.
        directory = r"C:\Users\me\work\secret\api"

        for pattern in (
            "secret",
            r"C:\Users\me\work",
            "c:\\users\\me\\WORK\\",
            "C:/Users/me/work/",
        ):
            self.assertTrue(data.is_excluded(directory, pattern), pattern)

        for pattern in ("sec", r"C:\Users\me\wor", r"D:\Users\me\work"):
            self.assertFalse(data.is_excluded(directory, pattern), pattern)

    def test_demo(self) -> None:
        """Leave out made-up projects too, even all of them."""
        raw = data.demo(2025, ["moonbase"])
        self.assertNotIn("moonbase", raw.projects)
        self.assertFalse(data.demo(2025, ["*"]).projects)


class HelperTest(unittest.TestCase):
    """Tests helpers on their own."""

    def test_project_name(self) -> None:
        """Name projects after their folders, on any system."""
        for directory, name in (
            ("/home/me/code/alpha", "alpha"),
            ("/home/me/code/alpha/.claude/worktrees/x", "alpha"),
            ("/home/me/.config/Claude/scratch-workspaces/a/b", None),
            (str(Path.home()), None),
            (None, None),
            ("/", None),
            (r"C:\Users\me\code\alpha", "alpha"),
            ("C:\\Users\\me\\code\\alpha\\", "alpha"),
            (r"C:\code\alpha\.claude\worktrees\blue-fox", "alpha"),
            (r"C:\code\alpha\.worktrees\blue-fox", "alpha"),
            (r"C:\Users\me\.claude-worktrees\alpha\blue-fox", "alpha"),
            ("C:\\", None),
            ("C:", None),
        ):
            self.assertEqual(data.get_project_name(directory), name, directory)

    def test_prompt_text(self) -> None:
        """Ignore everything that a person didn't ask for."""
        get_text = data.get_prompt_text
        tool_result = {"type": "tool_result", "content": "x"}
        self.assertIsNone(get_text({"content": [tool_result]}))

        for text in (
            "<system-reminder>hi</system-reminder>",
            "<command-name>/clear</command-name>",
        ):
            self.assertIsNone(get_text({"content": text}))

        self.assertEqual(get_text({"content": "hello"}), "hello")

        skill = "<command-name>/my-skill</command-name>"
        self.assertIsNotNone(get_text({"content": skill}))

    def test_clean_text(self) -> None:
        """Keep only what a person would have typed."""
        clean = data.clean_text
        self.assertEqual(clean(" a\n b [Pasted text #1 +20 lines]"), "a b")
        self.assertEqual(clean("see ```code``` here"), "see here")
        self.assertEqual(clean("x\x1b[31mred"), "x[31mred")
        self.assertEqual(clean("/clear"), "")
        self.assertEqual(len(clean("ab " * 500)), data.MAX_TEXT_CHARS)


if __name__ == "__main__":
    unittest.main()
