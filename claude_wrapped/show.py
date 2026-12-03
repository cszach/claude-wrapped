"""The interactive slideshow."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from . import posters
from .backgrounds import get_steps_per_sec
from .canvas import Canvas
from .music import Music
from .slides import FINISHED_SEC, get_deck, render
from .terminal import Terminal, get_size

if TYPE_CHECKING:
    from .slides import Slide
    from .stats import Stats

FRAMES_PER_SEC = 24

# How long a message stays.
NOTICE_SEC = 4.0

# Every slide has finished moving in by this time.
SETTLED_SEC = 6.0


def get_frame_wait_sec(
    elapsed_sec: float, animate: bool, steps_per_sec: int
) -> float:
    """Return how long to wait before drawing again.

    Args:
        elapsed_sec: Time since the slide appeared.
        animate: Whether animations are on.
        steps_per_sec: How often the background changes.

    Returns:
        A short wait while things move in, and a longer one after.
    """
    if not animate:
        return 0.25

    if elapsed_sec < SETTLED_SEC:
        return 1 / FRAMES_PER_SEC

    return 1 / steps_per_sec


def get_target(action: str, index: int, count: int) -> int:
    """Return the slide an action leads to.

    Args:
        action: What the key press means.
        index: The current slide.
        count: Number of slides.

    Returns:
        The slide's index.
    """
    last_index = count - 1
    targets = {
        "next": min(index + 1, last_index),
        "prev": max(index - 1, 0),
        "first": 0,
        "last": last_index,
    }

    return targets.get(action, index)


def get_keys(
    can_save: bool, can_pause: bool, is_paused: bool, music: Music
) -> list[str]:
    """Return what keys do, apart from those that always work.

    Args:
        can_save: Whether there's anything on the slide to save.
        can_pause: Whether there's a timer to pause.
        is_paused: Whether the timer is paused.
        music: What to listen to.

    Returns:
        Keys and what they do, most important first.
    """
    keys = []

    if can_save:
        keys.append("s save image")

    if can_pause:
        keys.append("space play" if is_paused else "space pause")

    if music.players:
        keys.append("m mute" if music.is_on else "m music")

    keys.append("r replay")

    return keys


def save_picture(slide: Slide, stats: Stats) -> str:
    """Save a picture of a slide, and return how that went."""
    try:
        path = posters.save(slide, stats)
    except OSError as error:
        return f"Couldn't save the image: {error.strerror}"
    except posters.UnsupportedTextError:
        return "Couldn't save the image: it can't write these letters"

    return f"Saved to {path}"


def play(
    terminal: Terminal,
    music: Music,
    stats: Stats,
    depth: int,
    animate: bool,
    is_timed: bool,
) -> None:
    """Show slides until the viewer quits.

    Args:
        terminal: Where to show them.
        music: What to listen to.
        stats: The year's numbers.
        depth: The terminal's colour depth.
        animate: Whether animations are on.
        is_timed: Whether slides move on by themselves.
    """
    slides = get_deck(stats)
    last_index = len(slides) - 1
    index = 0
    previous = None

    started_sec = time.monotonic()
    last_frame_sec = started_sec

    # Pausing stops the timer, but not the animations.

    timer_sec = 0.0
    is_paused = False
    notice = ""
    notice_end_sec = 0.0
    music.select([slide.tune for slide in slides[:2]])

    while True:
        now_sec = time.monotonic()
        elapsed_sec = now_sec - started_sec if animate else FINISHED_SEC

        if not is_paused:
            timer_sec += now_sec - last_frame_sec

        last_frame_sec = now_sec
        duration_sec = slides[index].duration_sec
        progress = min(1.0, timer_sec / duration_sec) if is_timed else 1.0

        # The last slide stays, so there's nothing left to pause.
        is_over = index == last_index and progress == 1.0

        width, height = get_size()
        canvas = Canvas(width, height, is_mono=depth == 0)
        render(
            canvas,
            slides[index],
            stats,
            elapsed_sec,
            index,
            len(slides),
            progress,
            get_keys(index > 0, is_timed and not is_over, is_paused, music),
            notice if now_sec < notice_end_sec else "",
        )

        is_resized = previous is None or not canvas.has_same_size(previous)
        terminal.show_frame(canvas.diff(previous, depth), is_resized)
        previous = canvas
        music.update(is_paused)

        action = terminal.wait_for_action(
            get_frame_wait_sec(
                elapsed_sec,
                animate,
                get_steps_per_sec(slides[index].look.background),
            )
        )

        if action is None and is_timed and progress == 1.0:
            action = "next"

        if action is None:
            continue

        if action == "quit":
            break

        if action == "music":
            music.is_on = not music.is_on
            continue

        if action == "save":
            # The first slide is only a title.
            if index > 0:
                notice = save_picture(slides[index], stats)
                notice_end_sec = time.monotonic() + NOTICE_SEC

            continue

        if action == "pause" and is_timed:
            is_paused = not is_paused and not is_over
            continue

        # Without a timer, there's nothing to pause.
        if action == "pause":
            action = "next"

        target = get_target(action, index, len(slides))

        if target != index or action == "replay":
            index = target
            started_sec = time.monotonic()
            last_frame_sec = started_sec
            timer_sec = 0.0
            is_paused = False
            music.select([slide.tune for slide in slides[index : index + 2]])


def run(stats: Stats, depth: int, animate: bool, is_timed: bool) -> None:
    """Take over the terminal and show the slides.

    Args:
        stats: The year's numbers.
        depth: The terminal's colour depth.
        animate: Whether animations are on.
        is_timed: Whether slides move on by themselves.
    """
    try:
        with Music() as music, Terminal() as terminal:
            play(terminal, music, stats, depth, animate, is_timed)
    except KeyboardInterrupt:
        pass
