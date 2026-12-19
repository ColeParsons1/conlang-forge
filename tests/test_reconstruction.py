"""The comparative reconstruction engine: daughter lexicons in, proto-forms out.

These tests grade the engine the way the project is scored: against the
seeded proto-language. The two tie-break cases encode the epistemology
of the real comparative method — an unchanged daughter is the witness
that breaks the label ambiguity between *p and *f, and without one,
either label is a correct reconstruction.
"""

import os
import unittest

from conlang.evolution import LexEntry, build_ruleset, evolve, load_lexicon, load_ruleset
from conlang.phonemes import Inventory
from conlang.reconstruct import (Corpus, align, directional_cost, drop_non_cognates,
                                 feature_distance, reconstruct, score)

_RULES = os.path.join(os.path.dirname(__file__), os.pardir, "rules", "grimm.py")


def _lexicon(inventory, *forms):
    return [LexEntry("word%02d" % n, "r%d" % n, form, inventory.segment(form))
            for n, form in enumerate(forms, 1)]


def _family(proto, daughters, forms):
    """Daughters: [(name, [(rule name, rule text), ...] per generation)]."""
    inventory = Inventory()
    spec = [{"name": name, "generations": [[r for r in gen] for gen in gens]}
            for name, gens in daughters]
    ruleset = build_ruleset(proto, spec)
    return ruleset, evolve(ruleset, _lexicon(inventory, *forms))


class AlignmentTest(unittest.TestCase):

    def test_identical_words_align_positionwise(self):
        inv = Inventory()
        pairs = align(inv.segment("pater"), inv.segment("pater"), inv)
        self.assertEqual(pairs, [(0, 0), (1, 1), (2, 2), (3, 3), (4, 4)])

    def test_shifted_words_align_positionwise(self):
        inv = Inventory()
        pairs = align(inv.segment("pater"), inv.segment("faθar"), inv)
        self.assertEqual(pairs, [(0, 0), (1, 1), (2, 2), (3, 3), (4, 4)])

    def test_deletion_introduces_a_gap(self):
        inv = Inventory()
        pairs = align(inv.segment("dekom"), inv.segment("dkom"), inv)
        self.assertIn((1, None), pairs)
        self.assertEqual(len(pairs), 5)

    def test_feature_distance_ordering(self):
        inv = Inventory()
        self.assertEqual(feature_distance("p", "p", inv), 0.0)
        self.assertLess(feature_distance("p", "b", inv), feature_distance("p", "x", inv))
        self.assertEqual(feature_distance("p", "a", inv), 6.0)   # vowel vs consonant

    def test_lenition_cheaper_than_fortition(self):
        inv = Inventory()
        self.assertLess(directional_cost("p", "f", inv), directional_cost("f", "p", inv))
        self.assertLess(directional_cost("bʰ", "b", inv), directional_cost("b", "bʰ", inv))


class TieBreakTest(unittest.TestCase):

    FORMS = ("pater", "takom", "kutus", "pokto")

    def test_unchanged_daughter_reveals_the_proto(self):
        # Two daughters lenite p t k > f θ x; a third changes nothing.
        # Its evidence must break the p/f label ambiguity back to *p.
        _, evo = _family("Proto-Tie", [
            ("Alpha", [[("Shift", "p t k > f θ x")]]),
            ("Beta", [[("Shift", "p t k > f θ x")]]),
            ("Gamma", [[]]),
        ], self.FORMS)
        r = reconstruct(Corpus.from_evolution(evo), Inventory(), iterations=4)
        self.assertEqual("".join(r.words["word01"]), "pater")
        self.assertEqual("".join(r.words["word02"]), "takom")

    def test_without_a_witness_the_cheap_label_wins(self):
        # Every daughter lenites identically: *p and *f explain the data
        # equally, and the cheaper explanation is proto *f (no change at
        # all). Preferring *f here is correct, not a miss.
        _, evo = _family("Proto-Same", [
            ("Alpha", [[("Shift", "p t k > f θ x")]]),
            ("Beta", [[("Shift", "p t k > f θ x")]]),
        ], self.FORMS)
        r = reconstruct(Corpus.from_evolution(evo), Inventory(), iterations=4)
        self.assertEqual("".join(r.words["word01"]), "faθer")

    def test_unchanged_family_reconstructs_perfectly(self):
        _, evo = _family("Proto-Still", [
            ("Alpha", [[]]),
            ("Beta", [[]]),
        ], self.FORMS)
        r = reconstruct(Corpus.from_evolution(evo), Inventory(), iterations=4)
        s = score(r, evo)
        self.assertEqual(s["exact_rate"], 1.0)


class NonCognateTest(unittest.TestCase):

    def test_replacement_is_dropped_from_its_group(self):
        inv = Inventory()
        groups = {
            "salt": {"Alpha": inv.segment("sale"),
                     "Beta": inv.segment("sale"),
                     "Gamma": inv.segment("tuku")},
            "sky": {"Alpha": inv.segment("kelo"),
                    "Beta": inv.segment("kelo"),
                    "Gamma": inv.segment("kelo")},
        }
        kept = drop_non_cognates(groups, inv)
        self.assertEqual(sorted(kept["salt"]), ["Alpha", "Beta"])
        self.assertEqual(len(kept["sky"]), 3)

    def test_two_member_groups_are_never_dropped(self):
        inv = Inventory()
        groups = {"salt": {"Alpha": inv.segment("sale"),
                           "Beta": inv.segment("tuku")}}
        kept = drop_non_cognates(groups, inv)
        self.assertEqual(len(kept["salt"]), 2)


class GrimmRegressionTest(unittest.TestCase):
    """The pass/fail bar: the engine must not regress on the shipped family."""

    EXACT_FLOOR = 0.80      # current: 0.836
    RECOVERED_FLOOR = 0.80  # current: 0.836

    @classmethod
    def setUpClass(cls):
        cls.ruleset = load_ruleset(_RULES)
        cls.lexicon = load_lexicon(cls.ruleset.lexicon_path, cls.ruleset.inventory)
        cls.evo = evolve(cls.ruleset, cls.lexicon)
        cls.reconstruction = reconstruct(Corpus.from_evolution(cls.evo),
                                         cls.ruleset.inventory, iterations=4)
        cls.scored = score(cls.reconstruction, cls.evo)

    def test_exact_accuracy_above_the_bar(self):
        self.assertGreaterEqual(self.scored["exact_rate"], self.EXACT_FLOOR)

    def test_recovered_accuracy_above_the_bar(self):
        self.assertGreaterEqual(self.scored["recovered_rate"], self.RECOVERED_FLOOR)

    def test_recovered_never_below_exact(self):
        self.assertGreaterEqual(self.scored["recovered"], self.scored["exact"])

    def test_deterministic_given_the_same_lexicon(self):
        other = reconstruct(Corpus.from_evolution(self.evo),
                            self.ruleset.inventory, iterations=4)
        self.assertEqual(other.words, self.reconstruction.words)
        self.assertEqual(other.anchor, self.reconstruction.anchor)

    def test_corpora_carry_only_daughter_forms(self):
        # The engine's input is gloss -> segment list, nothing else: no
        # proto-forms, no roots, no rule metadata can leak through Corpus.
        corpus = Corpus.from_evolution(self.evo)
        for language in corpus:
            for gloss, segs in language.words.items():
                self.assertIsInstance(segs, list)
                self.assertTrue(all(isinstance(s, str) for s in segs))
        proto_forms = {e.gloss: e.proto for e in self.evo.etymologies}
        identical = [g for g, form in proto_forms.items()
                     if form == "".join(corpus[-1].words.get(g, []))]
        self.assertLess(len(identical), len(proto_forms) - 10)

    def test_engine_runs_fast(self):
        import time
        t0 = time.time()
        reconstruct(Corpus.from_evolution(self.evo), self.ruleset.inventory, iterations=4)
        self.assertLess(time.time() - t0, 30.0)


if __name__ == "__main__":
    unittest.main()
