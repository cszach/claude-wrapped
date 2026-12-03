"""The music for each slide.

The tunes share a theme, the wrap: five notes that circle around one
note and then leap up, like G F A G C. It opens INTRO. It comes back as
a waltz in YEAR, as jazz in CLOCK, backwards and then forwards in
MOMENTS, as a fast pattern in TOKENS, as a jig in SHIPPED, in minor and
then major in PERSONA, and in full in SUMMARY.
"""

from __future__ import annotations

from dataclasses import replace

from .synth import Band, Part, Tune, Voice

# Instruments for melodies.

BRIGHT = Voice(
    (*["thin"] * 2, *["pulse"] * 10, "square"),
    0.4,
    2.6,
    sustain=0.35,
    vibrato=0.22,
)
BRASS = Voice((*["square"] * 3, "pulse"), 0.36, 2.2, sustain=0.5, vibrato=0.18)
REED = Voice((*["square"] * 12, "pulse"), 0.34, 2.2, sustain=0.4, vibrato=0.2)
PLUCKED = Voice(("thin", "pulse", "square"), 0.42, 9.0, sustain=0.06)
FLUTE = Voice(("triangle",), 0.62, 1.4, sustain=0.6, vibrato=0.16)
CHIME = Voice(("thin", "bell"), 0.62, 3.0, sustain=0.12)
WHISTLE = Voice(("pulse", "triangle"), 0.52, 2.0, sustain=0.6, vibrato=0.25)
NASAL = Voice(("pulse", "thin"), 0.46, 3.0, sustain=0.3, vibrato=0.15)
GLOW = Voice(("bell", "bell", "organ"), 0.54, 1.8, sustain=0.45, vibrato=0.14)
OCARINA = Voice(("triangle", "round"), 0.52, 1.4, sustain=0.6, vibrato=0.18)
CHATTY = Voice(
    ("triangle", "triangle", "pulse", "pulse", "thin"),
    0.5,
    4.0,
    sustain=0.3,
    gate=0.85,
)

# Instruments for second melodies.

SOFT_REED = replace(REED, volume=0.2)
SOFT_PULSE = Voice(("pulse",), 0.26, 3.0, sustain=0.35)
HORN = replace(BRASS, volume=0.24)
TWINKLE = Voice(("thin",), 0.28, 7.0)
REPLY = Voice(("pulse", "pulse", "square", "triangle"), 0.43, 4.0, sustain=0.3)

# Instruments for chords.

SHIMMER = Voice(("pulse",), 0.21, 3.0, sustain=0.4)
STAB = Voice(("square", "pulse"), 0.36, 11.0)
PAD = Voice(("organ",), 0.25, 1.2, sustain=0.6)
TICKING = Voice(("thin",), 0.26, 9.0)
MUSIC_BOX = Voice(("bell",), 0.34, 5.0)
PICKED = Voice(("pulse", "triangle"), 0.26, 6.0)

# Instruments for bass lines.

ROUND_BASS = Voice(("round",), 0.62, 3.0, sustain=0.45, gate=0.92)
PUNCHY_BASS = Voice(("square", "pulse", "round"), 0.6, 4.0, sustain=0.35)
SOFT_BASS = Voice((*["round"] * 8, "triangle"), 0.66, 2.4, sustain=0.45)
BUZZ_BASS = Voice((*["pulse"] * 3, "round"), 0.56, 3.5, sustain=0.4, gate=0.85)

# Unwrap: proud and curious, in C major. The theme climbs step by step.
INTRO_BAND = Band(BRIGHT, SOFT_REED, SHIMMER, ROUND_BASS)
INTRO_FILL = "k.k.s.s.t.t.l.l."
INTRO_A = Part(
    INTRO_BAND,
    chords=(
        *("C", "F", "Am7", "Dm7 G7"),
        *("C", "F Fm6", "C/E G7", "C"),
    ),
    lead=(
        "G4 - F4 A4 G4 - C5 - - - B4 - G4 - - -",
        "A4 - G4 B4 A4 - D5 - - - C5 - A4 - - -",
        "C5 - B4 D5 C5 - E5 - - - D5 - C5 - A4 -",
        "F4 - A4 - C5 - D5 - E5/ - D5 - - - . .",
        "G4 - F4 A4 G4 - C5 - - - B4 - G4 - - -",
        "A4 - G4 B4 A4 - D5 - - - C5 - Ab4 - - -",
        "C5 - D5 - E5 - G5/ - - - F5 - D5 - B4 -",
        "C5 - - - - - - - . . G4 - C5 - E5 -",
    ),
    counter=(
        ". . . . . . . . . . . . C5 E5 G5 E5",
        ". . . . . . . . . . . . C5 F5 A5 F5",
        "E4 - - - - - A4 - - - G4 - E4 - - -",
        "D4 - - - - - F4 - G4 - B4 - G4 B4 D5 F5",
        ". . . . . . . . . . . . C5 E5 G5 E5",
        ". . . . . . . . . . . . D5 F5 Ab5 F5",
        "G4 - - - C5 - - - B4 - - - G4 - - -",
        "E4 - G4 - E4 - G4 - E4 - . . . . . .",
    ),
    strum=("x - . x - . x - . . x - . . x .",),
    bass=(
        "1 - . 1 - . 8 - . 1 - . 5 - a -",
        "1 - . 1 - . 8 - . 1 - . 3 - a -",
        "1 - . 1 - . 8 - . 1 - . 7 - a -",
        "1 - . 1 - . 1 - 1 - . 1 8 - 5 -",
    ),
    drums=(
        (*["k.......k.k....."] * 7, INTRO_FILL),
        (*["....s.......s..g"] * 7, "................"),
        ("C.h.h.h.h.h.h.h.", *["h.h.h.h.h.h.h.o."] * 7),
    ),
)
INTRO_B = Part(
    replace(INTRO_BAND, lead=REED),
    chords=(
        *("Fmaj7", "G", "Em7", "Am7"),
        *("Dm7", "E7", "Fmaj7", "G7"),
    ),
    lead=(
        "A4 - C5 - E5 - - D5",
        "D5 - - B4 G4 - - .",
        "G4 - B4 - D5 - - C5",
        "C5 - - A4 E4 - - .",
        "F5 - - E5 D5 - A4 -",
        "E5 - - D5 B4 - G#4 -",
        "A4 - C5 - F5 - A5/ -",
        "G5 - - - F5 - D5 B4",
    ),
    counter=(
        "F4 - - - - - - -",
        ". . . . . . . . . . B4 D5 G5 D5 B4 .",
        "E4 - - - - - - -",
        ". . . . . . . . . . C5 E5 A5 E5 C5 .",
        "A4 - - - F4 - - -",
        "G#4 - - - D4 - - -",
        "F4 - A4 - C5 - F5 -",
        "D5 - - - B4 - G4 -",
    ),
    strum=("x - - - - - . . x - - - - - . .",),
    bass=(
        "1 - - 1 - - 5 - 8 - - 5 1 - a -",
        "1 - - 1 - - 5 - 8 - - 5 3 - a -",
    ),
    drums=(
        (*["k.........k....."] * 7, INTRO_FILL),
        (*["........s......."] * 7, "................"),
        ("C...h...h...h.h.", *["h...h...h...h.h."] * 7),
    ),
)
INTRO = Tune(122, (INTRO_A, INTRO_B))

# Question and Answer: cheeky funk, in E minor. One voice asks, and a
# lower one replies.
PROMPTS_BAND = Band(
    replace(PLUCKED, volume=0.52, vibrato=0.15),
    replace(HORN, volume=0.3, decay_per_sec=5.0),
    STAB,
    PUNCHY_BASS,
)
PROMPTS_A = Part(
    PROMPTS_BAND,
    chords=("Em7", "A7", "Em7", "A7", "Cmaj7", "D", "Em7", "B7"),
    lead=(
        "E5 . . E5 . G5 . A5 - G5 . E5 . D5 . .",
        ". . . . . . . . . . . . . . B4 D5",
        "E5 . . E5 . G5 . A5 - B5 . A5 . G5 . .",
        ". . . . . . . . . . . . . . E5 F#5",
        "G5 . . G5 . E5 . C5 . . D5 . E5 . G5 .",
        "F#5 . . F#5 . D5 . A4 . . B4 . D5 . F#5 .",
        "G5 - - - E5 . D5 . B4 . . D5 . E5 . .",
        "D#5 . . F#5 . . A5 . B5/ - - - - . . .",
    ),
    counter=(
        ".",
        "A4 . . A4 . C#5 . E5 - C#5 . A4 . . . .",
        ".",
        "G4 . . G4 . A4 . C#5 - B4 . A4 F#4 . . .",
        "E4 - - - G4 - - - E4 - - - . . . .",
        "D4 - - - F#4 - - - A4 - - - . . . .",
        ". . . . . . . . . . B3 . D4 . E4 .",
        ". . . . . . . . D#4 - - - F#4 - A4 -",
    ),
    strum=(". . . . x . . . . . x . x . . .",),
    bass=(
        "1 . . 1 . . 8 . . 1 . . 7 . 8 .",
        "1 . . 1 . . 8 . . 1 . 5 . 7 . a",
    ),
    drums=(
        (
            *["k..k......k..k.."] * 3,
            "k..k......k..k.k",
            *["k..k......k..k.."] * 3,
            "k..k....k...k.k.",
        ),
        (*["....s..g.g..s..."] * 7, "....s..g.gs.s.ss"),
        (*["h.hhh.h.h.hhh.o."] * 7, "h.hhh.h.h......."),
    ),
)
PROMPTS_B = Part(
    replace(PROMPTS_BAND, lead=BRASS, counter=SOFT_PULSE),
    chords=("Am7", "D7", "Gmaj7", "Cmaj7", "F#m7b5", "B7", "Em7", "B7"),
    lead=(
        "C5 - - - E5 - - C5 - - B4 - A4 - - .",
        "C5 - - - F#5 - - D5 - - C5 - A4 - - .",
        "B4 - - - D5 - - B4 - - A4 - G4 - - .",
        "B4 - - - E5 - - C5 - - . . G4 - A4 .",
        "C5 - - - E5 - - A5/ - - - - G5 - E5 .",
        "F#5 - - - D#5 - - B4 - - - - A4 - B4 .",
        "E5 . . G5 . . B5/ - - . A5 . G5 . E5 .",
        "D#5 . . B4 . . A4 . F#4 . . . . . . .",
    ),
    counter=(
        ". . . . . . . . . . . . E4 . C4 .",
        ". . . . . . . . . . . . F#4 . D4 .",
        ". . . . . . . . . . . . D4 . B3 .",
        ". . . . . . . . E4 G4 B4 E5 . . . .",
        ".",
        ". . . . . . . . D#4 F#4 A4 D#5 . . . .",
        ".",
        ". . . . . . . . . . B3 . D#4 . F#4 .",
    ),
    strum=("x - . . x . . x . . x . x . . .",),
    bass=("1 - . 1 . . 5 . 8 . . 5 . 7 . a",),
    drums=(
        (*["k.....k...k....."] * 7, "k.k.k.k.k......."),
        (*["....s..g....s..g"] * 7, "....s..g..ttllss"),
        ("C.h.h.h.h.h.h.h.", *["h.h.h.h.h.h.h.o."] * 7),
    ),
)
PROMPTS = Tune(106, (PROMPTS_A, PROMPTS_B), swing=0.3, echo=0.22)

# Twelve Pages: a music box waltz, in G major.
YEAR_BAND = Band(CHIME, SOFT_REED, MUSIC_BOX, SOFT_BASS, drums=1.3)
YEAR_A = Part(
    YEAR_BAND,
    chords=(
        *("G", "D/F#", "Em7", "C", "G", "Am7", "D7", "D7"),
        *("G", "D/F#", "Em7", "C", "G/B", "Cmaj7", "D7", "G"),
    ),
    lead=(
        "B4 - D5 - G5 -",
        "F#5 - - - A4 -",
        "G4 - B4 - E5 -",
        "D5 - - C5 - -",
        "B4 - D5 - G5 -",
        "A5 - - - E5 -",
        "F#5 - E5 - D5 -",
        "C5 - - - . A4",
        "B4 - D5 - G5 -",
        "F#5 - - - A4 -",
        "G4 - B4 - E5 -",
        "D5 - - C5 - -",
        "B4 - D5 - G5 -",
        "B5 - - - A5 G5",
        "F#5 - A5 - D5 -",
        "G5 - - - . .",
    ),
    counter=(
        *(".", ". . . . D4 F#4", ".", ". . E4 - G4 -"),
        *(".", "C5 - A4 - G4 -", "A4 - - - F#4 -", "A4 - F#4 - D4 -"),
        *("D4 - - - - -", "D4 - - - F#4 -", "E4 - - - - -", "G4 - E4 - C4 -"),
        *("D4 - - - - -", "E4 - - - G4 -", "C5 - - - A4 -", "B4 - D5 - B4 -"),
    ),
    strum=(". . x - x -",),
    bass=(
        *("1 - - - - .", "1 - - - - .", "1 - - - - .", "1 - - - 5 -"),
        *("1 - - - - .", "1 - - - 5 -", "1 - - - - .", "1 - 5 - 3 -"),
    ),
    drums=(("k.....", "k....."), ("..h.h.", "..h.hh")),
)
YEAR_B = Part(
    replace(YEAR_BAND, lead=replace(FLUTE, volume=0.52)),
    chords=(
        *("C", "C", "Bm7", "Em", "Am7", "Am7", "D7", "D7"),
        *("C", "C", "Bm7", "Em", "Am7", "D7", "G", "D7"),
    ),
    lead=(
        "G4 - F#4 A4 G4 -",
        "C5 - - - E5 -",
        "D5 - C5 E5 D5 -",
        "G5 - - - E5 -",
        "E5 - D5 F#5 E5 -",
        "A5 - - - G5 -",
        "F#5 - E5 - D5 -",
        "A4 - - - - .",
        "G4 - F#4 A4 G4 -",
        "C5 - - - E5 -",
        "D5 - C5 E5 D5 -",
        "G5 - - - B5 -",
        "A5 - G5 - E5 -",
        "F#5 - - - A5 -",
        "G5 - - D5 - B4",
        "C5 - - - A4 -",
    ),
    counter=(
        *("E4 - - - - -", "E4 - - G4 - -", "F#4 - - - - -"),
        *("E4 - - B4 - -", "C5 - - - - -", "E5 - - C5 - -"),
        *("A4 - - - - -", "F#4 - - D4 - -", "E4 - - - - -"),
        *("E4 - - G4 - -", "F#4 - - - - -", "E4 - - G4 - -"),
        *("C5 - - A4 - -", "A4 - - - - -", "G4 - - - - -"),
        "F#4 - - - - -",
    ),
    strum=("0 1 2 3 2 1",),
    bass=("1 - - - 5 -", "1 - - - - ."),
    drums=(("k.....", "......"), ("..h.h.", "..h..h")),
)
YEAR = Tune(158, (YEAR_A, YEAR_B), beats_per_bar=3, echo=0.28, echo_beats=1.5)

# Don't Break It: a sprint, in A major. Every phrase starts higher.
STREAK_BAND = Band(
    replace(BRIGHT, volume=0.38), SOFT_PULSE, SHIMMER, BUZZ_BASS
)
STREAK_LEAD = (
    "F#4 F#4 F#4 - A4 - D5 -",
    "E5 - - D5 B4 - G#4 -",
    "G#4 G#4 G#4 - C#5 - E5 -",
    "F#5 - - E5 C#5 - A4 -",
    "A4 A4 A4 - D5 - F#5 -",
    "G#5 - - F#5 E5 - B4 -",
)
STREAK_DRUMS = (
    (*["k.k.....k.k....."] * 7, "k.k.k.k.k.k.k.k."),
    (*["....s.......s..."] * 7, "....s...s.s.ssss"),
    ("C.h.h.h.h.h.h.h.", *["h.h.h.h.h.h.h.h."] * 7),
)
STREAK_A = Part(
    STREAK_BAND,
    chords=("D", "E", "C#m7", "F#m", "D", "E", "A", "E7"),
    lead=(*STREAK_LEAD, "A5/ - - E5 - - C#5 -", "B4 - - - . E4 F#4 G#4"),
    strum=("0 1 2 1 0 1 2 1 0 1 2 1 0 1 2 1",),
    bass=(*["1 1 1 1 1 1 1 1"] * 6, "1 1 1 1 5 5 3 3", "1 1 1 1 5 5 a a"),
    drums=STREAK_DRUMS,
)
STREAK_A2 = replace(
    STREAK_A,
    chords=("D", "E", "C#m7", "F#m", "D", "E", "E7", "A"),
    lead=(*STREAK_LEAD, "G#5 - A5 - B5 - G#5 -", "A5/ - - - - - . ."),
    counter=(
        "A3 - - - D4 - F#4 -",
        "G#4 - - - E4 - B3 -",
        "C#4 - - - E4 - G#4 -",
        "A4 - - - F#4 - C#4 -",
        "D4 - - - F#4 - A4 -",
        "B4 - - - G#4 - E4 -",
        "D4 - - - E4 - D5 -",
        "C#5 - E5 - C#5 - A4 -",
    ),
    bass=(*["1 1 1 1 1 1 8 1"] * 6, "1 1 1 1 5 5 7 7", "1 1 3 3 5 5 a a"),
)
STREAK_B = Part(
    replace(STREAK_BAND, lead=BRASS, counter=TWINKLE, chords=PAD),
    chords=("F#m", "D", "A/C#", "E", "Bm7", "D", "E", "E7"),
    lead=(
        "C#5 - - - F#5 - - -",
        "A5 - - F#5 D5 - - -",
        "E5 - - - C#5 - E5 -",
        "B4 - - - - - . .",
        "D5 - - - F#5 - - -",
        "A5 - - F#5 A5 - - -",
        "B5/ - - - G#5 - - -",
        "E4 G#4 B4 D5 E5 G#5 B5 .",
    ),
    counter=(
        *[".", "."],
        "A4 E4 A4 E4 A4 E4 A4 E4",
        "G#4 E4 G#4 E4 G#4 E4 G#4 E4",
        *[".", "."],
        "E5 B4 E5 B4 E5 B4 E5 B4",
        ".",
    ),
    strum=("x - - - - - - -",),
    bass=(*["1 - - 1 - - 5 -"] * 7, "1 1 1 1 5 5 a a"),
    drums=(
        (*["k.......k......."] * 6, "k...k...k...k...", "k.k.k.k.k.k.k.k."),
        (*["........s......."] * 6, "....s.......s...", "s.s.s.s.ssssssss"),
        ("C...h...h...h...", *["h...h...h...h..."] * 7),
    ),
)
STREAK = Tune(164, (STREAK_A, STREAK_A2, STREAK_B), echo_beats=0.5)

# Night Shift: late-night jazz, in D flat major, over a ticking clock.
CLOCK_BAND = Band(
    replace(FLUTE, volume=0.54),
    replace(SOFT_REED, volume=0.22),
    replace(STAB, waves=("organ",), volume=0.4, decay_per_sec=6.0),
    SOFT_BASS,
)
CLOCK_DRUMS = (
    ("k.....k.....", "k.....k....k"),
    ("...i.....i..", "...i.....i.."),
    ("j.....j.....", "j.....j....."),
    ("h..h.hh..h.h",),
    ("...g.....g..", "...g.....g.g"),
)
CLOCK_A = Part(
    CLOCK_BAND,
    chords=("Ebm7", "Ab7", "Fm7", "Bb7", "Ebm7", "Ab7", "Dbmaj7", "Bb7"),
    lead=(
        "Db5 - - - - Bb4 Db5 - Bb4 Gb4 - .",
        "Eb4 - - Gb4 - Ab4 C5 - - - - .",
        "Eb5 - - - - C5 Eb5 - C5 Ab4 - .",
        "F4 - - Ab4 - Bb4 D5 - - - - .",
        "F5 - Eb5 Db5 - - - - Bb4 Gb4 - .",
        "Ab4 - - C5 - Eb5 Gb5/ - - - - -",
        "F5 - - - - Db5 Ab4 - - - - .",
        ". . . D4 - F4 Ab4 - - Cb5 - -",
    ),
    counter=(
        *(".", ". . . . . . . . . Eb4 - C4"),
        *(".", ". . . . . . . . . F4 - D4"),
        *(".", "."),
        ". . . . . . . . . C4 - F4",
        ".",
    ),
    strum=("x - . . . x - . . . . .", ". . x - . . . . x - . ."),
    bass=(
        *("1 - . 3 - . 5 - . a - .", "8 - . 7 - . 5 - . 3 - ."),
        *("1 - . 3 - . 5 - . a - .", "1 - . 5 - . 7 - . a - ."),
        *("1 - . 3 - . 5 - . a - .", "8 - . 7 - . 5 - . 3 - ."),
        *("1 - . 3 - . 5 - . 7 - .", "1 - . 5 - . 3 - . a - ."),
    ),
    drums=CLOCK_DRUMS,
)
CLOCK_B = Part(
    replace(CLOCK_BAND, lead=WHISTLE),
    chords=("Gbmaj7", "Gbm6", "Dbmaj7/F", "Bb7", "Eb7", "Eb7", "Ebm7", "Ab7"),
    lead=(
        "Db5 - - - - Bb4 F4 - - Gb4 - .",
        "Db5 - - - - A4 Eb4 - - Gb4 - .",
        "Ab4 - - Gb4 - Bb4 Ab4 - - Db5 - -",
        "C5 - Bb4 - - - Ab4 - - - - .",
        "G4 - - - - Bb4 Db5 - - C5 - Bb4",
        "G4 - - - - - . . . . . Bb4",
        "Db5 - Bb4 Gb4 - - Bb4 - Gb4 Eb4 - .",
        "C4 - - Eb4 - Gb4 Bb4 - Ab4 - - .",
    ),
    counter=(
        *("Db4 - - - - - Bb3 - - - - .", "Db4 - - - - - A3 - - - - ."),
        *("F4 - - - - - C4 - - F4 - -", "D4 - - - - - - - - - - ."),
        *(". . . . . . F4 - - - - .", ". . . . . . Eb4 - - Db4 - ."),
        *("Bb3 - - - - - Db4 - - - - .", "."),
    ),
    strum=(". . . . . x - . . x - .",),
    bass=(
        *("1 - . 3 - . 5 - . 7 - .", "1 - . 3 - . 5 - . a - ."),
        *("1 - . 3 - . 5 - . a - .", "1 - . 3 - . 5 - . 7 - ."),
        *("1 - . 3 - . 5 - . 7 - .", "8 - . 7 - . 5 - . a - ."),
        *("1 - . 3 - . 5 - . a - .", "1 - . 3 - . 5 - . a - ."),
    ),
    drums=CLOCK_DRUMS,
)
CLOCK = Tune(96, (CLOCK_A, CLOCK_B), echo=0.34, echo_beats=2 / 3)

# Looking Back: a photo album, in A flat major. It opens with the theme
# played backwards. Then the bass steps down, and the theme returns the
# right way around.
MOMENTS_BAND = Band(
    GLOW,
    replace(CHIME, volume=0.3),
    PICKED,
    replace(ROUND_BASS, volume=0.56, decay_per_sec=1.8),
    drums=0.95,
)
MOMENTS_STRUM = "0 2 1 3 2 1 3 2 0 2 1 3 2 1 3 2"
MOMENTS_A = Part(
    MOMENTS_BAND,
    chords=(
        *("Ab Db", "Eb7/G Ab", "Fm7 Bbm7", "Db Eb7"),
        *("Fm7 Dbmaj7", "Cm7 Db", "Bbm7 Eb7", "Ab"),
    ),
    lead=(
        "Ab5 - - Eb5 - - F5 - Db5 - Eb5 - - - - -",
        "Db5 - - Bb4 - - C5 - - - - - - . . .",
        "F5 - - C5 - - Db5 - Bb4 - C5 - - - - -",
        "Ab4 - - F4 - - G4 - - - - - - . . .",
        "Ab5 - - Eb5 - - F5 - Db5 - Eb5 - - - - -",
        "C5 - - Eb5 - - F5 - - - - - Db5 - F5 -",
        "Ab5 - - G5 - - F5 - Eb5 - - - Db5 - - -",
        "C5 - - Bb4 - - Ab4 - - - - - - . . .",
    ),
    counter=(
        ".",
        ". . . . . . . . . . Eb5 - Ab5 - Eb5 -",
        ".",
        ". . . . . . . . . . Bb4 - Eb5 - Bb4 -",
        ".",
        "G4 - - - - - - - Ab4 - - - - - - -",
        "F4 - - - - - - - G4 - - - - - - -",
        ". . . . . . . . . . Eb5 - Ab5 - Eb5 -",
    ),
    strum=(MOMENTS_STRUM,),
    bass=(
        *("Ab2 - - Eb2 Db2 - - F2", "G2 - - Bb2 Ab2 - - G2"),
        *("F2 - - C2 Bb1 - - C2", "Db2 - - F2 Eb2 - - G2"),
        *("F2 - - C2 Db2 - - Db2", "C2 - - G2 Db2 - - C2"),
        *("Bb1 - - F2 Eb2 - - G2", "Ab2 - - Eb2 Ab2 - G2 -"),
    ),
    drums=(
        ("k.....k.k.......",),
        ("....g.......g..g",),
        ("h.h.h.h.h.h.h.h.",),
    ),
)
MOMENTS_B = Part(
    replace(MOMENTS_BAND, lead=OCARINA),
    chords=(
        *("Fm7", "Ab/Eb", "Dbmaj7", "Ab/C"),
        *("Bbm7", "Cm7", "Dbmaj7", "Eb7"),
    ),
    lead=(
        "Eb5 - - Db5 F5 - Eb5 -",
        "Ab5 - - - - - Eb5 .",
        "Db5 - - C5 Eb5 - Db5 -",
        "F5 - - Eb5 C5 - - .",
        "Db5 - - Bb4 Db5 - F5 -",
        "Eb5 - - C5 Eb5 - G5 -",
        "C6/ - - - Ab5 - F5 -",
        "G5 - - F5 Eb5 - - .",
    ),
    counter=(
        ".",
        ". . C5 - Eb5 - . .",
        ".",
        ". . . . . . . . . . Ab4 - C5 - Eb5 -",
        "F4 - - - Ab4 - - -",
        "G4 - - - Bb4 - - -",
        "Ab4 - - - C5 - Ab4 -",
        ". . . . . . . . . . G4 - Bb4 - Db5 -",
    ),
    strum=(*["0 2 1 3 2 1 3 2"] * 4, *[MOMENTS_STRUM] * 4),
    bass=(
        *("1 - - 1 5 - 1 -", "1 - - 1 Ab2 - 1 -", "1 - - 1 5 - 1 -"),
        *("1 - - 1 Eb2 - 1 -", "1 - - 1 5 - 1 -", "1 - - 1 5 - 1 -"),
        *("1 - - 1 5 - 1 -", "1 - - 1 Bb2 - G2 -"),
    ),
    drums=(
        ("k.......k.k.....",),
        (*["....g.......g..."] * 7, "....g.......g.gg"),
        ("c...h...h...h...", *["h...h...h...h.h."] * 3)
        + (*["h.h.h.h.h.h.h.h."] * 3, "h.h.h.h.h.h.h.o."),
    ),
)
MOMENTS = Tune(84, (MOMENTS_A, MOMENTS_B))

# Side Quests: sunny ska, in F major with a flat seventh. Two horns play
# together.
PROJECTS_BAND = Band(
    BRASS, replace(HORN, volume=0.27), STAB, replace(ROUND_BASS, gate=0.8)
)
PROJECTS_DRUMS = (
    (*["....k.......k..."] * 7, "....k.......k.k."),
    (*["....s.......s..."] * 3, "....s.......s.gg") * 2,
    ("C.h.h.hhh.h.h.hh", *["h.h.h.hhh.h.h.hh"] * 7),
)
PROJECTS_A = Part(
    PROJECTS_BAND,
    chords=("F", "Eb", "Bb", "F", "F", "Eb", "Gm7", "C7"),
    lead=(
        "C5 . A4 C5 . F5 . C5",
        "Bb4 - G4 - . . G4 Bb4",
        "D5 . Bb4 D5 . F5 . D5",
        "C5 - A4 - . . . .",
        "C5 . A4 C5 . F5 . A5",
        "G5 - Eb5 Bb4 . . Bb4 Eb5",
        "F5 . D5 F5 . G5 . F5",
        "E5 - F5 - G5/ - . .",
    ),
    counter=(
        "A4 . F4 A4 . C5 . A4",
        "G4 - Eb4 - . . Eb4 G4",
        "Bb4 . F4 Bb4 . D5 . Bb4",
        "A4 - F4 - . . . .",
        "A4 . F4 A4 . C5 . F5",
        "Eb5 - Bb4 G4 . . G4 Bb4",
        "D5 . Bb4 D5 . Bb4 . D5",
        "C5 - D5 - E5 - . .",
    ),
    strum=(". . x . . . x . . . x . . . x .",),
    bass=(
        *("1 - 3 - 5 - 3 -", "1 - 3 - 5 - a -", "1 - 3 - 5 - 3 -"),
        *("1 - 3 - 5 - 8 -", "1 - 3 - 5 - 3 -", "1 - 3 - 5 - a -"),
        *("1 - 3 - 5 - 7 -", "1 - 1 1 3 - 5 -"),
    ),
    drums=PROJECTS_DRUMS,
)
PROJECTS_B = Part(
    replace(PROJECTS_BAND, lead=REED, counter=SOFT_PULSE),
    chords=("Dm", "Am", "Bb", "F", "Dm", "Am", "Bb", "C7"),
    lead=(
        "F5 - - - E5 - D5 -",
        "C5 - - - - . A4 C5",
        "D5 - - - C5 - Bb4 -",
        "A4 - - - . . A4 C5",
        "F5 - - - A5/ - F5 -",
        "E5 - - - C5 - E5 -",
        "F5 - - D5 - - F5 -",
        "G5 - - E5 - - C5 -",
    ),
    counter=(
        ". . . . A4 - F4 -",
        "E4 - A4 - E4 - . .",
        ". . . . F4 - D4 -",
        "C4 - F4 - C4 - . .",
        ". . . . F4 - A4 -",
        "C5 - - - A4 - - -",
        "D5 - - Bb4 - - D5 -",
        "E5 - - C5 - - Bb4 -",
    ),
    strum=(". . x . . . x . . . x . . . x x",),
    bass=("1 - - 1 . 5 8 5", "1 - - 1 . 5 3 a"),
    drums=(
        (*["........k......."] * 7, "....k.....k.k.k."),
        (*["........s......."] * 7, "....s..s..ssttll"),
        ("C...h...h...h.h.", *["h...h...h...h.h."] * 7),
    ),
)
PROJECTS = Tune(
    138, (PROJECTS_A, PROJECTS_B), swing=0.2, echo=0.2, echo_beats=1.5
)

# Catwalk: a strutting disco, in F minor. Each phrase leans on a note a
# semitone too low.
MODELS_BAND = Band(
    replace(NASAL, volume=0.5),
    SOFT_PULSE,
    replace(STAB, volume=0.3),
    PUNCHY_BASS,
)
MODELS_A = Part(
    MODELS_BAND,
    chords=("Fm", "Fm7", "Db", "C7", "Fm", "Fm7", "Db", "C7"),
    lead=(
        "F4 . . Ab4 . . C5 . B4 - C5 . . . Ab4 .",
        "F5 . . Eb5 . . C5 . . . B4 - C5 . . .",
        "F4 . . Ab4 . . Db5 . C5 - Db5 . . . F5 .",
        "E5/ - - - . . Bb4 . G4 - - - . . . .",
        "F4 . . Ab4 . . C5 . B4 - C5 . . . Ab4 .",
        "F5 . . Eb5 . . C5 . . . E5 - F5 . . .",
        "Ab5/ - - F5 . . Db5 . E5 - F5 . . . Db5 .",
        "C5 - - - E5 - - - G5/ - - - . . . .",
    ),
    counter=(
        ".",
        ". . . . . . . . . . . . . . Eb4 E4",
        ".",
        ". . . . . . . . . . E4 . G4 . Bb4 .",
        ".",
        ". . . . . . . . . . . . . . Eb4 E4",
        "F4 - - - Ab4 - - - Db4 - - - F4 - - -",
        "E4 - - - G4 - - - Bb4 - - - G4 - E4 -",
    ),
    strum=(". . x . . . x . . . x . . . x .",),
    bass=(
        "1 . 8 . 1 . 8 . 1 . 8 . 1 . 8 .",
        "1 . 8 . 1 . 8 . 1 . 8 . 5 . a .",
    ),
    drums=(
        (*["k...k...k...k..."] * 7, "k...k...k...k.k."),
        (*["....s.......s..."] * 7, "....s.......s.ss"),
        ("C.o.h.o.h.o.h.o.", *["h.o.h.o.h.o.h.o."] * 7),
    ),
)
MODELS_B = Part(
    replace(MODELS_BAND, lead=BRASS, counter=TWINKLE, chords=PAD),
    chords=("Bbm7", "Eb7", "Abmaj7", "Dbmaj7", "Gm7b5", "C7", "Fm", "C7"),
    lead=(
        "Db5 - C5 Db5 F5 - - -",
        "Db5 - C5 Db5 G5 - - -",
        "C5 - B4 C5 Eb5 - - -",
        "C5 - B4 C5 F5 - - -",
        "Bb4 - A4 Bb4 F5 - - Db5",
        "Bb4 - A4 Bb4 E5 - G5 -",
        "Ab5/ - - G5 F5 - C5 -",
        "Bb4 - - - G4 - E4 -",
    ),
    counter=(
        ". . . . . . . . . . Ab4 Db5 Ab4 F4 Ab4 .",
        ". . . . . . . . . . Bb4 Db5 Bb4 G4 Bb4 .",
        ". . . . . . . . . . G4 C5 G4 Eb4 G4 .",
        ". . . . . . . . . . Ab4 C5 Ab4 F4 Ab4 .",
        *(".", ".", "."),
        "C5 E5 G5 E5 Bb4 E5 G5 E5 C5 E5 G5 E5 C5 Bb4 G4 E4",
    ),
    strum=("x - - - - - - -",),
    bass=(
        "1 . . 1 . . 8 . 1 . . 8 . . 5 .",
        "1 . . 1 . . 8 . 1 . . 8 . . a .",
    ),
    drums=(
        (*["k...k...k...k..."] * 7, "k...k.......k.k."),
        (*["....s.......s..."] * 7, "....s...s.s.ssss"),
        ("C.o...o...o...o.", *["..o...o...o...o."] * 7),
    ),
)
MODELS = Tune(124, (MODELS_A, MODELS_B), echo=0.24)

# Odometer: a rush of fast notes, in B minor. The bass keeps rolling
# down, like a counter.
TOKENS_BAND = Band(
    replace(BRIGHT, volume=0.4),
    SOFT_PULSE,
    replace(TICKING, volume=0.3),
    BUZZ_BASS,
)
TOKENS_STRUM = ("0 1 2 3 4 3 2 1 0 1 2 3 4 3 2 1",)
TOKENS_BASS = (". . 1 - . . 1 - . . 1 - . . 1 -",)
TOKENS_A = Part(
    TOKENS_BAND,
    chords=("Bm", "D/A", "G", "F#m", "Em", "Bm/D", "G", "A"),
    lead=(
        "B4 D5 F#5 - - - E5 D5",
        "A4 D5 F#5 - - - E5 D5",
        "B4 D5 G5 - - - F#5 E5",
        "C#5 F#5 A5 - - - F#5 C#5",
        "B4 E5 G5 - - - F#5 E5",
        "D5 - F#5 - B4 - D5 F#5",
        "G5 - - F#5 G5 - B5/ -",
        "A5 - - - E5 - C#5 .",
    ),
    counter=(
        "F#4 - - - - - - -",
        "F#4 - - - - - - -",
        "G4 - - - B4 - - -",
        "A4 - - - F#4 - - -",
        "G4 - - - B4 - - -",
        "F#4 - - - D4 - - -",
        "B4 - - - D5 - - -",
        "C#5 - - - A4 - - -",
    ),
    strum=TOKENS_STRUM,
    bass=TOKENS_BASS,
    drums=(
        (*["k...k...k...k..."] * 7, "k...k...k.k.k.k."),
        (*["....s.......s..."] * 7, "....s...s...ssss"),
        ("C.o.h.o.h.o.h.o.", *["h.o.h.o.h.o.h.o."] * 7),
    ),
)
TOKENS_B = Part(
    replace(TOKENS_BAND, lead=replace(PLUCKED, sustain=0.2)),
    chords=("Bm", "G", "D", "A", "Bm", "G", "Em", "F#7"),
    lead=(
        "F#5 . E5 G5 F#5 . B4 . F#5 . E5 G5 F#5 . D5 .",
        "G5 . F#5 A5 G5 . B4 . G5 . F#5 A5 G5 . D5 .",
        "F#5 . E5 G5 F#5 . A4 . F#5 . E5 G5 F#5 . D5 .",
        "E5 . D5 F#5 E5 . A4 . E5 - - - C#5 - - .",
        "F#5 . E5 G5 F#5 . B5 . F#5 . E5 G5 F#5 . D5 .",
        "G5 . F#5 A5 G5 . B5 . G5 . F#5 A5 G5 . D5 .",
        "G5 . F#5 A5 G5 . B5 . A5 . G5 . E5 . B4 .",
        "F#5 - - - A#5 - - - C#6/ - - - A#5 - F#5 .",
    ),
    counter=(
        *("D4 - - - F#4 - - -", "B3 - - - D4 - - -"),
        *("A3 - - - D4 - - -", "C#4 - - - E4 - - -"),
        *("D4 - - - F#4 - - -", "B3 - - - D4 - - -"),
        *("E4 - - - G4 - - -", "F#4 - - - E4 - C#4 -"),
    ),
    strum=(
        *[". . x - . . . . . . x - . . . ."] * 4,
        *["0 1 2 3 4 3 2 1 0 1 2 3 4 3 2 1"] * 4,
    ),
    bass=("1 - . 1 - . 1 - . 1 - . 1 - 8 -",),
    drums=(
        ("k...............", *["k.......k......."] * 3)
        + (*["k...k...k...k..."] * 3, "k.k.k.k.k.k.k.k."),
        (*["................"] * 3, "........s...s.ss")
        + (*["....s.......s..."] * 3, "s...s...s.s.ssss"),
        ("C.h.h.h.h.h.h.h.", *["h.h.h.h.h.h.h.h."] * 3)
        + ("C.o.h.o.h.o.h.o.", *["h.o.h.o.h.o.h.o."] * 3),
    ),
)
TOKENS = Tune(140, (TOKENS_A, TOKENS_B), echo=0.26)

# Cogs: a little machine, in D major with a sharp fourth. The melody
# jumps between two voices, and metal clanks.
TOOLS_BAND = Band(
    replace(PLUCKED, volume=0.54),
    replace(PLUCKED, waves=("thin",), volume=0.5),
    replace(STAB, volume=0.3),
    replace(PUNCHY_BASS, gate=0.6),
)
TOOLS_A = Part(
    TOOLS_BAND,
    chords=("D", "E/D", "D", "A7", "Bm", "E7", "Em7", "A7"),
    lead=(
        "D5 . F#5 . A5 . F#5 .",
        "E5 . G#5 . B5 - - .",
        "D5 . F#5 . A5 . F#5 .",
        "G5 . E5 . C#5 - - .",
        "D5 . F#5 . B5 . F#5 .",
        "G#5 . E5 . D5 . B4 .",
        "G5 - F#5 E5 D5 - B4 -",
        "C#5 - E5 - A4 - . .",
    ),
    counter=(
        ". A4 . D5 . F#5 . D5",
        ". B4 . E5 . . G#5 E5",
        ". A4 . D5 . F#5 . D5",
        ". C#5 . G4 . . E4 G4",
        ". B4 . D5 . F#5 . D5",
        ". B4 . G#4 . E4 . G#4",
        "B4 - A4 G4 G4 - D4 -",
        "G4 - C#5 - G4 - A4 C#5",
    ),
    strum=(". . . . x . . . . . . . x . x .",),
    bass=(
        "1 - . . 5 . . . 1 - . . 5 . 8 .",
        "1 - . . 1 . . . 1 - . . 1 . a .",
    ),
    drums=(
        ("k.......k.......",),
        ("....m.......m..m", "....m..m....m...") * 4,
        ("i.j.i.j.i.j.i.j.",),
        (*["..h...h...h...h."] * 7, "..h...h.....ssss"),
    ),
)
TOOLS_B = Part(
    replace(TOOLS_BAND, lead=replace(REED, gate=0.6, volume=0.36)),
    chords=("G", "D/F#", "Em7", "A7", "G", "F#7", "Bm", "A7"),
    lead=(
        "G5 G5 . G5 . B5 . G5",
        "F#5 F#5 . D5 . A4 . .",
        "E5 E5 . E5 . G5 . E5",
        "C#5 E5 . G5 . E5 . .",
        "G5 G5 . G5 . B5 . G5",
        "F#5 F#5 . A#5 . C#6/ . .",
        "B5 B5 . F#5 . D5 . F#5",
        "E5 - G5 - C#5 - - .",
    ),
    counter=(
        ". . D5 . B4 . D5 .",
        ". . A4 . F#4 . D4 F#4",
        ". . B4 . G4 . B4 .",
        ". . C#5 . A4 . C#5 E5",
        ". . D5 . B4 . D5 .",
        ". . C#5 . A#4 . F#4 A#4",
        ". . D5 . B4 . F#4 .",
        "C#5 - E5 - A4 . G4 E4",
    ),
    strum=("x . . . x . . . x . . . x . . .",),
    bass=("1 . 8 . 5 . 8 . 1 . 8 . 5 . a .",),
    drums=(
        ("k.......k.k.....",),
        ("....m.......m...", "....m.......m.mm") * 4,
        ("i.j.i.j.i.j.i.j.",),
        ("hh.hhh.hhh.hhh.h",),
    ),
)
TOOLS = Tune(116, (TOOLS_A, TOOLS_B), echo=0.16)

# Land Ho: a sea jig, in G minor with a bright sixth. Then land comes
# into sight, in B flat major.
SHIPPED_BAND = Band(
    WHISTLE, replace(HORN, volume=0.26), STAB, replace(ROUND_BASS, gate=0.8)
)
SHIPPED_LEAD = (
    "G4 - Bb4 D5 - E5",
    "D5 - Bb4 G4 - .",
    "A4 - C5 F5 - G5",
    "F5 - C5 A4 - .",
    "Bb4 - D5 G5 - A5",
    "G5 - E5 C5 - E5",
)
SHIPPED_A = Part(
    SHIPPED_BAND,
    chords=(
        *("Gm", "Gm", "F", "F", "Gm", "C", "Dm", "Gm"),
        *("Gm", "Gm", "F", "F", "Gm", "C", "D7", "Gm"),
    ),
    lead=(
        *(*SHIPPED_LEAD, "F5 - D5 A4 - C5", "Bb4 - A4 G4 - ."),
        *(*SHIPPED_LEAD, "F#5 - D5 A4 - C5", "Bb4 - G4 G4 - ."),
    ),
    counter=(
        *(".", ". . . . D4 F4", ".", ". . . . F4 G4"),
        *(".", "E4 - G4 E4 - G4", "D4 - - F4 - E4", "D4 - - . . ."),
        *("D4 - - G4 - -", "G4 - - D4 - -", "F4 - - A4 - -"),
        *("A4 - - F4 - -", "G4 - - Bb4 - -", "E4 - G4 E4 - G4"),
        *("A4 - F#4 D4 - F#4", "G4 - D4 D4 - ."),
    ),
    strum=(". . x . . x",),
    bass=("1 - . 5 - .", "1 - . 5 - a"),
    drums=(
        ("k..k..",),
        (*["...s..", "...s.g"] * 7, "...s..", "s.ss.."),
        ("C.hh.h", *["h.hh.h"] * 15),
    ),
)
SHIPPED_B = Part(
    replace(
        SHIPPED_BAND,
        lead=replace(BRASS, volume=0.38),
        chords=replace(SHIMMER, volume=0.24),
    ),
    chords=(
        *("Bb", "Bb", "Eb", "Bb", "Gm", "Dm", "C", "F"),
        *("Bb", "Bb", "Eb", "Cm7", "Bb/F", "F7", "D7", "D7"),
    ),
    lead=(
        *("F5 - Eb5 G5 - F5", "Bb5/ - - F5 - -"),
        *("G5 - F5 Eb5 - F5", "D5 - - - - ."),
        *("G5 - F5 A5 - G5", "A5 - F5 D5 - F5"),
        *("E5 - G5 C5 - E5", "F5 - - C5 - -"),
        *("F5 - Eb5 G5 - F5", "Bb5/ - - F5 - -"),
        *("G5 - F5 Eb5 - F5", "Eb5 - - G5 - -"),
        *("F5 - Eb5 D5 - Bb4", "C5 - D5 Eb5 - C5"),
        *("D5 - - F#5 - -", "A5/ - F#5 D5 - C5"),
    ),
    counter=(
        *("D5 - C5 Eb5 - D5", "D5 - - D5 - -"),
        *("Bb4 - - G4 - -", "F4 - Bb4 D5 - Bb4"),
        *("Bb4 - - D5 - -", "F4 - - A4 - -"),
        *("G4 - - E4 - G4", "A4 - - F4 - -"),
        *("D5 - C5 Eb5 - D5", "D5 - - D5 - -"),
        *("Bb4 - - G4 - -", "G4 - - Bb4 - -"),
        *("D5 - - Bb4 - F4", "A4 - - A4 - F4"),
        *("F#4 - - A4 - -", "F#4 - A4 F#4 - ."),
    ),
    strum=("x - - x - -",),
    bass=("1 - 1 5 - 5", "1 - 1 5 - a"),
    drums=(
        ("k..k..", "k..k.k"),
        (*["...s..", "...s.g"] * 7, "s.ss.s", "ssssss"),
        ("C.hh.h", *["h.hh.h"] * 7, "C.hh.h", *["h.hh.h"] * 7),
    ),
)
SHIPPED = Tune(
    118 * 1.5,
    (SHIPPED_A, SHIPPED_B),
    beats_per_bar=3,
    echo=0.22,
    echo_beats=1.5,
)

# Say It Again: a vaudeville double act, in G flat major. One voice
# copies the other, and the drummer laughs at the joke.
PHRASES_BAND = Band(
    CHATTY,
    REPLY,
    replace(STAB, waves=("pulse", "thin"), volume=0.36),
    replace(PUNCHY_BASS, gate=0.7),
)
PHRASES_A = Part(
    PHRASES_BAND,
    chords=(
        *("Gb", "Eb7", "Ab7 Db7", "Gb"),
        *("Gb", "Gb7/Bb", "Cb Cbm", "Gb Db7"),
    ),
    lead=(
        "Bb4 - Db5 Eb5/ - - . . . . . .",
        "Bb4 - Db5 G5/ - - . . . . . .",
        "Ab5 . Ab5 Gb5 . Eb5 F5 . Eb5 Bb4 - Db5",
        "Gb5 - - . . . . . . . . .",
        ". . . . . . Bb4 - Db5 Eb5/ - -",
        ". . . . . . Bb4 - Db5 Fb5/ - -",
        "Gb5 . . Eb5 . . Gb5 . . D5 . .",
        "Bb4 - Db5 Eb5 - . Cb5 - Db5 F5/ - -",
    ),
    counter=(
        ". . . . . . Bb3 - Db4 Eb4/ - -",
        ". . . . . . Bb3 - Db4 G4/ - -",
        ". . . . . . . . . F4 - Ab4",
        "Bb4 - - . . . . . . . . .",
        "Bb3 - Db4 Eb4/ - - . . . . . .",
        "Bb3 - Db4 Fb4/ - - . . . . . .",
        ". . Eb4 . . Gb4 . . D4 . . Gb4",
        "Gb4 - Bb4 Bb4 - . Ab4 - Ab4 Cb5/ - -",
    ),
    strum=(
        *[". . . x . . . . . x . ."] * 3,
        ". . . . . . x . . . . .",
        *[". . . x . . . . . x . ."] * 3,
        ". . . x . . . . . x . x",
    ),
    bass=(
        *("1 - . . . . Db2 - . . . D2", "1 - . . . . 5 - . . . a"),
        *("1 - . . . . 1 - . 5 - 7", "1 - . . . . 1 - . 5 - ."),
        *("1 - . . . . Db2 - . . . .", "1 - . . . . Db2 - . . . Bb1"),
        *("1 - . . . . 1 - . Db2 - F2", "1 - . . . . 1 - . Cb2 - ."),
    ),
    drums=(
        ("k.....k.....",),
        (*["...s.....s.."] * 3, "...t.ls.....")
        + (*["...s.....s.."] * 3, "...g.....g.g"),
        (*["h.hh.hh.hh.h"] * 3, "h.....C..h.h", *["h.hh.hh.hh.h"] * 4),
    ),
)
PHRASES_B = Part(
    replace(PHRASES_BAND, lead=replace(REED, volume=0.36)),
    chords=("Bb7", "Bb7", "Eb7", "Eb7", "Ab7", "Ab7", "Db7", "Db7"),
    lead=(
        "F5 - - - - D5 F5 - - Ab5 - -",
        "F5 - - - - . . . . . . .",
        "G5 - - - - Eb5 G5 - - Bb5/ - -",
        "G5 - - - - . . . . . . .",
        "Ab5 - - - - Gb5 Eb5 - - C5 - -",
        "Eb5 - - - - . . . . . . .",
        "Ab4 - Cb5 Db5 - . . . . . . .",
        "F5 - . . . . Ab5 - . . . .",
    ),
    counter=(
        ".",
        ". . . . . . Bb3 - D4 F4 - -",
        ".",
        ". . . . . . Bb3 - Db4 G4 - -",
        ".",
        ". . . . . . C4 - Eb4 Gb4 - -",
        ". . . . . . Ab3 - Cb4 Db4 - -",
        ". . . F4 - . . . . Ab4 - .",
    ),
    strum=(
        *["x - . . . x - . . . . .", ". . . x . . . . . x . ."] * 3,
        *("x - . . . . x - . . . .", ". . x . . . . . x . . ."),
    ),
    bass=(
        *["1 - . . . 1 - . . . . .", "1 - . 3 - . 5 - . 7 - ."] * 2,
        *("1 - . . . 1 - . . . . .", "1 - . Gb2 - . F2 - . Eb2 - ."),
        *("1 - . . . . 1 - . . . .", "1 - . . . . 5 - . 3 - ."),
    ),
    drums=(
        (
            *["k....k......", "k.....k....."] * 3,
            "k.....k.....",
            "k.....k.....",
        ),
        (
            *["............", "...s.....s.."] * 3,
            "...s.....s..",
            "..g..g..gtll",
        ),
        (*["h.hh.hh.hh.h"] * 7, "h.hh.hh....."),
    ),
)
PHRASES = Tune(148, (PHRASES_A, PHRASES_B), echo=0.12, echo_beats=1)

# Who Is It: a mystery, in C minor. The theme is in minor, and then the
# answer arrives in major.
PERSONA_BAND = Band(
    WHISTLE, replace(SOFT_REED, volume=0.2), MUSIC_BOX, SOFT_BASS
)
PERSONA_A = Part(
    PERSONA_BAND,
    chords=("Cm", "Ab Bb", "C", "F Fm6", "Cm", "Ab Bb", "C", "Dm7 G7"),
    lead=(
        "G4 - F4 Ab4 G4 - C5 -",
        "- - - - D5 - F5 -",
        "E5/ - - D5 C5 - G4 -",
        "A4 - C5 - - - Ab4 .",
        "G4 - F4 Ab4 G4 - C5 -",
        "- - - - D5 - F5 -",
        "G5/ - - E5 C5 - D5 E5",
        "F5 - - E5 D5 - - .",
    ),
    counter=(
        *("Eb4 - - - - - - -", "Eb4 - - - F4 - - -"),
        *("G4 - - - E4 - - -", "F4 - - - F4 - D4 -"),
        *("Eb4 - - - - - - -", "Eb4 - - - F4 - Bb4 -"),
        *("C5 - - - G4 - - -", "A4 - - - B4 - G4 -"),
    ),
    strum=("0 1 2 3 4 3 2 1 0 1 2 3 4 3 2 1",),
    bass=(
        *("1 - - - - - 5 -", "1 - - - 1 - - -"),
        *("1 - - 5 8 - 5 -", "1 - - - 1 - - -"),
    ),
    drums=(
        ("k..k............", "k..k............")
        + ("k.......k.k.....", "k.......k.......")
        + ("k..k............", "k..k......k.k.k.")
        + ("k.......k.k.....", "k.......k......."),
        ("................", "............t.l.")
        + ("....s.......s...", "....s.......s...")
        + ("................", "............ttll")
        + ("....s.......s...", "....s.......s.gg"),
        ("h...h...h...h...", "h...h...h.h.h.h.")
        + ("C.h.h.h.h.h.h.h.", "h.h.h.h.h.h.h.h."),
    ),
)
PERSONA_B = Part(
    replace(PERSONA_BAND, lead=replace(REED, volume=0.36)),
    chords=("Am7", "Fm6", "C/G", "G", "Eb", "Ab", "Fm7", "G7"),
    lead=(
        "E5 - D5 F5 E5 - A5/ -",
        "Ab5 - - F5 C5 - - .",
        "E5 - - D5 C5 - G4 -",
        "A4 - - - B4 - - .",
        "Bb4 - Ab4 C5 Bb4 - Eb5 -",
        "- - - C5 Ab4 - Eb5 -",
        "Eb5 - - - C5 - Ab4 -",
        "D5 - - - B4 - - .",
    ),
    counter=(
        *("C5 - - - A4 - - -", "Ab4 - - - F4 - - -"),
        *("G4 - - - E4 - - -", "D4 - - - G4 - - -"),
        *("G4 - - - Eb4 - - -", "Ab4 - - - C4 - - -"),
        *("C5 - - - Ab4 - F4 -", "F4 - - - D4 - F4 -"),
    ),
    strum=("0 2 1 3 2 4 3 2 0 2 1 3 2 4 3 2",),
    bass=("1 - - 1 5 - - 8", "1 - - 1 5 - a -"),
    drums=(
        (*["k.......k......."] * 7, "k..k............"),
        (*["........s......."] * 7, "............t.l."),
        ("C...h...h...h...", *["h...h...h...h..."] * 7),
    ),
)
PERSONA = Tune(96, (PERSONA_A, PERSONA_B), echo=0.36)

# That's a Wrap: the theme comes home, in E flat major.
SUMMARY_BAND = Band(
    replace(BRASS, waves=("thin", "pulse"), volume=0.4),
    replace(HORN, volume=0.25),
    SHIMMER,
    PUNCHY_BASS,
)
SUMMARY_FILL = "....s.s.s.s.ssss"
SUMMARY_DRUMS = (
    (*["k...k...k...k..."] * 7, "k...k...k...k.k."),
    (*["....s.......s..."] * 7, SUMMARY_FILL),
    ("C.o.h.o.h.o.h.o.", *["h.o.h.o.h.o.h.o."] * 7),
)
SUMMARY_A = Part(
    SUMMARY_BAND,
    chords=(
        *("Eb", "Ab", "Cm7", "Fm7 Bb7"),
        *("Eb/G", "Ab Abm6", "Cb Db", "Eb"),
    ),
    lead=(
        "Bb4 - Ab4 C5 Bb4 - Eb5 - - - D5 - Bb4 - - -",
        "C5 - Bb4 D5 C5 - F5 - - - Eb5 - C5 - - -",
        "Eb5 - D5 F5 Eb5 - G5 - - - F5 - Eb5 - C5 -",
        "Ab4 - C5 - Eb5 - F5 - G5/ - F5 - - - . .",
        "Bb4 - Ab4 C5 Bb4 - Eb5 - - - D5 - Bb4 - - -",
        "C5 - Bb4 D5 C5 - F5 - - - Eb5 - Cb5 - - -",
        "Eb5 - Db5 F5 Eb5 - Gb5 - F5 - Eb5 F5 Ab5 - - -",
        "Bb5/ - - - - - - - G5 - Eb5 - . . . .",
    ),
    counter=(
        "G4 - F4 Ab4 G4 - Bb4 - - - Bb4 - G4 - - -",
        "Ab4 - G4 Bb4 Ab4 - C5 - - - C5 - Ab4 - - -",
        "C5 - Bb4 D5 C5 - Eb5 - - - D5 - C5 - G4 -",
        "F4 - Ab4 - C5 - - - Eb5 - D5 - - - . .",
        "G4 - F4 Ab4 G4 - Bb4 - - - Bb4 - G4 - - -",
        "Ab4 - G4 Bb4 Ab4 - C5 - - - Cb5 - Ab4 - - -",
        "Cb5 - Bb4 Db5 Cb5 - Eb5 - Db5 - Cb5 Db5 F5 - - -",
        "G5 - - - - - - - Eb5 - Bb4 - G4 Bb4 Eb5 G5",
    ),
    strum=("x - . x - . x - . x - . x - x -",),
    bass=(
        "1 . 8 . 1 . 8 . 1 . 8 . 1 . a .",
        "1 . 8 . 1 . 8 . 1 . 8 . 5 . a .",
    ),
    drums=SUMMARY_DRUMS,
)
SUMMARY_B = Part(
    replace(SUMMARY_BAND, lead=REED, counter=SOFT_PULSE),
    chords=(
        *("Abmaj7", "Bb", "Gm7", "Cm7"),
        *("Fm7", "G7", "Abmaj7", "Bb7"),
    ),
    lead=(
        "C5 - Eb5 - G5 - - F5",
        "F5 - - D5 Bb4 - - .",
        "Bb4 - D5 - F5 - - Eb5",
        "Eb5 - - C5 G4 - - .",
        "Ab5 - - G5 F5 - C5 -",
        "G5 - - F5 D5 - B4 -",
        "C5 - Eb5 - G5 - Ab5 -",
        "Bb5 - - - Ab5 - F5 D5",
    ),
    counter=(
        ". . . . . . . . Eb4 - Db4 F4 Eb4 - Ab4 -",
        ". . . . . . . . D4 - C4 Eb4 D4 - F4 -",
        ". . . . . . . . D4 - C4 Eb4 D4 - G4 -",
        ". . . . . . . . Eb4 - D4 F4 Eb4 - G4 -",
        "C5 - - - - - - - Ab4 - - - - - - -",
        "B4 - - - - - - - G4 - - - - - - -",
        "Eb4 - - - Ab4 - - - C5 - - - Eb5 - - -",
        "D5 - - - - - - - D5 - - - Ab4 - - -",
    ),
    strum=("x - - - - - . . x - - - - - . .",),
    bass=(
        "1 - . 1 . . 5 . 8 . . 5 1 . a .",
        "1 - . 1 . . 5 . 8 . . 5 3 . a .",
    ),
    drums=(
        (*["k.....k.k......."] * 7, "k...k...k...k.k."),
        (*["....s.......s..."] * 7, SUMMARY_FILL),
        ("C.h.h.h.h.h.h.h.", *["h.h.h.h.h.h.h.o."] * 7),
    ),
)

# The second voice follows the first, half a bar behind.
SUMMARY_C = replace(
    SUMMARY_A,
    chords=(
        *("Eb", "Ab", "Cm7", "Fm7 Bb7"),
        *("Eb/G", "Ab", "Eb/Bb Bb7", "Eb"),
    ),
    lead=(
        "Bb4 - Ab4 C5 Bb4 - Eb5 - - - - - D5 - Eb5 -",
        "C5 - Bb4 D5 C5 - Ab5/ - - - - - G5 - F5 -",
        "Eb5 - D5 F5 Eb5 - G5 - - - - - F5 - Eb5 -",
        "C5 - Ab4 - C5 - Eb5 - D5 - - - F5 - - .",
        "G5 - F5 Ab5 G5 - Bb5/ - - - - - G5 - Eb5 -",
        "Ab5 - G5 Bb5 Ab5 - C6/ - - - - - Ab5 - F5 -",
        "G5 - F5 - Eb5 - G5 - F5 - - - D5 - F5 -",
        "Eb5 - - - - - - - . . Bb4 - Eb5 - G5 -",
    ),
    counter=(
        ". . . . . . . . G4 - F4 Ab4 G4 - Bb4 -",
        ". . . . . . . . Ab4 - G4 Bb4 Ab4 - C5 -",
        ". . . . . . . . G4 - F4 Ab4 G4 - C5 -",
        "Ab4 - F4 - Ab4 - C5 - Bb4 - - - D5 - - .",
        ". . . . . . . . Eb5 - D5 F5 Eb5 - Bb4 -",
        ". . . . . . . . C5 - Bb4 D5 C5 - Ab4 -",
        "Bb4 - - - - - - - D5 - - - Ab4 - - -",
        "G4 - Bb4 - - - G4 - Eb4 - . . . . . .",
    ),
)
SUMMARY = Tune(132, (SUMMARY_A, SUMMARY_B, SUMMARY_C), echo=0.26)
