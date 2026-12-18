"""Syllable templates, phonotactic constraints and word generation.

Templates are strings of class letters with optional parts in parentheses,
e.g. ``"(C)V(C)"`` or ``"SLV"`` where ``S`` and ``L`` are user classes.
A word is well formed if it can be split into syllables that each match
one expanded template, and it contains none of the banned sequences.

Generation is seeded and weighted: within each class, earlier members
are more frequent (a Zipf-like distribution, as in natural languages),
and every generated word is re-validated, so template or constraint
violations are never emitted.
"""

import itertools
import random

from .phonemes import Inventory, resolve_class


class PhonotacticsError(ValueError):
    pass


def expand_template(template):
    """All concrete patterns of a template: "(C)V(C)" -> ["V","CV","VC","CVC"]."""
    parts = []   # list of (letters, optional)
    i = 0
    while i < len(template):
        ch = template[i]
        if ch == "(":
            end = template.index(")", i)
            parts.append((template[i + 1:end], True))
            i = end + 1
        elif ch.isspace():
            i += 1
        else:
            parts.append((ch, False))
            i += 1
    optional_idx = [k for k, (_, opt) in enumerate(parts) if opt]
    patterns = set()
    for mask in itertools.product((False, True), repeat=len(optional_idx)):
        keep = dict(zip(optional_idx, mask))
        pattern = "".join(letters for k, (letters, opt) in enumerate(parts)
                          if not opt or keep[k])
        if pattern:
            patterns.add(pattern)
    return sorted(patterns, key=lambda p: (len(p), p))


def from_spec(spec, inventory=None):
    """Build Phonotactics from a rule-file dict (PHONOTACTICS / PROTO_PHONOTACTICS)."""
    return Phonotactics(spec["templates"], classes=spec.get("classes"),
                        banned=spec.get("banned"),
                        syllables=tuple(spec.get("syllables", (1, 3))),
                        inventory=inventory,
                        no_geminates=spec.get("no_geminates", True))


class Phonotactics:
    def __init__(self, templates, classes=None, banned=None, syllables=(1, 3),
                 inventory=None, no_geminates=True):
        self.inventory = inventory or Inventory()
        self.classes = {}
        defaults = {"C": self.inventory.consonants(), "V": self.inventory.vowels()}
        for key, members in dict(defaults, **(classes or {})).items():
            try:
                members = resolve_class(members, self.inventory)
            except ValueError as err:
                raise PhonotacticsError("class %s: %s" % (key, err))
            for m in members:
                if m not in self.inventory:
                    raise PhonotacticsError("class %s: unknown phoneme %r" % (key, m))
            self.classes[key] = members
        self.templates = list(templates)
        self.patterns = []
        for t in self.templates:
            for p in expand_template(t):
                for letter in p:
                    if letter not in self.classes:
                        raise PhonotacticsError("template %r uses undefined class %r"
                                                % (t, letter))
                if p not in self.patterns:
                    self.patterns.append(p)
        self.banned = [self.inventory.segment(b) if isinstance(b, str) else list(b)
                       for b in (banned or [])]
        self.min_syl, self.max_syl = syllables
        self.no_geminates = no_geminates
        self._sets = {k: set(v) for k, v in self.classes.items()}

    # -- validation ----------------------------------------------------------

    def syllabify(self, segs):
        """Split segments into template syllables, or return None.

        Dynamic programming over positions; prefers the parse with the
        fewest syllables, breaking ties toward onsets (CV.CV over CVC.V).
        """
        n = len(segs)
        best = [None] * (n + 1)
        best[0] = []
        for i in range(n):
            if best[i] is None:
                continue
            for p in self.patterns:
                j = i + len(p)
                if j > n:
                    continue
                if all(segs[i + k] in self._sets[p[k]] for k in range(len(p))):
                    cand = best[i] + [segs[i:j]]
                    if best[j] is None or _better(cand, best[j]):
                        best[j] = cand
        return best[n]

    def violations(self, segs):
        """Human-readable list of problems; empty means well formed."""
        problems = []
        sylls = self.syllabify(segs)
        if sylls is None:
            problems.append("does not fit templates %s" % ", ".join(self.templates))
        elif not (self.min_syl <= len(sylls) <= self.max_syl):
            problems.append("%d syllables (allowed %d-%d)"
                            % (len(sylls), self.min_syl, self.max_syl))
        for ban in self.banned:
            for i in range(len(segs) - len(ban) + 1):
                if segs[i:i + len(ban)] == ban:
                    problems.append("contains banned sequence %r" % "".join(ban))
                    break
        if self.no_geminates:
            for a, b in zip(segs, segs[1:]):
                if a == b:
                    problems.append("geminate %r" % (a + b))
                    break
        return problems

    def is_valid(self, word):
        segs = self.inventory.segment(word) if isinstance(word, str) else list(word)
        return not self.violations(segs)

    # -- generation ------------------------------------------------------------

    def _pick(self, rng, letter):
        members = self.classes[letter]
        weights = [1.0 / (rank + 1) for rank in range(len(members))]
        return rng.choices(members, weights=weights)[0]

    def generate(self, rng, max_tries=1000):
        """One well-formed word (string) drawn with `rng`."""
        for _ in range(max_tries):
            count = rng.randint(self.min_syl, self.max_syl)
            segs = []
            for _ in range(count):
                pattern = rng.choice(self.patterns)
                segs.extend(self._pick(rng, letter) for letter in pattern)
            word = "".join(segs)
            # Reject spellings that re-segment differently ("t"+"s" reads
            # back as the affricate "ts"), so every emitted string is
            # unambiguous and validates exactly as generated.
            if self.inventory.segment(word) != segs:
                continue
            if not self.violations(segs):
                return word
        raise PhonotacticsError("could not generate a valid word in %d tries" % max_tries)

    def generate_words(self, count, seed=0, unique=True):
        rng = random.Random(seed)
        words = []
        seen = set()
        attempts = 0
        while len(words) < count:
            attempts += 1
            if attempts > count * 50:
                raise PhonotacticsError("ran out of distinct words")
            w = self.generate(rng)
            if unique and w in seen:
                continue
            seen.add(w)
            words.append(w)
        return words


def _better(a, b):
    if len(a) != len(b):
        return len(a) < len(b)
    # Maximal onsets: prefer shorter early syllables (CV.CV over CVC.V).
    return [len(s) for s in a] < [len(s) for s in b]
