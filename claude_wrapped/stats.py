"""Turn the stitched data into the numbers that the slides show."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import TYPE_CHECKING

from .phrases import get_phrases, has_secret_word

if TYPE_CHECKING:
    from collections.abc import Iterable
    from datetime import datetime

    from .data import Raw


@dataclass
class Streaks:
    """Runs of days in a row."""

    longest: int
    start: date | None
    end: date | None
    current: int


@dataclass
class Daypart:
    """A nickname for a time of day."""

    name: str
    line: str


@dataclass
class Persona:
    """A nickname for a way of working.

    Attributes:
        score: How well it fits. 1 is a good match.
        rays: How many rays its starburst has.
    """

    score: float
    name: str
    line: str
    rays: int


@dataclass
class Moment:
    """Something special that happened.

    Attributes:
        label: What it was.
        value: When it was, or how long.
        detail: More about it, which can be empty.
    """

    label: str
    value: str
    detail: str


@dataclass
class Stats:
    """Everything the slides need.

    Attributes:
        ref: Today, or the last day of a past year.
        levels: How busy each day was, from 1 to 4.
        models: Name, tokens and share of each model.
        novels: Claude's output, in copies of War and Peace.
        prompt_note: Set when prompt counts miss some active days.
        token_note: Set when token counts miss some active days.
        log_note: Set when session logs miss some active days.
    """

    year: int
    demo: bool
    ref: date
    total_prompts: int = 0
    active_days: int = 0
    sessions: int = 0
    first_day: date | None = None
    levels: dict[date, int] = field(default_factory=dict)
    day_prompts: dict[date, int] = field(default_factory=dict)
    month_heat: list[int] = field(default_factory=lambda: [0] * 12)
    month_prompts: list[int] = field(default_factory=lambda: [0] * 12)
    top_month: int | None = None
    streak: int = 0
    streak_start: date | None = None
    streak_end: date | None = None
    current_streak: int = 0
    best_day: date | None = None
    best_day_prompts: int = 0
    hours: list[int] = field(default_factory=lambda: [0] * 24)
    peak_hour: int | None = None
    daypart: str = ""
    daypart_line: str = ""
    top_weekday: str = ""
    weekend_share: float = 0.0
    projects: list[tuple[str, int]] = field(default_factory=list)
    n_projects: int = 0
    models: list[tuple[str, int, float]] = field(default_factory=list)
    tokens_total: int = 0
    tokens_out: int = 0
    cache_share: float = 0.0
    novels: float = 0.0
    tools: list[tuple[str, int]] = field(default_factory=list)
    tool_calls: int = 0
    lines_added: int = 0
    lines_removed: int = 0
    prs: int = 0
    active_hours: float = 0.0
    longest_hours: float = 0.0
    longest_day: date | None = None
    longest_project: str | None = None
    persona: str = ""
    persona_line: str = ""
    persona_rays: int = 8
    phrases: list[tuple[str, int]] = field(default_factory=list)
    moments: list[Moment] = field(default_factory=list)
    prompt_note: str = ""
    token_note: str = ""
    log_note: str = ""


MONTHS = """January February March April May June July August September
    October November December""".split()
WEEKDAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()

# War and Peace, give or take a translation.
NOVEL_WORDS = 587_000
WORDS_PER_TOKEN = 0.75

MAGNITUDES = [(1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")]

DAYPARTS = [
    (
        range(5, 9),
        Daypart("EARLY BIRD", "Shipping before the world wakes up."),
    ),
    (range(9, 12), Daypart("MORNING MAKER", "Coffee in, prompts out.")),
    (
        range(12, 14),
        Daypart("LUNCH-BREAK HACKER", "Who needs a sandwich anyway."),
    ),
    (range(14, 18), Daypart("AFTERNOON ENGINE", "Peak hours, peak output.")),
    (
        range(18, 22),
        Daypart("EVENING TINKERER", "The day job ends, the real work starts."),
    ),
]
NIGHT_OWL = Daypart("NIGHT OWL", "The best ideas show up after midnight.")
NIGHT_HOURS = (22, 23, 0, 1, 2, 3, 4)

# How much of a prompt is quoted. Longer words might be passwords.

MAX_QUOTE_CHARS = 56
MAX_QUOTE_WORD_CHARS = 16

# Could be an address, a path, a code, or a key.
PRIVATE_WORD = re.compile(r"[@/\\=]|\d{4}|\d[.:-]\d|\d.*[^\W\d_]|[^\W\d_].*\d")

# Days further apart than this are in different ranges.
MAX_GAP_DAYS = 14

# A shorter break isn't special.
MIN_DAYS_OFF = 5

COLLABORATOR = Persona(
    0.5,
    "THE COLLABORATOR",
    "You and Claude, figuring it out one prompt at a time.",
    8,
)


def human(value: float) -> str:
    """Return a short form of a number, like 1.2K or 3M."""
    for size, suffix in MAGNITUDES:
        # From here, the next size down would show as 1000.
        if abs(value) >= size * 0.9995:
            scaled = value / size
            digits = f"{scaled:.0f}" if scaled >= 99.95 else f"{scaled:.1f}"

            return digits.removesuffix(".0") + suffix

    return f"{value:.0f}"


def commas(value: float) -> str:
    """Return a whole number with commas, like 1,234."""
    return f"{int(round(value)):,}"


def pluralize(noun: str, count: int) -> str:
    """Return a noun that fits a number of things."""
    return noun if count == 1 else f"{noun}s"


def short_date(day: date) -> str:
    """Return a date like Jan 2."""
    return f"{MONTHS[day.month - 1][:3]} {day.day}"


def hour_label(hour: int) -> str:
    """Return an hour like 3 PM."""
    return f"{hour % 12 or 12} {'AM' if hour < 12 else 'PM'}"


def format_span(start: date, end: date) -> str:
    """Return a range of dates like Jan 2 – Mar 2."""
    if start == end:
        return short_date(start)

    return f"{short_date(start)} – {short_date(end)}"


def fmt_ranges(days: Iterable[date]) -> str:
    """Return days as ranges, like Jan 2 – Mar 2 & Oct 3 – Dec 2."""
    spans: list[tuple[date, date]] = []

    for day in sorted(days):
        if spans and (day - spans[-1][1]).days <= MAX_GAP_DAYS:
            spans[-1] = (spans[-1][0], day)
        else:
            spans.append((day, day))

    return " & ".join(format_span(start, end) for start, end in spans)


def pretty_model(model: str) -> str:
    """Return a model's name as people say it, like Opus 4.5."""
    name = re.sub(r"^.*claude-", "", model.lower())
    name = re.sub(r"[-@]\d{8}.*$", "", name)
    name = re.sub(r"\[.*\]$|-v\d+:\d+$|-latest$", "", name)

    parts = name.split("-")
    words = [part.capitalize() for part in parts if part.isalpha()]
    numbers = [part for part in parts if part.isdigit()]
    title = " ".join(words) or model

    return f"{title} {'.'.join(numbers)}".strip()


def pretty_tool(name: str) -> str:
    """Return a tool's name, tidied up if it's from an MCP server."""
    if not name.startswith("mcp__"):
        return name

    parts = name.split("__")
    tool = parts[-1].replace("_", " ").replace("-", " ")
    server = parts[1] if len(parts) > 2 else ""
    server = re.sub(r"^(plugin_|claude_ai_)", "", server).split("_")[0]

    # Some servers only have a long ID for a name.
    if not server or re.fullmatch(r"[0-9a-f-]{16,}", server):
        return tool

    return f"{server}: {tool}"


def format_time(time: datetime) -> str:
    """Return a time of day like 3:07 AM."""
    hour, half = hour_label(time.hour).split()

    return f"{hour}:{time.minute:02} {half}"


def make_quote(text: str) -> str:
    """Return text in quotation marks, or nothing if it looks private.

    Args:
        text: What someone typed.

    Returns:
        The quote, cut short if it's long.
    """
    words = text.split()
    is_private = has_secret_word(text) or any(
        len(word) > MAX_QUOTE_WORD_CHARS or PRIVATE_WORD.search(word)
        for word in words
    )

    if not words or is_private:
        return ""

    quote = ""

    for word in words:
        if len(quote) + len(word) > MAX_QUOTE_CHARS:
            return f"“{quote.strip()}…”"

        quote += f"{word} "

    return f"“{quote.strip()}”"


def get_moments(raw: Raw, active: set[date], has_quotes: bool) -> list[Moment]:
    """Find the special moments of a year.

    Args:
        raw: The year.
        active: The active days.
        has_quotes: Whether they can have words that someone typed.

    Returns:
        The moments, in order of when to show them.
    """
    moments = []

    # Days with only a daily total might have had an earlier prompt.
    if raw.typed and raw.typed[0].time.date() == min(active):
        first = raw.typed[0]
        day = short_date(first.time.date())
        moments.append(
            Moment(
                "Your first prompt",
                f"{day} at {format_time(first.time)}",
                make_quote(first.text) if has_quotes else "",
            )
        )

    nights = [
        typed.time for typed in raw.typed if typed.time.hour in NIGHT_HOURS
    ]

    if nights:
        # The night starts at 10 PM.
        latest = max(
            nights, key=lambda time: ((time.hour + 2) % 24, time.minute)
        )
        day = short_date(latest.date())
        moments.append(
            Moment("Your latest night", format_time(latest), f"on {day}")
        )

    # Days off might have been spent on projects that were left out.
    if not raw.is_partial:
        ordered = sorted(active)
        breaks = [
            ((after - before).days - 1, after)
            for before, after in zip(ordered, ordered[1:])
        ]
        days_off, back = max(breaks, default=(0, None))

        if back is not None and days_off >= MIN_DAYS_OFF:
            moments.append(
                Moment(
                    "Your longest break",
                    f"{days_off} days off",
                    f"You came back on {short_date(back)}. We missed you.",
                )
            )

    return moments


def get_levels(counts: dict[date, int]) -> dict[date, int]:
    """Rank days by how busy they were.

    Args:
        counts: How much happened on each active day.

    Returns:
        A level from 1 to 4 for every day.
    """
    ordered = sorted(counts.values())

    if not ordered:
        return {}

    last_index = len(ordered) - 1
    thresholds = [
        ordered[int(last_index * fraction)] for fraction in (0.25, 0.5, 0.75)
    ]

    return {
        day: 1 + sum(count > threshold for threshold in thresholds)
        for day, count in counts.items()
    }


def get_streaks(days: set[date], today: date) -> Streaks:
    """Find the longest and current runs of active days.

    Args:
        days: The active days.
        today: The day to count the current run from. A run that ended
            yesterday is still current.

    Returns:
        Both runs.
    """
    one_day = timedelta(days=1)
    streaks = Streaks(0, None, None, 0)

    for start in sorted(days):
        if start - one_day in days:
            continue

        end = start

        while end + one_day in days:
            end += one_day

        length = (end - start).days + 1

        if length > streaks.longest:
            streaks.longest = length
            streaks.start = start
            streaks.end = end

    day = today if today in days else today - one_day

    while day in days:
        streaks.current += 1
        day -= one_day

    return streaks


def get_daypart(hour: int) -> Daypart:
    """Return the nickname for an hour of the day."""
    for hours, daypart in DAYPARTS:
        if hour in hours:
            return daypart

    return NIGHT_OWL


def get_tool_share(raw: Raw, *names: str) -> float:
    """Return the share of tool calls that went to some tools."""
    total = sum(raw.tools.values()) or 1

    return sum(raw.tools.get(name, 0) for name in names) / total


def get_persona(stats: Stats, raw: Raw) -> Persona:
    """Return the persona that fits the year best.

    The streak and the number of projects must be set.
    """
    night_prompts = sum(raw.hours[hour] for hour in NIGHT_HOURS)
    night_share = night_prompts / (sum(raw.hours) or 1)

    candidates = [
        Persona(
            get_tool_share(raw, "Agent", "Task", "Workflow") / 0.06,
            "THE ORCHESTRATOR",
            "Why do it yourself when you can run a fleet of agents?",
            12,
        ),
        Persona(
            night_share / 0.30,
            "THE MIDNIGHT SHIPPER",
            "Your best commits have a timestamp nobody should see.",
            7,
        ),
        Persona(
            stats.streak / 30,
            "THE MARATHONER",
            "Day after day after day. You don't break the chain.",
            16,
        ),
        Persona(
            stats.n_projects / 25,
            "THE JUGGLER",
            "So many projects in the air, and somehow none of them drop.",
            10,
        ),
        Persona(
            get_tool_share(raw, "Bash") / 0.38,
            "THE TERMINAL WHISPERER",
            "You and Claude speak fluent shell.",
            6,
        ),
        Persona(
            get_tool_share(raw, "Edit", "Write", "MultiEdit") / 0.36,
            "THE BUILDER",
            "Less talk, more diff. You came here to make things.",
            8,
        ),
        Persona(
            get_tool_share(raw, "Read", "Grep", "Glob") / 0.48,
            "THE DETECTIVE",
            "You read the whole codebase before touching a line.",
            9,
        ),
        Persona(
            get_tool_share(raw, "WebSearch", "WebFetch") / 0.08,
            "THE RESEARCHER",
            "Every answer starts with a dozen open tabs.",
            11,
        ),
    ]
    best = max(candidates, key=lambda persona: persona.score)

    return best if best.score >= COLLABORATOR.score else COLLABORATOR


def add_activity(
    stats: Stats, raw: Raw, active: set[date], today: date
) -> None:
    """Work out active days, months and streaks."""
    stats.day_prompts = dict(raw.prompts)
    stats.total_prompts = sum(raw.prompts.values())
    stats.active_days = len(active)
    stats.sessions = raw.session_count
    stats.first_day = min(active) if active else None

    # Sources count different things, so each gets its own levels.
    stats.levels = {
        **get_levels(raw.summary_messages),
        **get_levels(raw.prompts),
    }

    for day, level in stats.levels.items():
        stats.month_heat[day.month - 1] += level

    for day, count in raw.prompts.items():
        stats.month_prompts[day.month - 1] += count

    if stats.total_prompts:
        stats.top_month = stats.month_prompts.index(max(stats.month_prompts))
    elif active:
        stats.top_month = stats.month_heat.index(max(stats.month_heat))

    streaks = get_streaks(active, today)
    stats.streak = streaks.longest
    stats.streak_start = streaks.start
    stats.streak_end = streaks.end
    stats.current_streak = streaks.current

    if raw.prompts:
        stats.best_day = max(raw.prompts, key=lambda day: raw.prompts[day])
        stats.best_day_prompts = raw.prompts[stats.best_day]


def add_habits(stats: Stats, raw: Raw) -> None:
    """Work out favourite hours and weekdays."""
    stats.hours = list(raw.hours)

    if sum(stats.hours):
        stats.peak_hour = stats.hours.index(max(stats.hours))
        daypart = get_daypart(stats.peak_hour)
        stats.daypart = daypart.name
        stats.daypart_line = daypart.line

    weekdays = [0] * 7

    for day, count in raw.prompts.items():
        weekdays[day.weekday()] += count

    total = sum(weekdays)

    if total:
        stats.top_weekday = WEEKDAYS[weekdays.index(max(weekdays))]
        stats.weekend_share = (weekdays[5] + weekdays[6]) / total


def add_models(stats: Stats, raw: Raw) -> None:
    """Work out favourite models and token totals."""
    by_model: Counter[str] = Counter()

    for model, count in raw.model_tokens.items():
        # Some servers don't report tokens.
        if count > 0:
            by_model[pretty_model(model)] += count

    total = sum(by_model.values())
    stats.models = [
        (name, count, count / total) for name, count in by_model.most_common(6)
    ]

    tokens = raw.tokens
    read_tokens = tokens.cache_read + tokens.cache_write + tokens.input
    stats.tokens_total = read_tokens + tokens.output + tokens.other
    stats.tokens_out = tokens.output
    stats.cache_share = tokens.cache_read / read_tokens if read_tokens else 0.0
    stats.novels = stats.tokens_out * WORDS_PER_TOKEN / NOVEL_WORDS


def add_work(stats: Stats, raw: Raw) -> None:
    """Work out favourite projects and tools, and what got made."""
    stats.projects = raw.projects.most_common(8)
    stats.n_projects = len(raw.projects)

    by_tool: Counter[str] = Counter()

    for tool, count in raw.tools.items():
        by_tool[pretty_tool(tool)] += count

    stats.tools = by_tool.most_common(8)
    stats.tool_calls = sum(raw.tools.values()) + raw.extra_tool_calls

    stats.lines_added = raw.lines_added
    stats.lines_removed = raw.lines_removed
    stats.prs = raw.pull_request_count
    stats.active_hours = raw.active_sec / 3600

    longest = raw.longest

    if longest is not None and longest.active_sec >= 600:
        stats.longest_hours = longest.active_sec / 3600
        stats.longest_day = longest.day
        stats.longest_project = longest.project


def add_notes(stats: Stats, raw: Raw, active: set[date]) -> None:
    """Say which dates the numbers cover, if that isn't all of them."""
    if raw.summary_messages and raw.prompts:
        first_day = short_date(min(raw.prompts))
        stats.prompt_note = f"prompts counted from {first_day}"

    most_days = len(active) * 0.9
    has_most_tokens = active and len(raw.token_days) >= most_days

    if raw.token_days and not has_most_tokens:
        stats.token_note = f"from {fmt_ranges(raw.token_days)}"

    if raw.log_days and len(raw.log_days) < most_days:
        stats.log_note = f"from session logs, {fmt_ranges(raw.log_days)}"


def compute(
    raw: Raw, today: date | None = None, has_quotes: bool = True
) -> Stats:
    """Work out everything the slides need.

    Args:
        raw: The year.
        today: Where the year ends so far. The real today if None.
        has_quotes: Whether to include words that someone typed.

    Returns:
        The year's numbers.
    """
    today = today or date.today()
    ref = today if today.year == raw.year else date(raw.year, 12, 31)
    stats = Stats(raw.year, raw.is_demo, ref)

    active = set(raw.prompts) | set(raw.summary_messages)

    add_activity(stats, raw, active, today)
    add_habits(stats, raw)
    add_models(stats, raw)
    add_work(stats, raw)

    stats.moments = get_moments(raw, active, has_quotes)

    if has_quotes:
        stats.phrases = get_phrases(typed.text for typed in raw.typed)

    persona = get_persona(stats, raw)
    stats.persona = persona.name
    stats.persona_line = persona.line
    stats.persona_rays = persona.rays

    add_notes(stats, raw, active)

    return stats
