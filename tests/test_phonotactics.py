import unittest

from conlang.phonemes import Inventory
from conlang.phonotactics import Phonotactics, PhonotacticsError, expand_template

INV = Inventory()


def grammar():
    return Phonotactics(
        ["CV", "CVC", "V", "SLV"],
        classes={"C": "t k p m n s l r w j", "V": "a e i o u", "S": "p t k", "L": "r l"},
        banned=["ji", "wu", "tl"], syllables=(1, 3))


class FeatureClassTests(unittest.TestCase):
    def test_feature_bundle_classes(self):
        ph = Phonotactics(["SV"], classes={"S": "[manner=stop,voice=voiceless,aspirated=false]",
                                           "V": "a i u"}, inventory=INV)
        self.assertEqual(ph.classes["S"], ["p", "t", "k", "kʷ", "ʔ"])
        self.assertTrue(ph.is_valid("ta"))
        self.assertFalse(ph.is_valid("da"))
        for word in ph.generate_words(20, seed=1):
            self.assertIn(INV.segment(word)[0], ph.classes["S"])
        with self.assertRaises(PhonotacticsError):
            Phonotactics(["SV"], classes={"S": "[manner=click]"}, inventory=INV)


class TemplateTests(unittest.TestCase):
    def test_expand_optional_parts(self):
        self.assertEqual(expand_template("(C)V(C)"), ["V", "CV", "VC", "CVC"])
        self.assertEqual(expand_template("CV"), ["CV"])

    def test_undefined_class(self):
        with self.assertRaises(PhonotacticsError):
            Phonotactics(["CVQ"])

    def test_syllabify(self):
        p = grammar()
        self.assertEqual(p.syllabify(INV.segment("tata")), [["t", "a"], ["t", "a"]])
        self.assertEqual(p.syllabify(INV.segment("pratak")),
                         [["p", "r", "a"], ["t", "a", "k"]])
        self.assertIsNone(p.syllabify(INV.segment("ttt")))


class ValidationTests(unittest.TestCase):
    def test_violations_detected(self):
        p = grammar()
        self.assertTrue(p.is_valid("kami"))
        self.assertFalse(p.is_valid("kamst"))      # no template fits "mst"
        self.assertFalse(p.is_valid("jika"))       # banned "ji"
        self.assertFalse(p.is_valid("tlaka"))      # banned "tl"
        self.assertFalse(p.is_valid("kakka"))      # geminate
        self.assertFalse(p.is_valid("tatatata"))   # 4 syllables > 3
        self.assertFalse(p.is_valid("bata"))       # b is not in C

    def test_generated_words_never_violate(self):
        p = grammar()
        words = p.generate_words(3000, seed=11)
        self.assertEqual(len(words), len(set(words)))
        for w in words:
            segs = INV.segment(w)
            self.assertEqual(p.violations(segs), [], w)
            for ban in ("ji", "wu", "tl"):
                self.assertNotIn(ban, w)
            self.assertTrue(1 <= len(p.syllabify(segs)) <= 3)

    def test_generation_is_deterministic(self):
        p = grammar()
        self.assertEqual(p.generate_words(200, seed=5), p.generate_words(200, seed=5))
        self.assertNotEqual(p.generate_words(50, seed=5), p.generate_words(50, seed=6))

    def test_frequency_weighting(self):
        p = Phonotactics(["CV"], classes={"C": "t k p m", "V": "a i"}, syllables=(1, 1),
                         no_geminates=False)
        words = p.generate_words(8, seed=1, unique=True)
        self.assertEqual(len(words), 8)   # all CV combinations
        import random
        rng = random.Random(0)
        firsts = [p.generate(rng)[0] for _ in range(2000)]
        self.assertGreater(firsts.count("t"), firsts.count("m"))


if __name__ == "__main__":
    unittest.main()
