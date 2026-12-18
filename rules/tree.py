"""A branching family: one daughter splits into two granddaughters.

Proto-Aurelic > Westmark, which undergoes Grimm's law. Westmark then splits:

* Lowmark  - inherits Westmark's chain, then voices fricatives between vowels
             and loses final vowels; it also replaces two inherited words.
* Highmark - inherits Westmark's chain, then shifts its fricatives
             ("High German"-style) and turns final m into n.

A daughter with "parent" runs the parent's whole chain first, so Lowmark and
Highmark share Westmark's generations and differ only after the split.

    python3 -m conlang evolve --rules rules/tree.py --out tree.html
"""

PROTO = "Proto-Aurelic"
LEXICON = "../data/proto_lexicon.tsv"

CLASSES = {
    "T": "p t k kʷ",
    "D": "b d g gʷ",
    "A": "bʰ dʰ gʰ gʷʰ",
}

DAUGHTERS = [
    {
        "name": "Westmark",
        "description": "Grimm's law as a chain shift.",
        "romanize": {"θ": "th", "x": "h", "xʷ": "hw", "kʷ": "kw", "ð": "dh"},
        "generations": [
            [
                ("Grimm I: stops spirantize", "p t k kʷ > f θ x xʷ // s_, T_, D_"),
                ("Grimm II: voiced stops devoice", "D > p t k kʷ"),
                ("Grimm III: aspirates deaspirate", "A > b d g gʷ"),
            ],
        ],
    },
    {
        "name": "Lowmark",
        "parent": "Westmark",
        "description": "Westmark's child: fricative voicing and apocope.",
        # Lexical replacement: after generation 2 the inherited words for
        # "dog" and "horse" are swapped for new coinages. Replaced words drop
        # out of their cognate sets.
        "replacements": [
            (2, "dog", "rakka", "taboo replacement"),
            (2, "horse", "mear", "borrowing"),
        ],
        "generations": [
            [
                ("Fricatives voice between vowels", "f θ x s > v ð ɣ z / V_V"),
                ("Apocope of short final vowels", "a e i o u > ∅ / VC_#"),
            ],
        ],
    },
    {
        "name": "Highmark",
        "parent": "Westmark",
        "description": "Westmark's child: consonant shift.",
        "romanize": {"ts": "z"},
        "generations": [
            [
                # "two" keeps its old t: a lexical exception to the shift.
                ("Second shift: t affricates", "t > ts / #_, C_", {"exempt": ["two"]}),
                ("Final m becomes n", "m > n / _#"),
            ],
        ],
    },
]
