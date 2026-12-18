"""Ordered, context-sensitive sound-change rules.

Notation (the classic linguist's shorthand)::

    target > replacement / environment // exception

* ``target``: one or more space-separated alternatives. Each alternative is
  a segment ("p"), a sequence ("ns"), a class letter ("V"), a feature
  bundle ("[manner=stop,voice=voiceless]") or ``∅`` (insertion).
* ``replacement``: the same number of alternatives (parallel mapping,
  "p t k > f θ x"), or a single one applied to all. ``∅`` (or ``0``)
  deletes. A class maps index-to-index onto another class of equal size.
  A feature bundle rewrites features of the matched segment
  ("[manner=stop,voice=voiceless] > [manner=fricative]").
* ``environment``: where the change happens, with ``_`` marking the target
  and ``#`` a word boundary: ``_V``, ``#_``, ``V_V``, ``VC_CV``, ``_#``.
  Several environments may be given separated by commas (any may match).
  Parentheses mark optional elements: ``_(C)#`` matches both ``_#`` and
  ``_C#``. Omitted means "everywhere".
* ``exception``: environments in which the rule does *not* apply.

Rules apply simultaneously across a word: contexts are always checked
against the input form, so "p t k > f θ x" applied to "kt" sees the
original stops on both sides. Rule *order* across a chain matters, and is
the whole point of chains like Grimm's law.
"""

from .phonemes import Inventory, parse_feature_spec, resolve_class

NULL_SYMBOLS = ("∅", "0", "Ø")


class RuleError(ValueError):
    """Malformed rule notation or an impossible feature change."""


class _Matcher:
    """One environment/target element: a segment, class, feature set or #."""

    __slots__ = ("kind", "value", "text")

    def __init__(self, kind, value, text):
        self.kind = kind    # "seg" | "class" | "feat" | "boundary"
        self.value = value
        self.text = text

    def matches(self, symbol, inventory):
        if self.kind == "seg":
            return symbol == self.value
        if self.kind == "class":
            return symbol in self.value
        if self.kind == "feat":
            return symbol in inventory and inventory[symbol].matches(self.value)
        return False

    def __repr__(self):
        return self.text


def _tokenize(text, inventory, classes, allow_boundary=True):
    """Split an environment or target string into matchers.

    Class names are single uppercase ASCII letters; segments are matched
    longest-first against the inventory; spaces are ignored.
    """
    out = []
    i = 0
    text = text.strip()
    while i < len(text):
        ch = text[i]
        if ch.isspace():
            i += 1
            continue
        if ch == "#":
            if not allow_boundary:
                raise RuleError("word boundary not allowed here: %r" % text)
            out.append(_Matcher("boundary", None, "#"))
            i += 1
            continue
        if ch == "[":
            end = text.find("]", i)
            if end < 0:
                raise RuleError("unclosed feature bundle in %r" % text)
            spec_text = text[i:end + 1]
            try:
                spec = parse_feature_spec(spec_text, inventory)
            except ValueError as err:
                raise RuleError(str(err))
            out.append(_Matcher("feat", spec, spec_text))
            i = end + 1
            continue
        if ch in classes:
            out.append(_Matcher("class", classes[ch], ch))
            i += 1
            continue
        for size in range(min(4, len(text) - i), 0, -1):
            chunk = text[i:i + size]
            if chunk in inventory:
                out.append(_Matcher("seg", chunk, chunk))
                i += size
                break
        else:
            raise RuleError("unknown symbol %r in %r" % (text[i:], text))
    return out


class _Environment:
    __slots__ = ("left", "right", "text")

    def __init__(self, left, right, text):
        self.left = left
        self.right = right
        self.text = text

    def matches(self, segs, start, end, inventory):
        """Does the context around segs[start:end] fit this environment?"""
        # Left side: walk backwards from start-1.
        pos = start - 1
        for m in reversed(self.left):
            if m.kind == "boundary":
                if pos != -1:
                    return False
                continue
            if pos < 0 or not m.matches(segs[pos], inventory):
                return False
            pos -= 1
        pos = end
        for m in self.right:
            if m.kind == "boundary":
                if pos != len(segs):
                    return False
                continue
            if pos >= len(segs) or not m.matches(segs[pos], inventory):
                return False
            pos += 1
        return True


class Rule:
    """A parsed sound change. Use `Rule.parse(text, ...)`."""

    def __init__(self, text, targets, replacements, environments, exceptions,
                 inventory, name=None, exempt=()):
        self.text = text
        self.name = name or text
        self.exempt = frozenset(exempt)   # glosses this rule skips (lexical exceptions)
        self.targets = targets            # list of matcher-lists ([] == ∅)
        self.replacements = replacements  # list of ("null"|"seq"|"class"|"feat", value)
        self.environments = environments
        self.exceptions = exceptions
        self.inventory = inventory

    # -- parsing -----------------------------------------------------------

    @classmethod
    def parse(cls, text, inventory=None, classes=None, name=None, exempt=()):
        inventory = inventory or Inventory()
        all_classes = inventory.default_classes()
        for key, members in (classes or {}).items():
            if not (len(key) == 1 and key.isupper()):
                raise RuleError("class names must be one uppercase letter: %r" % key)
            try:
                members = resolve_class(members, inventory)
            except ValueError as err:
                raise RuleError("class %s: %s" % (key, err))
            for sym in members:
                if sym not in inventory:
                    raise RuleError("class %s contains unknown symbol %r" % (key, sym))
            all_classes[key] = _OrderedClass(members)
        if ">" not in text:
            raise RuleError("rule needs '>': %r" % text)
        main, sep, exception_text = text.partition("//")
        if not sep:
            exception_text = None
        change, _, context = main.partition("/")
        lhs, _, rhs = change.partition(">")
        lhs, rhs = lhs.strip(), rhs.strip()
        if not lhs or not rhs:
            raise RuleError("rule needs a target and a replacement: %r" % text)

        targets = []
        for alt in lhs.split():
            if alt in NULL_SYMBOLS:
                targets.append([])
            else:
                toks = _tokenize(alt, inventory, all_classes, allow_boundary=False)
                targets.append(toks)
        replacements = []
        for alt in rhs.split():
            if alt in NULL_SYMBOLS:
                replacements.append(("null", None))
                continue
            toks = _tokenize(alt, inventory, all_classes, allow_boundary=False)
            if len(toks) == 1 and toks[0].kind == "class":
                replacements.append(("class", toks[0].value))
            elif len(toks) == 1 and toks[0].kind == "feat":
                replacements.append(("feat", toks[0].value))
            elif all(t.kind == "seg" for t in toks):
                replacements.append(("seq", [t.value for t in toks]))
            else:
                raise RuleError("replacement %r must be segments, one class, one "
                                "feature bundle or ∅" % alt)
        # "T > b d g gʷ": expand a single target class into its members.
        if (len(targets) == 1 and len(targets[0]) == 1 and targets[0][0].kind == "class"
                and len(replacements) > 1):
            cls_ = targets[0][0].value
            if not isinstance(cls_, _OrderedClass) or len(cls_) != len(replacements):
                raise RuleError("class %s has %d members but %d replacements in %r"
                                % (targets[0][0].text, len(cls_), len(replacements), text))
            targets = [[_Matcher("seg", m, m)] for m in cls_.members]
        # "p t k > F": expand a single replacement class into its members.
        if (len(replacements) == 1 and replacements[0][0] == "class" and len(targets) > 1):
            members = replacements[0][1].members
            if len(members) != len(targets):
                raise RuleError("replacement class size %d does not match %d targets in %r"
                                % (len(members), len(targets), text))
            replacements = [("seq", [m]) for m in members]
        if len(replacements) == 1 and len(targets) > 1:
            replacements = replacements * len(targets)
        if len(replacements) != len(targets):
            raise RuleError("%d target(s) but %d replacement(s) in %r"
                            % (len(targets), len(replacements), text))
        if any(not t for t in targets) and len(targets) > 1:
            raise RuleError("insertion (∅ > X) cannot be mixed with other targets")
        for tgt, (kind, value) in zip(targets, replacements):
            if kind == "class":
                if len(tgt) != 1 or tgt[0].kind != "class" or \
                        len(tgt[0].value) != len(value):
                    raise RuleError("class replacement needs a target class of the "
                                    "same size in %r" % text)
            if kind == "feat" and len(tgt) != 1:
                raise RuleError("feature replacement needs a single-segment target")
            if not tgt and kind != "seq":
                raise RuleError("insertion must insert segments: %r" % text)

        environments = _parse_envs(context.strip(), inventory, all_classes, text)
        exceptions = _parse_envs(exception_text.strip(), inventory, all_classes, text) \
            if exception_text else []
        if exception_text is not None and not exceptions:
            raise RuleError("empty exception in %r" % text)
        return cls(text, targets, replacements, environments, exceptions,
                   inventory, name, exempt)

    # -- application -----------------------------------------------------------

    def _context_ok(self, segs, start, end):
        if self.environments and not any(
                e.matches(segs, start, end, self.inventory) for e in self.environments):
            return False
        if any(e.matches(segs, start, end, self.inventory) for e in self.exceptions):
            return False
        return True

    def _replace(self, matched, index):
        kind, value = self.replacements[index]
        if kind == "null":
            return []
        if kind == "seq":
            return list(value)
        if kind == "class":
            target_class = self.targets[index][0].value
            return [value.members[target_class.members.index(matched[0])]]
        new = self.inventory.shift(matched[0], value)
        if new is None:
            raise RuleError("rule %r: no phoneme like %r with %s"
                            % (self.text, matched[0], value))
        return [new]

    def apply(self, segs):
        """Apply to a list of segments; returns a new list."""
        segs = list(segs)
        if not self.targets[0]:
            return self._insert(segs)
        out = []
        i = 0
        n = len(segs)
        while i < n:
            done = False
            for index, tgt in enumerate(self.targets):
                end = i + len(tgt)
                if end > n:
                    continue
                if all(m.matches(segs[i + k], self.inventory) for k, m in enumerate(tgt)) \
                        and self._context_ok(segs, i, end):
                    out.extend(self._replace(segs[i:end], index))
                    i = end
                    done = True
                    break
            if not done:
                out.append(segs[i])
                i += 1
        return out

    def _insert(self, segs):
        out = []
        insertion = self.replacements[0][1]
        for gap in range(len(segs) + 1):
            if self._context_ok(segs, gap, gap):
                out.extend(insertion)
            if gap < len(segs):
                out.append(segs[gap])
        return out

    def apply_word(self, word):
        """Convenience: segment a string, apply, and join."""
        return "".join(self.apply(self.inventory.segment(word)))

    def __repr__(self):
        return "Rule(%r)" % self.text


class _OrderedClass(object):
    """A class that remembers member order (for class-to-class mapping)."""

    __slots__ = ("members", "_set")

    def __init__(self, members):
        self.members = list(members)
        self._set = set(members)

    def __contains__(self, symbol):
        return symbol in self._set

    def __len__(self):
        return len(self.members)


def _expand_optional(part, rule_text):
    """Expand "(X)" groups: "_(C)#" -> ["_#", "_C#"] (every combination)."""
    pieces = [""]
    i = 0
    while i < len(part):
        ch = part[i]
        if ch == ")":
            raise RuleError("unbalanced ')' in %r" % rule_text)
        if ch != "(":
            pieces = [p + ch for p in pieces]
            i += 1
            continue
        end = part.find(")", i)
        if end < 0:
            raise RuleError("unclosed '(' in %r" % rule_text)
        inner = part[i + 1:end]
        if not inner.strip() or "(" in inner or "_" in inner:
            raise RuleError("optional group %r must hold symbols only in %r"
                            % (part[i:end + 1], rule_text))
        pieces = [p + extra for p in pieces for extra in ("", inner)]
        i = end + 1
    return pieces


def _parse_envs(text, inventory, classes, rule_text):
    if not text:
        return []
    envs = []
    for part in text.split(","):
        part = part.strip()
        if part.count("_") != 1:
            raise RuleError("environment %r needs exactly one '_' in %r" % (part, rule_text))
        for variant in _expand_optional(part, rule_text):
            left, right = variant.split("_")
            lt = _tokenize(left, inventory, classes)
            rt = _tokenize(right, inventory, classes)
            if any(m.kind == "boundary" for m in lt[1:]) or \
                    any(m.kind == "boundary" for m in rt[:-1]):
                raise RuleError("'#' must be at the outer edge of %r" % part)
            envs.append(_Environment(lt, rt, part))
    return envs


def apply_rules(rules, segs, gloss=None):
    """Apply an ordered list of rules; returns (final, trace).

    `trace` lists (rule, before, after) for every rule that changed the word.
    A rule whose `exempt` set contains `gloss` is skipped for that word.
    """
    trace = []
    current = list(segs)
    for rule in rules:
        if gloss is not None and gloss in rule.exempt:
            continue
        new = rule.apply(current)
        if new != current:
            trace.append((rule, current, new))
        current = new
    return current, trace
