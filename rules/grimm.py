"""A Grimm's-law-flavoured family tree for Proto-Aurelic.

Three daughters descend from one proto-language over three generations:

* Northwind - the "Germanic" branch. Generation 1 is Grimm's law as a
  chain shift: voiceless stops become fricatives, then voiced stops
  devoice, then aspirates lose their aspiration. The order matters: run
  it backwards and every series collapses into fricatives.
  Generation 2 adds a Verner-like voicing of fricatives between vowels
  and the o > a merger; generation 3 brings syncope, palatalization of
  initial k, rhotacism and final-s loss.
* Southmarch - the "Celtic/Italic" branch: initial aspirates become
  fricatives, initial and intervocalic p is lost *before* kʷ > p (so the
  new p survives), long e raises to i.
* Eastreach - the "Indo-Iranian" branch: velars palatalize before front
  vowels, *then* e and o merge into a (the law of palatals), and s
  retracts after r, u, i, k (the RUKI rule) before becoming h initially.

Each daughter also carries a "romanize" table, an orthography profile that
maps segments to spellings (shown by ``evolve --spell`` and in the report).

Rule notation is documented in conlang/soundchange.py.
"""

PROTO = "Proto-Aurelic"
LEXICON = "../data/proto_lexicon.tsv"

CLASSES = {
    "T": "p t k kʷ",              # voiceless stops
    "D": "b d g gʷ",              # plain voiced stops
    "A": "bʰ dʰ gʰ gʷʰ",          # aspirates
    "E": "e i eː iː",             # front vowels
    "K": "r u uː i iː k",         # RUKI triggers
    "N": "m n",                   # nasals
}

DAUGHTERS = [
    {
        "name": "Northwind",
        "description": "Germanic-flavoured: Grimm's law, Verner voicing, rhotacism.",
        # Old-English-ish spelling: thorn and eth, doubled long vowels.
        "romanize": {"θ": "þ", "ð": "ð", "x": "h", "xʷ": "hw", "ɣ": "g", "kʷ": "kw",
                     "tʃ": "c", "j": "y", "eː": "ee", "oː": "oo"},
        "generations": [
            [
                ("Grimm I: stops spirantize", "p t k kʷ > f θ x xʷ // s_, T_, D_"),
                ("Grimm II: voiced stops devoice", "D > p t k kʷ"),
                ("Grimm III: aspirates deaspirate", "A > b d g gʷ"),
            ],
            [
                ("Verner: fricatives voice between vowels", "f θ x s > β ð ɣ z / V_V"),
                ("Long a rounds", "aː > oː"),
                ("Short o unrounds", "o > a"),
                ("Final m becomes n", "m > n / _#"),
            ],
            [
                ("Syncope of medial e", "e > ∅ / VC_CV"),
                ("Initial k palatalizes before front vowels", "k > tʃ / #_E"),
                ("Rhotacism of z", "z > r / V_"),
                ("Final s is lost", "s > ∅ / V_#"),
                ("β hardens to v", "β > v"),
                ("Labiovelar fricative loses rounding", "xʷ > h / #_"),
            ],
        ],
    },
    {
        "name": "Southmarch",
        "description": "Celtic/Italic-flavoured: initial aspirates to fricatives, p-loss before kʷ > p.",
        # Latin-ish spelling: long vowels with macrons, c for k.
        "romanize": {"k": "c", "aː": "ā", "iː": "ī", "oː": "ō", "j": "i", "w": "u"},
        "generations": [
            [
                ("Initial bʰ, dʰ become f", "bʰ dʰ > f f / #_"),
                ("Initial gʰ becomes h", "gʰ > h / #_"),
                ("Remaining aspirates deaspirate", "A > b d g gʷ"),
            ],
            [
                ("Celtic p-loss", "p > ∅ / #_, V_V"),
                ("P-Celtic: kʷ becomes p", "kʷ > p"),
                ("gʷ becomes b", "gʷ > b"),
            ],
            [
                ("Long e raises", "eː > iː"),
                ("Initial s becomes h before vowels", "s > h / #_V"),
                ("Final o raises", "o > u / _C#"),
                ("Final m is lost", "m > ∅ / V_#"),
            ],
        ],
    },
    {
        "name": "Eastreach",
        "description": "Indo-Iranian-flavoured: law of palatals, vowel merger, RUKI.",
        # Sanskrit-style transliteration.
        "romanize": {"tʃ": "c", "dʒ": "j", "ʃ": "ṣ", "j": "y", "w": "v", "aː": "ā"},
        "generations": [
            [
                ("Palatalization before front vowels", "k g gʰ > tʃ dʒ dʒ / _E"),
                ("Labiovelars delabialize", "kʷ gʷ gʷʰ > k g gʰ"),
            ],
            [
                ("Short e, o merge into a", "e o > a a"),
                ("Long e, o merge into aː", "eː oː > aː aː"),
                ("RUKI: s retracts", "s > ʃ / K_"),
            ],
            [
                ("Initial s becomes h", "s > h / #_V"),
                ("Aspirates lose aspiration", "A > b d g gʷ"),
                ("Final s weakens to h", "s > h / _#"),
            ],
        ],
    },
]

# What every Proto-Aurelic form must obey; `python3 -m conlang check` audits
# the seed lexicon against it. Up to two consonants at either edge of a
# syllable, no doubled segments.
PROTO_PHONOTACTICS = {
    "templates": ["(C)(C)V(C)(C)"],
    "syllables": [1, 4],
    "no_geminates": True,
}

# Phonotactics used by `python3 -m conlang generate` for fresh roots.
PHONOTACTICS = {
    "templates": ["CV", "CVC", "V", "SLV", "SLVC"],
    "classes": {
        "C": "t k p m n s r l w j d g b",
        "V": "a e o i u aː eː",
        "S": "p t k b d g",
        "L": "r l",
    },
    "banned": ["ji", "wu", "tl", "dl"],
    "syllables": [1, 3],
}
