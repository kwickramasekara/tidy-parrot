"""Needs the model, so `make test` skips it (its name doesn't start with test_); `make integration` runs it.

The real model on clips made with macOS `say`, so the checks don't depend on what the WAV passed to make integration
says: clean mode drops fillers that verbatim keeps, a clip longer than one 35 s chunk comes back whole, and no special
token reaches a transcript. They also pin decoding.py, the copy of mlx-audio's generate() loop: with no vocabulary, or a
boost that adds nothing, it must give generate()'s segments word for word, on these clips and on the WAV, so an edit to
the copy or an mlx-audio bump can't quietly change everyone's dictation. And a listed term must reach the transcript.
"""
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import decoding
import speech
from wire_protocol import SAMPLE_RATE

HELPER = Path(__file__).resolve().parent.parent
SPECIAL_TOKEN = re.compile(r"<\|?[A-Za-z0-9_]+\|?>")
FILLERS = {"um", "uh"}
# One noun per sentence, so a chunk that went missing shows up as missing nouns.
NOUNS = ["apple", "bridge", "candle", "desert", "engine", "forest", "garden", "harbor", "island", "jacket", "kitten",
         "ladder", "market", "orange", "pillow", "rocket"]


def words(text: str) -> list[str]:
    return re.findall(r"[a-z']+", text.lower())


@unittest.skipUnless(os.environ.get("TP_INTEGRATION_WAV"), "set TP_INTEGRATION_WAV, as make integration does")
class SpeechTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = speech.load(HELPER / "model")
        cls.folder = tempfile.TemporaryDirectory()

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def say(self, name: str, text: str, voice: str | None = None):
        path = Path(self.folder.name) / f"{name}.wav"
        command = ["say", "-o", str(path), f"--data-format=LEF32@{SAMPLE_RATE}", text]
        subprocess.run(command + (["-v", voice] if voice else []), check=True)
        return speech.load_clip(path)

    def transcribe(self, samples, clean_mode: bool) -> str:
        text = speech.transcribe(self.model, samples, clean_mode)
        self.assertIsNone(SPECIAL_TOKEN.search(text), f"special token in clean_mode={clean_mode} transcript")
        return text

    def assert_matches_generate(self, samples, rows: decoding.BoostRows | None = None):
        for mode in ("clean", "verbatim"):
            with self.subTest(mode=mode, boosted=rows is not None):
                stock = self.model.generate(samples, language=speech.LANGUAGE, transcript_mode=mode)
                ours = decoding.transcribe(self.model, samples, speech.LANGUAGE, mode, rows)
                self.assertEqual(ours, [segment["text"] for segment in stock.segments])

    def test_clean_mode_drops_fillers_that_verbatim_keeps(self):
        samples = self.say("fillers", "Um, I think we should, uh, ship it on Friday.")
        verbatim = words(self.transcribe(samples, clean_mode=False))
        clean = words(self.transcribe(samples, clean_mode=True))
        self.assertTrue(FILLERS & set(verbatim), "verbatim kept no filler")
        self.assertFalse(FILLERS & set(clean), "clean mode kept a filler")
        self.assertIn("friday", clean)
        self.assert_matches_generate(samples)

    def test_a_clip_longer_than_one_chunk_comes_back_whole(self):
        samples = self.say("long", " ".join(f"Next, we talked about the {noun} for a while." for noun in NOUNS))
        self.assertGreater(len(samples), 40 * SAMPLE_RATE, "the clip must span two chunks to test the split")
        # Verbatim, so clean mode's edits can't hide a lost chunk: on this clip clean mode dropped one of the
        # near-identical sentences as a repeat.
        heard = set(words(self.transcribe(samples, clean_mode=False)))
        self.assertIn(NOUNS[0], heard)
        self.assertIn(NOUNS[-1], heard)
        # Each chunk of this clip holds several nouns, so a dropped chunk fails this, and one misheard word doesn't.
        self.assertGreaterEqual(len(heard & set(NOUNS)), len(NOUNS) - 1)
        self.assert_matches_generate(samples)

    def test_the_copied_decoder_matches_generate_on_the_wav(self):
        samples = speech.load_clip(Path(os.environ["TP_INTEGRATION_WAV"]))
        self.assert_matches_generate(samples)
        # The boosted path itself, with a table of zeros, must not move the argmax either.
        self.assert_matches_generate(samples, decoding.boost_rows(self.model, {}))

    def test_the_boost_writes_a_listed_term(self):
        # Without the boost Nano hears "Cyprus" in this voice. A named voice, so a new system voice can't change that.
        samples = self.say("cypress", "Kick off the Cypress suite in CI.", voice="Samantha")
        self.assertNotIn("Cypress", self.transcribe(samples, clean_mode=True))
        rows = decoding.boost_rows(self.model, {"Cypress": 6.0})
        self.assertIn("Cypress", speech.transcribe(self.model, samples, True, rows))


if __name__ == "__main__":
    unittest.main()
