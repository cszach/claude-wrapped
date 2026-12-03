"""Tests for the command-line options."""

from __future__ import annotations

import contextlib
import io
import sys
import unittest
from unittest import mock

from claude_wrapped import cli


class OptionsTest(unittest.TestCase):
    """Reads options."""

    def test_several(self) -> None:
        """Take several names after one flag, or the flag again."""
        parser = cli.make_parser()

        for arguments in (
            ["--exclude", "a", "b", "c", "--demo"],
            ["--exclude", "a", "b", "--demo", "--exclude", "c"],
            ["--exclude", "a", "--exclude", "b", "--exclude", "c", "--demo"],
        ):
            options = parser.parse_args(arguments)
            self.assertEqual(options.exclude, ["a", "b", "c"])
            self.assertTrue(options.demo)

        # Earlier options are forgotten.
        self.assertEqual(parser.parse_args([]).exclude, [])

    def test_years(self) -> None:
        """Take only years that could be one."""
        parser = cli.make_parser()
        self.assertEqual(parser.parse_args(["--year", "2025"]).year, 2025)

        for year in ("0", "-5", "10000", "soon"):
            with (
                self.assertRaises(SystemExit),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                parser.parse_args(["--year", year])

    def test_closed_stream(self) -> None:
        """Show no loading bar if there's nowhere to show it."""
        with mock.patch.object(sys, "stderr", None):
            self.assertIsNone(cli.make_progress())


if __name__ == "__main__":
    unittest.main()
