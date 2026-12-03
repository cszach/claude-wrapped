"""Finds the phrases that someone types most."""

from __future__ import annotations

import re
from collections import Counter
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

MAX_WORDS = 4
MAX_PHRASES = 5

# Phrases typed in fewer prompts than this aren't habits.
MIN_PROMPTS = 3

# Longer words are more likely to be code than speech.
MAX_WORD_CHARS = 14

# A whole prompt, like "go ahead", says more than part of one.
WHOLE_PROMPT_BONUS = 1.5

# Prompts with these might give something away.
SECRET_WORD = re.compile(
    r"\b(?:api[ _-]?keys?|keys?|logins?|pass(?:code|phrase|wd|word)s?|pins?"
    r"|pwds?|secrets?|credentials?|tokens?)\b",
    re.IGNORECASE,
)

# Words that no phrase starts or ends with.
EDGE_WORDS = frozenset(
    """a an and are as at be been but by for from had has have if in
    into is its of on or so than that's the their then there these they
    to was were which will with your my our""".split()
)

# A phrase needs a word that isn't one of these.
COMMON_WORDS = EDGE_WORDS | frozenset(
    """about all also am any because can could did do does don't each
    get give go how i i'm i've it it's just let like me more need no not
    now one only other out please should some still that them thing
    things think this those through up use want we what when where
    while why would yes you""".split()
)


def has_secret_word(text: str) -> bool:
    """Return whether a prompt might have a password or a key in it."""
    return SECRET_WORD.search(text) is not None


def split_clauses(text: str) -> list[list[str]]:
    """Return the words of each part of a text between punctuation.

    Args:
        text: What someone typed. Anything that looks like code, such as
            a path, ends a part and isn't in any.

    Returns:
        The words, in lowercase.
    """
    clauses: list[list[str]] = [[]]

    for token in text.lower().replace("’", "'").split():
        word = token.strip("\"'()“”,.!?;:…")
        is_word = re.fullmatch(r"[^\W\d_]+(?:'[^\W\d_]+)?", word)

        if is_word and len(word) <= MAX_WORD_CHARS:
            clauses[-1].append(word)

        if not is_word or token[-1] in ",.!?;:…)":
            clauses.append([])

    return [clause for clause in clauses if clause]


def is_phrase(words: Sequence[str]) -> bool:
    """Return whether some words mean something by themselves."""
    return (
        words[0] not in EDGE_WORDS
        and words[-1] not in EDGE_WORDS
        and any(word not in COMMON_WORDS for word in words)
    )


def find_phrases(text: str) -> set[str]:
    """Return every phrase in a prompt, of two words or more."""
    phrases = set()

    for clause in split_clauses(text):
        for size in range(2, MAX_WORDS + 1):
            for start in range(len(clause) - size + 1):
                words = clause[start : start + size]

                if is_phrase(words):
                    phrases.add(" ".join(words))

    return phrases


def is_similar(phrase: str, other: str) -> bool:
    """Return whether at least half of a phrase's words are in both."""
    words = set(phrase.split())
    other_words = set(other.split())
    shared = len(words & other_words)

    return shared * 2 >= min(len(words), len(other_words))


def get_phrases(texts: Iterable[str]) -> list[tuple[str, int]]:
    """Find the phrases that are most like someone.

    Args:
        texts: Their prompts.

    Returns:
        Phrases and how many prompts have them, most typed first.
    """
    counts: Counter[str] = Counter()
    whole_counts: Counter[str] = Counter()
    seen = set()

    for text in texts:
        if has_secret_word(text):
            continue

        clauses = split_clauses(text)
        word_count = sum(len(clause) for clause in clauses)
        is_short = word_count == len(text.split()) <= MAX_WORDS

        # Long prompts that repeat word for word come from scripts.
        if not is_short and text in seen:
            continue

        seen.add(text)
        phrases = find_phrases(text)

        if is_short and len(clauses) == 1:
            whole = " ".join(clauses[0])
            whole_counts[whole] += 1
            phrases.add(whole)

        counts.update(phrases)

    def get_score(phrase: str) -> float:
        whole_share = whole_counts[phrase] / counts[phrase]
        bonus = 1 + (WHOLE_PROMPT_BONUS - 1) * whole_share

        return counts[phrase] * len(phrase.split()) ** 0.8 * bonus

    candidates = [
        phrase for phrase, count in counts.items() if count >= MIN_PROMPTS
    ]
    best: list[str] = []

    for phrase in sorted(
        candidates, key=lambda text: (-get_score(text), text)
    ):
        if not any(is_similar(phrase, other) for other in best):
            best.append(phrase)

        if len(best) == MAX_PHRASES:
            break

    best.sort(key=lambda phrase: -counts[phrase])

    return [(phrase, counts[phrase]) for phrase in best]
