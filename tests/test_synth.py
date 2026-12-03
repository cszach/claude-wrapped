"""Tests for the music."""

from __future__ import annotations

import unittest
from typing import TYPE_CHECKING

from claude_wrapped import slides, synth, tunes

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

VOICE = synth.Voice(("square",), 0.3, 2.0)
BAND = synth.Band(VOICE, VOICE, VOICE, VOICE)


def get_parts() -> Iterator[tuple[str, synth.Part]]:
    """Yield each part of every tune, with the name of its slide."""
    for slide in slides.SLIDES:
        for part in slide.tune.parts:
            yield slide.name, part


def get_pitch(event: synth.Event) -> int:
    """Return the note of a melody's step, in semitones above C0."""
    return synth.parse_pitch(event.token.rstrip(synth.SLIDE))


class SynthTest(unittest.TestCase):
    """Tests the music."""

    def test_pitches(self) -> None:
        """Tune notes to A4."""
        frequencies_hz = {
            "A4": 440.0,
            "A2": 110.0,
            "C4": 261.63,
            "F#5": 739.99,
        }

        for name, frequency_hz in frequencies_hz.items():
            pitch = synth.parse_pitch(name)
            self.assertAlmostEqual(
                synth.get_pitch_hz(pitch), frequency_hz, places=2
            )

        self.assertEqual(synth.parse_pitch("Eb4"), synth.parse_pitch("D#4"))

    def test_bad_names(self) -> None:
        """Refuse notes and chords that don't exist."""
        with self.assertRaises(ValueError):
            synth.parse_pitch("H4")

        with self.assertRaises(ValueError):
            synth.parse_chord("Cmaj9")

    def test_chords(self) -> None:
        """Keep chords in one octave, over any bass note."""
        chord = synth.parse_chord("D7/F#")
        self.assertEqual(
            {tone % synth.OCTAVE for tone in chord.tones}, {2, 6, 9, 0}
        )
        self.assertLess(chord.tones[-1] - chord.tones[0], synth.OCTAVE)
        self.assertEqual(chord.root % synth.OCTAVE, 2)
        self.assertEqual(chord.low % synth.OCTAVE, 6)

    def test_line(self) -> None:
        """Hold notes at hyphens, skip dots, and repeat bars."""
        self.assertEqual(
            synth.parse_line(("A4 - . C5/",), 2),
            [
                synth.Event("A4", 0.0, 0.5),
                synth.Event("C5/", 0.75, 0.25),
                synth.Event("A4", 1.0, 0.5),
                synth.Event("C5/", 1.75, 0.25),
            ],
        )

    def test_hold_across_bars(self) -> None:
        """Hold notes into the next bar, unless there's silence."""
        self.assertEqual(
            synth.parse_line((". A4", "- ."), 2),
            [synth.Event("A4", 0.5, 1.0)],
        )

        with self.assertRaises(ValueError):
            synth.parse_line(("A4 . - -",), 1)

    def test_swing(self) -> None:
        """Delay every second sixteenth note, and nothing else."""
        straight = synth.Tune(120, ())
        swung = synth.Tune(120, (), swing=1 / 3)
        sixteenth = synth.get_bar_samples(straight) / 16

        self.assertEqual(
            synth.get_sample(swung, 1 / 8), synth.get_sample(straight, 1 / 8)
        )
        self.assertAlmostEqual(
            synth.get_sample(swung, 1 / 16), sixteenth * 4 / 3, delta=1
        )

    def test_bass(self) -> None:
        """Find notes above a chord's root, and lead to the next one."""
        chord = synth.parse_chord("Am")
        next_chord = synth.parse_chord("Dm")
        places = {"1": 0, "3": 3, "5": 7, "7": 12, "8": 12}

        for token, interval in places.items():
            self.assertEqual(
                synth.get_bass(token, chord, next_chord),
                chord.root + interval,
            )

        self.assertEqual(
            synth.get_bass("a", chord, next_chord), next_chord.low - 1
        )

    def test_waves(self) -> None:
        """Centre waves on zero, and repeat them without a jump."""
        for name in synth.WAVES:
            wave = synth.make_wave(name, 60)
            self.assertEqual(len(wave), synth.WAVE_SIZE)
            self.assertAlmostEqual(sum(wave) / len(wave), 0, places=6)
            self.assertLess(abs(wave[0] - wave[-1]), 0.1, name)

    def test_note(self) -> None:
        """Start and end notes in silence, and play them in tune."""
        note = synth.make_note(VOICE, (57,), synth.SAMPLE_RATE_HZ)
        rises = sum(
            before < 0 <= after for before, after in zip(note, note[1:])
        )
        self.assertEqual(len(note), synth.SAMPLE_RATE_HZ)
        self.assertEqual((note[0], note[-1]), (0.0, 0.0))
        self.assertAlmostEqual(rises, 440, delta=2)

    def test_every_slide_has_its_own_tune(self) -> None:
        """Never play the same tune on two slides."""
        slide_tunes = {slide.tune for slide in slides.SLIDES}
        self.assertEqual(len(slide_tunes), len(slides.SLIDES))

    def test_lines_fit(self) -> None:
        """Write lines that end when their part does."""
        for name, part in get_parts():
            lines = [part.lead, part.counter, part.strum, part.bass]
            lines.extend(part.drums)

            for line in lines:
                self.assertEqual(len(part.chords) % len(line), 0, name)

            for line in part.drums:
                self.check_drums(line)

    def test_melodies_fit_chords(self) -> None:
        """Start most bars on a note of the chord."""
        for name, part in get_parts():
            fits = []

            for event in synth.parse_line(part.lead, len(part.chords)):
                if event.start.is_integer():
                    chord = part.chords[int(event.start)].split()[0]
                    tones = synth.parse_chord(chord).tones
                    pitches = {tone % synth.OCTAVE for tone in tones}
                    fits.append(get_pitch(event) % synth.OCTAVE in pitches)

            self.assertGreaterEqual(sum(fits) / len(fits), 0.75, name)

    def test_melodies_are_singable(self) -> None:
        """Keep melodies in a range that isn't shrill or muddy."""
        for name, part in get_parts():
            for event in synth.parse_line(part.lead, len(part.chords)):
                pitch = get_pitch(event)
                self.assertGreaterEqual(pitch, synth.parse_pitch("C4"), name)
                self.assertLessEqual(pitch, synth.parse_pitch("C#6"), name)

    def test_loop_is_clean(self) -> None:
        """Make a tune that's as loud as it should be, and centred."""
        loop = synth.make_loop(tunes.TOOLS)
        power = sum(sample * sample for sample in loop) / len(loop)
        loudness = power**0.5 / synth.MAX_SAMPLE
        limit = synth.PEAK * synth.MAX_SAMPLE

        self.assertLessEqual(max(abs(sample) for sample in loop), limit)
        self.assertAlmostEqual(loudness, synth.LOUDNESS, delta=0.004)
        self.assertLess(abs(sum(loop) / len(loop)), 0.001 * limit)
        self.assertLess(abs(loop[0] - loop[-1]), 0.03 * synth.MAX_SAMPLE)

    def test_tails_wrap(self) -> None:
        """Let a drum at the end ring on at the start."""
        drums = (("...............c",),)
        part = synth.Part(BAND, ("C",), (".",), drums=drums)
        loop = synth.make_loop(synth.Tune(120, (part,)))
        self.assertGreater(max(loop[:2000]), 100)

    def check_drums(self, line: Sequence[str]) -> None:
        """Check that drums exist, and that bars split into whole beats.

        Args:
            line: The bars.
        """
        for bar in line:
            self.assertIn(len(bar), (6, 12, 16))
            self.assertLessEqual(set(bar.lower()) - {"."}, set(synth.DRUMS))


if __name__ == "__main__":
    unittest.main()
