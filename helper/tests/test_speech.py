"""What speech.transcribe asks the decoder for, and what it makes of the answer. A fake decoder, so no model files."""
import unittest
from unittest import mock

import numpy as np

import decoding
import speech

MODEL = object()  # the fake decoder never looks at it


class FakeDecoder:
    """Answers like decoding.transcribe: one text per 35 s chunk."""

    def __init__(self, chunks=("We should move.",), error: Exception | None = None):
        self.chunks = list(chunks)
        self.error = error
        self.calls = []

    def __call__(self, model, samples, language, transcript_mode, rows):
        self.calls.append({"model": model, "samples": samples, "language": language, "mode": transcript_mode,
                           "rows": rows})
        if self.error is not None:
            raise self.error
        return list(self.chunks)


def transcribe(decoder: FakeDecoder, samples: np.ndarray, clean_mode: bool = True, rows=None) -> str:
    with mock.patch.object(decoding, "transcribe", decoder):
        return speech.transcribe(MODEL, samples, clean_mode, rows)


def clip(seconds: float) -> np.ndarray:
    return np.full(round(seconds * 16_000), 0.1, dtype=np.float32)


class TranscribeTests(unittest.TestCase):
    def test_asks_for_english_in_the_chosen_mode(self):
        for clean_mode, transcript_mode in [(True, "clean"), (False, "verbatim")]:
            with self.subTest(clean_mode=clean_mode):
                decoder, samples = FakeDecoder(), clip(1)
                self.assertEqual(transcribe(decoder, samples, clean_mode), "We should move.")
                self.assertEqual(len(decoder.calls), 1)
                call = decoder.calls[0]
                self.assertIs(call["model"], MODEL)
                self.assertIs(call["samples"], samples)
                self.assertEqual(call["language"], "en")
                self.assertEqual(call["mode"], transcript_mode)
                self.assertIsNone(call["rows"])

    def test_boosts_with_the_vocabulary_it_is_given(self):
        decoder, rows = FakeDecoder(), object()
        transcribe(decoder, clip(1), rows=rows)
        self.assertIs(decoder.calls[0]["rows"], rows)

    def test_a_clip_under_half_a_second_is_empty_without_asking_the_model(self):
        decoder = FakeDecoder()
        self.assertEqual(transcribe(decoder, np.zeros(7_999, dtype=np.float32)), "")
        self.assertEqual(decoder.calls, [])
        transcribe(decoder, np.zeros(8_000, dtype=np.float32))
        self.assertEqual(len(decoder.calls), 1)

    def test_silent_chunks_add_no_spaces(self):
        # A long dictation whose last 35 s chunk is silence decodes that chunk to "".
        self.assertEqual(transcribe(FakeDecoder(chunks=["a b", "", "c", ""]), clip(80)), "a b c")

    def test_model_errors_reach_the_caller(self):
        # serve() turns them into an {"error"} reply.
        with self.assertRaises(RuntimeError):
            transcribe(FakeDecoder(error=RuntimeError("decode failed")), clip(1))


if __name__ == "__main__":
    unittest.main()
