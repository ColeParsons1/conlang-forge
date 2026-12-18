"""Daughter-language evolution: rule chains over generations.

A *rule set* describes a proto-language and its daughters. Each daughter
has a list of generations, and each generation is an ordered list of
sound changes. Evolving a proto-lexicon runs every word through each
daughter's generations in order, recording every intermediate form and
every rule that fired, so each daughter word carries a complete
etymology back to its proto-form. Words that share a proto root form a
cognate set across the whole family.

Rule sets are plain Python files (see rules/grimm.py)::

    PROTO = "Proto-Aurelic"
    LEXICON = "../data/proto_lexicon.tsv"      # relative to the rule file
    CLASSES = {"E": "e i eː iː"}
    DAUGHTERS = [
        {"name": "Northwind",
         "generations": [
             [("Grimm I", "p t k kʷ > f θ x xʷ // s_, T_"), ...],
             ...]},
    ]
"""

import importlib.util
import os

from .phonemes import Inventory
from .soundchange import Rule, apply_rules


class LexEntry:
    __slots__ = ("gloss", "root", "form", "segs")

    def __init__(self, gloss, root, form, segs):
        self.gloss = gloss
        self.root = root
        self.form = form
        self.segs = segs

    def __repr__(self):
        return "LexEntry(%r, *%s)" % (self.gloss, self.form)


def load_lexicon(path, inventory=None):
    """Read a TSV lexicon: gloss, root, form (lines starting with # ignored)."""
    inventory = inventory or Inventory()
    entries = []
    seen = set()
    with open(path, "r", encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            line = line.rstrip("\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            parts = [p.strip() for p in line.split("\t")]
            if len(parts) != 3:
                raise ValueError("%s:%d: expected gloss<TAB>root<TAB>form" % (path, lineno))
            gloss, root, form = parts
            if gloss in seen:
                raise ValueError("%s:%d: duplicate gloss %r" % (path, lineno, gloss))
            seen.add(gloss)
            entries.append(LexEntry(gloss, root, form, inventory.segment(form)))
    return entries


class Daughter:
    def __init__(self, name, generations, description="", romanization=None,
                 parent=None, inherited=0, replacements=None):
        self.name = name
        self.generations = generations   # list of lists of Rule (parent's first)
        self.description = description
        self.romanization = romanization or {}   # segment -> spelling
        self.parent = parent             # name of the parent daughter, or None
        self.inherited = inherited       # leading generations shared with the parent
        # Lexical replacement: generation -> {gloss: (segs, reason)}. After that
        # generation's sound changes, the word is swapped for a new one.
        self.replacements = replacements or {}

    def lineage(self, ruleset):
        """Names from the proto-language down to this daughter."""
        chain = [self.name]
        node = self
        while node.parent:
            node = ruleset.daughter(node.parent)
            chain.append(node.name)
        return [ruleset.proto] + chain[::-1]

    def spell(self, segs):
        """Romanize a segment list with this daughter's orthography profile.

        Segments missing from the profile are written as-is.
        """
        return "".join(self.romanization.get(seg, seg) for seg in segs)


class RuleSet:
    def __init__(self, proto, daughters, classes=None, lexicon_path=None,
                 inventory=None, phonotactics=None, path=None, proto_phonotactics=None):
        self.proto = proto
        self.daughters = daughters
        self.classes = classes or {}
        self.lexicon_path = lexicon_path
        self.inventory = inventory or Inventory()
        self.phonotactics = phonotactics              # for generating fresh roots
        self.proto_phonotactics = proto_phonotactics  # what proto-forms must obey
        self.path = path

    def daughter(self, name):
        for d in self.daughters:
            if d.name == name:
                return d
        raise KeyError(name)


def build_ruleset(proto, daughters_spec, classes=None, lexicon_path=None,
                  phonotactics=None, path=None, inventory=None, proto_phonotactics=None):
    inventory = inventory or Inventory()
    daughters = []
    by_name = {}
    for spec in daughters_spec:
        if spec["name"] in by_name:
            raise ValueError("duplicate daughter name %r" % spec["name"])
        generations = []
        for gen in spec["generations"]:
            rules = []
            for item in gen:
                if isinstance(item, (tuple, list)):
                    name, text = item[0], item[1]
                    options = item[2] if len(item) > 2 else {}
                else:
                    name, text, options = None, item, {}
                unknown = set(options) - {"exempt"}
                if unknown:
                    raise ValueError("%s: unknown rule option(s) %s for %r"
                                     % (spec["name"], sorted(unknown), text))
                rules.append(Rule.parse(text, inventory, classes, name=name,
                                        exempt=options.get("exempt", ())))
            generations.append(rules)
        romanization = spec.get("romanize") or {}
        for seg in romanization:
            if seg not in inventory:
                raise ValueError("%s: romanization key %r is not a known segment"
                                 % (spec["name"], seg))
        parent_name = spec.get("parent")
        inherited = 0
        replacements = {}
        if parent_name:
            # A daughter of a daughter: run the parent's whole chain first,
            # and start from the parent's spelling conventions.
            if parent_name not in by_name:
                raise ValueError("%s: parent %r must be listed before it"
                                 % (spec["name"], parent_name))
            parent = by_name[parent_name]
            inherited = len(parent.generations)
            generations = parent.generations + generations
            romanization = dict(parent.romanization, **romanization)
            replacements = {g: dict(words) for g, words in parent.replacements.items()}
        for item in spec.get("replacements", ()):
            gen, gloss, form = item[0], item[1], item[2]
            reason = item[3] if len(item) > 3 else ""
            if not 1 <= gen <= len(generations):
                raise ValueError("%s: replacement of %r names generation %d of %d"
                                 % (spec["name"], gloss, gen, len(generations)))
            replacements.setdefault(gen, {})[gloss] = (inventory.segment(form), reason)
        daughter = Daughter(spec["name"], generations, spec.get("description", ""),
                            romanization, parent_name, inherited, replacements)
        daughters.append(daughter)
        by_name[daughter.name] = daughter
    return RuleSet(proto, daughters, classes, lexicon_path, inventory, phonotactics, path,
                   proto_phonotactics)


def load_ruleset(path):
    """Import a rule-set Python file and build a RuleSet from it."""
    spec = importlib.util.spec_from_file_location("conlang_rules", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    lexicon = getattr(module, "LEXICON", None)
    if lexicon is not None and not os.path.isabs(lexicon):
        lexicon = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(path)),
                                                lexicon))
    return build_ruleset(module.PROTO, module.DAUGHTERS,
                         classes=getattr(module, "CLASSES", None),
                         lexicon_path=lexicon,
                         phonotactics=getattr(module, "PHONOTACTICS", None),
                         path=path,
                         proto_phonotactics=getattr(module, "PROTO_PHONOTACTICS", None))


class StageRecord:
    """One generation of one word in one daughter."""

    __slots__ = ("generation", "before", "after", "fired", "replaced")

    def __init__(self, generation, before, after, fired, replaced=None):
        self.generation = generation  # 1-based
        self.before = before          # segment lists
        self.after = after
        self.fired = fired            # list of (Rule, before, after)
        self.replaced = replaced      # (regular outcome, reason) if the word was replaced


class Reflex:
    __slots__ = ("language", "segs", "stages")

    def __init__(self, language, segs, stages):
        self.language = language
        self.segs = segs
        self.stages = stages

    @property
    def form(self):
        return "".join(self.segs)

    def chain(self):
        """Forms from the proto-form through every generation."""
        if not self.stages:
            return []
        return ["".join(self.stages[0].before)] + ["".join(s.after) for s in self.stages]

    def rules_fired(self):
        return [rule for st in self.stages for (rule, _, _) in st.fired]

    @property
    def replaced(self):
        """True if lexical replacement broke this word's line of descent."""
        return any(st.replaced for st in self.stages)


class Etymology:
    __slots__ = ("entry", "reflexes")

    def __init__(self, entry, reflexes):
        self.entry = entry
        self.reflexes = reflexes   # daughter name -> Reflex

    @property
    def gloss(self):
        return self.entry.gloss

    @property
    def root(self):
        return self.entry.root

    @property
    def proto(self):
        return self.entry.form


class CognateSet:
    __slots__ = ("root", "members")

    def __init__(self, root, members):
        self.root = root
        self.members = members   # list of (language, gloss, form)


class Evolution:
    def __init__(self, ruleset, lexicon, generations):
        self.ruleset = ruleset
        self.lexicon = lexicon
        self.generations = generations
        self.etymologies = []
        self.rule_counts = {d.name: {} for d in ruleset.daughters}

    @property
    def languages(self):
        return [d.name for d in self.ruleset.daughters]

    def daughter(self, language):
        return self.ruleset.daughter(language)

    def spelling(self, ety, language):
        """The romanized spelling of one reflex."""
        return self.daughter(language).spell(ety.reflexes[language].segs)

    def lookup(self, gloss):
        for ety in self.etymologies:
            if ety.gloss == gloss:
                return ety
        raise KeyError(gloss)

    def cognate_sets(self):
        """Group every proto entry and its reflexes by shared root."""
        groups = {}
        order = []
        for ety in self.etymologies:
            if ety.root not in groups:
                groups[ety.root] = []
                order.append(ety.root)
            groups[ety.root].append((self.ruleset.proto, ety.gloss, ety.proto))
            for lang in self.languages:
                rx = ety.reflexes[lang]
                if not rx.replaced:   # a replacement is not a cognate
                    groups[ety.root].append((lang, ety.gloss, rx.form))
        return [CognateSet(root, groups[root]) for root in order]

    def unused_rules(self):
        """Rules that never changed any word: daughter -> [(generation, Rule)].

        A rule that never fires is usually a typo in its environment, or a
        change bled away by an earlier rule in the chain.
        """
        out = {}
        for d in self.ruleset.daughters:
            gens = d.generations if self.generations is None else d.generations[:self.generations]
            counts = self.rule_counts[d.name]
            dead = [(number, rule) for number, rules in enumerate(gens, 1)
                    for rule in rules if not counts.get(rule.text)]
            if dead:
                out[d.name] = dead
        return out

    def correspondences(self, language, position="first"):
        """Sound correspondences at a word edge between proto and a daughter.

        Returns {proto segment: {daughter segment: count}} comparing the
        first (or last) segment of each proto-form with the same edge of its
        reflex. The alignment is deliberately naive: an edge counts as lost
        ("∅") when the whole word vanished, or when the reflex is shorter
        and its edge looks like the proto-form's neighbouring segment: the
        same segment (pater > ater), or a vowel where the proto edge was a
        consonant next to a vowel (dekom > deku).
        This is the raw material of the comparative method: regular sound
        change shows up as one dominant reflex per proto segment.
        """
        if position not in ("first", "last"):
            raise ValueError("position must be 'first' or 'last'")
        index = 0 if position == "first" else -1
        table = {}
        for ety in self.etymologies:
            proto = ety.entry.segs
            if not proto:
                continue
            reflex = ety.reflexes[language].segs
            neighbour = 1 if index == 0 else -2
            if not reflex:
                got = "∅"
            elif len(reflex) < len(proto) and len(proto) > 1 and (
                    reflex[index] == proto[neighbour]
                    or (self._is_vowel(reflex[index]) and self._is_vowel(proto[neighbour])
                        and not self._is_vowel(proto[index]))):
                got = "∅"
            else:
                got = reflex[index]
            row = table.setdefault(proto[index], {})
            row[got] = row.get(got, 0) + 1
        return table

    def phonemes(self, language=None):
        """Segments that occur in the proto lexicon (language=None) or in a
        daughter's reflexes, in inventory order."""
        used = set()
        for ety in self.etymologies:
            segs = ety.entry.segs if language is None else ety.reflexes[language].segs
            used.update(segs)
        order = list(self.ruleset.inventory.phonemes)
        return sorted(used, key=lambda s: order.index(s) if s in order else len(order))

    def inventory_changes(self, language):
        """{"phonemes", "gained", "lost"}: a daughter's phoneme inventory as
        attested in its lexicon, and how it differs from the proto-language's."""
        proto = self.phonemes()
        mine = self.phonemes(language)
        return {"phonemes": mine,
                "gained": [s for s in mine if s not in proto],
                "lost": [s for s in proto if s not in mine]}

    def _is_vowel(self, seg):
        inv = self.ruleset.inventory
        return seg in inv and inv[seg].is_vowel

    def mergers(self, language):
        """Homophones created by sound change: form -> glosses (distinct roots)."""
        by_form = {}
        for ety in self.etymologies:
            by_form.setdefault(ety.reflexes[language].form, []).append(ety)
        out = {}
        for form, etys in by_form.items():
            if len({e.root for e in etys}) > 1:
                out[form] = [e.gloss for e in etys]
        return out


def lexicon_violations(ruleset, lexicon):
    """Proto-forms that break the rule set's PROTO_PHONOTACTICS.

    Returns [(entry, [problem, ...])]; empty when the rule set declares no
    proto phonotactics or every form is well formed.
    """
    if not ruleset.proto_phonotactics:
        return []
    from .phonotactics import from_spec
    ph = from_spec(ruleset.proto_phonotactics, ruleset.inventory)
    out = []
    for entry in lexicon:
        problems = ph.violations(entry.segs)
        if problems:
            out.append((entry, problems))
    return out


class OrderEffect:
    """How much swapping two adjacent rules in one generation would matter."""

    __slots__ = ("language", "generation", "first", "second", "changed", "example")

    def __init__(self, language, generation, first, second, changed, example):
        self.language = language
        self.generation = generation  # 1-based
        self.first = first            # the rule that runs first as written
        self.second = second
        self.changed = changed        # number of words whose output differs
        self.example = example        # (gloss, as written, swapped) or None


def order_effects(ruleset, lexicon, generations=None):
    """For every adjacent pair of rules, count words that come out differently
    if the pair is swapped. A non-zero count means the order is doing real
    work (one rule feeds or bleeds the other); zero means the pair commutes
    on this lexicon. Returns a list of OrderEffect in rule-set order."""
    effects = []
    for d in ruleset.daughters:
        gens = d.generations if generations is None else d.generations[:generations]
        inputs = [list(e.segs) for e in lexicon]
        for number, rules in enumerate(gens, 1):
            outputs = [apply_rules(rules, segs, e.gloss)[0]
                       for e, segs in zip(lexicon, inputs)]
            for i in range(len(rules) - 1):
                swapped_rules = rules[:i] + [rules[i + 1], rules[i]] + rules[i + 2:]
                changed = 0
                example = None
                for entry, segs, out in zip(lexicon, inputs, outputs):
                    alt = apply_rules(swapped_rules, segs, entry.gloss)[0]
                    if alt != out:
                        changed += 1
                        if example is None:
                            example = (entry.gloss, "".join(out), "".join(alt))
                effects.append(OrderEffect(d.name, number, rules[i], rules[i + 1],
                                           changed, example))
            # Carry lexical replacements forward, exactly as evolve() does.
            swaps = d.replacements.get(number, {})
            inputs = [list(swaps[e.gloss][0]) if e.gloss in swaps else out
                      for e, out in zip(lexicon, outputs)]
    return effects


def write_daughter_lexicons(evo, directory):
    """Write each daughter's lexicon as <name>.tsv in the seed-lexicon format.

    Roots are kept from the proto-language, so a daughter lexicon can seed
    a further round of evolution (a daughter of a daughter) and cognates
    still group correctly. Words reduced to nothing are left out, with a
    comment line noting them. Returns the list of paths written.
    """
    os.makedirs(directory, exist_ok=True)
    paths = []
    for lang in evo.languages:
        path = os.path.join(directory, "%s.tsv" % lang)
        lost = []
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("# %s lexicon, evolved from %s: gloss<TAB>root<TAB>form\n"
                     % (lang, evo.ruleset.proto))
            for ety in evo.etymologies:
                form = ety.reflexes[lang].form
                if not form:
                    lost.append(ety.gloss)
                    continue
                fh.write("%s\t%s\t%s\n" % (ety.gloss, ety.root, form))
            if lost:
                fh.write("# lost entirely: %s\n" % ", ".join(lost))
        paths.append(path)
    return paths


def evolve(ruleset, lexicon, generations=None):
    """Run every lexicon entry through every daughter's first `generations`."""
    evo = Evolution(ruleset, lexicon, generations)
    glosses = {e.gloss for e in lexicon}
    for daughter in ruleset.daughters:
        for words in daughter.replacements.values():
            for gloss in words:
                if gloss not in glosses:
                    raise ValueError("%s: replacement for unknown gloss %r"
                                     % (daughter.name, gloss))
        for rules in daughter.generations:
            for rule in rules:
                for gloss in sorted(rule.exempt - glosses):
                    raise ValueError("%s: rule %r exempts unknown gloss %r"
                                     % (daughter.name, rule.name, gloss))
    for entry in lexicon:
        reflexes = {}
        for daughter in ruleset.daughters:
            gens = daughter.generations
            if generations is not None:
                gens = gens[:generations]
            current = list(entry.segs)
            stages = []
            counts = evo.rule_counts[daughter.name]
            for number, rules in enumerate(gens, 1):
                after, trace = apply_rules(rules, current, entry.gloss)
                replaced = None
                swap = daughter.replacements.get(number, {}).get(entry.gloss)
                if swap is not None:
                    replaced = ("".join(after), swap[1])
                    after = list(swap[0])
                stages.append(StageRecord(number, current, after, trace, replaced))
                for rule, _, _ in trace:
                    counts[rule.text] = counts.get(rule.text, 0) + 1
                current = after
            reflexes[daughter.name] = Reflex(daughter.name, current, stages)
        evo.etymologies.append(Etymology(entry, reflexes))
    return evo
