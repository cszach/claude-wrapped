"""Load Claude Code's local usage data and stitch it into one year.

Three sources live under ~/.claude, each covering a different stretch of
time:

  stats-cache.json     daily totals (messages, sessions, tool calls)
  history.jsonl        one row per prompt typed in the CLI
  projects/**/*.jsonl  full session logs (tokens, tools, models, edits)

For every calendar day we take the richest source that has it, so
nothing is counted twice. Everything is read-only and stays on this
machine.
"""

from __future__ import annotations

import json
import os
import random
import re
from collections import Counter, defaultdict
from dataclasses import astuple, dataclass, field
from datetime import date, datetime, timedelta
from fnmatch import fnmatchcase
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

JSONObject = dict[str, object]

CACHE_VERSION = 4

# Longer gaps between messages don't count as active time.
IDLE_GAP_SEC = 300

# How much of a prompt's text is kept.
MAX_TEXT_CHARS = 300

# What the CLI puts in a prompt instead of something long.
PLACEHOLDER = re.compile(r"\[(?:Pasted text|Image|File) ?#?\d*[^\]]*\]")

# Slash commands that drive the app, and ask Claude for nothing.
BUILTIN_COMMANDS = frozenset(
    """add-dir agents clear compact config context cost doctor effort
    exit export fast help hooks ide login logout mcp memory model
    permissions plugin quit rename resume status statusline
    terminal-setup theme usage vim""".split()
)


@dataclass
class TokenCounts:
    """Tokens by kind.

    Attributes:
        other: Tokens from daily summaries, which don't say what kind.
    """

    input: int = 0
    output: int = 0
    cache_read: int = 0
    cache_write: int = 0
    other: int = 0


@dataclass
class LongestSession:
    """The session with the most active time."""

    active_sec: float
    day: date
    project: str | None


@dataclass
class Prompt:
    """One prompt, as counted towards a day.

    Attributes:
        text: The start of it, or nothing if it was only a command.
    """

    time: datetime
    text: str
    directory: str | None = None
    session_id: str | None = None


@dataclass
class Raw:
    """Everything known about one year, before any analysis.

    Attributes:
        prompts: Exact number of prompts per day.
        summary_messages: Messages per day, for days that only have a
            daily summary.
        token_days: Days with known token counts.
        extra_tool_calls: Tool calls on summary-only days, which don't
            say which tool.
        log_days: Days backed by full session logs.
        typed: Prompts in order.
        is_partial: Whether some projects were left out.
    """

    year: int
    prompts: dict[date, int] = field(default_factory=dict)
    summary_messages: dict[date, int] = field(default_factory=dict)
    hours: list[int] = field(default_factory=lambda: [0] * 24)
    projects: Counter[str] = field(default_factory=Counter)
    session_count: int = 0
    model_tokens: Counter[str] = field(default_factory=Counter)
    tokens: TokenCounts = field(default_factory=TokenCounts)
    token_days: set[date] = field(default_factory=set)
    tools: Counter[str] = field(default_factory=Counter)
    extra_tool_calls: int = 0
    log_days: set[date] = field(default_factory=set)
    lines_added: int = 0
    lines_removed: int = 0
    pull_request_count: int = 0
    active_sec: float = 0.0
    longest: LongestSession | None = None
    typed: list[Prompt] = field(default_factory=list)
    is_partial: bool = False
    is_demo: bool = False


@dataclass
class PromptRecord:
    """A prompt found in a session log."""

    prompt_id: str
    epoch_sec: float
    directory: str | None
    text: str


@dataclass
class MessageRecord:
    """A reply from Claude found in a session log."""

    message_id: str
    epoch_sec: float
    model: str
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int


@dataclass
class ToolRecord:
    """A tool call found in a session log."""

    tool_id: str
    epoch_sec: float
    name: str
    lines_added: int
    lines_removed: int


@dataclass
class PullRequestRecord:
    """A pull request found in a session log."""

    url: str
    epoch_sec: float


@dataclass
class Transcript:
    """The few facts we need from one session log.

    Attributes:
        active_spans: When each stretch of activity started and ended,
            in seconds since 1970.
    """

    session_id: str
    is_subagent: bool
    directory: str | None = None
    directories: list[str] = field(default_factory=list)
    prompts: list[PromptRecord] = field(default_factory=list)
    messages: list[MessageRecord] = field(default_factory=list)
    tools: list[ToolRecord] = field(default_factory=list)
    pull_requests: list[PullRequestRecord] = field(default_factory=list)
    active_spans: list[tuple[float, float]] = field(default_factory=list)


class UnknownProjectError(Exception):
    """There's no project to leave out with a given name."""


def get_claude_dir(override: str | None) -> Path:
    """Return the folder that holds Claude Code's data.

    Args:
        override: A folder to use instead of the usual one.

    Returns:
        The override, else `CLAUDE_CONFIG_DIR`, else `~/.claude`.
    """
    if override:
        return Path(override).expanduser()

    configured = os.environ.get("CLAUDE_CONFIG_DIR")

    if configured:
        return Path(configured).expanduser()

    return Path.home() / ".claude"


def get_worktree_project(directory: str) -> str | None:
    """Return the project of a worktree that's kept in the home folder.

    Args:
        directory: Path of any directory.

    Returns:
        The project's folder name, or None if it isn't such a worktree.
    """
    match = re.search(r"[/\\]\.claude-worktrees[/\\]([^/\\]+)", directory)

    return match.group(1) if match else None


def get_project_name(directory: object) -> str | None:
    """Return the project a working directory belongs to.

    Args:
        directory: Path of the directory. Anything but text is ignored.

    Returns:
        The project's folder name, or None if it isn't a real project.
    """
    if not isinstance(directory, str) or not directory:
        return None

    if "scratch-workspaces" in directory:
        return None

    worktree_project = get_worktree_project(directory)

    if worktree_project is not None:
        return worktree_project

    pattern = r"[/\\]\.(?:claude[/\\])?worktrees[/\\]"
    root = re.split(pattern, directory)[0].rstrip("/\\")

    # Nothing is left of the top folder, or just a drive on Windows.
    if re.fullmatch(r"(?:[A-Za-z]:)?", root):
        return None

    if os.path.normcase(root) == os.path.normcase(Path.home()):
        return None

    return re.split(r"[/\\]", root)[-1] or None


def parse_epoch_sec(timestamp: object) -> float | None:
    """Return a timestamp as seconds since 1970.

    Args:
        timestamp: ISO 8601 text, or seconds or milliseconds.

    Returns:
        The time in seconds, or None if it can't be understood.
    """
    try:
        if isinstance(timestamp, str):
            epoch_sec = datetime.fromisoformat(
                timestamp.replace("Z", "+00:00")
            ).timestamp()
        elif isinstance(timestamp, (int, float)):
            # Seconds won't get this large for another thousand years.
            epoch_sec = timestamp / (1000 if timestamp > 1e11 else 1)
        else:
            return None

        # Damaged logs can have times that aren't in any year.
        datetime.fromtimestamp(epoch_sec)
    except (ValueError, OverflowError, OSError):
        return None

    return epoch_sec


def parse_day(text: object) -> date | None:
    """Return the date that some text starts with, or None."""
    try:
        return date.fromisoformat(str(text)[:10])
    except ValueError:
        return None


def parse_object(line: str) -> JSONObject | None:
    """Return the JSON object in a line of text, or None."""
    try:
        value = json.loads(line)
    except (ValueError, RecursionError):
        return None

    return value if isinstance(value, dict) else None


def get_int(record: JSONObject, key: str) -> int:
    """Return a number from a JSON object, or 0 if it isn't one."""
    value = record.get(key)

    try:
        return int(value) if isinstance(value, (int, float)) else 0
    except (ValueError, OverflowError):
        return 0


def get_text(record: JSONObject, key: str) -> str | None:
    """Return text from a JSON object, or None if empty or not text."""
    value = record.get(key)

    return value if isinstance(value, str) and value else None


def get_objects(record: JSONObject, key: str) -> list[JSONObject]:
    """Return the objects in a list that is inside a JSON object."""
    value = record.get(key)

    if not isinstance(value, list):
        return []

    return [item for item in value if isinstance(item, dict)]


def is_builtin_command(text: str) -> bool:
    """Return whether a prompt is a slash command for the app itself."""
    match = re.match(r"/([\w:-]+)", text.strip())

    return match is not None and match.group(1) in BUILTIN_COMMANDS


def get_prompt_text(message: JSONObject) -> str | None:
    """Return the text a person typed.

    Args:
        message: A user message from a session log.

    Returns:
        The text, or None for tool results and rows added by the app.
    """
    content = message.get("content")

    if isinstance(content, str):
        text = content
    else:
        blocks = get_objects(message, "content")

        if any(block.get("type") == "tool_result" for block in blocks):
            return None

        text = "\n".join(
            get_text(block, "text") or ""
            for block in blocks
            if block.get("type") == "text"
        )

    text = text.strip()

    if not text or text.startswith(("[Request interrupted", "Caveat:")):
        return None

    if text.startswith("<"):
        match = re.search(r"<command-name>\s*(/[\w:-]+)", text[:400])

        if match is None or is_builtin_command(match.group(1)):
            return None

    return text


def clean_text(text: str) -> str:
    """Return the start of what someone typed, on one line.

    Args:
        text: A prompt.

    Returns:
        The text without code blocks and placeholders, or nothing if it
        was a command.
    """
    if text.lstrip().startswith(("/", "<", "!")):
        return ""

    text = re.sub(r"```.*?(?:```|$)", " ", text, flags=re.DOTALL)
    words = PLACEHOLDER.sub(" ", text).split()
    line = "".join(char for char in " ".join(words) if char.isprintable())

    return line[:MAX_TEXT_CHARS]


def count_text_lines(text: object) -> int:
    """Return how many lines some text has, or 0 if it isn't text."""
    return len(text.splitlines()) if isinstance(text, str) else 0


def count_changed_lines(edit: JSONObject) -> tuple[int, int]:
    """Return the lines added and removed by replacing some text."""
    old_lines = Counter((get_text(edit, "old_string") or "").splitlines())
    new_lines = Counter((get_text(edit, "new_string") or "").splitlines())
    added = sum((new_lines - old_lines).values())
    removed = sum((old_lines - new_lines).values())

    return added, removed


def count_edit_lines(tool: str, tool_input: object) -> tuple[int, int]:
    """Return the lines added and removed by a tool call."""
    if not isinstance(tool_input, dict):
        return 0, 0

    if tool == "Write":
        return count_text_lines(tool_input.get("content")), 0

    if tool == "NotebookEdit":
        return count_text_lines(tool_input.get("new_source")), 0

    if tool == "Edit":
        return count_changed_lines(tool_input)

    added = 0
    removed = 0

    if tool == "MultiEdit":
        for edit in get_objects(tool_input, "edits"):
            edit_added, edit_removed = count_changed_lines(edit)
            added += edit_added
            removed += edit_removed

    return added, removed


def load_history(path: Path, year: int) -> dict[date, list[Prompt]]:
    """Load the prompts typed in the CLI.

    Args:
        path: The history file.
        year: The only year to load.

    Returns:
        Prompts by day. Empty if the file can't be read.
    """
    prompts = defaultdict(list)

    try:
        file = open(path, encoding="utf-8", errors="replace")
    except OSError:
        return prompts

    with file:
        for line in file:
            record = parse_object(line)

            if record is None:
                continue

            epoch_sec = parse_epoch_sec(record.get("timestamp"))

            if epoch_sec is None:
                continue

            time = datetime.fromtimestamp(epoch_sec)

            if time.year != year:
                continue

            text = get_text(record, "display")

            if text is None or not text.strip() or is_builtin_command(text):
                continue

            prompts[time.date()].append(
                Prompt(
                    time,
                    clean_text(text),
                    get_text(record, "project"),
                    get_text(record, "sessionId"),
                )
            )

    return prompts


def parse_message(
    record: JSONObject, message: JSONObject, epoch_sec: float
) -> MessageRecord | None:
    """Return a reply's model and token counts.

    Args:
        record: The log row.
        message: The message inside the row.
        epoch_sec: When the row was written.

    Returns:
        The reply, or None if it has no token counts.
    """
    model = get_text(message, "model")
    usage = message.get("usage")

    if not isinstance(usage, dict) or not model or model == "<synthetic>":
        return None

    return MessageRecord(
        get_text(message, "id") or get_text(record, "uuid") or "",
        epoch_sec,
        model,
        get_int(usage, "input_tokens"),
        get_int(usage, "output_tokens"),
        get_int(usage, "cache_read_input_tokens"),
        get_int(usage, "cache_creation_input_tokens"),
    )


def parse_tools(message: JSONObject, epoch_sec: float) -> list[ToolRecord]:
    """Return the tool calls in a reply, in order."""
    tools = []

    for block in get_objects(message, "content"):
        tool_id = get_text(block, "id")

        if block.get("type") != "tool_use" or tool_id is None:
            continue

        name = str(block.get("name") or "?")
        added, removed = count_edit_lines(name, block.get("input"))
        tools.append(ToolRecord(tool_id, epoch_sec, name, added, removed))

    return tools


def get_active_spans(times_sec: list[float]) -> list[tuple[float, float]]:
    """Return when stretches between idle gaps started and ended."""
    spans: list[tuple[float, float]] = []

    for time_sec in sorted(times_sec):
        if spans and time_sec - spans[-1][1] < IDLE_GAP_SEC:
            spans[-1] = (spans[-1][0], time_sec)
        else:
            spans.append((time_sec, time_sec))

    return [span for span in spans if span[0] < span[1]]


def get_session_id(path: Path) -> str:
    """Return the session that a log belongs to."""
    parts = path.parts

    if "subagents" in parts:
        return parts[parts.index("subagents") - 1]

    return path.stem


def parse_transcript(path: Path) -> Transcript:
    """Boil one session log down to the few facts we need."""
    transcript = Transcript(get_session_id(path), "subagents" in path.parts)
    messages: dict[str, MessageRecord] = {}
    tools: dict[str, ToolRecord] = {}
    pull_requests: dict[str, PullRequestRecord] = {}
    directories = set()
    times_sec = []

    # Older versions kept subagents' logs next to the session's.
    is_old_subagent = not transcript.is_subagent and path.stem.startswith(
        "agent-"
    )

    with open(path, encoding="utf-8", errors="replace") as file:
        for line in file:
            # Parsing JSON is slow, so skip most rows without doing it.
            if not any(
                marker in line
                for marker in (
                    '"type":"assistant"',
                    '"type":"user"',
                    '"type":"pr-link"',
                )
            ):
                continue

            record = parse_object(line)

            if record is None:
                continue

            kind = record.get("type")
            epoch_sec = parse_epoch_sec(record.get("timestamp"))

            if epoch_sec is None:
                continue

            if kind == "pr-link":
                url = get_text(record, "prUrl")

                if url is not None:
                    row = PullRequestRecord(url, epoch_sec)
                    pull_requests.setdefault(url, row)

                continue

            message = record.get("message")

            if kind not in ("assistant", "user") or not isinstance(
                message, dict
            ):
                continue

            directory = get_text(record, "cwd")
            transcript.directory = directory or transcript.directory

            if directory is not None:
                directories.add(directory)

            if is_old_subagent:
                session_id = get_text(record, "sessionId")
                transcript.session_id = session_id or transcript.session_id

            is_subagent = transcript.is_subagent or bool(
                record.get("isSidechain")
            )

            if not is_subagent:
                times_sec.append(epoch_sec)

            if kind == "assistant":
                reply = parse_message(record, message, epoch_sec)

                if reply is not None:
                    known = messages.get(reply.message_id)

                    # Rows repeat while a reply streams in. Keep the
                    # fullest count.
                    if (
                        known is None
                        or reply.output_tokens >= known.output_tokens
                    ):
                        messages[reply.message_id] = reply

                for tool in parse_tools(message, epoch_sec):
                    tools[tool.tool_id] = tool

                continue

            text = get_prompt_text(message)

            if (
                text is not None
                and not is_subagent
                and not record.get("isMeta")
                and not record.get("isCompactSummary")
            ):
                prompt_id = get_text(record, "uuid")
                transcript.prompts.append(
                    PromptRecord(
                        prompt_id or f"{path.stem}:{epoch_sec}",
                        epoch_sec,
                        directory,
                        clean_text(text),
                    )
                )

    transcript.messages = list(messages.values())
    transcript.tools = list(tools.values())
    transcript.pull_requests = list(pull_requests.values())
    transcript.directories = sorted(directories)
    transcript.active_spans = get_active_spans(times_sec)

    return transcript


def decode_transcript(values: object) -> Transcript | None:
    """Return a transcript from the cache, or None if it's damaged."""
    try:
        transcript = Transcript(*values)
        transcript.prompts = [PromptRecord(*row) for row in transcript.prompts]
        transcript.messages = [
            MessageRecord(*row) for row in transcript.messages
        ]
        transcript.tools = [ToolRecord(*row) for row in transcript.tools]
        transcript.pull_requests = [
            PullRequestRecord(*row) for row in transcript.pull_requests
        ]
        transcript.active_spans = [
            (start_sec, end_sec)
            for start_sec, end_sec in transcript.active_spans
        ]
    except (TypeError, ValueError):
        return None

    return transcript


def get_cache_path() -> Path:
    """Return the file that remembers parsed session logs."""
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    name = f"transcripts-v{CACHE_VERSION}.json"

    return Path(base) / "claude-wrapped" / name


def load_object(path: Path) -> JSONObject:
    """Return the JSON object in a file, or {} if it can't be read."""
    try:
        return parse_object(path.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        return {}


def save_cache(path: Path, entries: JSONObject) -> None:
    """Write the cache, or do nothing if that fails."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)

        # Swapping a finished file in means nobody sees half of one.
        temporary_path = path.with_suffix(".tmp")

        # It holds what people typed, so only they can read it.
        temporary_path.touch(mode=0o600)
        temporary_path.chmod(0o600)
        temporary_path.write_text(
            json.dumps(entries, separators=(",", ":")), encoding="utf-8"
        )
        temporary_path.replace(path)

        for old_path in path.parent.glob("transcripts-v*.json"):
            if old_path != path:
                old_path.unlink()
    except OSError:
        pass


def load_transcripts(
    root: Path,
    progress: Callable[[int, int], None] | None,
    use_cache: bool,
) -> list[Transcript]:
    """Load every session log.

    Args:
        root: The folder to search.
        progress: Called with the number of files done and in total.
        use_cache: Whether to remember logs that haven't changed.

    Returns:
        One transcript per log that could be read.
    """
    paths = sorted(root.rglob("*.jsonl")) if root.is_dir() else []
    cache_path = get_cache_path()
    old_entries = load_object(cache_path) if use_cache else {}
    new_entries: JSONObject = {}
    is_outdated = False
    transcripts = []

    for done_count, path in enumerate(paths):
        if progress is not None:
            progress(done_count, len(paths))

        try:
            status = path.stat()
        except OSError:
            continue

        key = [status.st_size, status.st_mtime_ns]
        entry = old_entries.get(str(path))
        transcript = None

        if isinstance(entry, dict) and entry.get("key") == key:
            transcript = decode_transcript(entry.get("values"))

        if transcript is not None:
            new_entries[str(path)] = entry
        else:
            try:
                transcript = parse_transcript(path)
            except OSError:
                continue

            is_outdated = True

            if use_cache:
                values = astuple(transcript)
                new_entries[str(path)] = {"key": key, "values": values}

        transcripts.append(transcript)

    if progress is not None:
        progress(len(paths), len(paths))

    if use_cache and (is_outdated or len(new_entries) != len(old_entries)):
        save_cache(cache_path, new_entries)

    return transcripts


def get_real_path(path: str) -> str:
    """Return a path with its links followed, if it can be."""
    try:
        return os.path.realpath(path)
    except (OSError, ValueError):
        return path


def is_inside(path: str, folder: str) -> bool:
    """Return whether a path is a folder or inside it, ignoring case."""
    path, folder = (
        name.replace("\\", "/").rstrip("/").lower() for name in (path, folder)
    )

    return f"{path}/".startswith(f"{folder}/")


def is_excluded(directory: str | None, pattern: str) -> bool:
    """Return whether a directory should be left out.

    Args:
        directory: The directory.
        pattern: A path, or the name of a folder that the directory is
            or is in. It can have wildcards.
    """
    if directory is None:
        return False

    is_path = "/" in pattern or "\\" in pattern

    if is_path or pattern in (".", "..", "~"):
        folder = os.path.abspath(os.path.expanduser(pattern))

        # Logs can have either name of a folder that's linked to.
        return any(
            is_inside(path, name)
            for path in (directory, get_real_path(directory))
            for name in (folder, get_real_path(folder))
        )

    return any(
        fnmatchcase(name.lower(), pattern.lower())
        for name in re.split(r"[/\\]", directory)
        if name
    )


def get_excluded_dirs(
    directories: Iterable[str], patterns: Sequence[str]
) -> set[str]:
    """Return the directories that should be left out.

    Args:
        directories: Every known directory.
        patterns: What to leave out.

    Returns:
        The directories.

    Raises:
        UnknownProjectError: A pattern matches nothing, so it might be a
            mistake.
    """
    known = set(directories)
    excluded = set()

    for pattern in patterns:
        matches = {
            directory for directory in known if is_excluded(directory, pattern)
        }

        if not matches:
            raise UnknownProjectError(f"no project matches {pattern}")

        excluded |= matches

    # These worktrees are kept outside the project's folder.
    projects = {get_project_name(directory) for directory in excluded}
    excluded.update(
        directory
        for directory in known
        if (project := get_worktree_project(directory)) is not None
        and project in projects
    )

    return excluded


def add_messages(raw: Raw, transcript: Transcript, seen: set[str]) -> None:
    """Add a transcript's replies to the year.

    Args:
        raw: The year.
        transcript: Where the replies come from.
        seen: IDs already added. Resumed sessions repeat them.
    """
    tokens = raw.tokens

    for message in transcript.messages:
        if message.message_id in seen:
            continue

        seen.add(message.message_id)
        day = datetime.fromtimestamp(message.epoch_sec).date()

        if day.year != raw.year:
            continue

        raw.model_tokens[message.model] += (
            message.input_tokens + message.output_tokens
        )
        tokens.input += message.input_tokens
        tokens.output += message.output_tokens
        tokens.cache_read += message.cache_read_tokens
        tokens.cache_write += message.cache_write_tokens
        raw.token_days.add(day)
        raw.log_days.add(day)


def add_tools(raw: Raw, transcript: Transcript, seen: set[str]) -> None:
    """Add a transcript's tool calls to the year.

    Args:
        raw: The year.
        transcript: Where the tool calls come from.
        seen: IDs already added. Resumed sessions repeat them.
    """
    for tool in transcript.tools:
        if tool.tool_id in seen:
            continue

        seen.add(tool.tool_id)

        if datetime.fromtimestamp(tool.epoch_sec).year == raw.year:
            raw.tools[tool.name] += 1
            raw.lines_added += tool.lines_added
            raw.lines_removed += tool.lines_removed


def add_active_time(
    raw: Raw, transcript: Transcript, seen_ends_sec: dict[float, float]
) -> None:
    """Add a transcript's active time to the year.

    Args:
        raw: The year.
        transcript: Where the active time comes from.
        seen_ends_sec: Where the time already added ended, by where it
            started. Copied sessions repeat it.
    """
    year_start_sec = datetime(raw.year, 1, 1).timestamp()
    year_end_sec = datetime(raw.year + 1, 1, 1).timestamp()
    active_sec = 0.0
    first_day = None

    for span_start_sec, span_end_sec in transcript.active_spans:
        start_sec = max(span_start_sec, year_start_sec)
        end_sec = min(span_end_sec, year_end_sec)

        if start_sec >= end_sec:
            continue

        active_sec += end_sec - start_sec
        seen_end_sec = seen_ends_sec.get(start_sec, start_sec)
        raw.active_sec += max(0.0, end_sec - seen_end_sec)
        seen_ends_sec[start_sec] = max(end_sec, seen_end_sec)

        if first_day is None:
            first_day = datetime.fromtimestamp(start_sec).date()

    if first_day is not None and (
        raw.longest is None or active_sec > raw.longest.active_sec
    ):
        project = get_project_name(transcript.directory)
        raw.longest = LongestSession(active_sec, first_day, project)


def add_transcripts(
    raw: Raw, transcripts: list[Transcript], excluded: list[Transcript]
) -> dict[date, list[Prompt]]:
    """Add session logs to the year.

    Args:
        raw: The year.
        transcripts: The session logs.
        excluded: Logs to leave out, even where others repeat them.

    Returns:
        The prompts in the logs, by day.
    """
    prompts = defaultdict(list)
    seen_prompts: set[str] = set()
    seen_messages: set[str] = set()
    seen_tools: set[str] = set()
    seen_ends_sec: dict[float, float] = {}
    first_seen_sec: dict[str, float] = {}
    excluded_urls = set()

    for transcript in excluded:
        seen_prompts.update(row.prompt_id for row in transcript.prompts)
        seen_messages.update(row.message_id for row in transcript.messages)
        seen_tools.update(row.tool_id for row in transcript.tools)
        excluded_urls.update(row.url for row in transcript.pull_requests)

    for transcript in transcripts:
        for prompt in transcript.prompts:
            if prompt.prompt_id in seen_prompts:
                continue

            seen_prompts.add(prompt.prompt_id)
            time = datetime.fromtimestamp(prompt.epoch_sec)

            if time.year == raw.year:
                prompts[time.date()].append(
                    Prompt(
                        time,
                        prompt.text,
                        prompt.directory,
                        transcript.session_id,
                    )
                )

        add_messages(raw, transcript, seen_messages)
        add_tools(raw, transcript, seen_tools)

        if not transcript.is_subagent:
            add_active_time(raw, transcript, seen_ends_sec)

        for row in transcript.pull_requests:
            seen_sec = first_seen_sec.get(row.url, row.epoch_sec)
            first_seen_sec[row.url] = min(seen_sec, row.epoch_sec)

    raw.pull_request_count = sum(
        datetime.fromtimestamp(epoch_sec).year == raw.year
        for url, epoch_sec in first_seen_sec.items()
        if url not in excluded_urls
    )

    return prompts


def add_prompts(
    raw: Raw,
    history: dict[date, list[Prompt]],
    logged: dict[date, list[Prompt]],
) -> None:
    """Add each day's prompts, from whichever source saw more of them.

    Args:
        raw: The year.
        history: Prompts from the CLI history, by day.
        logged: Prompts from session logs, by day.
    """
    session_ids = set()

    for day in sorted(set(history) | set(logged)):
        prompts = max(history.get(day, []), logged.get(day, []), key=len)

        if not prompts:
            continue

        raw.prompts[day] = len(prompts)
        raw.typed.extend(prompts)

        for prompt in prompts:
            raw.hours[prompt.time.hour] += 1
            project = get_project_name(prompt.directory)

            if project:
                raw.projects[project] += 1

            if prompt.session_id:
                session_ids.add(prompt.session_id)

    raw.session_count = len(session_ids)
    raw.typed.sort(key=lambda prompt: prompt.time)


def add_summaries(raw: Raw, summaries: JSONObject) -> None:
    """Fill in the days that nothing else remembers.

    Args:
        raw: The year.
        summaries: Claude Code's daily totals.
    """
    for record in get_objects(summaries, "dailyActivity"):
        day = parse_day(record.get("date"))

        if day is None or day.year != raw.year or day in raw.prompts:
            continue

        message_count = get_int(record, "messageCount")

        if message_count <= 0:
            continue

        raw.summary_messages[day] = message_count
        raw.session_count += get_int(record, "sessionCount")

        if day not in raw.log_days:
            raw.extra_tool_calls += get_int(record, "toolCallCount")

    for record in get_objects(summaries, "dailyModelTokens"):
        day = parse_day(record.get("date"))
        tokens_by_model = record.get("tokensByModel")

        if (
            day is None
            or day.year != raw.year
            or day in raw.log_days
            or not isinstance(tokens_by_model, dict)
        ):
            continue

        for model in tokens_by_model:
            token_count = get_int(tokens_by_model, model)

            if token_count > 0:
                raw.model_tokens[model] += token_count
                raw.tokens.other += token_count
                raw.token_days.add(day)


def split_excluded(
    history: dict[date, list[Prompt]],
    transcripts: list[Transcript],
    patterns: Sequence[str],
) -> tuple[dict[date, list[Prompt]], list[Transcript], list[Transcript]]:
    """Separate the projects to leave out from the rest.

    A session is left out if any of it was in one of those projects, or
    if it's unknown where it was.

    Args:
        history: Prompts from the CLI history, by day.
        transcripts: The session logs.
        patterns: What to leave out.

    Returns:
        The history to keep, the logs to keep, and the logs to leave
        out.

    Raises:
        UnknownProjectError: A pattern matches nothing.
    """
    directories = {
        directory
        for transcript in transcripts
        for directory in transcript.directories
    }
    directories.update(
        prompt.directory
        for prompts in history.values()
        for prompt in prompts
        if prompt.directory is not None
    )
    excluded_dirs = get_excluded_dirs(directories, patterns)
    known_ids = {log.session_id for log in transcripts if log.directories}
    session_ids = {
        log.session_id
        for log in transcripts
        if log.session_id not in known_ids
        or excluded_dirs.intersection(log.directories)
    }
    session_ids.update(
        prompt.session_id
        for prompts in history.values()
        for prompt in prompts
        if prompt.session_id is not None and prompt.directory in excluded_dirs
    )

    kept_history = {
        day: [
            prompt
            for prompt in prompts
            if prompt.directory is not None
            and prompt.directory not in excluded_dirs
            and prompt.session_id not in session_ids
        ]
        for day, prompts in history.items()
    }
    kept = [log for log in transcripts if log.session_id not in session_ids]
    excluded = [log for log in transcripts if log.session_id in session_ids]

    # Old history doesn't say which session it's from, so what was typed
    # might be from one that's left out.
    for prompts in kept_history.values():
        for prompt in prompts:
            if prompt.session_id is None:
                prompt.text = ""

    return kept_history, kept, excluded


def load(
    year: int,
    root: Path,
    progress: Callable[[int, int], None] | None = None,
    use_cache: bool = True,
    excludes: Sequence[str] = (),
) -> Raw:
    """Load one year of usage from every source.

    Args:
        year: The year to load.
        root: Claude Code's data folder.
        progress: Called with the number of logs done and in total.
        use_cache: Whether to remember logs that haven't changed.
        excludes: Projects to leave out.

    Returns:
        The year.

    Raises:
        UnknownProjectError: There's no such project to leave out.
    """
    raw = Raw(year)
    history = load_history(root / "history.jsonl", year)
    transcripts = load_transcripts(root / "projects", progress, use_cache)
    excluded: list[Transcript] = []

    if excludes:
        history, transcripts, excluded = split_excluded(
            history, transcripts, excludes
        )
        raw.is_partial = True

    logged = add_transcripts(raw, transcripts, excluded)
    add_prompts(raw, history, logged)

    # Daily totals don't say which project they're for.
    if not excludes:
        add_summaries(raw, load_object(root / "stats-cache.json"))

    return raw


def add_demo_texts(raw: Raw) -> None:
    """Make up what was typed."""
    rng = random.Random(raw.year + 1)
    weights = {
        "looks good, ship it": 12,
        "make it faster": 9,
        "why is this failing": 8,
        "fix the tests": 7,
        "one more time": 5,
        "can you clean this up": 4,
        "": 55,
    }

    for day, prompt_count in sorted(raw.prompts.items()):
        texts = rng.choices(
            list(weights), list(weights.values()), k=prompt_count
        )
        times = sorted(
            datetime(day.year, day.month, day.day, hour, rng.randrange(60))
            for hour in rng.choices(range(24), raw.hours, k=prompt_count)
        )
        raw.typed.extend(map(Prompt, times, texts))

    if raw.typed:
        raw.typed[0].text = "hello, Claude. let's build a moonbase"


def demo(year: int, excludes: Sequence[str] = ()) -> Raw:
    """Make up a believable year, for screenshots and trying it out.

    Args:
        year: The year.
        excludes: Projects to leave out.

    Returns:
        The year.

    Raises:
        UnknownProjectError: There's no such project to leave out.
    """
    rng = random.Random(year)
    raw = Raw(year, is_demo=True)

    so_far = max(date.today(), date(year, 1, 31))
    last_day = min(so_far, date(year, 12, 31))

    project_weights = {
        "moonbase": 30,
        "pixel-garden": 22,
        "api-gateway": 14,
        "tiny-compiler": 10,
        "dotfiles": 6,
        "side-quest": 5,
        "weekend-synth": 4,
        "paper-notes": 2,
    }

    for name in get_excluded_dirs(project_weights, excludes):
        del project_weights[name]

    projects = list(project_weights)
    weights = list(project_weights.values())

    night_weights = [2, 1, 1, 0, 0, 0]
    morning_weights = [1, 2, 4, 7, 9, 9]
    afternoon_weights = [6, 7, 9, 10, 9, 7]
    evening_weights = [5, 5, 7, 8, 7, 4]
    hour_weights = (
        night_weights + morning_weights + afternoon_weights + evening_weights
    )

    day = date(year, 1, 1)
    mood = 0.6

    while day <= last_day:
        mood = min(0.95, max(0.15, mood + rng.uniform(-0.12, 0.12)))
        weekend_factor = 0.7 if day.weekday() >= 5 else 1.0

        if rng.random() < mood * weekend_factor:
            prompt_count = max(1, int(rng.lognormvariate(3.0, 0.8)))
            raw.prompts[day] = prompt_count

            for _ in range(prompt_count):
                raw.hours[rng.choices(range(24), hour_weights)[0]] += 1

                if projects:
                    project = rng.choices(projects, weights)[0]
                    raw.projects[project] += 1

            raw.log_days.add(day)
            raw.token_days.add(day)

        day += timedelta(days=1)

    total = sum(raw.prompts.values())
    raw.session_count = total // 9
    raw.model_tokens.update(
        {
            "claude-opus-4-5-20251101": total * 5200,
            "claude-sonnet-4-5-20250929": total * 2900,
            "claude-haiku-4-5-20251001": total * 700,
        }
    )
    raw.tokens = TokenCounts(
        input=total * 1900,
        output=total * 6900,
        cache_read=total * 410_000,
        cache_write=total * 38_000,
    )

    tool_weights = {
        "Bash": 31,
        "Read": 24,
        "Edit": 19,
        "Grep": 9,
        "Write": 6,
        "Agent": 4,
        "Glob": 4,
        "WebSearch": 2,
        "TodoWrite": 1,
    }

    for tool, weight in tool_weights.items():
        raw.tools[tool] = total * weight // 8

    raw.lines_added = total * 23
    raw.lines_removed = total * 9
    raw.pull_request_count = total // 60
    raw.active_sec = total * 140.0

    best_day = max(raw.prompts, key=lambda day: raw.prompts[day])
    top_project = projects[0] if projects else None
    raw.longest = LongestSession(6.4 * 3600, best_day, top_project)
    add_demo_texts(raw)

    return raw
