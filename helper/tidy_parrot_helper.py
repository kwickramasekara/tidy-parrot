"""Tidy Parrot transcription helper: keeps Cohere Transcribe 2 Nano (MLX) loaded and transcribes clips sent over stdin.

The Swift app is the only client; the protocol is in wire_protocol.py and the model in speech.py. Logs go to stderr,
which the app appends to ~/Library/Logs/TidyParrot.log, so stdout stays a clean JSON-lines channel.

Test without the app:  python tidy_parrot_helper.py --file audio.wav [--vocabulary vocabulary.txt]
"""
import sys

# Before any other import: anything a library prints goes to the log instead of corrupting the protocol channel.
PROTOCOL_OUT = sys.stdout
sys.stdout = sys.stderr

import os  # noqa: E402

# Before mlx_audio pulls in huggingface_hub, which reads it at import. speech.py loads from a local folder and asks for
# nothing, so this only stops a library that tries the network anyway.
os.environ["HF_HUB_OFFLINE"] = "1"

import argparse  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402

import snap  # noqa: E402
import speech  # noqa: E402
import vocabulary as vocab  # noqa: E402
from wire_protocol import SAMPLE_RATE, serve, write_reply  # noqa: E402

HERE = Path(__file__).resolve().parent
# Pinned local copy from scripts/setup.sh. No network at runtime.
MODEL_DIR = HERE / "model"
DEFAULT_VOCABULARY = HERE / "default_vocabulary.txt"


def log(msg: str) -> None:
    print(f"[helper] {msg}", file=sys.stderr, flush=True)


def reply(obj: dict) -> None:
    write_reply(PROTOCOL_OUT, obj)


def transcribe(model, samples: np.ndarray, clean_mode: bool, vocabulary: vocab.Vocabulary | None) -> str:
    active = vocabulary.active if vocabulary is not None else None  # one reference per clip: a rebuild can't change it
    text = speech.transcribe(model, samples, clean_mode)
    return snap.snap(text, active.built) if active is not None and active.built is not None else text


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--verbatim", action="store_true", help="keep fillers and repeated words (clean mode off)")
    parser.add_argument("--vocabulary", type=Path, help="terms to respell, one per line (the app passes it)")
    parser.add_argument("--file", help="transcribe this file and exit, for testing")
    args = parser.parse_args()
    clean_mode = not args.verbatim

    if not MODEL_DIR.is_dir():
        reply({"error": f"model not found at {MODEL_DIR}; run make setup"})
        sys.exit(1)

    # Before the model loads, so Edit Vocabulary finds the file as soon as the app starts.
    if args.vocabulary:
        try:
            if vocab.seed(args.vocabulary, DEFAULT_VOCABULARY):
                log("vocabulary created with the default terms")
        except OSError as e:  # without the file the vocabulary is just off; dictation must still start
            log(f"couldn't create the vocabulary file ({type(e).__name__})")

    start = time.perf_counter()
    model = speech.load(MODEL_DIR)
    # Warm up so the first real clip doesn't pay for kernel compilation.
    transcribe(model, np.zeros(SAMPLE_RATE, dtype=np.float32), clean_mode, None)
    load_ms = round((time.perf_counter() - start) * 1000)
    log(f"model loaded in {load_ms} ms (clean_mode={clean_mode})")

    # Respelling only: the vocabulary boost was built for Parakeet's decoder and is off with this model.
    vocabulary = vocab.Vocabulary(args.vocabulary, snap.build, log) if args.vocabulary else None

    if args.file:
        if vocabulary is not None:
            vocabulary.reload()
        samples = speech.load_clip(Path(args.file))
        start = time.perf_counter()
        text = transcribe(model, samples, clean_mode, vocabulary)
        reply({"text": text, "ms": round((time.perf_counter() - start) * 1000)})
        return

    ready = {"ready": True, "load_ms": load_ms, "clean_mode": clean_mode}
    if vocabulary is not None:
        # Built in the background: dictation works meanwhile, without the vocabulary for a moment.
        vocab.start(vocabulary, log)
        ready["vocabulary"] = vocabulary.status()
    reply(ready)
    serve(sys.stdin.buffer, PROTOCOL_OUT, lambda samples: transcribe(model, samples, clean_mode, vocabulary), log,
          vocabulary.status if vocabulary is not None else None)


if __name__ == "__main__":
    main()
