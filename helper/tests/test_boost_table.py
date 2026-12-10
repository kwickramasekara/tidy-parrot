"""BoostTable must give exactly the rows parakeet-mlx's own tabulate() gives, for every state the decoder can reach.

BoostTableTests uses a small made-up token list. NanoTokenTests uses Nano's real tokens from helper/model/tokenizer.json
(make setup downloads it), without loading the model:  cd helper && .venv/bin/python -m unittest discover -s tests -t .
"""
import string
import unittest
from pathlib import Path

import numpy as np
from parakeet_mlx import boost
from tokenizers import Tokenizer

import decoding
from boost_table import BoostTable

TOKENIZER = Path(__file__).resolve().parent.parent / "model" / "tokenizer.json"

TERMS = {term: 6.0 for term in ["React", "React Native", "Next.js", "PostHog", "ast-grep", "Fallow", "i18next", "C#"]}
# Word starts ("▁…"), word pieces, and every single character, like a real BPE vocabulary. "" is a token that types
# nothing, as a special token does.
PIECES = ["▁React", "▁Re", "act", "▁Native", "▁Next", ".", "js", "▁Post", "Hog", "▁post", "hog", "▁ast", "-",
          "grep", "▁Fall", "ow", "▁fallow", "▁i", "18", "next", "▁the", "▁quick", "ly", "▁C", "#", "▁", "'s", ",", "?",
          ""]
VOCABULARY = list(dict.fromkeys(PIECES + [f"▁{c}" for c in string.ascii_letters] + list(string.printable.strip())))


class BoostTableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.table = BoostTable(TERMS, VOCABULARY)
        cls.states = cls.table.build_all()
        # staticmethod: the lru_cache wrapper would otherwise bind like a method.
        cls.stock = staticmethod(boost.tabulate(boost.lift(boost.words(TERMS), VOCABULARY), len(VOCABULARY)))

    def test_every_reachable_state_matches_the_stock_builder(self):
        self.assertGreater(self.states, 20)
        self.assertEqual(len(self.table.rows), self.states)
        for state, row in self.table.rows.items():
            with self.subTest(state=state):
                self.assertEqual(row.dtype, np.float32)  # float64 would double the table's memory
                np.testing.assert_allclose(row, np.array(self.stock(state)), rtol=0, atol=1e-5)

    def test_build_all_covers_every_state_a_token_sequence_can_reach(self):
        state = self.table.start
        pieces = ["▁React", "▁Native", "▁Next", ".", "js", "▁Post", "Hog", "▁ast", "-", "grep", "▁C", "#"]
        for piece in pieces:
            state = self.table.advance(state, VOCABULARY.index(piece))
            self.assertIn(state, self.table.rows)

    def test_continuing_a_term_scores_higher_than_leaving_it(self):
        state = self.table.advance(self.table.start, VOCABULARY.index("▁Post"))
        row = self.table.row(state)
        self.assertGreater(row[VOCABULARY.index("Hog")], row[VOCABULARY.index("hog")])

    def test_no_terms_means_no_bonus(self):
        table = BoostTable({}, VOCABULARY)
        self.assertEqual(table.build_all(), 2)  # the start state and the after-a-word state
        for row in table.rows.values():
            self.assertFalse(row.any())


@unittest.skipUnless(TOKENIZER.exists(), "needs helper/model/tokenizer.json; run make setup")
class NanoTokenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tokenizer = Tokenizer.from_file(str(TOKENIZER))
        cls.texts = decoding.token_texts(cls.tokenizer)
        # Tokens that must never take a bonus: every special token, end-of-text included, and the byte-fallback tokens
        # that aren't a printable ASCII character.
        cls.silent = [i for i, text in enumerate(cls.texts) if text == ""]

    def ids(self, text: str) -> list[int]:
        return self.tokenizer.encode(text, add_special_tokens=False).ids

    def test_each_token_types_its_text(self):
        token = self.tokenizer.token_to_id
        self.assertEqual(len(self.texts), 16_384)
        self.assertEqual(self.texts[self.ids("the")[0]], "▁the")
        self.assertEqual(self.texts[token("<0x23>")], "#")  # "#" has no token of its own
        for special in ["<unk>", "<pad>", "<|endoftext|>", "<|en|>", "<|pnc|>", "<|clean|>"]:
            self.assertEqual(self.texts[token(special)], "", special)
        for unprintable in ["<0x0A>", "<0x7F>", "<0xC3>"]:  # a newline, DEL, half of a UTF-8 character
            self.assertEqual(self.texts[token(unprintable)], "", unprintable)
        self.assertEqual(len(self.silent), 255 + 256 - 95)  # specials + bytes − printable ASCII bytes

    def test_special_and_unprintable_byte_tokens_never_take_a_bonus(self):
        # Terms that spell a special token's name: without blanking, "en" would boost <|en|> by the full weight.
        terms = ["en", "pnc", "unk", "pad", "0x41", "endoftext", "nospeech", "React"]
        table = BoostTable({term: 6.0 for term in terms}, self.texts)
        table.build_all()
        for state, row in table.rows.items():
            with self.subTest(state=state):
                self.assertFalse(row[self.silent].any())

    def test_a_broken_term_resets_the_state(self):
        table = BoostTable({"PostHog": 6.0}, self.texts)
        the = self.ids("the")[0]
        state = table.start
        for token in self.ids("PostHog")[:2]:  # ▁P, ost
            state = table.advance(state, token)
        self.assertLess(table.row(state)[the], 0)  # leaving a half-typed term gives back its bonus
        self.assertEqual(table.advance(state, the), table.advance(table.start, the))

    def test_every_reachable_state_matches_the_stock_builder(self):
        weights = {term: 6.0 for term in ["PostHog", "C#", "Next.js", "en"]}
        table = BoostTable(weights, self.texts)
        states = table.build_all()
        self.assertGreater(states, 10)
        stock = boost.tabulate(boost.lift(boost.words(weights), self.texts), len(self.texts))
        for state, row in table.rows.items():
            with self.subTest(state=state):
                np.testing.assert_allclose(row, np.array(stock(state)), rtol=0, atol=1e-5)


if __name__ == "__main__":
    unittest.main()
