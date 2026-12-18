import unittest

from conlang.phonemes import Inventory, SegmentError, parse_feature_spec


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.inv = Inventory()

    def test_segment_longest_match(self):
        self.assertEqual(self.inv.segment("bʰraːter"), ["bʰ", "r", "aː", "t", "e", "r"])
        self.assertEqual(self.inv.segment("gʷʰermos"), ["gʷʰ", "e", "r", "m", "o", "s"])
        self.assertEqual(self.inv.segment("tʃaka"), ["tʃ", "a", "k", "a"])

    def test_unknown_symbol(self):
        with self.assertRaises(SegmentError):
            self.inv.segment("paQa")

    def test_features_and_shift(self):
        self.assertTrue(self.inv["p"].matches({"manner": "stop", "voice": "voiceless"}))
        self.assertTrue(self.inv["aː"].matches({"type": "vowel", "long": True}))
        self.assertEqual(self.inv.shift("kʷ", {"manner": "fricative"}), "xʷ")
        self.assertEqual(self.inv.shift("t", {"voice": "voiced"}), "d")
        self.assertEqual(self.inv.shift("e", {"long": True}), "eː")
        self.assertIsNone(self.inv.shift("l", {"manner": "stop", "place": "glottal"}))

    def test_select_natural_class(self):
        spec = parse_feature_spec("[manner=stop,voice=voiced,aspirated=true]")
        self.assertEqual(self.inv.select(spec), ["bʰ", "dʰ", "gʰ", "gʷʰ"])

    def test_feature_spec_parsing(self):
        self.assertEqual(parse_feature_spec("[+long, height=high]"),
                         {"long": True, "height": "high"})
        with self.assertRaises(ValueError):
            parse_feature_spec("[colour=blue]", self.inv)
        with self.assertRaises(ValueError):
            parse_feature_spec("manner=stop")


if __name__ == "__main__":
    unittest.main()
