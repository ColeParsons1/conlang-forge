"""Feature-based IPA phoneme inventory and word segmentation.

Every phoneme is a symbol plus a feature dict. Consonants carry
``place``, ``manner``, ``voice`` and ``aspirated``; vowels carry
``height``, ``back``, ``round`` and ``long``. Features let sound-change
rules talk about natural classes ("[manner=stop,voice=voiceless]") and
transform segments ("[manner=fricative]") instead of listing symbols.
"""


class SegmentError(ValueError):
    """A word contains characters that are not in the inventory."""


class Phoneme:
    __slots__ = ("symbol", "features")

    def __init__(self, symbol, **features):
        self.symbol = symbol
        self.features = features

    @property
    def is_vowel(self):
        return self.features.get("type") == "vowel"

    @property
    def is_consonant(self):
        return self.features.get("type") == "consonant"

    def matches(self, spec):
        """True if every feature in `spec` has the same value here."""
        return all(self.features.get(k) == v for k, v in spec.items())

    def __repr__(self):
        return "Phoneme(%r)" % self.symbol


def _c(symbol, place, manner, voice, aspirated=False):
    return Phoneme(symbol, type="consonant", place=place, manner=manner,
                   voice=voice, aspirated=aspirated)


def _v(symbol, height, back, round_, long_=False):
    return Phoneme(symbol, type="vowel", height=height, back=back,
                   round=round_, long=long_)


def _default_phonemes():
    cons = [
        # stops
        _c("p", "bilabial", "stop", "voiceless"),
        _c("b", "bilabial", "stop", "voiced"),
        _c("bʰ", "bilabial", "stop", "voiced", True),
        _c("t", "alveolar", "stop", "voiceless"),
        _c("d", "alveolar", "stop", "voiced"),
        _c("dʰ", "alveolar", "stop", "voiced", True),
        _c("k", "velar", "stop", "voiceless"),
        _c("g", "velar", "stop", "voiced"),
        _c("gʰ", "velar", "stop", "voiced", True),
        _c("kʷ", "labiovelar", "stop", "voiceless"),
        _c("gʷ", "labiovelar", "stop", "voiced"),
        _c("gʷʰ", "labiovelar", "stop", "voiced", True),
        _c("ʔ", "glottal", "stop", "voiceless"),
        # fricatives
        _c("ɸ", "bilabial", "fricative", "voiceless"),
        _c("β", "bilabial", "fricative", "voiced"),
        _c("f", "labiodental", "fricative", "voiceless"),
        _c("v", "labiodental", "fricative", "voiced"),
        _c("θ", "dental", "fricative", "voiceless"),
        _c("ð", "dental", "fricative", "voiced"),
        _c("s", "alveolar", "fricative", "voiceless"),
        _c("z", "alveolar", "fricative", "voiced"),
        _c("ʃ", "postalveolar", "fricative", "voiceless"),
        _c("ʒ", "postalveolar", "fricative", "voiced"),
        _c("x", "velar", "fricative", "voiceless"),
        _c("ɣ", "velar", "fricative", "voiced"),
        _c("xʷ", "labiovelar", "fricative", "voiceless"),
        _c("ɣʷ", "labiovelar", "fricative", "voiced"),
        _c("h", "glottal", "fricative", "voiceless"),
        # affricates
        _c("ts", "alveolar", "affricate", "voiceless"),
        _c("dz", "alveolar", "affricate", "voiced"),
        _c("tʃ", "postalveolar", "affricate", "voiceless"),
        _c("dʒ", "postalveolar", "affricate", "voiced"),
        # sonorants
        _c("m", "bilabial", "nasal", "voiced"),
        _c("n", "alveolar", "nasal", "voiced"),
        _c("ŋ", "velar", "nasal", "voiced"),
        _c("l", "alveolar", "lateral", "voiced"),
        _c("r", "alveolar", "trill", "voiced"),
        _c("w", "labiovelar", "approximant", "voiced"),
        _c("j", "palatal", "approximant", "voiced"),
    ]
    vowels = []
    for sym, height, back, rnd in [
        ("i", "high", "front", False), ("y", "high", "front", True),
        ("u", "high", "back", True), ("e", "mid", "front", False),
        ("ø", "mid", "front", True), ("o", "mid", "back", True),
        ("ə", "mid", "central", False), ("æ", "low", "front", False),
        ("a", "low", "central", False), ("ɑ", "low", "back", False),
    ]:
        vowels.append(_v(sym, height, back, rnd))
        vowels.append(_v(sym + "ː", height, back, rnd, True))
    return cons + vowels


class Inventory:
    """A set of phonemes with feature lookup and greedy segmentation."""

    def __init__(self, phonemes=None):
        self.phonemes = {}
        for ph in (phonemes if phonemes is not None else _default_phonemes()):
            self.phonemes[ph.symbol] = ph
        self._by_length = sorted(self.phonemes, key=len, reverse=True)
        self._max_len = max(len(s) for s in self.phonemes)

    def __contains__(self, symbol):
        return symbol in self.phonemes

    def __getitem__(self, symbol):
        return self.phonemes[symbol]

    def __len__(self):
        return len(self.phonemes)

    def segment(self, word):
        """Split a word into phoneme symbols, longest match first.

        >>> Inventory().segment("bʰraːter")
        ['bʰ', 'r', 'aː', 't', 'e', 'r']
        """
        out = []
        i = 0
        while i < len(word):
            for size in range(min(self._max_len, len(word) - i), 0, -1):
                chunk = word[i:i + size]
                if chunk in self.phonemes:
                    out.append(chunk)
                    i += size
                    break
            else:
                raise SegmentError("cannot segment %r at %r" % (word, word[i:]))
        return out

    def select(self, spec):
        """All symbols whose features match `spec`, in inventory order."""
        return [s for s, ph in self.phonemes.items() if ph.matches(spec)]

    def shift(self, symbol, changes):
        """The phoneme equal to `symbol` with `changes` applied, or None."""
        base = dict(self.phonemes[symbol].features)
        base.update(changes)
        for s, ph in self.phonemes.items():
            if ph.features == base:
                return s
        return None

    def vowels(self):
        return [s for s, ph in self.phonemes.items() if ph.is_vowel]

    def consonants(self):
        return [s for s, ph in self.phonemes.items() if ph.is_consonant]

    def default_classes(self):
        """The classes every rule set gets for free: C (consonant), V (vowel)."""
        return {"C": set(self.consonants()), "V": set(self.vowels())}


def resolve_class(members, inventory):
    """Members of a class definition, in order.

    A class is a space-separated list ("p t k"), a list of symbols, or a
    feature bundle ("[manner=stop,voice=voiceless]"), which selects every
    matching phoneme in inventory order.
    """
    if isinstance(members, str) and members.strip().startswith("["):
        selected = inventory.select(parse_feature_spec(members, inventory))
        if not selected:
            raise ValueError("feature class %s matches no phonemes" % members.strip())
        return selected
    return members.split() if isinstance(members, str) else list(members)


def parse_feature_spec(text, inventory=None):
    """Parse "[manner=stop,voice=voiceless]" into a dict.

    Values "true"/"false" become booleans. Unknown feature names are
    rejected when an inventory is given.
    """
    body = text.strip()
    if not (body.startswith("[") and body.endswith("]")):
        raise ValueError("feature spec must look like [name=value,...]: %r" % text)
    spec = {}
    for part in body[1:-1].split(","):
        part = part.strip()
        if not part:
            continue
        if part[0] in "+-" and "=" not in part:
            # "+long" / "-aspirated" boolean shorthand
            name, value = part[1:], part[0] == "+"
        else:
            if "=" not in part:
                raise ValueError("bad feature %r in %r" % (part, text))
            name, value = (p.strip() for p in part.split("=", 1))
            if value in ("true", "false"):
                value = value == "true"
        spec[name] = value
    if inventory is not None:
        known = set()
        for ph in inventory.phonemes.values():
            known.update(ph.features)
        unknown = set(spec) - known
        if unknown:
            raise ValueError("unknown feature(s) %s in %r" % (sorted(unknown), text))
    return spec
