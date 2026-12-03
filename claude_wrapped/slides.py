"""The slides, and the layout that makes them fit any terminal.

A slide is a stack of blocks. Each block knows its own height, and has a
priority: 0 is essential, and blocks with higher numbers are dropped
first when the stack doesn't fit.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import zip_longest
from typing import TYPE_CHECKING, Final

from . import art, backgrounds, entrances, font, tunes
from .canvas import (
    BLACK,
    WHITE,
    Canvas,
    clamp,
    ease,
    get_text_width,
    mix,
    parse_hex,
    sample_gradient,
    triangle_wave,
    truncate,
)
from .stats import MONTHS, commas, hour_label, human, pluralize, short_date

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from .backgrounds import Background, Extent
    from .canvas import Color
    from .entrances import Opening
    from .stats import Moment, Stats
    from .synth import Tune


@dataclass(frozen=True)
class Palette:
    """A slide's colours.

    Attributes:
        background: Gradient behind everything.
        accent: Colour of highlights.
        big: Gradient for big text and charts.
        text: Colour of small text.
    """

    background: tuple[Color, ...]
    accent: Color
    big: tuple[Color, ...]
    text: Color = WHITE


@dataclass(frozen=True)
class Look:
    """How a slide moves.

    Attributes:
        background: What moves behind it.
        opening: How it appears. Without one, a slanted curtain opens.
        reveal: How its big text appears: "fade", "roll" or "bounce".
    """

    background: Background
    opening: Opening | None = None
    reveal: str = "fade"


@dataclass
class Context:
    """What a block needs to know to lay itself out.

    Attributes:
        width: The terminal's number of columns.
        height: The terminal's number of rows.
        available_rows: Number of rows that blocks can use.
        stats: The year's numbers.
        palette: The slide's colours.
        reveal: How big text appears.
    """

    width: int
    height: int
    available_rows: int
    stats: Stats
    palette: Palette
    reveal: str = "fade"

    @property
    def dim(self) -> Color:
        """Colour of unimportant text."""
        return mix(self.palette.background[1], self.palette.text, 0.62)

    @property
    def note(self) -> Color:
        """Colour of small text that has to be easy to read."""
        return mix(self.dim, self.palette.text, 0.6)


@dataclass
class Word:
    """A word or a highlighted phrase.

    Attributes:
        text: The word.
        is_highlighted: Whether it has the accent colour.
        is_glued: Whether it has no space before it.
    """

    text: str
    is_highlighted: bool
    is_glued: bool


@dataclass
class Bar:
    """A row of a bar chart.

    Attributes:
        label: Text before the bar.
        value: Length of the bar, relative to the others.
        value_text: Text after the bar.
    """

    label: str
    value: float
    value_text: str


@dataclass
class Slide:
    """One screen of the show.

    Attributes:
        name: A unique name.
        build: Makes the slide's blocks.
        palette: The slide's colours.
        tune: The slide's music.
        look: How it moves.
        duration_sec: How long it stays before the next one.
        is_shown: Returns whether there's enough data for the slide.
    """

    name: str
    build: Callable[[Context], list[Block]]
    palette: Palette
    tune: Tune
    look: Look
    duration_sec: float
    is_shown: Callable[[Stats], bool] = lambda stats: True


def make_palette(
    background: Sequence[str], accent: str, big: Sequence[str]
) -> Palette:
    """Make a palette from text like #ff8a5c."""
    return Palette(
        tuple(parse_hex(color) for color in background),
        parse_hex(accent),
        tuple(parse_hex(color) for color in big),
    )


EMBER = make_palette(
    ["#1c0a06", "#5e1c10", "#b84a26"],
    "#ffd166",
    ["#ffb38a", "#fff3dc", "#ff8a5c"],
)
PINK = make_palette(
    ["#1a0420", "#5e0f55", "#c2247a"],
    "#c8ff3d",
    ["#ffffff", "#ffc2e6", "#c8ff3d"],
)
VIOLET = make_palette(
    ["#0a0624", "#2f1578", "#6a3be0"],
    "#3df5ff",
    ["#f6d1ff", "#9ef7ff", "#ffffff"],
)
GREEN = make_palette(
    ["#02140d", "#0a4d32", "#1aa550"],
    "#f7ff5c",
    ["#eaffd0", "#ffffff", "#7dffb0"],
)
BLUE = make_palette(
    ["#030a24", "#0b3484", "#1c7fe6"],
    "#ff7ad9",
    ["#d6ecff", "#ffffff", "#ffb3ec"],
)
SUNSET = make_palette(
    ["#1c0526", "#8f1a55", "#f07a35"],
    "#fff06a",
    ["#fff06a", "#ffffff", "#ffc49a"],
)
TEAL = make_palette(
    ["#02161a", "#0a4f5c", "#12a3a0"],
    "#ffb347",
    ["#d9fffb", "#ffffff", "#ffd9a0"],
)

# Bars that fill a cell from 0 to 8 eighths.

HORIZONTAL_BARS = " ▏▎▍▌▋▊▉█"
VERTICAL_BARS = " ▁▂▃▄▅▆▇█"

# Shades for a day's activity when there's no colour, from 0 to 4.
MONO_SHADES = "·░▒▓█"

# Characters for two days, by whether each had any activity.
MONO_HALVES = {
    (False, False): "·",
    (True, False): "▀",
    (False, True): "▄",
    (True, True): "█",
}

# Blocks fainter than this aren't drawn.
MIN_ALPHA = 0.02

COUNT_UP_SEC = 1.6
MOMENT_GAP_SEC = 1.1
WIPE_SEC = 0.5

# A time long after every animation.
FINISHED_SEC = 1e3

MAX_BARS = 5
MAX_BARS_SMALL = 3

TAG = " claude-wrapped "


def fade_in(elapsed_sec: float) -> float:
    """Return how solid something is after it appears, from 0 to 1."""
    return ease(elapsed_sec / 0.45)


def parse_words(markup: str) -> list[Word]:
    """Split text into words.

    Args:
        markup: The text. Phrases between asterisks are highlighted, and
            stay on one line.

    Returns:
        The words, in order.
    """
    words: list[Word] = []

    for index, part in enumerate(re.split(r"\*([^*]+)\*", markup)):
        if index % 2 == 1:
            words.append(Word(part, True, False))
            continue

        follows_highlight = bool(words) and words[-1].is_highlighted

        for piece_index, piece in enumerate(part.split(" ")):
            if piece:
                # Punctuation right after a highlight stays next to it.
                is_glued = piece_index == 0 and follows_highlight
                words.append(Word(piece, False, is_glued))

    return words


def wrap_words(words: Sequence[Word], max_width: int) -> list[list[Word]]:
    """Arrange words into lines.

    Args:
        words: The words.
        max_width: How many cells a line may take up.

    Returns:
        The lines.
    """
    lines: list[list[Word]] = []
    line: list[Word] = []
    line_width = 0

    for word in words:
        text = truncate(word.text, max_width)
        text_width = get_text_width(text)
        is_glued = word.is_glued
        added_width = text_width + (1 if line and not is_glued else 0)

        if line and line_width + added_width > max_width:
            lines.append(line)
            line = []
            line_width = 0
            is_glued = False
            added_width = text_width

        line.append(Word(text, word.is_highlighted, is_glued))
        line_width += added_width

    if line:
        lines.append(line)

    return lines


def draw_column(
    canvas: Canvas,
    left: int,
    bottom: int,
    width: int,
    eighths: int,
    color: Color,
    alpha: float,
) -> None:
    """Draw a bar that goes up.

    Args:
        canvas: Where to draw.
        left: First column.
        bottom: Last row.
        width: Number of columns.
        eighths: Height, in eighths of a row.
        color: Colour of the bar.
        alpha: How solid the bar is, from 0 to 1.
    """
    for row in range(math.ceil(eighths / 8)):
        char = VERTICAL_BARS[min(8, eighths - row * 8)]

        for column in range(width):
            canvas.put(left + column, bottom - row, char, color, alpha=alpha)


def get_eighths(share: float, cells: int, growth: float) -> int:
    """Return how long a bar is, in eighths of a cell.

    Args:
        share: The bar's length as a share of the longest one's.
        cells: Length of the longest bar.
        growth: How far the bar has grown, from 0 to 1.

    Returns:
        The length. Bars that have a value never disappear.
    """
    eighths = int(share * cells * 8 * growth)

    return max(eighths, 1) if share > 0 and growth > 0 else eighths


class Block:
    """Part of a slide.

    Attributes:
        context: What the block was laid out for.
        priority: When to drop it if space is short. Higher goes first.
        height: Number of rows.
    """

    context: Final[Context]
    priority: Final[int]
    height: int

    def __init__(self, context: Context, priority: int) -> None:
        """Make a block that is one row tall."""
        self.context = context
        self.priority = priority
        self.height = 1

    def draw(self, canvas: Canvas, top: int, elapsed_sec: float) -> None:
        """Draw the block, if it has begun to appear.

        Args:
            canvas: Where to draw.
            top: First row.
            elapsed_sec: Time since the block appeared. Negative if it
                hasn't yet.
        """
        alpha = fade_in(elapsed_sec)

        if alpha > MIN_ALPHA:
            self._draw(canvas, top, elapsed_sec, alpha)

    def _draw(
        self, canvas: Canvas, top: int, elapsed_sec: float, alpha: float
    ) -> None:
        raise NotImplementedError


class Text(Block):
    """Small text, wrapped and centred.

    Attributes:
        words: The text.
        color: Colour of what isn't highlighted.
    """

    words: Final[list[Word]]
    color: Final[Color]

    _is_bold: Final[bool]
    _lines: Final[list[list[Word]]]

    def __init__(
        self,
        context: Context,
        markup: str,
        priority: int = 0,
        color: Color | None = None,
        is_bold: bool = False,
    ) -> None:
        """Wrap some text.

        Args:
            context: What to lay out for.
            markup: The text, with highlights between asterisks.
            priority: When to drop it if space is short.
            color: Colour of the text. The palette's if None.
            is_bold: Whether all of it is bold.
        """
        super().__init__(context, priority)
        self.words = parse_words(markup)
        self.color = color or context.palette.text
        self._is_bold = is_bold

        max_width = max(8, min(context.width - 4, 72))
        self._lines = wrap_words(self.words, max_width)
        self.height = len(self._lines)

    def _draw(
        self, canvas: Canvas, top: int, elapsed_sec: float, alpha: float
    ) -> None:
        for row, line in enumerate(self._lines):
            self._draw_line(canvas, top + row, line, alpha)

    def _draw_line(
        self, canvas: Canvas, y: int, line: Sequence[Word], alpha: float
    ) -> None:
        # The first word never has a space before it.
        spaces = sum(not word.is_glued for word in line[1:])
        width = sum(get_text_width(word.text) for word in line) + spaces
        x = (canvas.width - width) // 2

        for index, word in enumerate(line):
            if index > 0 and not word.is_glued:
                x += 1

            color = self.color

            if word.is_highlighted:
                color = self.context.palette.accent

            x = canvas.text(
                x,
                y,
                word.text,
                color,
                is_bold=word.is_highlighted or self._is_bold,
                alpha=alpha,
            )


class Big(Block):
    """Huge text.

    Attributes:
        options: Different ways to write it, as lines, best first.
        colors: Its gradient.
        scale: Size of the text, or 0 if it's too long to be huge.
        choice: Which of the options is shown.
    """

    options: Final[Sequence[list[str]]]
    colors: Final[Sequence[Color]]
    scale: Final[int]
    choice: Final[int]

    _lines: Final[list[str]]

    def __init__(
        self,
        context: Context,
        options: Sequence[list[str]],
        priority: int = 0,
        max_scale: int = 4,
        max_height: int | None = None,
        colors: Sequence[Color] | None = None,
    ) -> None:
        """Pick the text that looks best.

        Args:
            context: What to lay out for.
            options: Different ways to write the text, as lines, best
                first.
            priority: When to drop it if space is short.
            max_scale: The biggest size allowed.
            max_height: How many rows it can take up.
            colors: Gradient for the text. The palette's if None.
        """
        super().__init__(context, priority)
        self.options = options
        self.colors = colors or context.palette.big

        if max_height is None:
            max_height = max(3, int(context.available_rows * 0.42))

        max_height = min(max_height, max(1, context.available_rows))
        scales = [
            self._get_scale(lines, max_height, max_scale) for lines in options
        ]

        # Earlier options win, as long as they still come out big.
        choice = next(
            (index for index, scale in enumerate(scales) if scale >= 2),
            scales.index(max(scales)),
        )

        self.scale = scales[choice]

        if self.scale == 0:
            choice = self._choose_plain(options)

        self.choice = choice
        self._lines = options[choice]

        gaps = len(self._lines) - 1
        line_height = font.get_height(self.scale) if self.scale else 1
        self.height = len(self._lines) * line_height

        if self.scale > 0:
            self.height += gaps

    def get_lines(self, elapsed_sec: float) -> list[str]:
        """Return the lines of text to show at some time."""
        return self._lines

    def _draw(
        self, canvas: Canvas, top: int, elapsed_sec: float, alpha: float
    ) -> None:
        row_step = font.get_height(self.scale) + 1 if self.scale else 1

        for index, line in enumerate(self.get_lines(elapsed_sec)):
            y = top + index * row_step

            if self.scale > 0:
                self._draw_big(canvas, y, line, elapsed_sec, alpha)
            else:
                self._draw_plain(canvas, y, line, elapsed_sec, alpha)

    def _get_scale(
        self, lines: list[str], max_height: int, max_scale: int
    ) -> int:
        # The font draws both kinds of dash the same way.
        if not all(
            font.is_supported(line.replace("–", "-")) for line in lines
        ):
            return 0

        max_width = self.context.width - 4

        return font.fit(lines, max_width, max_height, max_scale)

    def _choose_plain(self, options: Sequence[list[str]]) -> int:
        max_width = self.context.width - 2
        choices = [
            index
            for index, lines in enumerate(options)
            if all(get_text_width(line) <= max_width for line in lines)
        ]

        if not choices:
            return len(options) - 1

        return min(choices, key=lambda index: len(options[index]))

    def _draw_plain(
        self,
        canvas: Canvas,
        y: int,
        line: str,
        elapsed_sec: float,
        alpha: float,
    ) -> None:
        text = " ".join(line.upper())

        if get_text_width(text) > canvas.width - 4:
            text = truncate(line.upper(), canvas.width)

        x = (canvas.width - get_text_width(text)) // 2

        for index, char in enumerate(text):
            position = index / max(8, len(text)) * 0.5 + elapsed_sec * 0.12
            color = sample_gradient(self.colors, triangle_wave(position))
            x = canvas.text(x, y, char, color, is_bold=True, alpha=alpha)

    def _draw_big(
        self,
        canvas: Canvas,
        y: int,
        line: str,
        elapsed_sec: float,
        alpha: float,
    ) -> None:
        left = (canvas.width - font.get_width(line, self.scale)) // 2

        def get_color(column: int, row: int, width: int) -> Color:
            position = (left + column) / canvas.width * 0.55 + row * 0.025
            position += elapsed_sec * 0.12

            return sample_gradient(self.colors, triangle_wave(position))

        reveal = self.context.reveal

        if reveal == "fade":
            font.draw(canvas, left, y, line, self.scale, get_color, alpha)

            return

        entrances.draw_revealed(
            canvas,
            left,
            y,
            line,
            self.scale,
            get_color,
            elapsed_sec,
            reveal,
        )


class MomentText(Block):
    """A special moment, which appears a while after the one before.

    Attributes:
        moment: The moment.
        detail: More about it, as text.
    """

    moment: Final[Moment]
    detail: Final[Text]

    _delay_sec: Final[float]

    def __init__(self, context: Context, moment: Moment, index: int) -> None:
        """Lay out a moment.

        Args:
            context: What to lay out for.
            moment: The moment.
            index: How many moments come before it.
        """
        super().__init__(context, index)
        self.moment = moment
        self._delay_sec = index * MOMENT_GAP_SEC

        # Asterisks would be read as highlights.
        self.detail = Text(context, moment.detail.replace("*", ""))
        self.height = 2 + self.detail.height

    def draw(self, canvas: Canvas, top: int, elapsed_sec: float) -> None:
        """Draw the moment, some time after the one before."""
        super().draw(canvas, top, elapsed_sec - self._delay_sec)

    def _draw(
        self, canvas: Canvas, top: int, elapsed_sec: float, alpha: float
    ) -> None:
        label = " ".join(self.moment.label.upper())

        if get_text_width(label) > canvas.width - 4:
            label = self.moment.label

        canvas.center(top, label, self.context.dim, alpha)

        value = truncate(f"✦ {self.moment.value} ✦", canvas.width - 2)
        x = (canvas.width - get_text_width(value)) // 2
        accent = self.context.palette.accent
        canvas.text(x, top + 1, value, accent, is_bold=True, alpha=alpha)
        self.detail.draw(canvas, top + 2, elapsed_sec)


class Count(Big):
    """A huge number that counts up from zero."""

    _value: Final[int]
    _format: Final[Callable[[float], str]]

    def __init__(
        self,
        context: Context,
        value: int,
        formats: Sequence[Callable[[float], str]],
    ) -> None:
        """Pick how to write the number.

        Args:
            context: What to lay out for.
            value: The number.
            formats: Different ways to write it, best first.
        """
        options = [[format_number(value)] for format_number in formats]
        super().__init__(context, options)
        self._value = value
        self._format = formats[self.choice]

    def get_lines(self, elapsed_sec: float) -> list[str]:
        """Return the number to show at some time, as one line."""
        progress = ease(elapsed_sec / COUNT_UP_SEC)

        # A rolling number already counts up.
        if self.context.reveal == "roll":
            progress = 1.0

        return [self._format(self._value * progress)]


class Bars(Block):
    """A ranking, drawn as a bar chart.

    Attributes:
        bars: The bars to show.
    """

    bars: Final[Sequence[Bar]]

    _row_step: Final[int]
    _width: Final[int]

    def __init__(
        self, context: Context, bars: Sequence[Bar], priority: int = 0
    ) -> None:
        """Pick how many bars to show.

        Args:
            context: What to lay out for.
            bars: The bars, longest first.
            priority: When to drop it if space is short.
        """
        super().__init__(context, priority)

        is_small = context.width < 60 or context.height < 12
        self.bars = bars[: MAX_BARS_SMALL if is_small else MAX_BARS]

        is_spaced = context.available_rows >= 30 and len(self.bars) > 1
        self._row_step = 2 if is_spaced else 1
        self._width = max(10, min(context.width - 4, 84))
        self.height = (len(self.bars) - 1) * self._row_step + 1

    def _draw(
        self, canvas: Canvas, top: int, elapsed_sec: float, alpha: float
    ) -> None:
        bars = self.bars
        value_width = max(get_text_width(bar.value_text) for bar in bars)
        label_width = min(
            max(get_text_width(bar.label) for bar in bars),
            max(6, int(self._width * 0.32)),
        )

        # A rank goes before the label, and spaces go around the bar.
        bar_width = self._width - 2 - label_width - 1 - value_width - 1

        if bar_width < 4:
            label_width = max(3, self._width - 2 - 1 - value_width)
            bar_width = 0

        accent = self.context.palette.accent
        longest = max(bar.value for bar in bars) or 1
        left = (canvas.width - self._width) // 2

        for index, bar in enumerate(bars):
            y = top + index * self._row_step
            x = canvas.text(
                left, y, f"{index + 1} ", accent, is_bold=True, alpha=alpha
            )
            canvas.text(
                x,
                y,
                truncate(bar.label, label_width),
                self.context.palette.text,
                is_bold=index == 0,
                alpha=alpha,
            )
            x += label_width + 1

            if bar_width > 0:
                growth = ease((elapsed_sec - 0.1 * index) / 0.9)
                share = bar.value / longest
                eighths = get_eighths(share, bar_width, growth)
                self._draw_bar(canvas, x, y, bar_width, eighths, alpha)
                x += bar_width + 1

            x += value_width - get_text_width(bar.value_text)
            canvas.text(
                x, y, bar.value_text, accent, is_bold=True, alpha=alpha
            )

    def _draw_bar(
        self,
        canvas: Canvas,
        left: int,
        y: int,
        max_width: int,
        eighths: int,
        alpha: float,
    ) -> None:
        for column in range(math.ceil(eighths / 8)):
            char = HORIZONTAL_BARS[min(8, eighths - column * 8)]
            position = column / max(1, max_width - 1)
            color = sample_gradient(self.context.palette.big, position)
            canvas.put(left + column, y, char, color, alpha=alpha)


class Hours(Block):
    """A chart of when prompts were sent during the day."""

    _column_width: Final[int]
    _rows: Final[int]

    def __init__(self, context: Context, priority: int = 0) -> None:
        """Pick the chart's size."""
        super().__init__(context, priority)

        if context.width >= 84:
            self._column_width = 3
        elif context.width >= 54:
            self._column_width = 2
        else:
            self._column_width = 1

        if context.available_rows >= 24:
            self._rows = 6
        elif context.available_rows >= 16:
            self._rows = 4
        else:
            self._rows = 2

        self.height = self._rows + 1

    def _draw(
        self, canvas: Canvas, top: int, elapsed_sec: float, alpha: float
    ) -> None:
        stats = self.context.stats
        palette = self.context.palette
        most = max(stats.hours) or 1
        left = (canvas.width - 24 * self._column_width) // 2
        bar_width = max(1, self._column_width - 1)

        for hour, prompts in enumerate(stats.hours):
            growth = ease((elapsed_sec - hour * 0.025) / 0.8)
            eighths = get_eighths(prompts / most, self._rows, growth)
            color = sample_gradient(palette.big, hour / 23)

            if hour == stats.peak_hour:
                color = palette.accent

            x = left + hour * self._column_width
            bottom = top + self._rows - 1
            draw_column(canvas, x, bottom, bar_width, eighths, color, alpha)

        for hour, label in ((0, "12a"), (6, "6a"), (12, "12p"), (18, "6p")):
            x = left + hour * self._column_width
            y = top + self._rows
            canvas.text(x, y, label, self.context.note, alpha=alpha)


class Heat(Block):
    """A chart of the whole year.

    It's a day-by-day heatmap, a bar for each month, or a single line,
    depending on the space. In a small heatmap, each cell holds two
    days, one above the other, so that days are square.
    """

    _first_monday: Final[date]
    _weeks: Final[int]
    _kind: Final[str]
    _column_width: Final[int]

    def __init__(self, context: Context, max_height: int) -> None:
        """Pick the kind of chart that fits."""
        super().__init__(context, 0)

        first_day = date(context.stats.year, 1, 1)
        last_day = date(context.stats.year, 12, 31)
        monday = first_day - timedelta(days=first_day.weekday())
        self._first_monday = monday
        self._weeks = (last_day - monday).days // 7 + 1
        self._kind = "line"
        self._column_width = 1

        max_width = context.width - 4

        if max_height >= 8 and max_width >= self._weeks * 2 + 2:
            self._kind = "grid"
            self._column_width = 2
            self.height = 8
        elif max_height >= 5 and max_width >= self._weeks:
            self._kind = "small grid"
            self.height = 5
        elif max_height >= 5 and max_width >= 24:
            self._kind = "months"
            self._column_width = min(4, max_width // 12)
            self.height = min(7, max_height)

    def _draw(
        self, canvas: Canvas, top: int, elapsed_sec: float, alpha: float
    ) -> None:
        if self._kind in ("grid", "small grid"):
            self._draw_grid(canvas, top, elapsed_sec, alpha)
        elif self._kind == "months":
            self._draw_months(canvas, top, elapsed_sec, alpha)
        else:
            self._draw_line(canvas, top, alpha)

    def _get_week(self, day: date) -> int:
        return (day - self._first_monday).days // 7

    def _draw_grid(
        self, canvas: Canvas, top: int, elapsed_sec: float, alpha: float
    ) -> None:
        stats = self.context.stats
        dim = self.context.dim
        is_wide = self._column_width == 2
        first_day = date(stats.year, 1, 1)
        last_day = min(stats.ref, date(stats.year, 12, 31))

        # Weeks that haven't happened yet aren't drawn, so they don't
        # count. Neither does the gap after the last week.

        weeks = self._get_week(last_day) + 1
        width = weeks * self._column_width - (1 if is_wide else 0)
        left = (canvas.width - width) // 2

        for index, month in enumerate(MONTHS):
            month_start = date(stats.year, index + 1, 1)

            if month_start <= last_day:
                week = self._get_week(month_start)
                x = left + week * self._column_width
                label = month[:3] if is_wide else month[0]
                canvas.text(x, top, label, dim, alpha=alpha)

        if is_wide:
            for weekday, label in ((0, "M"), (2, "W"), (4, "F")):
                y = top + 1 + weekday
                canvas.text(left - 2, y, label, dim, alpha=alpha)

        # Weeks appear from left to right.
        last_week = ease(elapsed_sec / 1.4) * (self._weeks + 2)

        for week in range(min(weeks, int(last_week) + 1)):
            x = left + week * self._column_width
            levels = self._get_levels(week, first_day, last_day)

            if is_wide:
                for y, level in enumerate(levels, top + 1):
                    self._draw_day(canvas, x, y, level, alpha)
            else:
                pairs = zip_longest(levels[::2], levels[1::2])

                for y, (upper, lower) in enumerate(pairs, top + 1):
                    self._draw_two_days(canvas, x, y, upper, lower, alpha)

    def _get_levels(
        self, week: int, first_day: date, last_day: date
    ) -> list[int | None]:
        """Return the level of each day of a week, or None outside."""
        monday = self._first_monday + timedelta(weeks=week)
        days = [monday + timedelta(days=offset) for offset in range(7)]
        levels = self.context.stats.levels

        return [
            levels.get(day, 0) if first_day <= day <= last_day else None
            for day in days
        ]

    def _get_color(
        self, canvas: Canvas, x: int, y: int, level: int | None
    ) -> Color:
        background = canvas.get_background(x, y)

        if level is None:
            return background

        if level == 0:
            return mix(background, WHITE, 0.1)

        accent = self.context.palette.accent
        colors = (
            mix(background, WHITE, 0.28),
            mix(accent, WHITE, 0.15),
            accent,
        )

        return sample_gradient(colors, (level - 1) / 3)

    def _draw_day(
        self, canvas: Canvas, x: int, y: int, level: int | None, alpha: float
    ) -> None:
        if level is None or not canvas.contains(x, y):
            return

        if canvas.is_mono:
            canvas.put(x, y, MONO_SHADES[level])
        elif level == 0:
            canvas.put(x, y, "·", WHITE, alpha=0.22 * alpha)
        else:
            color = self._get_color(canvas, x, y, level)
            canvas.put(x, y, "■", color, alpha=alpha)

    def _draw_two_days(
        self,
        canvas: Canvas,
        x: int,
        y: int,
        upper: int | None,
        lower: int | None,
        alpha: float,
    ) -> None:
        if not canvas.contains(x, y) or upper is lower is None:
            return

        if canvas.is_mono:
            canvas.put(x, y, MONO_HALVES[bool(upper), bool(lower)])

            return

        background = canvas.get_background(x, y)
        upper_color = self._get_color(canvas, x, y, upper)
        lower_color = self._get_color(canvas, x, y, lower)
        canvas.put(
            x,
            y,
            "▀",
            mix(background, upper_color, alpha),
            mix(background, lower_color, alpha),
        )

    def _draw_months(
        self, canvas: Canvas, top: int, elapsed_sec: float, alpha: float
    ) -> None:
        stats = self.context.stats
        palette = self.context.palette
        rows = self.height - 1
        most = max(stats.month_heat) or 1
        left = (canvas.width - 12 * self._column_width) // 2
        bar_width = max(1, self._column_width - 1)

        for month, heat in enumerate(stats.month_heat):
            growth = ease((elapsed_sec - month * 0.05) / 0.8)
            eighths = get_eighths(heat / most, rows, growth)
            color = sample_gradient(palette.big, month / 11)

            if month == stats.top_month:
                color = palette.accent

            x = left + month * self._column_width
            bottom = top + rows - 1
            draw_column(canvas, x, bottom, bar_width, eighths, color, alpha)

            label = MONTHS[month][0]
            canvas.text(x, top + rows, label, self.context.dim, alpha=alpha)

    def _draw_line(self, canvas: Canvas, y: int, alpha: float) -> None:
        stats = self.context.stats
        values = list(stats.month_heat)

        if canvas.width - 2 >= self._weeks:
            values = [0] * self._weeks

            for day, level in stats.levels.items():
                values[self._get_week(day)] += level

        most = max(values) or 1
        left = (canvas.width - len(values)) // 2

        for index, value in enumerate(values):
            char = "·"

            if value > 0:
                char = VERTICAL_BARS[max(1, int(value / most * 8))]

            position = index / max(1, len(values) - 1)
            color = sample_gradient(self.context.palette.big, position)
            canvas.put(left + index, y, char, color, alpha=alpha)


class Spark(Block):
    """Claude's starburst."""

    _radius_px: Final[int]

    def __init__(self, context: Context, priority: int = 0) -> None:
        """Pick the starburst's size."""
        super().__init__(context, priority)

        radius_px = min(context.available_rows // 4, context.width // 8)
        self._radius_px = max(3, min(radius_px, 9))
        self.height = self._radius_px + 1

    def _draw(
        self, canvas: Canvas, top: int, elapsed_sec: float, alpha: float
    ) -> None:
        palette = self.context.palette
        art.draw_spark(
            canvas,
            (canvas.width - (2 * self._radius_px + 1)) // 2,
            top,
            self._radius_px,
            max(0.0, elapsed_sec),
            (palette.accent, palette.big[0]),
            alpha,
        )


def get_facts(stats: Stats) -> dict[str, str]:
    """Return the year's main numbers, by label."""
    facts = {}

    if stats.total_prompts > 0:
        facts["PROMPTS"] = commas(stats.total_prompts)

    if stats.active_days > 0:
        facts["ACTIVE DAYS"] = str(stats.active_days)

    if stats.streak > 1:
        facts["LONGEST STREAK"] = f"{stats.streak} days"

    if stats.projects:
        facts["TOP PROJECT"] = stats.projects[0][0]

    if stats.models:
        facts["TOP MODEL"] = stats.models[0][0]

    if stats.tokens_total > 0:
        facts["TOKENS"] = human(stats.tokens_total)

    if stats.tools:
        facts["TOP TOOL"] = stats.tools[0][0]

    if stats.peak_hour is not None:
        facts["PEAK HOUR"] = hour_label(stats.peak_hour)

    if stats.lines_added > 0:
        facts["LINES WRITTEN"] = human(stats.lines_added)

    facts["PERSONA"] = stats.persona.title()

    return facts


class Card(Block):
    """The summary: the year's main numbers, in a box.

    It's a grid, or a list if space is short. The smallest lists have no
    box.
    """

    _facts: Final[list[tuple[str, str]]]
    _width: Final[int]
    _title: Final[str]
    _title_rows: int
    _has_big_title: bool
    _is_boxed: bool
    _is_grid: bool
    _columns: int

    def __init__(self, context: Context, max_height: int) -> None:
        """Pick a layout that fits."""
        super().__init__(context, 0)
        self._facts = list(get_facts(context.stats).items())
        self._width = max(12, min(context.width - 2, 78))
        self._title = f"WRAPPED {context.stats.year}"

        inner_width = self._width - 4
        title_width = font.get_width(self._title, 1)
        self._has_big_title = inner_width >= title_width
        self._title_rows = self._get_title_rows()
        self._is_boxed = True
        self._is_grid = True
        self._columns = 2 if inner_width >= 52 else 1

        fact_rows = math.ceil(len(self._facts) / self._columns) * 3
        self.height = 2 + self._title_rows + fact_rows

        if self.height > max_height:
            self._make_list(max_height)

    def _draw(
        self, canvas: Canvas, top: int, elapsed_sec: float, alpha: float
    ) -> None:
        left = (canvas.width - self._width) // 2
        facts_top = top

        if self._is_boxed:
            self._draw_box(canvas, left, top, alpha)
            self._draw_title(canvas, left, top + 1, elapsed_sec, alpha)
            facts_top += 1 + self._title_rows

        if self._is_grid:
            self._draw_grid(canvas, left + 2, facts_top, elapsed_sec, alpha)
        else:
            self._draw_list(canvas, left + 2, facts_top, alpha)

    def _get_title_rows(self) -> int:
        # There's a blank row after the title, and a big title has a
        # small line above it.
        return font.get_height(1) + 2 if self._has_big_title else 2

    def _make_list(self, max_height: int) -> None:
        if 2 + 2 + len(self._facts) > max_height:
            self._has_big_title = False

        self._title_rows = self._get_title_rows()
        self._is_grid = False
        self._columns = 1
        self._is_boxed = max_height >= 5

        other_rows = 2 + self._title_rows if self._is_boxed else 0
        del self._facts[max(1, max_height - other_rows) :]
        self.height = other_rows + len(self._facts)

    def _draw_box(
        self, canvas: Canvas, left: int, top: int, alpha: float
    ) -> None:
        right = left + self._width - 1
        bottom = top + self.height - 1

        for y in range(top, bottom + 1):
            for x in range(left, right + 1):
                if not canvas.contains(x, y):
                    continue

                background = None

                if not canvas.is_mono:
                    base = canvas.get_background(x, y)
                    background = mix(base, BLACK, 0.42 * alpha)

                canvas.put(x, y, " ", background=background)

        accent = self.context.palette.accent
        line = "─" * (self._width - 2)
        canvas.text(left, top, f"╭{line}╮", accent, alpha=alpha)
        canvas.text(left, bottom, f"╰{line}╯", accent, alpha=alpha)

        for y in range(top + 1, bottom):
            canvas.put(left, y, "│", accent, alpha=alpha)
            canvas.put(right, y, "│", accent, alpha=alpha)

        if self._width > len(TAG) + 8:
            x = right - len(TAG) - 2
            canvas.text(x, bottom, TAG, self.context.dim, alpha=alpha)

    def _draw_title(
        self,
        canvas: Canvas,
        left: int,
        top: int,
        elapsed_sec: float,
        alpha: float,
    ) -> None:
        palette = self.context.palette
        small_title = "C L A U D E"

        if not self._has_big_title:
            full_title = f"CLAUDE {self._title}"
            options = (
                " ".join(full_title),
                full_title,
                self._title,
                str(self.context.stats.year),
            )
            small_title = next(
                (text for text in options if len(text) <= self._width - 4), ""
            )

        x = left + (self._width - len(small_title)) // 2
        canvas.text(
            x, top, small_title, palette.accent, is_bold=True, alpha=alpha
        )

        if not self._has_big_title:
            return

        def get_color(column: int, row: int, width: int) -> Color:
            position = column / width + elapsed_sec * 0.1

            return sample_gradient(palette.big, triangle_wave(position))

        x = left + (self._width - font.get_width(self._title, 1)) // 2
        font.draw(canvas, x, top + 1, self._title, 1, get_color, alpha)

    def _draw_grid(
        self,
        canvas: Canvas,
        left: int,
        top: int,
        elapsed_sec: float,
        alpha: float,
    ) -> None:
        palette = self.context.palette
        column_width = (self._width - 4) // self._columns
        indent = 1 if self._columns > 1 else 0

        for index, (label, value) in enumerate(self._facts):
            row, column = divmod(index, self._columns)
            x = left + column * column_width + indent
            y = top + row * 3
            fact_alpha = fade_in(elapsed_sec - 0.08 * index) * alpha
            canvas.text(
                x,
                y,
                truncate(label, column_width - 2),
                self.context.dim,
                alpha=fact_alpha,
            )
            canvas.text(
                x,
                y + 1,
                truncate(value, column_width - 2),
                palette.accent if index % 2 == 0 else palette.big[0],
                is_bold=True,
                alpha=fact_alpha,
            )

    def _draw_list(
        self, canvas: Canvas, left: int, top: int, alpha: float
    ) -> None:
        accent = self.context.palette.accent
        inner_width = self._width - 4
        label_width = max(len(label) for label, _ in self._facts)
        has_labels = inner_width >= label_width + 8

        for y, (label, value) in enumerate(self._facts, top):
            x = left

            if has_labels:
                text = truncate(value, inner_width - label_width - 2)
                canvas.text(x, y, label, self.context.dim, alpha=alpha)
                x += inner_width - get_text_width(text)
            else:
                label = label.split()[-1].lower()
                text = truncate(f"{label}: {value}", inner_width)

            canvas.text(x, y, text, accent, is_bold=True, alpha=alpha)


def make_note(context: Context, text: str) -> list[Text]:
    """Make a footnote, or nothing if there's no text."""
    if not text:
        return []

    return [Text(context, f"∗ {text}", 1, context.note)]


def make_headline(context: Context, text: str) -> Big:
    """Make big text that leaves room for a chart."""
    max_height = max(3, int(context.available_rows * 0.3))

    return Big(context, [[text]], max_height=max_height)


def build_intro(context: Context) -> list[Block]:
    """Make the blocks of the opening slide."""
    stats = context.stats
    palette = context.palette
    title = Big(
        context,
        [["CLAUDE WRAPPED"], ["CLAUDE", "WRAPPED"]],
        max_height=max(3, int(context.available_rows * 0.55)),
    )
    year = Big(
        context,
        [[str(stats.year)]],
        priority=1,
        max_scale=max(1, min(2, title.scale)),
        max_height=6,
        colors=(palette.accent, palette.big[1]),
    )
    tagline = "Your year with Claude Code, unwrapped."

    if stats.demo:
        tagline += " *Demo data.*"

    return [
        Spark(context, 2),
        title,
        year,
        Text(context, tagline, 1),
    ]


def build_prompts(context: Context) -> list[Block]:
    """Make the blocks of the slide that counts prompts."""
    stats = context.stats
    per_day = stats.total_prompts / len(stats.day_prompts)
    sessions = f"*{commas(stats.sessions)}* "
    sessions += pluralize("session", stats.sessions)
    days = f"*{stats.active_days}* "
    days += pluralize("different day", stats.active_days)

    return [
        Text(context, "This year, you sent Claude"),
        Count(context, stats.total_prompts, [commas, human]),
        Text(context, f"*{pluralize('prompt', stats.total_prompts)}*"),
        Text(context, f"across {sessions} on {days}", 1),
        Text(
            context,
            f"That's about *{per_day:.0f}* every day you showed up.",
            2,
        ),
        *make_note(context, stats.prompt_note),
    ]


def build_year(context: Context) -> list[Block]:
    """Make the blocks of the slide that shows the whole year."""
    stats = context.stats
    blocks: list[Block] = [
        Text(context, "Your year at a glance", is_bold=True),
        Heat(context, context.available_rows - 2),
    ]

    if stats.top_month is not None:
        month = f"*{MONTHS[stats.top_month]}*"
        prompts = stats.month_prompts[stats.top_month]
        text = f"{month} was your busiest month."

        if prompts > 0:
            noun = pluralize("prompt", prompts)
            text = f"{month} was your month, with *{commas(prompts)}* {noun}."

        blocks.append(Text(context, text, 1))

    elapsed_days = (stats.ref - date(stats.year, 1, 1)).days + 1
    active_pct = round(100 * stats.active_days / elapsed_days)
    days = pluralize("day", stats.active_days)
    is_over = stats.ref.month == 12 and stats.ref.day == 31
    ending = "." if is_over else " so far."
    blocks.append(
        Text(
            context,
            f"You showed up on *{stats.active_days}* {days}. "
            f"That's *{active_pct}%* of the year{ending}",
            2,
        )
    )

    return blocks


def build_streak(context: Context) -> list[Block]:
    """Make the blocks of the slide about the longest streak."""
    stats = context.stats
    blocks: list[Block] = [
        Text(context, "Your longest streak ran for"),
        Big(
            context,
            [[f"{stats.streak} DAYS"], [str(stats.streak), "DAYS"]],
        ),
    ]

    if stats.streak_start and stats.streak_end:
        start = short_date(stats.streak_start)
        end = short_date(stats.streak_end)
        blocks.append(
            Text(context, f"*{start}* to *{end}*, without missing one.", 1)
        )

    if stats.best_day:
        day = short_date(stats.best_day)
        prompts = commas(stats.best_day_prompts)
        noun = pluralize("prompt", stats.best_day_prompts)
        blocks.append(
            Text(
                context,
                f"Biggest single day: *{day}*, with *{prompts}* {noun}.",
                1,
            )
        )

    if stats.current_streak > 1:
        blocks.append(
            Text(
                context,
                f"Current streak: *{stats.current_streak} days*. "
                "Keep it going.",
                2,
            )
        )

    return blocks


def build_clock(context: Context) -> list[Block]:
    """Make the blocks of the slide about the time of day."""
    stats = context.stats
    blocks: list[Block] = [Text(context, "You and Claude clicked most around")]

    if stats.peak_hour is not None:
        blocks.append(make_headline(context, hour_label(stats.peak_hour)))

    if context.width >= 28:
        blocks.append(Hours(context, 1))

    blocks.append(
        Text(context, f"Certified *{stats.daypart}*. {stats.daypart_line}", 1)
    )

    weekend_pct = round(stats.weekend_share * 100)
    blocks.append(
        Text(
            context,
            f"*{stats.top_weekday}s* were your day, and "
            f"*{weekend_pct}%* of your prompts landed on a weekend.",
            2,
        )
    )

    return blocks


def build_moments(context: Context) -> list[Block]:
    """Make the blocks of the slide about special moments."""
    title = Text(context, "Some moments to remember", is_bold=True)
    moments = [
        MomentText(context, moment, index)
        for index, moment in enumerate(context.stats.moments)
    ]

    return [title, *moments]


def build_projects(context: Context) -> list[Block]:
    """Make the blocks of the slide that ranks projects."""
    stats = context.stats
    bars = [
        Bar(name, prompts, commas(prompts)) for name, prompts in stats.projects
    ]
    blocks: list[Block] = [
        Text(context, "Your number one project was"),
        make_headline(context, bars[0].label),
    ]

    if len(bars) > 1:
        blocks.append(Bars(context, bars, 1))

    if stats.n_projects > 1:
        blocks.append(
            Text(
                context,
                f"You worked across *{stats.n_projects}* projects this year.",
                2,
            )
        )

    return blocks


def build_models(context: Context) -> list[Block]:
    """Make the blocks of the slide that ranks models."""
    stats = context.stats
    bars = [
        Bar(name, share, f"{round(share * 100)}%")
        for name, _, share in stats.models
    ]
    top = bars[0]
    blocks: list[Block] = [
        Text(context, "Your go-to model was"),
        make_headline(context, top.label),
        Text(context, f"It handled *{top.value_text}* of your tokens.", 1),
    ]

    if len(bars) > 1:
        blocks.append(Bars(context, bars, 1))

    blocks.extend(make_note(context, stats.token_note))

    return blocks


def build_tokens(context: Context) -> list[Block]:
    """Make the blocks of the slide that counts tokens."""
    stats = context.stats
    blocks: list[Block] = [
        Text(context, "Together you pushed"),
        Count(context, stats.tokens_total, [human]),
        Text(context, "*tokens* through Claude"),
    ]

    if stats.tokens_out > 0:
        written = human(stats.tokens_out)
        amount = f"*{round(stats.novels * 100)}%*"

        if stats.novels >= 1.5:
            amount = f"*{stats.novels:.0f}* copies"

        blocks.append(
            Text(context, f"Claude wrote *{written}* of them back to you.", 1)
        )
        blocks.append(
            Text(context, f"That's about {amount} of War and Peace.", 1)
        )

    if stats.cache_share > 0.01:
        cache_pct = round(stats.cache_share * 100)
        blocks.append(
            Text(
                context,
                f"*{cache_pct}%* of what Claude read came straight from "
                "cache.",
                2,
            )
        )

    blocks.extend(make_note(context, stats.token_note))

    return blocks


def build_tools(context: Context) -> list[Block]:
    """Make the blocks of the slide that ranks tools."""
    stats = context.stats
    bars = [Bar(name, calls, commas(calls)) for name, calls in stats.tools]
    blocks: list[Block] = [
        Text(context, "Claude's favourite tool, working for you"),
        make_headline(context, bars[0].label),
    ]

    if len(bars) > 1:
        blocks.append(Bars(context, bars, 1))

    blocks.append(
        Text(context, f"*{commas(stats.tool_calls)}* tool calls in all.", 2)
    )
    blocks.extend(make_note(context, stats.log_note))

    return blocks


def build_shipped(context: Context) -> list[Block]:
    """Make the blocks of the slide about finished work."""
    stats = context.stats
    blocks: list[Block] = [
        Text(context, "And Claude wrote you"),
        Count(context, stats.lines_added, [commas, human]),
        Text(context, "*lines of code*"),
    ]
    extras = []

    if stats.prs > 0:
        noun = pluralize("pull request", stats.prs)
        extras.append(f"*{commas(stats.prs)}* {noun}")

    if stats.active_hours >= 1:
        hours = commas(stats.active_hours)
        extras.append(f"*{hours}* hours of hands-on session time")

    if extras:
        blocks.append(Text(context, f"{' and '.join(extras)}.", 1))

    if stats.longest_hours >= 0.5 and stats.longest_day:
        length = f"*{stats.longest_hours:.1f} hours*"
        day = f"*{short_date(stats.longest_day)}*"
        place = ""

        if stats.longest_project:
            place = f" in *{stats.longest_project}*"

        blocks.append(
            Text(context, f"Longest session: {length} on {day}{place}.", 2)
        )

    blocks.extend(make_note(context, stats.log_note))

    return blocks


def build_phrases(context: Context) -> list[Block]:
    """Make the blocks of the slide about favourite phrases."""
    phrases = context.stats.phrases
    bars = [Bar(phrase, count, commas(count)) for phrase, count in phrases]
    phrase, count = phrases[0]
    words = phrase.upper().split()
    middle = (len(words) + 1) // 2
    options = [[" ".join(words)]]

    if len(words) > 1:
        options.append([" ".join(words[:middle]), " ".join(words[middle:])])

    max_height = max(3, int(context.available_rows * 0.36))
    blocks: list[Block] = [
        Text(context, "Your catchphrase was"),
        Big(context, options, max_height=max_height),
        Text(context, f"You typed it in *{commas(count)}* prompts.", 1),
    ]

    if len(bars) > 1:
        blocks.append(Bars(context, bars, 2))

    return blocks


def build_persona(context: Context) -> list[Block]:
    """Make the blocks of the slide that reveals the persona."""
    stats = context.stats

    return [
        Text(context, "Your Claude persona is"),
        Spark(context, 2),
        Big(context, [[stats.persona], stats.persona.split(" ", 1)]),
        Text(context, stats.persona_line, 1),
    ]


def build_summary(context: Context) -> list[Block]:
    """Make the blocks of the closing slide."""
    return [
        Card(context, context.available_rows),
        Text(context, "That's a wrap. See you next year.", 2),
    ]


SUMMARY = Slide(
    "summary",
    build_summary,
    SUNSET,
    tunes.SUMMARY,
    Look(backgrounds.BURST, entrances.SPARK),
    10.0,
)
SLIDES = [
    Slide(
        "intro",
        build_intro,
        EMBER,
        tunes.INTRO,
        Look(backgrounds.BURST, entrances.UNWRAP, "bounce"),
        5.0,
    ),
    Slide(
        "prompts",
        build_prompts,
        PINK,
        tunes.PROMPTS,
        Look(backgrounds.ECHO, entrances.SPARK, "roll"),
        6.5,
        lambda stats: stats.total_prompts > 0,
    ),
    Slide(
        "year",
        build_year,
        GREEN,
        tunes.YEAR,
        Look(backgrounds.CONTOURS),
        7.0,
        lambda stats: stats.active_days > 0,
    ),
    Slide(
        "streak",
        build_streak,
        SUNSET,
        tunes.STREAK,
        Look(backgrounds.FIRE, None, "bounce"),
        7.5,
        lambda stats: stats.streak >= 2,
    ),
    Slide(
        "clock",
        build_clock,
        VIOLET,
        tunes.CLOCK,
        Look(backgrounds.ORBIT, entrances.SPARK),
        8.0,
        lambda stats: stats.peak_hour is not None,
    ),
    Slide(
        "moments",
        build_moments,
        EMBER,
        tunes.MOMENTS,
        Look(backgrounds.CONTOURS),
        10.0,
        lambda stats: len(stats.moments) >= 2,
    ),
    Slide(
        "projects",
        build_projects,
        BLUE,
        tunes.PROJECTS,
        Look(backgrounds.CUBES, entrances.SPARK, "bounce"),
        7.5,
        lambda stats: bool(stats.projects),
    ),
    Slide(
        "models",
        build_models,
        EMBER,
        tunes.MODELS,
        Look(backgrounds.KALEIDOSCOPE),
        6.0,
        lambda stats: bool(stats.models),
    ),
    Slide(
        "tokens",
        build_tokens,
        TEAL,
        tunes.TOKENS,
        Look(backgrounds.CONTOURS, entrances.SPARK, "roll"),
        8.5,
        lambda stats: stats.tokens_total > 0,
    ),
    Slide(
        "tools",
        build_tools,
        PINK,
        tunes.TOOLS,
        Look(backgrounds.CUBES, None, "bounce"),
        7.0,
        lambda stats: bool(stats.tools),
    ),
    Slide(
        "shipped",
        build_shipped,
        GREEN,
        tunes.SHIPPED,
        Look(backgrounds.CODE, entrances.SPARK, "roll"),
        7.5,
        lambda stats: stats.lines_added > 0,
    ),
    Slide(
        "phrases",
        build_phrases,
        PINK,
        tunes.PHRASES,
        Look(backgrounds.ECHO, None, "bounce"),
        8.5,
        lambda stats: bool(stats.phrases),
    ),
    Slide(
        "persona",
        build_persona,
        VIOLET,
        tunes.PERSONA,
        Look(backgrounds.KALEIDOSCOPE, entrances.UNWRAP, "bounce"),
        7.0,
    ),
    SUMMARY,
]


def get_deck(stats: Stats) -> list[Slide]:
    """Return the slides that there's enough data for."""
    return [slide for slide in SLIDES if slide.is_shown(stats)]


def get_total_height(blocks: Sequence[Block], gap: int) -> int:
    """Return how many rows a stack of blocks takes up."""
    gaps = gap * max(0, len(blocks) - 1)

    return sum(block.height for block in blocks) + gaps


def drop_blocks(
    blocks: Sequence[Block], rows: int, gap: int, min_priority: int
) -> list[Block]:
    """Remove the least important blocks until the rest fit.

    Args:
        blocks: The blocks.
        rows: Number of rows there's room for.
        gap: Number of blank rows between blocks.
        min_priority: Blocks with a lower priority are always kept.

    Returns:
        The blocks to keep, which might still not fit.
    """
    kept = list(blocks)

    while get_total_height(kept, gap) > rows:
        droppable = [block for block in kept if block.priority >= min_priority]

        if not droppable:
            break

        # Of equally important blocks, the last one goes first.
        kept.remove(max(reversed(droppable), key=lambda block: block.priority))

    return kept


def draw_blocks(
    canvas: Canvas,
    blocks: Sequence[Block],
    top: int,
    bottom: int,
    elapsed_sec: float,
) -> None:
    """Draw blocks in a stack, dropping some if they don't fit.

    Args:
        canvas: Where to draw.
        blocks: The blocks, from top to bottom.
        top: First row.
        bottom: Row after the last.
        elapsed_sec: Time since the slide appeared.
    """
    rows = bottom - top
    gap = 1
    kept = drop_blocks(blocks, rows, gap, 2)

    if get_total_height(kept, gap) > rows:
        gap = 0
        kept = drop_blocks(kept, rows, gap, 1)

    y = top + max(0, (rows - get_total_height(kept, gap)) // 2)

    for index, block in enumerate(kept):
        if y >= bottom:
            break

        block.draw(canvas, y, elapsed_sec - 0.3 - 0.14 * index)
        y += block.height + gap


def draw_segment(
    canvas: Canvas, left: int, width: int, palette: Palette, progress: float
) -> None:
    """Draw the current slide's part of the bar at the top.

    Args:
        canvas: Where to draw.
        left: First column.
        width: Number of columns.
        palette: The slide's colours.
        progress: How much of it is filled, from 0 to 1.
    """
    for column in range(width):
        # The cell at the tip lights up gradually, so the bar fills
        # smoothly.
        fill = clamp(progress * width - column)

        canvas.put(
            left + column,
            0,
            "━" if fill >= 0.5 else "─",
            mix(palette.text, palette.accent, fill),
            is_bold=fill >= 0.5,
            alpha=0.25 + 0.75 * fill,
        )


def draw_progress(
    canvas: Canvas,
    context: Context,
    index: int,
    count: int,
    progress: float,
) -> None:
    """Draw how far the show is, at the top.

    Args:
        canvas: Where to draw.
        context: What to lay out for.
        index: The current slide.
        count: Number of slides.
        progress: How far the current slide is, from 0 to 1.
    """
    max_width = canvas.width - 2
    segment_width = (max_width - (count - 1)) // count

    if segment_width < 1:
        label = f"{index + 1}/{count}"
        x = canvas.width - len(label) - 1
        canvas.text(x, 0, label, context.dim)

        return

    width = segment_width * count + count - 1
    x = 1 + (max_width - width) // 2

    for segment in range(count):
        if segment == index:
            draw_segment(canvas, x, segment_width, context.palette, progress)
        else:
            is_done = segment < index
            canvas.text(
                x,
                0,
                ("━" if is_done else "─") * segment_width,
                context.palette.text,
                alpha=0.75 if is_done else 0.25,
            )

        x += segment_width + 1


def get_hints(width: int, keys: Sequence[str]) -> str:
    """Return the keys to show at the bottom.

    Args:
        width: The terminal's number of columns.
        keys: Extra keys and what they do, most important first.

    Returns:
        As many keys as fit.
    """
    hints = "   ".join(["← back", "→ next", *keys, "q quit"])
    kept = list(keys)

    while len(hints) + 4 > width:
        hints = " · ".join(["← →", *kept, "q quit"])

        if not kept:
            break

        kept.pop()

    return hints


def draw_wipe(canvas: Canvas, palette: Palette, elapsed_sec: float) -> None:
    """Draw the slanted curtain that opens when a slide appears."""
    progress = ease(elapsed_sec / WIPE_SEC)
    fade_width = max(1.0, canvas.width * 0.12)

    for y in range(canvas.height):
        slant = 0.35 * (y / max(1, canvas.height - 1))
        edge = int((progress * 1.35 - slant) * canvas.width)

        for x in range(max(0, edge), canvas.width):
            background = None

            if not canvas.is_mono:
                amount = clamp((x - edge) / fade_width)
                background = mix(
                    palette.accent, palette.background[2], 1 - amount
                )

            canvas.put(x, y, " ", background=background)


# Where each row of a slide has text, by the slide and its size, and the
# numbers that it was worked out for.
extents_by_layout: dict[
    tuple[str, int, int], tuple[Stats, tuple[Extent, ...]]
] = {}


def get_extents(
    slide: Slide, context: Context, blocks: Sequence[Block], top: int
) -> tuple[Extent, ...]:
    """Find where each row of a slide has text, once it has settled.

    Args:
        slide: The slide.
        context: What its blocks are laid out for.
        blocks: The blocks.
        top: First row that blocks can use.

    Returns:
        The first column with text and the column after the last, or
        None, for each row.
    """
    key = (slide.name, context.width, context.height)
    known = extents_by_layout.get(key)

    if known is not None and known[0] is context.stats:
        return known[1]

    blank = Canvas(context.width, context.height)
    bottom = top + context.available_rows
    draw_blocks(blank, blocks, top, bottom, FINISHED_SEC)
    extents = []

    for chars, colors in zip(blank.chars, blank.backgrounds):
        columns = [
            x
            for x, (char, color) in enumerate(zip(chars, colors))
            if char != " " or color is not None
        ]
        extents.append((columns[0], columns[-1] + 1) if columns else None)

    extents_by_layout[key] = (context.stats, tuple(extents))

    return tuple(extents)


def get_words(slide: Slide, stats: Stats) -> str:
    """Return the text that a slide's background can draw."""
    if slide.name == "phrases":
        phrase, _ = stats.phrases[0]

        if font.is_supported(phrase):
            return phrase.upper()

    return "HEY CLAUDE"


def get_weights(slide: Slide, stats: Stats) -> tuple[float, ...]:
    """Return the numbers that shape a slide's background."""
    if slide.name == "year":
        most = max(stats.month_heat) or 1

        return tuple(heat / most for heat in stats.month_heat)

    return ()


def render(
    canvas: Canvas,
    slide: Slide,
    stats: Stats,
    elapsed_sec: float,
    index: int = 0,
    count: int = 1,
    progress: float = 1.0,
    keys: Sequence[str] = ("r replay",),
    notice: str = "",
) -> None:
    """Draw a slide.

    Args:
        canvas: Where to draw.
        slide: The slide.
        stats: The year's numbers.
        elapsed_sec: Time since the slide appeared.
        index: The slide's position in the show.
        count: Number of slides in the show.
        progress: How far the slide's timer is, from 0 to 1.
        keys: Extra keys and what they do, most important first.
        notice: A message to show instead of the keys, if any.
    """
    width = canvas.width
    height = canvas.height
    palette = slide.palette

    top = 0
    bottom = height
    has_controls = height >= 9 and width >= 20

    if has_controls:
        top = 2
        bottom = height - 1

    look = slide.look
    context = Context(width, height, bottom - top, stats, palette, look.reveal)
    blocks = slide.build(context)
    backgrounds.draw(
        canvas,
        look.background,
        palette,
        elapsed_sec,
        index + 1,
        get_words(slide, stats),
        get_weights(slide, stats),
        get_extents(slide, context, blocks, top),
        has_controls,
    )

    # What's on the slide waits until the opening has begun to show it.
    hold_sec = look.opening.hold_sec if look.opening else 0.0
    draw_blocks(canvas, blocks, top, bottom, elapsed_sec - hold_sec)

    if has_controls:
        draw_progress(canvas, context, index, count, progress)

        if notice:
            message = truncate(notice, width - 2)
            canvas.center(height - 1, message, palette.accent)
        else:
            hints = get_hints(width, keys)
            canvas.center(height - 1, hints, context.dim, 0.8)

    if look.opening is not None:
        entrances.draw_opening(canvas, look.opening, palette, elapsed_sec)
    elif 0 <= elapsed_sec < WIPE_SEC:
        draw_wipe(canvas, palette, elapsed_sec)


def summary_canvas(stats: Stats, width: int, is_mono: bool) -> Canvas:
    """Draw the summary card by itself, for printing.

    Args:
        stats: The year's numbers.
        width: Number of columns.
        is_mono: Whether to draw without colour.

    Returns:
        A frame that is just tall enough.
    """
    palette = SUMMARY.palette
    max_height = 200
    context = Context(width, max_height, max_height, stats, palette)
    card = Card(context, max_height)
    canvas = Canvas(width, card.height + 2, is_mono)

    if not is_mono:
        art.draw_backdrop(canvas, palette.background)
        art.draw_confetti(canvas)

    card.draw(canvas, 1, FINISHED_SEC)

    return canvas
