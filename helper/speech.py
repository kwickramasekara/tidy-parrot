"""Cohere Transcribe 2 Nano through mlx-audio: the one module that knows the model.

tidy_parrot_helper.py wires it to the protocol and the vocabulary. Importing this changes nothing, so tests can drive
transcribe() with a fake model.
"""
from pathlib import Path

import mlx.core as mx
import numpy as np
from mlx_audio.stt import load as load_model
from mlx_audio.stt.utils import load_audio

from wire_protocol import SAMPLE_RATE

# Always English. Naming the language matters most on short clips, where letting Nano detect it can write a word or two
# in another language (Cohere's model card), and most dictation is short. Another language means changing this.
LANGUAGE = "en"
# Shorter clips come back empty without asking the model. On 0.25–0.4 s of near-silence, which a quick second tap
# makes, Nano sometimes wrote "Thank you." or "Yeah."; from 0.5 s it never did (white noise, 45 clips each side).
MIN_SAMPLES = SAMPLE_RATE // 2


def load(model_dir: Path):
    # A Path, not a str: mlx-audio looks a str up on the Hugging Face Hub when no such folder exists, and a Path never.
    return load_model(model_dir)


def transcribe(model, samples: np.ndarray, clean_mode: bool) -> str:
    if samples.size < MIN_SAMPLES:
        return ""
    try:
        result = model.generate(samples, language=LANGUAGE, transcript_mode="clean" if clean_mode else "verbatim")
        # Not result.text: that joins every 35 s chunk with a space, empty ones too, so a dictation that ends in silence
        # would paste a stray space.
        return " ".join(segment["text"] for segment in result.segments if segment["text"])
    finally:
        # MLX keeps freed GPU buffers cached up to roughly the GPU working set, and each clip length needs new sizes,
        # so the idle helper grew by GBs over a session. Clearing per clip measured no slower.
        mx.clear_cache()


def load_clip(path: Path) -> np.ndarray:
    """A sound file as 16 kHz mono float32, the way the app sends clips. For --file and smoke_test.py."""
    return np.array(load_audio(str(path), sr=SAMPLE_RATE))
