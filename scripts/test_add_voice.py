#!/usr/bin/env python3
"""Tests for scripts/video/add_voice.py: finding the spoken lines in the owner's clip (no video is rendered here).

    python scripts/test_add_voice.py
"""
import array, math, os, random, sys, tempfile, unittest, wave

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "video"))
import add_voice as V

RATE = 44100


def clip(path, lines, gap=1.0, breath_in=(), hum=12, lead=0.7):
    """A stand-in for a voice clip: a tone for each line (words at 2.9 a second), room hum between them. Returns each line's true (start, end)."""
    random.seed(3)
    out, truth = array.array("h"), []
    tone = lambda sec: array.array("h", [int(32767 * 0.35 * math.sin(2 * math.pi * (180 + 40 * math.sin(i / 2500)) * i / RATE) * (0.6 + 0.4 * math.sin(i / 900)))
                                         for i in range(int(sec * RATE))])
    quiet = lambda sec: array.array("h", [int(random.gauss(0, hum)) for _ in range(int(sec * RATE))])
    out.extend(quiet(lead))
    for i, words in enumerate(lines):
        d, t0 = words / 2.9, len(out) / RATE
        if i in breath_in:                                          # a breath in the middle of the line: shorter than the pause between lines
            out.extend(tone(d / 2)); out.extend(quiet(0.38)); out.extend(tone(d / 2)); d += 0.38
        else:
            out.extend(tone(d))
        truth.append((t0, t0 + d))
        out.extend(quiet(gap if i % 2 else gap - 0.15))
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(out.tobytes())
    return truth


class Lines(unittest.TestCase):
    WORDS = [8, 10, 25, 19, 19, 22, 17, 14, 9, 9]                   # a ten-line script, like an auction-table Short

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="voice-test-")

    def found(self, **kw):
        raw, wav = os.path.join(self.dir, "raw.wav"), os.path.join(self.dir, "clean.wav")
        truth = clip(raw, self.WORDS, **kw)
        V.clean(raw, wav)
        return truth, V.find_lines(wav, len(self.WORDS))

    def test_every_line_is_found_where_it_was_said(self):
        truth, (lines, warn, total) = self.found()
        self.assertEqual(len(lines), len(self.WORDS))
        self.assertIsNone(warn)
        for (a, b), (ta, tb) in zip(lines, truth):
            self.assertAlmostEqual(a, ta, delta=0.12)
            self.assertAlmostEqual(b, tb, delta=0.12)

    def test_a_breath_inside_a_line_does_not_split_it(self):
        truth, (lines, warn, total) = self.found(breath_in=(2, 5))
        for (a, b), (ta, tb) in zip(lines, truth):
            self.assertAlmostEqual(a, ta, delta=0.12)
            self.assertAlmostEqual(b, tb, delta=0.12)

    def test_a_noisy_room_still_splits(self):
        truth, (lines, warn, total) = self.found(hum=260)            # hum about 30 dB under the voice
        self.assertEqual(len(lines), len(self.WORDS))
        for (a, b), (ta, tb) in zip(lines, truth):
            self.assertAlmostEqual(a, ta, delta=0.2)
            self.assertAlmostEqual(b, tb, delta=0.2)

    def test_too_few_pauses_is_refused_not_guessed(self):
        raw, wav = os.path.join(self.dir, "raw.wav"), os.path.join(self.dir, "clean.wav")
        clip(raw, self.WORDS[:6])
        V.clean(raw, wav)
        with self.assertRaises(SystemExit):
            V.find_lines(wav, len(self.WORDS))

    def test_pauses_too_close_to_a_breath_are_flagged(self):
        truth, (lines, warn, total) = self.found(gap=0.6, breath_in=(2,))   # a 0.45 s pause between lines, a 0.38 s breath inside one
        self.assertIsNotNone(warn)


if __name__ == "__main__":
    unittest.main()
