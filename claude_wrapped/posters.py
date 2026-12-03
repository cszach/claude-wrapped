"""Draws pictures to share, of one slide or of the whole year.

The picture of the year has no projects or phrases in it, because they
can be private. A picture of a slide has whatever is on the slide.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar, Final

from . import art, backgrounds, font
from .canvas import WHITE, mix, sample_gradient
from .picture import HEIGHT, WIDTH, Picture
from .slides import (
    SLIDES,
    SUMMARY,
    Bars,
    Big,
    Context,
    Heat,
    Hours,
    MomentText,
    Spark,
    Text,
    get_facts,
    get_weights,
    get_words,
)
from .stats import hour_label

if TYPE_CHECKING:
    from collections.abc import Sequence

    from .canvas import Color
    from .slides import Bar, Block, Palette, Slide, Word
    from .stats import Moment, Stats

# Apps cover the top and bottom of a story with their own buttons.
TOP = 44

WEEKS_PER_ROW = 27
DAY_STEP = 6
DAY_SIZE = 5

CARD_LEFT = 14
CARD_PADDING = 8

# Facts with nothing private in them, best first.
PUBLIC_FACTS = (
    "PROMPTS",
    "ACTIVE DAYS",
    "LONGEST STREAK",
    "TOKENS",
    "TOP MODEL",
    "LINES WRITTEN",
    "PEAK HOUR",
)

# Columns and rows between facts.

FACT_WIDTH = 94
FACT_STEP = 25

ADDRESS = "WRAPPED.ZACHNGUYEN.COM"

# Where a slide's blocks go.

BODY_TOP = TOP + 36
BODY_BOTTOM = HEIGHT - 44
MAX_TEXT_WIDTH = 192

MIN_GAP = 9
MAX_GAP = 26

MAX_BIG_SCALE = 8

# Text this big doesn't need a shorter way to write it.
GOOD_BIG_SCALE = 4

BIG_LINE_GAP = 6
SPARK_RADIUS = 34
HOUR_STEP = 8
HOURS_HEIGHT = 64
BAR_HEIGHT = 6

# How a terminal would have to be for a slide to show everything.

CONTEXT_WIDTH = 84
CONTEXT_ROWS = 40


class UnsupportedTextError(Exception):
    """There's text that the pixel font can't write."""


@dataclass(frozen=True)
class Style:
    """How big to draw the parts of a slide.

    Attributes:
        text_scale: Size of the main text.
        detail_scale: Size of text that matters less.
        label_scale: Size of a chart's labels.
        big_height: How tall huge text can be.
    """

    text_scale: int
    detail_scale: int
    label_scale: int
    big_height: int


# The first that fits is used.
STYLES = (
    Style(2, 2, 2, 110),
    Style(2, 2, 1, 90),
    Style(2, 2, 1, 60),
    Style(2, 1, 2, 90),
    Style(2, 1, 1, 70),
    Style(1, 1, 1, 50),
)


class Part:
    """Part of a picture of a slide.

    Attributes:
        height: Number of rows.
    """

    height: int

    def draw(self, picture: Picture, top: int) -> None:
        """Draw the part.

        Args:
            picture: Where to draw.
            top: First row.
        """
        raise NotImplementedError


def get_line_height(scale: int) -> int:
    """Return how many rows a line of small text takes up."""
    return font.ROWS_PX * scale + 3 + scale // 2


def clean(text: str) -> str:
    """Return text that the pixel font can write.

    Args:
        text: Any text.

    Returns:
        The text, with accents and decorations removed.

    Raises:
        UnsupportedTextError: It has letters that the font lacks.
    """
    for old, new in (("…", "..."), ("’", "'"), ("“", '"'), ("”", '"')):
        text = text.replace(old, new)

    chars = []

    for char in unicodedata.normalize("NFKD", text):
        if unicodedata.combining(char):
            continue

        if font.is_supported(char) or char in "–—~":
            chars.append(char)
        elif char.isalnum():
            raise UnsupportedTextError(text)
        else:
            chars.append(" ")

    return " ".join("".join(chars).split())


def is_writable(text: str) -> bool:
    """Return whether the pixel font can write some text."""
    try:
        clean(text)
    except UnsupportedTextError:
        return False

    return True


def shorten(text: str, scale: int, max_width: int) -> str:
    """Cut text short with dots if it's too wide."""
    if font.get_width(text, scale) <= max_width:
        return text

    while text and font.get_width(f"{text}...", scale) > max_width:
        text = text[:-1]

    return f"{text.rstrip()}..."


def wrap(words: Sequence[str], scale: int, max_width: int) -> list[str]:
    """Arrange words into lines.

    Args:
        words: The words. There's no space after one that ends in a
            hyphen.
        scale: Their size.
        max_width: Number of columns there's room for.

    Returns:
        The lines.
    """
    lines = [""]

    for word in words:
        space = "" if lines[-1].endswith(("-", "_")) else " "
        line = f"{lines[-1]}{space}{word}".strip()

        if not lines[-1] or font.get_width(line, scale) <= max_width:
            lines[-1] = line
        else:
            lines.append(word)

    return lines


def wrap_pieces(
    pieces: Sequence[tuple[str, Color, bool]], scale: int, max_width: int
) -> list[list[tuple[str, Color]]]:
    """Arrange coloured words into lines.

    Args:
        pieces: The words, from `split_words`.
        scale: Their size.
        max_width: Number of columns there's room for.

    Returns:
        The text and colour of each word, with its space.
    """
    lines: list[list[tuple[str, Color]]] = [[]]

    for text, color, is_glued in pieces:
        spaced_text = text if is_glued or not lines[-1] else f" {text}"
        line_text = "".join(word for word, _ in lines[-1]) + spaced_text

        if lines[-1] and font.get_width(line_text, scale) > max_width:
            lines.append([(text, color)])
        else:
            lines[-1].append((spaced_text, color))

    return lines


class TextPart(Part):
    """Small text, wrapped and centred."""

    _scale: Final[int]
    _lines: list[list[tuple[str, Color]]]

    def __init__(
        self, words: Sequence[Word], scale: int, color: Color, accent: Color
    ) -> None:
        """Wrap some text.

        Args:
            words: The text.
            scale: Its size.
            color: Its colour.
            accent: Colour of highlights.
        """
        self._scale = scale
        pieces = [
            (shorten(text, scale, MAX_TEXT_WIDTH), word_color, is_glued)
            for text, word_color, is_glued in split_words(words, color, accent)
        ]
        widest = max(font.get_width(text, scale) for text, _, _ in pieces)
        self._lines = wrap_pieces(pieces, scale, MAX_TEXT_WIDTH)

        # Lines of similar lengths look better than a full one and a
        # short one.
        for max_width in range(MAX_TEXT_WIDTH, widest - 1, -4):
            lines = wrap_pieces(pieces, scale, max_width)

            if len(lines) > len(self._lines):
                break

            self._lines = lines

        self.height = len(self._lines) * get_line_height(scale)

    def draw(self, picture: Picture, top: int) -> None:
        """Draw the text."""
        for line in self._lines:
            full_text = "".join(text for text, _ in line)
            left = (WIDTH - font.get_width(full_text, self._scale)) // 2

            for text, color in line:
                picture.text(left, top, text, self._scale, (color, color))
                left += font.get_width(text, self._scale) + self._scale

            top += get_line_height(self._scale)


def split_words(
    words: Sequence[Word], color: Color, accent: Color
) -> list[tuple[str, Color, bool]]:
    """Split highlighted phrases, so that they can wrap.

    Args:
        words: The words.
        color: Their colour.
        accent: Colour of highlights.

    Returns:
        The text and colour of each word, and whether it has no space
        before it.
    """
    pieces = []

    for word in words:
        word_color = accent if word.is_highlighted else color

        for index, text in enumerate(clean(word.text).split()):
            is_glued = word.is_glued and index == 0
            pieces.append((text, word_color, is_glued))

    return pieces


class BigPart(Part):
    """Huge text."""

    _scale: Final[int]
    _lines: Final[list[str]]
    _colors: Final[Sequence[Color]]

    def __init__(self, big: Big, max_height: int) -> None:
        """Pick the lines that come out biggest.

        Args:
            big: The text.
            max_height: How many rows it can take up.
        """
        options = [[clean(line) for line in lines] for lines in big.options]
        words = re.split(r"(?<=[-_])| ", " ".join(options[0]))
        options.extend(
            wrap(words, scale, MAX_TEXT_WIDTH)
            for scale in range(GOOD_BIG_SCALE, 1, -1)
        )
        scales = [self._get_scale(lines, max_height) for lines in options]
        choice = next(
            (
                index
                for index, scale in enumerate(scales)
                if scale >= GOOD_BIG_SCALE
            ),
            scales.index(max(scales)),
        )
        self._scale = scales[choice]
        self._lines = [
            shorten(line, self._scale, MAX_TEXT_WIDTH)
            for line in options[choice]
        ]
        self._colors = big.colors
        self.height = self._get_height(len(self._lines), self._scale)

    def draw(self, picture: Picture, top: int) -> None:
        """Draw the text."""
        for line in self._lines:
            picture.center(top, line, self._scale, self._colors)
            top += font.ROWS_PX * self._scale + BIG_LINE_GAP

    @staticmethod
    def _get_height(line_count: int, scale: int) -> int:
        return line_count * (font.ROWS_PX * scale + BIG_LINE_GAP)

    def _get_scale(self, lines: Sequence[str], max_height: int) -> int:
        width = max(font.get_width(line, 1) for line in lines)
        scale = min(MAX_BIG_SCALE, MAX_TEXT_WIDTH // max(1, width))

        while scale > 1 and self._get_height(len(lines), scale) > max_height:
            scale -= 1

        return max(1, scale)


class BarsPart(Part):
    """A ranking, with a bar under each name."""

    _bars: Final[list[Bar]]
    _scale: Final[int]
    _palette: Final[Palette]
    _step: Final[int]

    def __init__(
        self, bars: Sequence[Bar], scale: int, palette: Palette
    ) -> None:
        """Lay out the bars.

        Args:
            bars: The bars, longest first.
            scale: Size of the labels.
            palette: The picture's colours.
        """
        self._bars = [bar for bar in bars if is_writable(bar.label)]
        self._scale = scale
        self._palette = palette

        widths = [
            font.get_width(clean(f"{bar.label} {bar.value_text}"), scale)
            for bar in self._bars
        ]

        if max(widths, default=0) > MAX_TEXT_WIDTH:
            self._scale = scale = 1

        self._step = get_line_height(scale) + BAR_HEIGHT + 4 + 2 * scale
        self.height = len(self._bars) * self._step

    def draw(self, picture: Picture, top: int) -> None:
        """Draw the bars."""
        palette = self._palette
        left = (WIDTH - MAX_TEXT_WIDTH) // 2
        right = left + MAX_TEXT_WIDTH
        longest = max((bar.value for bar in self._bars), default=0) or 1

        for bar in self._bars:
            value = clean(bar.value_text)
            max_width = MAX_TEXT_WIDTH - font.get_width(
                f"{value} ", self._scale
            )
            label = shorten(clean(bar.label), self._scale, max_width)
            value_left = right - font.get_width(value, self._scale)
            picture.text(
                left, top, label, self._scale, (palette.text, palette.text)
            )
            picture.text(
                value_left,
                top,
                value,
                self._scale,
                (palette.accent, palette.accent),
            )
            bar_top = top + get_line_height(self._scale)
            width = max(2, round(MAX_TEXT_WIDTH * bar.value / longest))

            for x in range(width):
                color = sample_gradient(palette.big, x / MAX_TEXT_WIDTH)
                picture.fill(left + x, bar_top, 1, BAR_HEIGHT, color)

            top += self._step


@dataclass
class HoursPart(Part):
    """A chart of when prompts were sent during the day."""

    height: ClassVar[int] = HOURS_HEIGHT + 10

    stats: Stats
    palette: Palette

    def draw(self, picture: Picture, top: int) -> None:
        """Draw the chart."""
        palette = self.palette
        most = max(self.stats.hours) or 1
        left = (WIDTH - 24 * HOUR_STEP + 1) // 2
        bottom = top + HOURS_HEIGHT

        for hour, prompts in enumerate(self.stats.hours):
            height = max(1, round(HOURS_HEIGHT * prompts / most))
            color = sample_gradient(palette.big, hour / 23)

            if hour == self.stats.peak_hour:
                color = palette.accent

            x = left + hour * HOUR_STEP
            picture.fill(x, bottom - height, HOUR_STEP - 1, height, color)

        for hour in (0, 6, 12, 18):
            x = left + hour * HOUR_STEP
            label = hour_label(hour)
            picture.text(x, bottom + 4, label, 1, (palette.text,) * 2)


@dataclass
class CalendarPart(Part):
    """Every day of the year, in two rows of weeks.

    Attributes:
        accent: Colour of the busiest days.
    """

    height: ClassVar[int] = 2 * 7 * DAY_STEP + 5

    stats: Stats
    accent: Color

    def draw(self, picture: Picture, top: int) -> None:
        """Draw the calendar."""
        stats = self.stats
        first_day = date(stats.year, 1, 1)
        monday = first_day - timedelta(days=first_day.weekday())
        left = (WIDTH - WEEKS_PER_ROW * DAY_STEP + 1) // 2
        day = first_day

        while day.year == stats.year:
            week, weekday = divmod((day - monday).days, 7)
            row, column = divmod(week, WEEKS_PER_ROW)
            x = left + column * DAY_STEP
            y = top + row * (7 * DAY_STEP + 5) + weekday * DAY_STEP
            level = stats.levels.get(day, 0) if day <= stats.ref else 0
            base = picture.pixels[y][x]
            colors = (
                mix(base, WHITE, 0.3),
                mix(self.accent, base, 0.35),
                mix(self.accent, WHITE, 0.1),
            )
            color = mix(base, WHITE, 0.08 if day <= stats.ref else 0.03)

            if level > 0:
                color = sample_gradient(colors, (level - 1) / 3)

            picture.fill(x, y, DAY_SIZE, DAY_SIZE, color)
            day += timedelta(days=1)


class MomentPart(Part):
    """A special moment."""

    _label: Final[str]
    _value: Final[str]
    _detail: Final[TextPart | None]
    _palette: Final[Palette]
    _dim: Final[Color]
    _scale: Final[int]

    def __init__(
        self, moment: Moment, detail: Text, style: Style, palette: Palette
    ) -> None:
        """Lay out a moment.

        Args:
            moment: The moment.
            detail: More about it.
            style: How big to draw it.
            palette: The picture's colours.
        """
        self._label = clean(moment.label)
        self._value = clean(moment.value)
        self._palette = palette
        self._dim = mix(palette.background[1], palette.text, 0.75)
        self._detail = None
        is_wide = font.get_width(self._value, 3) > MAX_TEXT_WIDTH
        self._scale = 2 if is_wide or style.text_scale < 2 else 3
        self.height = get_line_height(1) + get_line_height(self._scale) + 3

        if is_writable(moment.detail) and clean(moment.detail):
            self._detail = TextPart(
                detail.words, style.detail_scale, palette.text, palette.accent
            )
            self.height += self._detail.height

    def draw(self, picture: Picture, top: int) -> None:
        """Draw the moment."""
        accent = self._palette.accent
        picture.center(top, self._label, 1, (self._dim, self._dim))
        top += get_line_height(1)
        picture.center(top, self._value, self._scale, (accent, accent))
        top += get_line_height(self._scale) + 3

        if self._detail is not None:
            self._detail.draw(picture, top)


class SparkPart(Part):
    """Claude's starburst."""

    _palette: Final[Palette]
    _pixels: Final[list[list[float]]]

    def __init__(self, radius: int, rays: int, palette: Palette) -> None:
        """Lay out the starburst.

        Args:
            radius: Distance from its centre to its longest tips.
            rays: Number of rays.
            palette: The picture's colours.
        """
        self._palette = palette
        self._pixels = art.make_spark(radius, 0.0, rays)
        self.height = 2 * radius + 1

    def draw(self, picture: Picture, top: int) -> None:
        """Draw the starburst."""
        colors = (self._palette.accent, self._palette.big[0])
        left = (WIDTH - self.height + 1) // 2

        for y, row in enumerate(self._pixels, top):
            for x, brightness in enumerate(row, left):
                if brightness > 0:
                    color = sample_gradient(colors, 1 - brightness)
                    picture.pixels[y][x] = color


def make_part(block: Block, style: Style) -> Part | None:
    """Make the part of a picture that shows a block.

    Args:
        block: The block.
        style: How big to draw it.

    Returns:
        The part, or None if it would be empty.

    Raises:
        UnsupportedTextError: The font can't write it.
    """
    stats = block.context.stats
    palette = block.context.palette

    if isinstance(block, Big):
        return BigPart(block, style.big_height)

    if isinstance(block, Text):
        is_note = block.color != palette.text
        scale = style.detail_scale if block.priority else style.text_scale

        text = " ".join(word.text for word in block.words)

        if not is_writable(text) or not clean(text):
            return None

        return TextPart(
            block.words, 1 if is_note else scale, block.color, palette.accent
        )

    if isinstance(block, MomentText):
        return MomentPart(block.moment, block.detail, style, palette)

    if isinstance(block, Bars):
        return BarsPart(block.bars, style.label_scale, palette)

    if isinstance(block, Hours):
        return HoursPart(stats, palette)

    if isinstance(block, Heat):
        return CalendarPart(stats, palette.accent)

    if isinstance(block, Spark):
        return SparkPart(SPARK_RADIUS, stats.persona_rays, palette)

    return None


def make_parts(blocks: Sequence[Block]) -> list[Part]:
    """Make the parts of a picture of a slide, as big as will fit.

    Args:
        blocks: The slide's blocks.

    Returns:
        The parts, from top to bottom.

    Raises:
        UnsupportedTextError: The font can't write the main text.
    """
    kept = list(blocks)

    while True:
        for style in STYLES:
            parts = [make_part(block, style) for block in kept]
            shown = [part for part in parts if part is not None]
            height = sum(part.height for part in shown)
            height += MIN_GAP * (len(shown) - 1)

            if height <= BODY_BOTTOM - BODY_TOP or len(kept) == 1:
                return shown

        kept.remove(max(reversed(kept), key=lambda block: block.priority))


def get_public_facts(stats: Stats) -> list[tuple[str, str]]:
    """Return labels and values that are fine to share."""
    facts = get_facts(stats)

    return [(key, facts[key]) for key in PUBLIC_FACTS if key in facts][:6]


def draw_title(picture: Picture, stats: Stats) -> None:
    """Draw the starburst and the title."""
    palette = SUMMARY.palette
    SparkPart(10, 8, palette).draw(picture, TOP)
    title = f"CLAUDE {stats.year}"
    picture.center(TOP + 27, title, 2, (palette.accent, palette.accent))
    picture.center(TOP + 42, "WRAPPED", 4, palette.big)


def draw_facts(picture: Picture, stats: Stats, top: int) -> int:
    """Draw the year's numbers.

    Args:
        picture: Where to draw.
        stats: The year's numbers.
        top: First row.

    Returns:
        The row after the last.
    """
    palette = SUMMARY.palette
    facts = get_public_facts(stats)
    left = CARD_LEFT + CARD_PADDING
    dim = mix(palette.background[1], palette.text, 0.75)

    for index, (label, value) in enumerate(facts):
        row, column = divmod(index, 2)
        x = left + column * FACT_WIDTH
        y = top + row * FACT_STEP
        scale = 2 if font.get_width(value, 2) <= FACT_WIDTH - 8 else 1
        color = palette.accent if index % 2 == 0 else palette.big[1]
        picture.text(x, y, label, 1, (dim, dim))
        picture.text(x, y + 8, value[:15], scale, (color, color))

    return top + (len(facts) + 1) // 2 * FACT_STEP


def draw_persona(picture: Picture, stats: Stats, top: int) -> None:
    """Draw the persona's name, on as many lines as it needs."""
    palette = SUMMARY.palette
    dim = mix(palette.background[1], palette.text, 0.75)
    max_width = WIDTH - 2 * (CARD_LEFT + CARD_PADDING)
    lines = wrap(stats.persona.split(), 2, max_width)
    picture.center(top, "PERSONA", 1, (dim, dim))

    for index, line in enumerate(lines):
        picture.center(top + 9 + index * 14, line, 2, palette.big)


def draw_footer(picture: Picture, stats: Stats, palette: Palette) -> None:
    """Draw where the picture is from."""
    footer = "DEMO DATA" if stats.demo else ADDRESS
    picture.center(HEIGHT - 34, footer, 1, (palette.text, palette.text))


def start_picture(slide: Slide) -> Picture:
    """Return an empty picture in a slide's colours."""
    return Picture(backgrounds.get_empty_color(slide.palette))


def draw_background(picture: Picture, slide: Slide, stats: Stats) -> None:
    """Draw a slide's background behind everything on a picture."""
    color = backgrounds.get_empty_color(slide.palette)
    rows = backgrounds.draw_still(
        slide.look.background,
        slide.palette,
        WIDTH,
        SLIDES.index(slide) + 1,
        get_words(slide, stats),
        get_weights(slide, stats),
        picture.get_extents(color),
    )
    picture.put_behind(rows, color)


def draw_overview(stats: Stats) -> Picture:
    """Draw a picture of the year."""
    palette = SUMMARY.palette
    picture = start_picture(SUMMARY)
    draw_title(picture, stats)

    calendar_top = TOP + 74
    CalendarPart(stats, palette.accent).draw(picture, calendar_top)

    card_top = calendar_top + 96
    card_width = WIDTH - 2 * CARD_LEFT
    fact_rows = (len(get_public_facts(stats)) + 1) // 2
    card_height = fact_rows * FACT_STEP + 10
    picture.shade(CARD_LEFT, card_top, card_width, card_height)

    bottom = draw_facts(picture, stats, card_top + CARD_PADDING)

    draw_persona(picture, stats, bottom + 12)
    draw_footer(picture, stats, palette)
    draw_background(picture, SUMMARY, stats)

    return picture


def draw_slide(slide: Slide, stats: Stats) -> Picture:
    """Draw a picture of a slide.

    Args:
        slide: The slide.
        stats: The year's numbers.

    Returns:
        The picture.

    Raises:
        UnsupportedTextError: The font can't write the main text.
    """
    if slide is SUMMARY:
        return draw_overview(stats)

    palette = slide.palette
    picture = start_picture(slide)
    context = Context(
        CONTEXT_WIDTH, CONTEXT_ROWS, CONTEXT_ROWS, stats, palette
    )
    parts = make_parts(slide.build(context))

    SparkPart(9, 8, palette).draw(picture, TOP)
    title = f"CLAUDE WRAPPED {stats.year}"
    picture.center(TOP + 24, title, 1, (palette.accent, palette.accent))

    space = BODY_BOTTOM - BODY_TOP - sum(part.height for part in parts)
    gap = min(MAX_GAP, max(0, space) // (len(parts) + 1))
    y = BODY_TOP + max(0, space - gap * (len(parts) - 1)) // 2

    for part in parts:
        part.draw(picture, y)
        y += part.height + gap

    draw_footer(picture, stats, palette)
    draw_background(picture, slide, stats)

    return picture


def save(slide: Slide, stats: Stats) -> Path:
    """Save a picture of a slide.

    Args:
        slide: The slide.
        stats: The year's numbers.

    Returns:
        Where it was saved.

    Raises:
        OSError: It can't be saved.
        UnsupportedTextError: The font can't write the main text.
    """
    folder = Path.home() / "Pictures"

    if not folder.is_dir():
        folder = Path.home()

    name = f"claude-wrapped-{stats.year}"

    if stats.demo:
        name += "-demo"

    if slide is not SUMMARY:
        name += f"-{slide.name}"

    path = folder / f"{name}.png"
    path.write_bytes(draw_slide(slide, stats).encode())

    return path
