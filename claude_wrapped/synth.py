"""Makes 8-bit music, so there are no sound files to ship.

It works like the sound chips of old game consoles. Each instrument
repeats one tiny wave, and changes its pitch and loudness 50 times a
second. One instrument can play a whole chord by running through the
chord's notes very quickly.
"""

from __future__ import annotations

import math
import re
from array import array
from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import accumulate, repeat
from operator import add, mul
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence


@dataclass(frozen=True)
class Voice:
    """The sound of an instrument.

    Attributes:
        waves: Names of waves. A note moves to the next one every frame,
            and stays on the last one.
        volume: Loudness, from 0 to 1.
        decay_per_sec: How quickly notes fade.
        sustain: How loud notes stay after fading, from 0 to 1.
        gate: How much of a note's length is heard, from 0 to 1.
        vibrato: How far long notes wobble, in semitones.
    """

    waves: tuple[str, ...]
    volume: float
    decay_per_sec: float
    sustain: float = 0.0
    gate: float = 1.0
    vibrato: float = 0.0


@dataclass(frozen=True)
class Band:
    """The instruments of a part.

    Attributes:
        lead: Plays the melody.
        counter: Plays a second melody.
        chords: Plays chords.
        bass: Plays low notes.
        drums: Loudness of the drums.
    """

    lead: Voice
    counter: Voice
    chords: Voice
    bass: Voice
    drums: float = 1.0


@dataclass(frozen=True)
class Drum:
    """The sound of a drum: a falling tone, and noise.

    Attributes:
        duration_sec: Length.
        decay_per_sec: How quickly it fades.
        noise: Loudness of the noise.
        is_metal: Whether the noise rings like metal.
        hiss: How much of the noise's low part to remove, from 0 to 1.
        tone: Loudness of the tone.
        start_hz: The tone's pitch at first.
        end_hz: The tone's pitch at last.
        fall_per_sec: How quickly the pitch falls.
    """

    duration_sec: float
    decay_per_sec: float
    noise: float = 0.0
    is_metal: bool = False
    hiss: float = 0.0
    tone: float = 0.0
    start_hz: float = 200.0
    end_hz: float = 50.0
    fall_per_sec: float = 30.0


@dataclass(frozen=True)
class Part:
    """Some bars of a tune.

    Each line is a tuple of bars, which repeats until the part ends.
    Each bar is split into equal steps. In a step, a hyphen holds the
    note before it, and a dot is silent.

    Attributes:
        band: The instruments.
        chords: Names of one or more chords for each bar. They set how
            long the part is.
        lead: Notes of the melody. A slash after a note slides into it
            from the note before.
        counter: Notes of a second melody, which are written likewise.
        strum: What the chord instrument does. An x is the whole chord,
            and a number is one of its notes, from 0 for the lowest.
        bass: Notes, or their places above the chord's root: 1, 3, 5, 7,
            or 8. The letter a leads into the next bar's root from a
            semitone below.
        drums: Patterns, each a line. Steps have no spaces between them.
            Letters are in DRUMS, and capitals are louder.
    """

    band: Band
    chords: tuple[str, ...]
    lead: tuple[str, ...]
    counter: tuple[str, ...] = (".",)
    strum: tuple[str, ...] = (".",)
    bass: tuple[str, ...] = (".",)
    drums: tuple[tuple[str, ...], ...] = ()


@dataclass(frozen=True)
class Tune:
    """A piece of music that loops.

    Attributes:
        beats_per_min: Speed.
        parts: The parts, in order.
        beats_per_bar: Number of beats in a bar.
        swing: How late every second sixteenth note is, from 0 for on
            time to 1 for a whole sixteenth.
        echo: Loudness of the melodies' echo, from 0 to 1.
        echo_beats: How long after a note its echo is.
    """

    beats_per_min: float
    parts: tuple[Part, ...]
    beats_per_bar: int = 4
    swing: float = 0.0
    echo: float = 0.3
    echo_beats: float = 0.75


@dataclass(frozen=True)
class Chord:
    """Notes that sound good together, in semitones above C0.

    Attributes:
        root: The note it's named after.
        low: The bass note.
        intervals: Semitones from the root to each note.
        tones: The notes, close to each other, from low to high.
    """

    root: int
    low: int
    intervals: tuple[int, ...]
    tones: tuple[int, ...]


@dataclass(frozen=True)
class Event:
    """A step of a line that isn't silent.

    Attributes:
        token: What to play.
        start: When it starts, in bars.
        length: How long it lasts, in bars.
    """

    token: str
    start: float
    length: float


SAMPLE_RATE_HZ = 22050
MAX_SAMPLE = 32767

# How loud tunes are on average, and how loud their loudest moment can
# be. Moments above the knee are squeezed to fit.

LOUDNESS = 0.08
PEAK = 0.5
KNEE = 0.3

# Number of samples between changes of a note's pitch and wave.
FRAME_SAMPLES = SAMPLE_RATE_HZ // 50

# Notes start and end this smoothly, so that they don't click.

ATTACK_SEC = 0.002
RELEASE_SEC = 0.008

# Frames that a slide into a note takes.
SLIDE_FRAMES = 4

VIBRATO_HZ = 5.5
VIBRATO_DELAY_SEC = 0.22
VIBRATO_RISE_SEC = 0.2

# Comes after a note that is slid into.
SLIDE = "/"

# How much louder drums in capitals are.
LOUD = 1.4

# One cycle of each wave, as levels from 0 to f.
WAVES = {
    "thin": "f0000000",
    "pulse": "ff000000",
    "square": "ffff0000",
    "triangle": "0123456789abcdeffedcba9876543210",
    "round": "adffedcbbba999887766654443210025",
    "organ": "9dffeeddedca86678997532122110026",
    "bell": "addccdedbacffc987630035421233225",
}

# Number of points in a wave, once it's ready to play.
WAVE_SIZE = 2048

# Positions in a wave are counted in steps this fine, in bits.
POSITION_BITS = 16

# How many samples a wave's sharp edges are spread over. This keeps out
# pitches that are too high for the sample rate.
EDGE_SAMPLES = 1.5

# Pitches below this are removed, because small speakers can't play
# them.
LOWEST_HZ = 45.0

DRUMS = {
    # Bass drum
    "k": Drum(0.18, 16.0, noise=0.06, tone=0.62, start_hz=260, end_hz=52),
    # Snare drum
    "s": Drum(
        0.16,
        22.0,
        noise=0.34,
        hiss=0.35,
        tone=0.32,
        start_hz=300,
        end_hz=165,
        fall_per_sec=40.0,
    ),
    # Light tap of the snare drum
    "g": Drum(0.07, 45.0, noise=0.15, hiss=0.4),
    # Cymbals: closed, open, and crashing
    "h": Drum(0.045, 85.0, noise=0.13, hiss=1.0),
    "o": Drum(0.16, 20.0, noise=0.12, hiss=1.0),
    "c": Drum(0.75, 5.0, noise=0.20, hiss=0.8),
    # Toms: high and low
    "t": Drum(0.16, 15.0, noise=0.03, tone=0.55, start_hz=330, end_hz=170),
    "l": Drum(0.2, 13.0, noise=0.03, tone=0.6, start_hz=230, end_hz=105),
    # Wood blocks: tick and tock
    "i": Drum(0.04, 70.0, tone=0.3, start_hz=1150, end_hz=1050),
    "j": Drum(0.05, 60.0, tone=0.36, start_hz=780, end_hz=700),
    # Clank of metal
    "m": Drum(0.12, 30.0, noise=0.17, is_metal=True, hiss=0.5),
}

OCTAVE = 12
A4 = 57
LETTERS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
ACCIDENTALS = {"": 0, "#": 1, "b": -1}

# Notes of each kind of chord, in semitones above its root.
QUALITIES = {
    "": (0, 4, 7),
    "m": (0, 3, 7),
    "m6": (0, 3, 7, 9),
    "7": (0, 4, 7, 10),
    "m7": (0, 3, 7, 10),
    "maj7": (0, 4, 7, 11),
    "m7b5": (0, 3, 6, 10),
}

# The lowest notes of the bass and of chords: A1 and G3.

LOWEST_BASS = 21
LOWEST_TONE = 43

# Where to find each place above a chord's root in its intervals.
PLACES = {"1": 0, "3": 1, "5": 2, "7": 3}


def parse_pitch(name: str) -> int:
    """Return how many semitones a note like C#4 is above C0.

    Args:
        name: A letter, an optional # or b, and an octave.

    Returns:
        Number of semitones.

    Raises:
        ValueError: The name isn't a note.
    """
    match = re.fullmatch(r"([A-G])([#b]?)(\d)", name)

    if match is None:
        raise ValueError(f"not a note: {name}")

    letter, accidental, octave = match.groups()

    return LETTERS[letter] + ACCIDENTALS[accidental] + OCTAVE * int(octave)


@lru_cache(maxsize=256)
def parse_chord(name: str) -> Chord:
    """Return the notes of a chord like Am7 or D/F#.

    Args:
        name: A letter, an optional # or b, an optional quality, and an
            optional bass note after a slash.

    Returns:
        The notes.

    Raises:
        ValueError: The name isn't a chord.
    """
    match = re.fullmatch(r"([A-G][#b]?)([^/]*)(?:/([A-G][#b]?))?", name)

    if match is None or match[2] not in QUALITIES:
        raise ValueError(f"not a chord: {name}")

    root_name, quality, low_name = match.groups()
    root = parse_pitch(f"{root_name}0")
    low = parse_pitch(f"{low_name or root_name}0")
    intervals = QUALITIES[quality]
    tones = sorted(
        raise_pitch(root + interval, LOWEST_TONE) for interval in intervals
    )

    return Chord(
        raise_pitch(root, LOWEST_BASS),
        raise_pitch(low, LOWEST_BASS),
        intervals,
        tuple(tones),
    )


def raise_pitch(pitch: int, lowest: int) -> int:
    """Return a note, moved to the octave above another note."""
    return lowest + (pitch - lowest) % OCTAVE


def get_pitch_hz(pitch: float) -> float:
    """Return the frequency of a note, in semitones above C0."""
    return 440.0 * 2 ** ((pitch - A4) / OCTAVE)


def parse_line(line: Sequence[str], bars: int) -> list[Event]:
    """Read a line of a part.

    Args:
        line: The bars, whose steps have spaces between them.
        bars: How many bars to play. The line repeats to fill them.

    Returns:
        What to play, in order.

    Raises:
        ValueError: A hyphen has no note to hold.
    """
    events: list[Event] = []
    is_silent = True

    for bar in range(bars):
        tokens = line[bar % len(line)].split()
        length = 1 / len(tokens)

        for index, token in enumerate(tokens):
            if token == "-":
                if is_silent:
                    raise ValueError(f"nothing to hold in {line}")

                last = events.pop()
                events.append(
                    Event(last.token, last.start, last.length + length)
                )
            elif token != ".":
                events.append(Event(token, bar + index * length, length))

            is_silent = token == "."

    return events


@lru_cache(maxsize=128)
def make_wave(name: str, pitch: int) -> list[float]:
    """Make one cycle of a wave, with edges smooth enough for a pitch.

    Args:
        name: The wave.
        pitch: The highest pitch to play it at, in semitones above C0.

    Returns:
        The points, from about -1 to 1.
    """
    levels = [int(char, 16) / 7.5 - 1 for char in WAVES[name]]
    average = sum(levels) / len(levels)
    size = WAVE_SIZE // len(levels)
    wave = [level - average for level in levels for _ in range(size)]
    cycles_per_sample = get_pitch_hz(pitch) / SAMPLE_RATE_HZ
    width = max(1, round(EDGE_SAMPLES * cycles_per_sample * WAVE_SIZE))

    # Blur it twice. Each sum is of every point before it, so that the
    # sum of some points in a row is a difference.

    for _ in range(2):
        sums = list(accumulate(wave + wave[:width], initial=0.0))
        wave = [(sums[i + width] - sums[i]) / width for i in range(WAVE_SIZE)]

    return wave


@lru_cache(maxsize=128)
def make_envelope(voice: Voice, count: int) -> array[float]:
    """Return how loud each moment of a note is.

    Args:
        voice: The instrument.
        count: Number of samples in the note.

    Returns:
        The loudness of each sample.
    """
    attack = ATTACK_SEC * SAMPLE_RATE_HZ
    release = RELEASE_SEC * SAMPLE_RATE_HZ
    sustain = voice.volume * voice.sustain
    fall = math.exp(-voice.decay_per_sec / SAMPLE_RATE_HZ)
    falls = accumulate(
        repeat(fall, count - 1), mul, initial=voice.volume - sustain
    )
    envelope = array("d", [sustain + extra for extra in falls])

    for index in range(min(count, int(attack))):
        envelope[index] *= index / attack

    for index in range(min(count, int(release))):
        envelope[count - 1 - index] *= index / release

    return envelope


def get_bend(voice: Voice, frame: int, slide: int) -> float:
    """Return how far off its pitch a note is.

    Args:
        voice: The instrument.
        frame: Number of frames since the note started.
        slide: Semitones from the note to where its slide starts.

    Returns:
        Number of semitones.
    """
    if frame < SLIDE_FRAMES:
        return slide * (1 - frame / SLIDE_FRAMES)

    time_sec = frame * FRAME_SAMPLES / SAMPLE_RATE_HZ - VIBRATO_DELAY_SEC

    if voice.vibrato == 0 or time_sec <= 0:
        return 0.0

    depth = voice.vibrato * min(1.0, time_sec / VIBRATO_RISE_SEC)

    return depth * math.sin(2 * math.pi * VIBRATO_HZ * time_sec)


@lru_cache(maxsize=512)
def make_note(
    voice: Voice, pitches: tuple[int, ...], count: int, slide: int = 0
) -> array[float]:
    """Make the sound of a note, or of a chord.

    Args:
        voice: The instrument.
        pitches: The notes, in semitones above C0. If there are many, it
            runs through them.
        count: Number of samples.
        slide: Semitones from the note to where its slide starts.

    Returns:
        The samples.
    """
    samples = array("d")
    mask = WAVE_SIZE - 1
    position = 0

    for frame, start in enumerate(range(0, count, FRAME_SAMPLES)):
        pitch = pitches[frame % len(pitches)] + get_bend(voice, frame, slide)
        name = voice.waves[min(frame, len(voice.waves) - 1)]
        wave = make_wave(name, math.ceil(pitch))
        cycles_per_sample = get_pitch_hz(pitch) / SAMPLE_RATE_HZ
        step = int(cycles_per_sample * (WAVE_SIZE << POSITION_BITS))
        end = position + min(FRAME_SAMPLES, count - start) * step
        samples.extend(
            [
                wave[(point >> POSITION_BITS) & mask]
                for point in range(position, end, step)
            ]
        )
        position = end

    return array("d", map(mul, samples, make_envelope(voice, count)))


def get_noise(is_metal: bool) -> Iterator[float]:
    """Yield noise as the NES makes it, with a shift register.

    Metal noise repeats quickly, so that it rings.
    """
    bits = 1
    tap = 6 if is_metal else 1

    while True:
        feedback = (bits ^ (bits >> tap)) & 1
        bits = (bits >> 1) | (feedback << 14)

        yield 1.0 if bits & 1 else -1.0


@lru_cache(maxsize=64)
def make_drum(symbol: str, volume: float) -> array[float]:
    """Make the sound of a drum.

    Args:
        symbol: A letter in DRUMS.
        volume: How much louder than usual it is.

    Returns:
        The samples.
    """
    drum = DRUMS[symbol]
    count = int(drum.duration_sec * SAMPLE_RATE_HZ)
    voice = Voice((), volume, drum.decay_per_sec)
    envelope = make_envelope(voice, count)
    samples = array("d")
    phase = 0.0
    previous = 0.0

    for index, noise in zip(range(count), get_noise(drum.is_metal)):
        time_sec = index / SAMPLE_RATE_HZ
        fall = math.exp(-drum.fall_per_sec * time_sec)
        tone_hz = drum.end_hz + (drum.start_hz - drum.end_hz) * fall
        phase += tone_hz / SAMPLE_RATE_HZ
        tone = math.sin(2 * math.pi * phase)
        hiss = noise - drum.hiss * previous
        previous = noise
        sound = drum.tone * tone + drum.noise * hiss
        samples.append(sound * envelope[index])

    return samples


def add_sound(mix: list[float], sound: array[float], start: int) -> None:
    """Add a sound to a loop. Its end can wrap around to the start.

    Args:
        mix: The loop.
        sound: The sound's samples.
        start: Where it starts.
    """
    start %= len(mix)
    end = min(start + len(sound), len(mix))
    mix[start:end] = map(add, mix[start:end], sound)
    rest = sound[end - start :]

    if rest:
        add_sound(mix, rest, 0)


def get_bar_samples(tune: Tune) -> int:
    """Return how many samples a bar of a tune has."""
    bar_sec = 60 * tune.beats_per_bar / tune.beats_per_min

    return round(bar_sec * SAMPLE_RATE_HZ)


def get_sample(tune: Tune, bar: float) -> int:
    """Return where a moment, in bars, is in a tune's loop."""
    # An eighth note is two sixteenth notes. The second one swings.

    eighths_per_bar = 2 * tune.beats_per_bar
    eighths = bar * eighths_per_bar
    position = eighths % 1
    eighths += tune.swing * min(position, 1 - position)

    return round(eighths / eighths_per_bar * get_bar_samples(tune))


def add_note(
    mix: list[float],
    tune: Tune,
    event: Event,
    voice: Voice,
    pitches: tuple[int, ...],
    slide: int = 0,
) -> None:
    """Add a note or a chord to a loop.

    Args:
        mix: The loop.
        tune: The tune.
        event: When to play it, from the start of the tune.
        voice: The instrument.
        pitches: The notes, in semitones above C0.
        slide: Semitones from the note to where its slide starts.
    """
    start = get_sample(tune, event.start)
    end = get_sample(tune, event.start + event.length)

    # Rounding gives more notes the same length, so that each is only
    # made once.
    count = int((end - start) * voice.gate) // 16 * 16
    add_sound(mix, make_note(voice, pitches, count, slide), start)


def add_melody(
    mix: list[float], tune: Tune, events: Sequence[Event], voice: Voice
) -> None:
    """Add a melody to a loop.

    Args:
        mix: The loop.
        tune: The tune.
        events: The melody's notes.
        voice: The instrument.
    """
    previous = None

    for event in events:
        pitch = parse_pitch(event.token.rstrip(SLIDE))
        slide = 0

        if event.token.endswith(SLIDE) and previous is not None:
            slide = previous - pitch

        add_note(mix, tune, event, voice, (pitch,), slide)
        previous = pitch


def get_strum(token: str, chord: Chord) -> tuple[int, ...]:
    """Return the notes that a step of chords plays.

    Args:
        token: The step.
        chord: The chord at that moment.

    Returns:
        Notes, in semitones above C0.
    """
    if token == "x":
        return chord.tones

    octaves, index = divmod(int(token), len(chord.tones))

    return (chord.tones[index] + octaves * OCTAVE,)


def get_bass(token: str, chord: Chord, next_chord: Chord) -> int:
    """Return the note that a step of bass plays.

    Args:
        token: The step.
        chord: The chord at that moment.
        next_chord: The next bar's chord.

    Returns:
        The note, in semitones above C0.
    """
    if token == "1":
        return chord.low

    if token == "8":
        return chord.low + OCTAVE

    if token == "a":
        return next_chord.low - 1

    if token in PLACES:
        # Chords without a seventh have their root there instead.
        intervals = (*chord.intervals, OCTAVE)

        return chord.root + intervals[PLACES[token]]

    return parse_pitch(token)


def add_part(
    mix: list[float],
    melody: list[float],
    tune: Tune,
    part: Part,
    first_bar: int,
    next_chord: Chord,
) -> None:
    """Add a part to a loop.

    Args:
        mix: The loop.
        melody: Another loop, for the melodies.
        tune: The tune.
        part: The part.
        first_bar: The bar it starts at.
        next_chord: The chord that the next part starts with.
    """
    band = part.band
    bars = len(part.chords)
    chords = [
        [parse_chord(name) for name in names.split()] for names in part.chords
    ]
    chords.append([next_chord])

    def read(line: Sequence[str]) -> list[Event]:
        return [
            replace(event, start=first_bar + event.start)
            for event in parse_line(line, bars)
        ]

    add_melody(melody, tune, read(part.lead), band.lead)
    add_melody(melody, tune, read(part.counter), band.counter)

    def get_chord(event: Event) -> Chord:
        bar, position = divmod(event.start - first_bar + 1e-9, 1)
        names = chords[int(bar)]

        return names[int(position * len(names))]

    for event in read(part.strum):
        pitches = get_strum(event.token, get_chord(event))
        add_note(mix, tune, event, band.chords, pitches)

    for event in read(part.bass):
        following = chords[int(event.start - first_bar + 1e-9) + 1][0]
        pitch = get_bass(event.token, get_chord(event), following)
        add_note(mix, tune, event, band.bass, (pitch,))

    for line in part.drums:
        for event in read([" ".join(bar) for bar in line]):
            volume = band.drums * (LOUD if event.token.isupper() else 1.0)
            sound = make_drum(event.token.lower(), volume)
            add_sound(mix, sound, get_sample(tune, event.start))


def remove_rumble(mix: Sequence[float]) -> list[float]:
    """Remove pitches that are too low to hear from a loop."""
    keep = 1 - 2 * math.pi * LOWEST_HZ / SAMPLE_RATE_HZ
    output = 0.0
    previous = 0.0
    samples = []

    # The end comes before the start, because the loop repeats.
    for sample in mix[-SAMPLE_RATE_HZ // 4 :]:
        output = keep * (output + sample - previous)
        previous = sample

    for sample in mix:
        output = keep * (output + sample - previous)
        previous = sample
        samples.append(output)

    return samples


def soften(sample: float) -> float:
    """Squeeze a loud moment, so that it isn't louder than the limit."""
    room = PEAK - KNEE
    squeezed = KNEE + room * math.tanh((abs(sample) - KNEE) / room)

    return math.copysign(squeezed, sample)


def make_loop(tune: Tune) -> array[int]:
    """Turn a tune into 16-bit samples that repeat without a gap."""
    bars = sum(len(part.chords) for part in tune.parts)
    mix = [0.0] * (bars * get_bar_samples(tune))
    melody = mix[:]
    first_bar = 0

    for index, part in enumerate(tune.parts):
        next_part = tune.parts[(index + 1) % len(tune.parts)]
        next_chord = parse_chord(next_part.chords[0].split()[0])
        add_part(mix, melody, tune, part, first_bar, next_chord)
        first_bar += len(part.chords)

    delay = get_sample(tune, tune.echo_beats / tune.beats_per_bar)
    echo = melody[-delay:] + melody[:-delay]
    mix = [
        sample + note + tune.echo * late_note
        for sample, note, late_note in zip(mix, melody, echo)
    ]
    samples = remove_rumble(mix)
    power = sum(map(mul, samples, samples)) / len(samples)
    scale = LOUDNESS / math.sqrt(power)

    # Notes are only worth keeping while their tune is being made.
    make_note.cache_clear()

    knee = KNEE / scale

    return array(
        "h",
        [
            int(MAX_SAMPLE * scale * sample)
            if -knee < sample < knee
            else int(MAX_SAMPLE * soften(scale * sample))
            for sample in samples
        ],
    )
