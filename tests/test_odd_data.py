"""Tests for damaged, copied and unusual data."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from claude_wrapped import data

WORK = "/home/me/work"
SECRET = "/home/me/secret"


def make_row(
    number: int,
    directory: str | None = WORK,
    session_id: str = "s1",
    text: str = "hello there",
) -> str:
    """Return a log row with a prompt, a minute after the one before.

    Args:
        number: Which row of the log it is, from 0 to 9.
        directory: The working directory, if known.
        session_id: The session.
        text: What was typed.
    """
    row = {
        "type": "user",
        "uuid": f"u{number}",
        "timestamp": f"2025-06-01T12:0{number}:00Z",
        "sessionId": session_id,
        "message": {"content": text},
    }

    if directory is not None:
        row["cwd"] = directory

    return json.dumps(row, separators=(",", ":"))


def make_reply(reply_id: str, tokens: object = 5) -> str:
    """Return a log row with a reply.

    Args:
        reply_id: A name for it.
        tokens: How many tokens it says it wrote.
    """
    row = {
        "type": "assistant",
        "timestamp": "2025-06-01T12:09:00Z",
        "cwd": WORK,
        "sessionId": "s1",
        "isSidechain": True,
        "message": {
            "id": reply_id,
            "model": "claude-opus-4-5",
            "usage": {"output_tokens": tokens},
        },
    }

    return json.dumps(row, separators=(",", ":"))


class OddDataTest(unittest.TestCase):
    """Loads odd logs from a temporary folder."""

    root: Path

    def setUp(self) -> None:
        """Make the folder."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(os.path.realpath(folder.name))

    def write(self, name: str, *rows: str) -> None:
        """Write a file.

        Args:
            name: Its path inside the folder.
            *rows: Its lines.
        """
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(rows), encoding="utf-8")

    def load(self, *excludes: str) -> data.Raw:
        """Load 2025, leaving out some projects."""
        return data.load(2025, self.root, use_cache=False, excludes=excludes)

    def test_damaged_rows(self) -> None:
        """Skip rows that make no sense, and keep the rest."""
        times = ("1e300", "Infinity", "NaN", "1e15", "-1e18", '"0001-01-01"')
        history = [
            f'{{"display":"hi there","timestamp":{time}}}' for time in times
        ]
        logs = [
            make_row(0).replace('"2025-06-01T12:00:00Z"', time)
            for time in times
        ]
        deep = '{"type":"user","message":' + "[" * 200_000
        self.write("history.jsonl", *history, '{"a":' + "[" * 200_000)
        self.write("projects/a/s1.jsonl", *logs, deep, make_row(1))
        self.write(
            "projects/a/s2.jsonl",
            make_reply("m1", float("inf")),
            make_reply("m2"),
        )
        raw = self.load()
        self.assertEqual(sum(raw.prompts.values()), 1)
        self.assertEqual(raw.tokens.output, 5)

    def test_damaged_cache(self) -> None:
        """Read the logs again if the cache can't be read."""
        self.write("projects/a/s1.jsonl", make_row(0))
        (self.root / "stats-cache.json").write_bytes(b"\xff\xfe{}")
        cache = self.root / "cache" / "claude-wrapped"
        cache.mkdir(parents=True)
        path = cache / f"transcripts-v{data.CACHE_VERSION}.json"
        old_path = cache / "transcripts-v1.json"
        old_path.touch()

        with mock.patch.dict(
            os.environ, {"XDG_CACHE_HOME": str(self.root / "cache")}
        ):
            for content in (b"\xff\xfe\x00", b'{"a', b"[]", None):
                if content is not None:
                    path.write_bytes(content)

                raw = data.load(2025, self.root)
                self.assertEqual(sum(raw.prompts.values()), 1)

        # Windows doesn't have these.
        if os.name != "nt":
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

        self.assertFalse(old_path.exists())

    def test_copied_session(self) -> None:
        """Count a copied session's time once."""
        rows = [make_row(number) for number in range(5)]
        self.write("projects/a/s1.jsonl", *rows)
        self.write("projects/a/s2.jsonl", *rows, make_row(5))
        raw = self.load()
        self.assertEqual(sum(raw.prompts.values()), 6)
        self.assertEqual(raw.active_sec, 300)
        self.assertIsNotNone(raw.longest)
        self.assertEqual(raw.longest.active_sec, 300)

    def test_pull_request_counts_in_its_own_year(self) -> None:
        """Count a pull request in the year it was first seen."""
        rows = [
            json.dumps(
                {"type": "pr-link", "prUrl": url, "timestamp": time},
                separators=(",", ":"),
            )
            for url, time in (
                ("new", "2025-06-01T12:00:00Z"),
                ("old", "2024-06-01T12:00:00Z"),
                ("old", "2025-06-01T12:00:00Z"),
                ("damaged", "never"),
            )
        ]
        self.write("projects/a/s1.jsonl", make_row(0), *rows)
        self.assertEqual(self.load().pull_request_count, 1)

    @unittest.skipIf(os.name == "nt", "Windows rarely allows links")
    def test_exclude_linked_folder(self) -> None:
        """Leave out a folder by any of its names."""
        real = self.root / "real"
        real.mkdir()
        link = self.root / "link"
        link.symlink_to(real)
        self.write("projects/a/s1.jsonl", make_row(0, f"{real}/app"))
        self.write("projects/a/s2.jsonl", make_row(1, f"{link}/app", "s2"))
        self.write("projects/a/s3.jsonl", make_row(2, WORK, "s3"))

        for path in (real, link):
            raw = self.load(str(path))
            self.assertEqual(dict(raw.projects), {"work": 1}, path)

    def test_exclude_worktrees(self) -> None:
        """Leave out worktrees that are kept somewhere else."""
        worktree = "/home/me/.claude-worktrees/secret/blue-fox"
        self.write("projects/a/s1.jsonl", make_row(0, SECRET))
        self.write("projects/a/s2.jsonl", make_row(1, worktree, "s2"))
        self.write("projects/a/s3.jsonl", make_row(2, WORK, "s3"))
        self.assertEqual(dict(self.load().projects), {"secret": 2, "work": 1})

        for pattern in (SECRET, "secret", "/home/me/secret/"):
            raw = self.load(pattern)
            self.assertEqual(dict(raw.projects), {"work": 1}, pattern)

    def test_exclude_keeps_other_sessions(self) -> None:
        """Keep a session when just one of its logs has no folder."""
        self.write("projects/a/s1.jsonl", make_row(0))
        self.write(
            "projects/a/s1/subagents/w/journal.jsonl", make_row(1, None)
        )
        self.write("projects/a/s2.jsonl", make_row(2, SECRET, "s2"))
        self.write("projects/a/s3.jsonl", make_row(3, None, "s3"))
        raw = self.load("secret")
        self.assertEqual(dict(raw.projects), {"work": 1})
        self.assertEqual(sum(raw.prompts.values()), 1)

    def test_exclude_old_subagents(self) -> None:
        """Leave out a session's subagents, even from older versions."""
        self.write("projects/a/s1.jsonl", make_row(0, SECRET))
        self.write("projects/a/agent-x.jsonl", make_reply("m1"))
        self.write("projects/a/s2.jsonl", make_row(1, WORK, "s2"))
        self.assertEqual(self.load().tokens.output, 5)
        self.assertEqual(self.load("secret").tokens.output, 0)

    def test_exclude_old_history(self) -> None:
        """Don't keep words from old history, which has no sessions."""
        rows = [
            json.dumps(
                {
                    "display": "look at this",
                    "timestamp": "2025-06-01T12:00:00Z",
                    "project": project,
                }
            )
            for project in (WORK, SECRET)
        ]
        self.write("history.jsonl", *rows)
        self.assertEqual(len(self.load().typed), 2)
        raw = self.load("secret")
        self.assertEqual([typed.text for typed in raw.typed], [""])


if __name__ == "__main__":
    unittest.main()
