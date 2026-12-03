"""Tests for the numbers and labels on the slides."""

from __future__ import annotations

import unittest
from collections import Counter
from datetime import date, datetime

from claude_wrapped import stats
from claude_wrapped.data import Prompt, Raw, demo


class StatsTest(unittest.TestCase):
    """Tests the numbers and labels on the slides."""

    def test_streaks(self) -> None:
        """Find the longest streak and the current one."""
        days = {date(2025, 1, day) for day in (1, 2, 3, 10, 11, 20)}

        # A streak that ran until yesterday isn't over yet.
        streaks = stats.get_streaks(days, date(2025, 1, 21))

        self.assertEqual(
            streaks,
            stats.Streaks(
                longest=3,
                start=date(2025, 1, 1),
                end=date(2025, 1, 3),
                current=1,
            ),
        )

        streaks = stats.get_streaks(days, date(2025, 1, 25))
        self.assertEqual(streaks.current, 0)

    def test_formatting(self) -> None:
        """Shorten numbers and write hours."""
        self.assertEqual(stats.human(999), "999")
        self.assertEqual(stats.human(1234), "1.2K")
        self.assertEqual(stats.human(5_100_000_000), "5.1B")
        self.assertEqual(stats.human(2_000_000), "2M")
        self.assertEqual(stats.human(999_499), "999K")
        self.assertEqual(stats.human(999_999), "1M")
        self.assertEqual(stats.human(999_950_000), "1B")
        self.assertEqual(stats.hour_label(0), "12 AM")
        self.assertEqual(stats.hour_label(15), "3 PM")

    def test_model_names(self) -> None:
        """Turn model IDs into names."""
        names = {
            "claude-opus-4-5-20251101": "Opus 4.5",
            "claude-3-5-sonnet-20241022": "Sonnet 3.5",
            "claude-fable-5-2": "Fable 5.2",
            "us.anthropic.claude-haiku-4-5-20251001-v1:0": "Haiku 4.5",
        }

        for model, name in names.items():
            self.assertEqual(stats.pretty_model(model), name)

    def test_tool_names(self) -> None:
        """Turn tool IDs into names."""
        names = {
            "Bash": "Bash",
            "mcp__github__create_issue": "github: create issue",
            "mcp__1a59c906-04da-521d-bda7__batch": "batch",
        }

        for tool, name in names.items():
            self.assertEqual(stats.pretty_tool(tool), name)

    def test_ranges(self) -> None:
        """Join days that are close together."""
        days = [
            date(2025, 1, 2),
            date(2025, 1, 9),
            date(2025, 6, 1),
            date(2025, 6, 3),
        ]
        self.assertEqual(
            stats.fmt_ranges(days), "Jan 2 – Jan 9 & Jun 1 – Jun 3"
        )

    def test_levels_are_separate_per_source(self) -> None:
        """Compare days only with days from the same source."""
        raw = Raw(2025)
        raw.prompts = {date(2025, 3, day): day for day in range(1, 9)}
        raw.summary_messages = {
            date(2025, 1, 1): 5000,
            date(2025, 1, 2): 9000,
        }
        levels = stats.compute(raw, date(2025, 12, 31)).levels
        self.assertEqual(levels[date(2025, 1, 1)], 1)
        self.assertEqual(levels[date(2025, 1, 2)], 4)
        self.assertEqual(levels[date(2025, 3, 8)], 4)
        self.assertEqual(levels[date(2025, 3, 1)], 1)

    def test_old_streak(self) -> None:
        """Don't call a streak current once its year is long over."""
        raw = Raw(2025, prompts={date(2025, 12, day): 1 for day in (30, 31)})

        for today, current in (
            (date(2025, 12, 31), 2),
            (date(2026, 1, 1), 2),
            (date(2026, 6, 1), 0),
        ):
            year_stats = stats.compute(raw, today)
            self.assertEqual(year_stats.streak, 2)
            self.assertEqual(year_stats.current_streak, current)

    def test_models_without_tokens(self) -> None:
        """Leave out models that don't report tokens."""
        raw = Raw(2025, model_tokens=Counter({"local": 0}))
        self.assertEqual(stats.compute(raw).models, [])

    def test_demo_is_deterministic(self) -> None:
        """Make the same demo data every time."""
        raw = demo(2025)
        self.assertEqual(raw.prompts, demo(2025).prompts)
        self.assertGreater(stats.compute(raw).total_prompts, 1000)


class MomentsTest(unittest.TestCase):
    """Finds special moments."""

    def test_moments(self) -> None:
        """Find a first prompt, a latest night and a break."""
        times = [
            datetime(2025, 1, 3, 9, 5),
            datetime(2025, 1, 4, 23, 59),
            datetime(2025, 1, 20, 2, 7),
        ]
        raw = Raw(2025, typed=[Prompt(time, "hi") for time in times])
        raw.prompts = {time.date(): 1 for time in times}
        moments = stats.compute(raw, date(2025, 12, 31)).moments
        self.assertEqual(
            [moment.value for moment in moments],
            ["Jan 3 at 9:05 AM", "2:07 AM", "15 days off"],
        )
        self.assertEqual(moments[0].detail, "“hi”")

        quiet = stats.compute(raw, date(2025, 12, 31), has_quotes=False)
        self.assertEqual(quiet.moments[0].detail, "")
        self.assertEqual(quiet.phrases, [])

        raw.is_partial = True
        partial = stats.compute(raw, date(2025, 12, 31)).moments
        self.assertEqual(len(partial), 2)

    def test_quotes_hide_secrets(self) -> None:
        """Don't quote what could be a key, a path or an address."""
        self.assertEqual(stats.make_quote("fix it"), "“fix it”")

        for text in (
            "use sk-ant-abcdefghijkl",
            "mail me@example.com",
            "open /etc/passwd",
            "pin 123456",
            "password=hunter",
            "the db password is swordfish",
            "my api key is abc",
            "login admin hunter",
            "use gsk_a8Xq2ZpL9",
            "host 10.0.0.12",
            "",
        ):
            self.assertEqual(stats.make_quote(text), "", text)

        long_quote = stats.make_quote("word " * 40)
        self.assertTrue(long_quote.endswith("…”"))
        self.assertLess(len(long_quote), 62)


if __name__ == "__main__":
    unittest.main()
