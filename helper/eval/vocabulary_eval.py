"""How well the vocabulary works, on synthetic dictation: #3's 120 sentences, each read by three macOS voices.

    helper/.venv/bin/python helper/eval/vocabulary_eval.py [--split dev|held-out|fresh] [--weights 0,6]

Tune on dev, then check on held-out, whose sentences and voices tuning never saw, and finally once on fresh: the
held-out sentences in voices no choice has seen. Weight 0 is respelling alone. Per weight it prints:
- terms right: the share of the references' dictionary terms that come out spelled and cased exactly
- false hits: dictionary terms the output has more often than its reference; 30 of the sentences are traps for this
- errors: misses plus false hits, the number #3's tuning minimised
- WER, clips that lost their final punctuation (a boost that ends a sentence early), and mean time per clip

Clips are rendered once into helper/eval/clips/ (gitignored); per-clip results are appended to results.jsonl there.
Synthetic voices only, so expect lower numbers from a real voice and mic. The model is imported inside main(), so
another venv can reuse clips() and score() for a different model.
"""
import argparse
import json
import re
import statistics
import subprocess
import sys
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

EVAL = Path(__file__).resolve().parent
HELPER = EVAL.parent
CLIPS = EVAL / "clips"
sys.path.insert(0, str(EVAL))
sys.path.insert(0, str(HELPER))

from sentences import DICTIONARY, SENTENCES, VOICES, items  # noqa: E402


def clips(split: str) -> list[dict]:
    """The split's clips, rendering any that are missing with `say`."""
    CLIPS.mkdir(exist_ok=True)
    out, missing = [], []
    for id_, split_, _, ref, spoken, terms in items():
        if split_ != SENTENCES[split]:
            continue
        for voice in VOICES[split]:
            path = CLIPS / f"{id_}_{voice.split()[0]}.wav"  # "Reed (English (UK))" → j001_Reed.wav
            out.append({"id": id_, "voice": voice, "ref": ref, "terms": terms, "path": path})
            if not path.exists():
                missing.append(["say", "-v", voice, "-o", str(path), "--data-format=LEI16@16000", spoken])
    with ThreadPoolExecutor(8) as pool:
        for result in pool.map(lambda command: subprocess.run(command, capture_output=True), missing):
            if result.returncode:
                raise SystemExit(result.stderr.decode())
    for clip in out:
        with wave.open(str(clip["path"])) as w:
            clip["samples"] = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    return out


def count(term: str, text: str) -> int:
    return len(re.findall(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])", text))


def words(text: str) -> list[str]:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).split()


def edits(a: list[str], b: list[str]) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def score(clip: dict, text: str) -> dict:
    ref = clip["ref"]
    return {
        "terms": sum(count(t, ref) for t in set(clip["terms"])),
        "misses": sum(max(0, count(t, ref) - count(t, text)) for t in set(clip["terms"])),
        "false_hits": [t for t in DICTIONARY if count(t, text) > count(t, ref)],
        "word_errors": edits(words(ref), words(text)),
        "ref_words": len(words(ref)),
        "lost_end": ref.endswith(".") and not text.endswith((".", "?", "!")),
    }


def summarize(label: str, rows: list[dict]) -> str:
    misses = sum(r["misses"] for r in rows)
    false_hits = [t for r in rows for t in r["false_hits"]]
    wer = sum(r["word_errors"] for r in rows) / sum(r["ref_words"] for r in rows)
    right = 1 - misses / sum(r["terms"] for r in rows)
    return (f"{label:>12}: terms right {right:6.1%}  false hits {len(false_hits):2}"
            f"  errors {misses + len(false_hits):3}  WER {wer:5.1%}  lost end {sum(r['lost_end'] for r in rows)}"
            f"  mean {statistics.mean(r['ms'] for r in rows):5.1f} ms  {sorted(set(false_hits))}")


def main() -> None:
    import decoding
    import snap
    import speech

    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=list(VOICES), default="held-out")
    parser.add_argument("--weights", default=f"0,{decoding.BOOST_WEIGHT:g}",
                        help="comma-separated; 0 is respelling alone")
    args = parser.parse_args()
    weights = [float(w) for w in args.weights.split(",")]

    split = clips(args.split)
    model = speech.load(HELPER / "model")
    snap_table = snap.build(DICTIONARY)
    print(f"{args.split}: {len(split)} clips, {len(DICTIONARY)} terms", flush=True)
    for weight in weights:
        boost, build_ms = None, 0.0
        if weight:
            start = time.perf_counter()
            boost = decoding.boost_rows(model, {term: weight for term in DICTIONARY})
            build_ms = (time.perf_counter() - start) * 1000
            decoding.warm_up_boost(model)
        for clip in split[:5]:  # untimed: the steady state of a helper that has been running
            speech.transcribe(model, clip["samples"], True, boost)
        results = []
        for clip in split:
            start = time.perf_counter()
            text = snap.snap(speech.transcribe(model, clip["samples"], True, boost), snap_table)
            ms = (time.perf_counter() - start) * 1000
            results.append({"clip": clip["path"].name, "text": text, "ms": ms, **score(clip, text)})
        label = f"weight {weight:g}" if weight else "snap only"
        print(summarize(label, results) + (f"  (table {build_ms:.0f} ms)" if weight else ""), flush=True)
        with open(CLIPS / "results.jsonl", "a") as f:
            f.write(json.dumps({"split": args.split, "weight": weight, "rows": results}) + "\n")


if __name__ == "__main__":
    main()
