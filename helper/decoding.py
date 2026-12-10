"""Nano's greedy decoding with the vocabulary boost. mlx-audio's `Model.generate` picks each token inline, with no hook
for adding to the scores, so this owns the loop.

Copied from mlx-audio's `cohere_asr_v2.Model.generate` at the commit requirements.txt pins, minus word timestamps and
the joiner for Chinese and Japanese, which an English-only helper never uses. It calls the model's own pieces, some of
them private (`_frontend`, `_tokenizer`), so recheck it on any mlx-audio bump. With no vocabulary it must give
`generate()`'s segments word for word; tests/integration_speech.py checks that.
"""
import re

import mlx.core as mx
import mlx.nn as nn
import numpy as np
from tokenizers import Tokenizer

from boost_table import BoostTable

# generate()'s default.
MAX_TOKENS = 1024
# Chunks of up to 35 s, each cut at the quietest 0.1 s window in its last 5 s, as generate() splits.
CHUNK_SECONDS, SEARCH_SECONDS, WINDOW = 35, 5, 1600
BYTE_TOKEN = re.compile(r"<0x([0-9A-F]{2})>")
# The bonus a term earns in log-probability units, the same for every term. Tuned with eval/vocabulary_eval.py: dev's
# fewest misses plus false hits was at 12, but held-out voices got 9 false hits there ("fallow" became Fallow) and one
# already at 8. 6 is the highest weight with none.
BOOST_WEIGHT = 6.0


def token_texts(tokenizer: Tokenizer) -> list[str]:
    """What each token types, by id, for BoostTable. Special tokens type nothing: the transcript skips them, and a term
    spelling their name ("en" for <|en|>) must not boost them. A byte-fallback token types its character when that is
    printable ASCII, since Nano has no other token for "#", "@", "_" and a few more; any other byte types nothing."""
    special = tokenizer.get_added_tokens_decoder()
    texts = []
    for i in range(tokenizer.get_vocab_size()):
        token = tokenizer.id_to_token(i)
        byte = BYTE_TOKEN.fullmatch(token)
        if i in special:
            texts.append("")
        elif byte:
            code = int(byte.group(1), 16)
            texts.append(chr(code) if 0x20 <= code <= 0x7E else "")
        else:
            texts.append(token)
    return texts


class BoostRows:
    """A table's rows as MLX arrays, converted on first use by the thread that transcribes. It's built on the
    vocabulary thread, which must create no MLX arrays: MLX streams belong to a thread, and using an array from another
    one fails with "There is no Stream(gpu, …) in current thread"."""

    def __init__(self, table: BoostTable):
        self.table = table
        self._rows: dict = {}

    def __call__(self, state) -> mx.array:
        row = self._rows.get(state)
        if row is None:
            row = self._rows[state] = mx.array(self.table.row(state))
        return row


def boost_rows(model, weights: dict[str, float]) -> BoostRows:
    """Every row the vocabulary can need, built ahead. Makes no MLX arrays, so it can run on any thread."""
    table = BoostTable(weights, token_texts(model._tokenizer))
    table.build_all()
    return BoostRows(table)


def warm_up_boost(model) -> None:
    """Compiles the boosted step's kernels at startup; otherwise the first dictation after the vocabulary loads pays
    for it."""
    width = model.config.vocab_size
    mx.eval(_boosted(mx.zeros((1, width)), mx.zeros(width)))


def _boosted(logits: mx.array, row: mx.array) -> mx.array:
    # The bonus is in log-probability units; softmax ignores shifts, so this keeps the plain argmax otherwise.
    return nn.log_softmax(logits.astype(mx.float32), axis=-1) + row


def transcribe(model, samples: np.ndarray, language: str, transcript_mode: str, rows: BoostRows | None) -> list[str]:
    """Each chunk's text, as generate()'s segments hold it."""
    waveform = model._frontend._normalize_waveform(mx.array(samples, dtype=mx.float32))
    if waveform.size == 0:
        return []
    prompt = model.prompt_tokens(language, transcript_mode)
    budget = min(MAX_TOKENS, model.config.decoder_config.get("max_position_embeddings", 4096) - len(prompt))
    chunk, search = CHUNK_SECONDS * model.sample_rate, SEARCH_SECONDS * model.sample_rate
    texts, position = [], 0
    while position < len(waveform):
        end = min(position + chunk, len(waveform))
        if end < len(waveform):
            end = min(range(end - search, end - WINDOW, WINDOW),
                      key=lambda i: float(mx.mean(waveform[i : i + WINDOW] ** 2).item()))
        texts.append(_decode_chunk(model, waveform[position:end], prompt, budget, rows))
        position = end
    return texts


def _decode_chunk(model, chunk: mx.array, prompt: list[int], budget: int, rows: BoostRows | None) -> str:
    features, lengths = model._frontend([chunk])
    features = features.astype(model.model["encoder"].subsampler.layers[0].weight.dtype)
    encoded, valid, _ = model.encode(features, lengths)
    memory = model.model["decoder"].proj(encoded)
    cache, ids, tokens = model.make_cache(), mx.array([prompt]), []
    # Each chunk starts from a fresh prompt, so a term can't carry over from the last one.
    state = rows.table.start if rows is not None else None
    for _ in range(budget):
        logits = model.decode(ids, memory, valid, cache)[:, -1]
        if rows is not None:
            logits = _boosted(logits, rows(state))
        next_token = mx.argmax(logits, axis=-1)
        token = int(next_token.item())
        if token == model.config.eos_token_id:
            break
        tokens.append(token)
        if rows is not None:
            state = rows.table.advance(state, token)
        ids = next_token[:, None]
    return model._tokenizer.decode(tokens, skip_special_tokens=True).strip()
