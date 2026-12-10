"""What speech.transcribe asks the model for, and what it makes of the answer. A fake model, so no model files."""
import unittest
from types import SimpleNamespace

import numpy as np

import speech


class FakeModel:
    """Answers like mlx-audio's Model.generate: one segment per 35 s chunk, and .text joining all of them."""

    def __init__(self, chunks=("We should move.",), error: Exception | None = None):
        self.chunks = list(chunks)
        self.error = error
        self.calls = []

    def generate(self, audio, **kwargs):
        self.calls.append((audio, kwargs))
        if self.error is not None:
            raise self.error
        return SimpleNamespace(text=" ".join(self.chunks), segments=[{"text": chunk} for chunk in self.chunks])


def clip(seconds: float) -> np.ndarray:
    return np.full(round(seconds * 16_000), 0.1, dtype=np.float32)


class TranscribeTests(unittest.TestCase):
    def test_asks_for_english_in_the_chosen_mode(self):
        for clean_mode, transcript_mode in [(True, "clean"), (False, "verbatim")]:
            with self.subTest(clean_mode=clean_mode):
                model, samples = FakeModel(), clip(1)
                self.assertEqual(speech.transcribe(model, samples, clean_mode), "We should move.")
                self.assertEqual(len(model.calls), 1)
                audio, kwargs = model.calls[0]
                self.assertIs(audio, samples)
                self.assertEqual(kwargs["language"], "en")
                self.assertEqual(kwargs["transcript_mode"], transcript_mode)

    def test_a_clip_under_half_a_second_is_empty_without_asking_the_model(self):
        model = FakeModel()
        self.assertEqual(speech.transcribe(model, np.zeros(7_999, dtype=np.float32), True), "")
        self.assertEqual(model.calls, [])
        speech.transcribe(model, np.zeros(8_000, dtype=np.float32), True)
        self.assertEqual(len(model.calls), 1)

    def test_silent_chunks_add_no_spaces(self):
        # A long dictation whose last 35 s chunk is silence decodes that chunk to "".
        model = FakeModel(chunks=["a b", "", "c", ""])
        self.assertEqual(speech.transcribe(model, clip(80), True), "a b c")

    def test_model_errors_reach_the_caller(self):
        # serve() turns them into an {"error"} reply.
        with self.assertRaises(RuntimeError):
            speech.transcribe(FakeModel(error=RuntimeError("decode failed")), clip(1), True)


if __name__ == "__main__":
    unittest.main()
