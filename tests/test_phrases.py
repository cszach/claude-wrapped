"""Tests for finding phrases."""

from __future__ import annotations

import unittest

from claude_wrapped import phrases


class PhrasesTest(unittest.TestCase):
    """Finds phrases in made-up prompts."""

    def test_most_typed_comes_first(self) -> None:
        """Sort phrases by how many prompts have them."""
        texts = ["fix the tests"] * 4 + ["looks good"] * 6 + ["never mind"]
        self.assertEqual(
            phrases.get_phrases(texts),
            [("looks good", 6), ("fix the tests", 4)],
        )

    def test_phrases_inside_prompts(self) -> None:
        """Find phrases in longer prompts, whatever is around them."""
        texts = [f"{word}, make sure it works" for word in "abc"]
        found = dict(phrases.get_phrases(texts))
        self.assertEqual(list(found.values()), [3])

    def test_secrets_are_ignored(self) -> None:
        """Ignore prompts that might have a password in them."""
        texts = ["the password is: correct horse battery"] * 5
        texts += ["password correct horse"] * 5
        self.assertEqual(phrases.get_phrases(texts), [])

    def test_scripts_do_not_count(self) -> None:
        """Count a long prompt once, however often it repeats."""
        texts = ["check every open issue and write a short report"] * 50
        self.assertEqual(phrases.get_phrases(texts), [])

    def test_code_is_not_a_phrase(self) -> None:
        """Leave out paths, numbers and possible passwords."""
        texts = ["open src/app.py sk-12345abcdef now", "v2 token_x"] * 5
        self.assertEqual(phrases.get_phrases(texts), [])

    def test_similar_phrases_are_merged(self) -> None:
        """Keep only one of some phrases that share most words."""
        texts = ["please fix the tests"] * 5 + ["fix the tests now"] * 5
        self.assertEqual(len(phrases.get_phrases(texts)), 1)


if __name__ == "__main__":
    unittest.main()
