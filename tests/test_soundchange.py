import unittest

from conlang.phonemes import Inventory
from conlang.soundchange import Rule, RuleError, apply_rules

INV = Inventory()
CLASSES = {"T": "p t k kʷ", "F": "f θ x xʷ", "E": "e i eː iː"}


def change(rule, *words, classes=CLASSES):
    r = Rule.parse(rule, INV, classes)
    return [r.apply_word(w) for w in words]


class NotationTests(unittest.TestCase):
    def test_before_vowel(self):
        # "p > f / _V": only a p followed by a vowel changes.
        self.assertEqual(change("p > f / _V", "pata", "apt", "ap"), ["fata", "apt", "ap"])

    def test_word_initial_boundary(self):
        # "k > tʃ / #_": only the first k of the word.
        self.assertEqual(change("k > tʃ / #_", "kakak", "akka"), ["tʃakak", "akka"])

    def test_word_final_boundary(self):
        self.assertEqual(change("s > ∅ / _#", "sasas"), ["sasa"])
        self.assertEqual(change("s > h / #_V", "sasas", "stas"), ["hasas", "stas"])

    def test_deletion_between_contexts(self):
        # "e > ∅ / VC_CV": syncope of a medial e between single consonants.
        self.assertEqual(change("e > ∅ / VC_CV", "aketa", "keta", "akteta", "aketta"),
                         ["akta", "keta", "akteta", "aketta"])

    def test_intervocalic(self):
        self.assertEqual(change("t > d / V_V", "atata", "tat"), ["adada", "tat"])

    def test_unconditioned(self):
        self.assertEqual(change("o > a", "domos"), ["damas"])

    def test_parallel_lists(self):
        self.assertEqual(change("p t k > f θ x", "patak"), ["faθax"])

    def test_class_to_list_and_class_to_class(self):
        self.assertEqual(change("T > b d g gʷ", "tapakʷa"), ["dabagʷa"])
        self.assertEqual(change("T > F / V_", "apatakʷa"), ["afaθaxʷa"])

    def test_single_replacement_for_many_targets(self):
        self.assertEqual(change("bʰ dʰ > f / #_", "bʰera", "dʰura", "abʰa"),
                         ["fera", "fura", "abʰa"])

    def test_sequence_target(self):
        self.assertEqual(change("ns > s", "mens", "nasa"), ["mes", "nasa"])

    def test_feature_bundles(self):
        # t is alveolar, so its fricative counterpart is s (θ is dental).
        self.assertEqual(change("[manner=stop,voice=voiceless] > [manner=fricative]", "pataka"),
                         ["ɸasaxa"])
        self.assertEqual(change("[type=vowel,long=false] > [long=true] / _#", "domo"), ["domoː"])

    def test_exceptions(self):
        # Grimm-style: no spirantization after s or after another stop.
        self.assertEqual(change("p t k kʷ > f θ x xʷ // s_, T_", "nokʷtis", "spak", "pata"),
                         ["noxʷtis", "spax", "faθa"])

    def test_multiple_environments(self):
        self.assertEqual(change("p > ∅ / #_, V_V", "papap", "apa"), ["aap", "aa"])

    def test_optional_elements(self):
        # "_(C)#": the vowel is final, or followed by one final consonant.
        self.assertEqual(change("e > i / _(C)#", "pate", "pates", "patest", "epa"),
                         ["pati", "patis", "patest", "epa"])
        # Two optional groups expand to every combination.
        self.assertEqual(change("a > o / #(C)(C)_", "a", "ta", "sta", "stra"),
                         ["o", "to", "sto", "stra"])
        # Optional elements also work in exceptions.
        self.assertEqual(change("t > d // _(V)#", "tat", "ata", "tatat"),
                         ["dat", "ata", "dadat"])

    def test_feature_defined_classes(self):
        classes = {"S": "[manner=stop,voice=voiceless,place=bilabial]",
                   "Z": "[manner=fricative,voice=voiced]"}
        # A feature class works in environments ...
        self.assertEqual(change("a > e / _Z", "aza", "asa", "ava", classes=classes),
                         ["eza", "asa", "eva"])
        # ... and as a target.
        self.assertEqual(change("S > ɸ", "papa", classes=classes), ["ɸaɸa"])
        with self.assertRaises(RuleError):
            Rule.parse("a > e / _Q", INV, {"Q": "[manner=click]"})
        with self.assertRaises(RuleError):
            Rule.parse("a > e / _Q", INV, {"Q": "[colour=red]"})

    def test_bad_optional_groups(self):
        for bad in ("e > i / _(C#", "e > i / _C)#", "e > i / (_)C", "e > i / _()#"):
            with self.assertRaises(RuleError, msg=bad):
                Rule.parse(bad, INV, CLASSES)

    def test_insertion(self):
        self.assertEqual(change("∅ > e / #_sC", "stal", "sal"), ["estal", "sal"])

    def test_simultaneous_application(self):
        # Contexts are read from the input: both t's see the original vowels.
        self.assertEqual(change("a > ∅ / t_t", "tatat"), ["ttt"])

    def test_front_vowel_class(self):
        self.assertEqual(change("k > tʃ / _E", "keki", "kaku"), ["tʃetʃi", "kaku"])

    def test_bad_rules(self):
        for bad in ["p f", "p > ", "p t > f θ x", "p > f / V", "p > f / _V_", "Q > p",
                    "p > f / V#_", "T > b d", "p > f // "]:
            with self.assertRaises(RuleError, msg=bad):
                Rule.parse(bad, INV, CLASSES)


class OrderTests(unittest.TestCase):
    GRIMM = ["p t k kʷ > f θ x xʷ // s_, T_", "b d g gʷ > p t k kʷ", "bʰ dʰ gʰ gʷʰ > b d g gʷ"]

    def run_chain(self, rules, word):
        parsed = [Rule.parse(r, INV, CLASSES) for r in rules]
        final, trace = apply_rules(parsed, INV.segment(word))
        return "".join(final), trace

    def test_rule_order_matters(self):
        forward, _ = self.run_chain(self.GRIMM, "bʰraːter")
        backward, _ = self.run_chain(list(reversed(self.GRIMM)), "bʰraːter")
        self.assertEqual(forward, "braːθer")
        # Reversed, the aspirate is fed all the way down the chain.
        self.assertEqual(backward, "fraːθer")
        self.assertNotEqual(forward, backward)

    def test_exempt_words_skip_a_rule(self):
        rule = Rule.parse("p > f", INV, CLASSES, exempt=["father"])
        self.assertEqual(apply_rules([rule], ["p", "a"], gloss="father")[0], ["p", "a"])
        self.assertEqual(apply_rules([rule], ["p", "a"], gloss="foot")[0], ["f", "a"])
        self.assertEqual(apply_rules([rule], ["p", "a"])[0], ["f", "a"])

    def test_trace_records_only_fired_rules(self):
        final, trace = self.run_chain(self.GRIMM, "dekom")
        self.assertEqual(final, "texom")
        self.assertEqual([r.text for r, _, _ in trace], self.GRIMM[:2])
        self.assertEqual("".join(trace[0][1]), "dekom")
        self.assertEqual("".join(trace[0][2]), "dexom")


if __name__ == "__main__":
    unittest.main()
