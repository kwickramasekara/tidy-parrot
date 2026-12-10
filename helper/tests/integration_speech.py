"""Needs the model, so `make test` skips it (its name doesn't start with test_); `make integration` runs it.

The real model on clips made with macOS `say`, so the checks don't depend on what the WAV passed to make integration
says: clean mode drops fillers that verbatim keeps, a clip longer than one 35 s chunk comes back whole, and no special
token reaches a transcript.
"""
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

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

    def say(self, name: str, text: str):
        path = Path(self.folder.name) / f"{name}.wav"
        subprocess.run(["say", "-o", str(path), f"--data-format=LEF32@{SAMPLE_RATE}", text], check=True)
        return speech.load_clip(path)

    def transcribe(self, samples, clean_mode: bool) -> str:
        text = speech.transcribe(self.model, samples, clean_mode)
        self.assertIsNone(SPECIAL_TOKEN.search(text), f"special token in clean_mode={clean_mode} transcript")
        return text

    def test_clean_mode_drops_fillers_that_verbatim_keeps(self):
        samples = self.say("fillers", "Um, I think we should, uh, ship it on Friday.")
        verbatim = words(self.transcribe(samples, clean_mode=False))
        clean = words(self.transcribe(samples, clean_mode=True))
        self.assertTrue(FILLERS & set(verbatim), "verbatim kept no filler")
        self.assertFalse(FILLERS & set(clean), "clean mode kept a filler")
        self.assertIn("friday", clean)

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


if __name__ == "__main__":
    unittest.main()
