"""Automatic comparative reconstruction: the comparative method, run backwards.

The engine gets *only* daughter-language word lists — a meaning-aligned
lexicon, exactly the material real reconstruction starts from — and
recovers the proto-forms:

1. **Cognate grouping.** Words are grouped by meaning (gloss); a word
   whose shape is far from every other member of its group is treated as
   a replacement or borrowing and dropped from it.
2. **Alignment.** Every daughter word is aligned to the current proto
   estimate with feature-aware Needleman–Wunsch: matches are scored by
   phonological-feature distance, not spelling.
3. **Proto inference (EM).** For every alignment column the engine picks
   the proto phoneme whose *correspondence probabilities* — one table
   per daughter, smoothed by feature distance — best explain the
   observed reflexes, then re-aligns everything to the new estimate and
   repeats. Mergers in one daughter are resolved by the daughters where
   the distinction survived.
4. **Scoring.** The reconstruction is graded against the proto-language
   the simulation actually used: exact phoneme accuracy, and accuracy up
   to *recoverability* — proto symbols whose reflex signatures are
   identical in every daughter are information-theoretically
   indistinguishable, so a reconstruction that lands anywhere in the
   same signature class counts as recovered.

Nothing in steps 1-3 ever looks at the etymology metadata; scoring does,
because grading is its job.
"""

import math

from .phonemes import Inventory

GAP = "∅"                 # marks a deleted segment in a correspondence
_TYPE_MISMATCH = 6.0       # feature distance between a vowel and a consonant
_DELETION_DISTANCE = 3.0  # pseudo-distance between a segment and GAP
_SMOOTHING = 0.15          # pseudo-count weight for unseen correspondences
_TAU = 1.6                 # temperature of the feature-distance smoothing
_KERNEL_TAU = 1.0          # how far correspondence evidence spreads in feature space
_CHANGE_TAU = 1.25         # discount on evidence that needs a large feature change
_E = 2.718281828
_GAP_LAW = pow(_E, -3.0 / 1.25)   # change-cost prior for a deletion
_COST_WEIGHT = 4.0              # nats of run score per unit of change cost
_GAP_COST = 1.0                 # directional cost of a deletion

# Directional weights: lenition is cheap, fortition is expensive. Real
# comparative reconstruction argues this way — "p became f" is a natural
# chain shift, "f became p" is implausible — so the engine's model
# selection prefers proto hypotheses whose implied laws run downhill.
_MANNER_COST = {
    ("stop", "fricative"): 0.5, ("fricative", "stop"): 3.0,
    ("stop", "affricate"): 0.8, ("affricate", "stop"): 2.5,
    ("affricate", "fricative"): 0.5, ("fricative", "affricate"): 2.0,
}
_DIR_CACHE = {}


def directional_cost(a, b, inventory):
    """Asymmetric cost of the change a -> b (lenition cheaper than fortition)."""
    if a == b:
        return 0.0
    if b == GAP:
        return _GAP_COST
    pa, pb = inventory[a], inventory[b]
    if pa.features.get("type") != pb.features.get("type"):
        return 5.0
    fa, fb = pa.features, pb.features
    cost = 0.0
    if "manner" in fa:
        cost += _MANNER_COST.get((fa["manner"], fb["manner"]), 1.4)
        if fa.get("place") != fb.get("place"):
            cost += 0.5 if {fa["place"], fb["place"]} <= {"bilabial", "labiodental"} else 1.0
        if fa.get("voice") != fb.get("voice"):
            cost += 0.8
        if fa.get("aspirated") != fb.get("aspirated"):
            cost += 0.3 if not fb.get("aspirated") else 1.8
    else:
        for key in ("height", "back", "round"):
            if fa.get(key) != fb.get(key):
                cost += 0.7
        if fa.get("long") != fb.get("long"):
            cost += 0.4 if not pb.features.get("long") else 1.0
    return cost
_GAP_PSEUDO = 0.03         # pseudo-count for deletions
_GAP_PENALTY = -2.0        # alignment score for a gap
_MAX_SIM = 6.0             # similarity of identical segments


# ---------------------------------------------------------------------------
# feature distance and alignment

def feature_distance(a, b, inventory):
    """Phonological distance between two symbols (0.0 for the same symbol)."""
    if a == b:
        return 0.0
    pa, pb = inventory[a], inventory[b]
    if pa.features.get("type") != pb.features.get("type"):
        return _TYPE_MISMATCH
    d = 0.0
    for key in set(pa.features) | set(pb.features):
        if key == "type":
            continue
        if pa.features.get(key) != pb.features.get(key):
            d += 1.0
    return d


def align(a, b, inventory):
    """Needleman–Wunsch alignment of two segment lists.

    Returns a list of ``(i, j)`` pairs where either index may be None
    (a gap). Match score is ``_MAX_SIM - feature_distance``; gaps score
    ``_GAP_PENALTY``.
    """
    n, m = len(a), len(b)
    score = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        score[i][0] = score[i - 1][0] + _GAP_PENALTY
    for j in range(1, m + 1):
        score[0][j] = score[0][j - 1] + _GAP_PENALTY
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            sub = score[i - 1][j - 1] + (_MAX_SIM - feature_distance(a[i - 1], b[j - 1], inventory))
            score[i][j] = max(sub,
                             score[i - 1][j] + _GAP_PENALTY,
                             score[i][j - 1] + _GAP_PENALTY)
    pairs = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and score[i][j] == score[i - 1][j - 1] + (
                _MAX_SIM - feature_distance(a[i - 1], b[j - 1], inventory)):
            pairs.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif i > 0 and score[i][j] == score[i - 1][j] + _GAP_PENALTY:
            pairs.append((i - 1, None))
            i -= 1
        else:
            pairs.append((None, j - 1))
            j -= 1
    pairs.reverse()
    return pairs


def word_distance(a, b, inventory):
    """Mean feature distance per aligned position between two words."""
    if not a or not b:
        return _DELETION_DISTANCE
    total = n = 0
    for i, j in align(a, b, inventory):
        if i is not None and j is not None:
            total += feature_distance(a[i], b[j], inventory)
            n += 1
        else:
            total += _DELETION_DISTANCE
            n += 1
    return total / max(n, 1)


# ---------------------------------------------------------------------------
# corpora

class Corpus:
    """One daughter language: a meaning-aligned word list."""

    __slots__ = ("name", "words")

    def __init__(self, name, words):
        self.name = name
        self.words = words        # gloss -> segment list

    @classmethod
    def from_evolution(cls, evo):
        """Daughter corpora from an Evolution, using no etymology metadata."""
        corpora = []
        for lang in evo.languages:
            words = {}
            for ety in evo.etymologies:
                segs = ety.reflexes[lang].segs
                if segs:
                    words[ety.gloss] = list(segs)
            corpora.append(cls(lang, words))
        return corpora


def drop_non_cognates(groups, inventory, factor=1.8, margin=1.5):
    """Remove words that pattern with no other member of their gloss group.

    A replacement or borrowing keeps its gloss but not its shape — a
    different root shares almost no segments (distance ~2.5+), while a
    genuinely divergent cognate still shares most of its material (~1-2).
    Each word's mean distance to the group is compared against the *other*
    members' mutual baseline distance plus an absolute margin, so a lone
    unchanged witness next to two shifted sisters survives while a true
    replacement does not. Groups of two are left alone (there is no
    majority to trust). Returns the filtered groups.
    """
    out = {}
    for gloss, members in groups.items():
        if len(members) < 3:
            out[gloss] = members
            continue
        names = list(members)
        pair = {}
        for i, n1 in enumerate(names):
            for n2 in names[i + 1:]:
                d = word_distance(members[n1], members[n2], inventory)
                pair[(n1, n2)] = pair[(n2, n1)] = d
        kept = {}
        for name in names:
            others = [n for n in names if n != name]
            mine = sum(pair[(name, o)] for o in others) / len(others)
            if len(others) > 1:
                base = sum(pair[(a, b)] for i, a in enumerate(others)
                          for b in others[i + 1:])
                base /= len(others) * (len(others) - 1) / 2
            else:
                base = pair[(name, others[0])]
            if mine <= factor * base + margin:
                kept[name] = members[name]
        out[gloss] = kept if len(kept) >= 2 else members
    return out


# ---------------------------------------------------------------------------
# the reconstruction engine

class Reconstruction:
    """The result of running the engine over a set of daughter corpora."""

    __slots__ = ("words", "correspondences", "iterations", "dropped",
                 "anchor", "log_likelihood")

    def __init__(self, words, correspondences, iterations, dropped,
                 anchor=None, log_likelihood=None):
        self.words = words                    # gloss -> reconstructed segments
        self.correspondences = correspondences  # lang -> {proto: {reflex: count}}
        self.iterations = iterations
        self.dropped = dropped                # glosses reduced by non-cognate filtering
        self.anchor = anchor                  # winning restart's anchor language
        self.log_likelihood = log_likelihood

    def form(self, gloss):
        segs = self.words.get(gloss)
        return "*" + "".join(segs) if segs else None


_law_cache = {}


def law_cost(p, r, inventory):
    """Prior plausibility of the change p -> r: natural changes are cheap."""
    key = (p, r)
    if key not in _law_cache:
        _law_cache[key] = pow(_E, -directional_cost(p, r, inventory) / _CHANGE_TAU)
    return _law_cache[key]


def _similarity_table(inventory, reflexes):
    """exp(-directional change cost/tau) for every (candidate, reflex) pair.

    The gap symbol is excluded (deletions get their own pseudo-count).
    """
    table = {}
    real = [r for r in reflexes if r != GAP]
    for p in inventory.phonemes:
        table[p] = {r: _SMOOTHING * pow(_E, -directional_cost(p, r, inventory) / _TAU)
                    for r in real}
    return table


def reconstruct(corpora, inventory=None, iterations=4, _runs=None):
    """Recover proto-forms from daughter corpora (see _engine for the loop)."""
    inventory = inventory or Inventory()
    groups = {}
    for corpus in corpora:
        for gloss, segs in corpus.words.items():
            groups.setdefault(gloss, {})[corpus.name] = segs
    kept = drop_non_cognates(groups, inventory)
    all_runs = _runs or _engine(corpora, kept, inventory, iterations)
    best_anchor, best_run, best_ll = None, None, None
    for anchor, estimate, ll in all_runs:
        if best_ll is None or ll > best_ll:
            best_anchor, best_run, best_ll = anchor, estimate, ll
    dropped = sorted(g for g in groups if len(groups[g]) - len(kept.get(g, {})) > 0)

    # Final pass: alignments once more, for the correspondence tables.
    correspondences = {c.name: {} for c in corpora}
    for gloss, proto in best_run.items():
        for name, segs in kept[gloss].items():
            for i, j in align(proto, segs, inventory):
                if i is None or j is None:
                    continue
                row = correspondences[name].setdefault(proto[i], {})
                row[segs[j]] = row.get(segs[j], 0) + 1
    return Reconstruction(best_run, correspondences, iterations, dropped,
                          best_anchor, best_ll)


def _engine(corpora, kept, inventory, iterations):
    """The EM loop, parameterized; returns [(anchor, estimate, score)].

    `corpora` is a list of Corpus objects (any order). The engine runs
    expectation-maximization once per anchor language and scores each run
    by a leave-one-out likelihood of its final estimate:

    * **E-step** — every daughter word is aligned to the current proto
      estimate (feature-aware Needleman–Wunsch). Each estimate position
      becomes a *column* holding the reflex every daughter shows there,
      GAP where it deleted the segment. Daughter segments that align to no
      estimate position are recorded as insertion runs at that boundary.
    * **M-step** — a kernel-smoothed correspondence model: from every
      observed (current proto symbol, reflex) pair, evidence propagates
      to feature-similar candidates, so the estimate can move to a
      symbol no daughter still has (the *p of Grimm's law, surviving
      only as f, θ and x). Each column is re-estimated by the candidate
      whose implied reflex distribution best explains the column, and
      boundaries where a majority of daughters inserted segments gain new
      columns, recovering positions the anchor language lost.
    * **Selection** — each run is scored by the likelihood of its final
      estimate with every column's *own* contribution to the
      correspondence weights subtracted before that column is scored
      (leave-one-out). Without this, a run that merges two proto
      phonemes is self-consistent and outscores the true split; with it,
      only correspondences that generalize across words earn likelihood.
    """
    symbols = list(inventory.phonemes)
    # All reflexes seen anywhere, for the smoothing table.
    reflexes = {GAP}
    for members in kept.values():
        for segs in members.values():
            reflexes.update(segs)
    reflexes.update(symbols)
    smooth = _similarity_table(inventory, sorted(reflexes))
    # Kernel: how much a (proto -> reflex) observation at symbol p says
    # about a candidate c. Sound change is feature-local, so evidence
    # transfers between phonologically similar symbols.
    kernel = {p: {c: pow(2.718281828, -feature_distance(p, c, inventory) / _KERNEL_TAU)
                  for c in symbols} for p in symbols}
    names = [c.name for c in corpora]

    def estep(estimate):
        columns = {}   # gloss -> [(current symbol or None, [(lang, reflex)])]
        for gloss, proto in estimate.items():
            cols = [[p, []] for p in proto]
            ins = {}   # boundary -> [(lang, [segments])]
            for name, segs in kept[gloss].items():
                pending = []
                for i, j in align(proto, segs, inventory):
                    if i is None:
                        pending.append(segs[j])
                        continue
                    if pending:
                        ins.setdefault(i, []).append((name, pending))
                        pending = []
                    cols[i][1].append((name, segs[j] if j is not None else GAP))
                if pending:
                    ins.setdefault(len(proto), []).append((name, pending))
            # Insertion recovery: a boundary where at least half the
            # languages (minimum two) inserted segments gains columns.
            members = kept[gloss]
            need = max(2, (len(members) + 1) // 2)
            extra = {}
            for b, lst in sorted(ins.items(), reverse=True):
                if len({n for n, _ in lst}) >= need:
                    width = min(len(s) for _, s in lst)
                    extra[b] = [[None, [(n, s[l]) for n, s in lst]]
                                for l in range(width)]
            merged = []
            for b in range(len(proto) + 1):
                if b in extra:
                    merged.extend(extra[b])
                if b < len(proto):
                    merged.append(cols[b])
            columns[gloss] = merged
        return columns

    def weights_from(columns):
        # Kernel-smoothed correspondence weights per daughter. An
        # observation (p -> r) supports candidate c in proportion to
        # exp(-d(c,p)/KERNEL_TAU) — c is feature-near p — times a
        # change-cost prior exp(-d(p,r)/CHANGE_TAU): regular sound
        # change is mostly local, so evidence that needs a large feature
        # change counts for less than an identity match.
        weights = {n: {} for n in names}   # lang -> reflex -> {cand: mass}
        for gloss, cols in columns.items():
            for p, col in cols:
                if p is None:
                    continue
                krow = kernel[p]
                for name, reflex in col:
                    law = _GAP_LAW if reflex == GAP else law_cost(p, reflex, inventory)
                    tab = weights[name].setdefault(reflex, {})
                    for cand in symbols:
                        tab[cand] = tab.get(cand, 0.0) + krow[cand] * law
        return weights

    def mstep(columns, weights):
        new_estimate = {}
        for gloss, cols in columns.items():
            rebuilt = []
            for _, col in cols:
                if not any(reflex != GAP for _, reflex in col):
                    continue      # deleted in every daughter: unrecoverable
                best, best_ll = None, None
                for cand in symbols:
                    score = 0.0
                    for name, reflex in col:
                        mass = weights[name].get(reflex, {}).get(cand, 0.0)
                        if reflex == GAP:
                            mass += _GAP_PSEUDO
                        else:
                            mass += smooth[cand].get(reflex, _SMOOTHING)
                        score += math.log(mass + 1e-12)
                    if best_ll is None or score > best_ll:
                        best, best_ll = cand, score
                rebuilt.append(best)
            new_estimate[gloss] = rebuilt
        return new_estimate

    def run_score(estimate):
        """Model selection: regularity minus the cost of the implied laws.

        Regularity alone cannot tell a true proto from a daughter posing
        as one — "the anchor is the ancestor" is internally consistent.
        The tiebreaker is the direction of the implied laws: a hypothesis
        under which daughters lenite (p > f, loss of aspiration) is
        cheap; one under which they fortify (f > p) is expensive, and
        rare in the real history of languages.

        Cost is counted per *law*, not per occurrence: two daughters with
        the same correspondence most likely share one innovation on their
        common branch, so a law spread across k languages costs
        ``cost * (1 + 0.25 (k-1))``, not k times the cost. Residual
        (non-dominant) correspondences are charged per occurrence —
        irregularity is real but rare.
        """
        pairs = []   # (language, proto symbol, reflex)
        for gloss, proto in estimate.items():
            for name, segs in kept[gloss].items():
                for i, j in align(proto, segs, inventory):
                    if i is None:
                        continue
                    pairs.append((name, proto[i], segs[j] if j is not None else GAP))
        # Regularity: leave-one-out multinomial likelihood of each
        # language's correspondence table (sound change is regular).
        counts = {}
        for name, p, r in pairs:
            row = counts.setdefault((name, p), {})
            row[r] = row.get(r, 0) + 1
        reg = 0.0
        alpha = 0.5
        for row in counts.values():
            n = sum(row.values())
            for r, k in row.items():
                reg += k * math.log((k - 1 + alpha)
                                    / (n - 1 + alpha * (len(row) + 1)) + 1e-12)
        # Law-level cost, deduplicated across daughters that share it.
        laws = {}          # (proto symbol, dominant reflex) -> languages
        residual = 0.0
        for (name, p), row in counts.items():
            dominant = max(row, key=row.get)
            laws.setdefault((p, dominant), set()).add(name)
            for r, k in row.items():
                if r != dominant:
                    residual += k * directional_cost(p, r, inventory)
        cost = residual
        for (p, dominant), langs in laws.items():
            share = 1.0 + 0.25 * (len(langs) - 1)
            cost += directional_cost(p, dominant, inventory) * share
        return reg - _COST_WEIGHT * cost

    def em_run(anchor):
        estimate = {}
        for g, members in kept.items():
            seed = members.get(anchor) or next(iter(members.values()))
            estimate[g] = list(seed)
        for _ in range(max(1, iterations)):
            columns = estep(estimate)
            estimate = mstep(columns, weights_from(columns))
        return estimate, run_score(estimate)

    return [(anchor,) + em_run(anchor) for anchor in names]


# ---------------------------------------------------------------------------
# scoring against the seeded proto

def signature_classes(evo, inventory):
    """Equivalence classes of proto symbols by reflex signature.

    For every occurrence of every proto symbol, the signature is the
    tuple of reflexes (one per daughter, GAP where the position was
    deleted) at the aligned position. Two proto symbols whose sets of
    signatures are identical cannot be told apart from the daughters, by
    any method: they are one recoverability class.
    """
    langs = evo.languages
    profiles = {}
    for ety in evo.etymologies:
        proto = ety.entry.segs
        per_lang = []
        for lang in langs:
            segs = ety.reflexes[lang].segs
            sig = {}
            for i, j in align(proto, segs, inventory):
                if i is not None:
                    sig[i] = segs[j] if j is not None else GAP
            per_lang.append(sig)
        for pos, symbol in enumerate(proto):
            sig = tuple(s.get(pos, GAP) for s in per_lang)
            profiles.setdefault(symbol, set()).add(sig)
    groups = {}
    for symbol, profile in sorted(profiles.items()):
        groups.setdefault(frozenset(profile), []).append(symbol)
    class_of = {}
    for members in groups.values():
        for symbol in members:
            class_of[symbol] = frozenset(members)
    return [sorted(m) for m in groups.values()], class_of


def score(reconstruction, evo, inventory=None):
    """Grade a reconstruction against the true proto-language.

    Returns a dict with:
    * ``exact`` / ``exact_rate`` — proto phonemes recovered exactly
    * ``recovered`` / ``recovered_rate`` — recovered up to the signature
      class (what any method could know)
    * ``unrecoverable_rate`` — true segments in non-singleton classes
    * ``words`` — per-gloss (gloss, true form, reconstructed form,
      exact count, recovered count, true length)
    * ``confusion`` — {true symbol: {reconstructed symbol: count}}
    * ``classes`` — the signature classes themselves
    """
    inventory = inventory or evo.ruleset.inventory
    classes, class_of = signature_classes(evo, inventory)
    exact = recovered = total = unrecoverable = 0
    words = []
    confusion = {}
    for ety in evo.etymologies:
        true = ety.entry.segs
        est = reconstruction.words.get(ety.gloss)
        e_n = r_n = 0
        if est is not None:
            for i, j in align(est, true, inventory):
                if i is None or j is None:
                    continue
                got, want = est[i], true[j]
                row = confusion.setdefault(want, {})
                row[got] = row.get(got, 0) + 1
                if got == want:
                    e_n += 1
                if got in class_of.get(want, frozenset((want,))):
                    r_n += 1
        exact += e_n
        recovered += r_n
        total += len(true)
        unrecoverable += sum(1 for s in true if len(class_of.get(s, (s,))) > 1)
        words.append((ety.gloss, "".join(true),
                     "".join(est) if est else None, e_n, r_n, len(true)))
    return {
        "exact": exact,
        "recovered": recovered,
        "total": total,
        "unrecoverable": unrecoverable,
        "exact_rate": exact / total if total else 1.0,
        "recovered_rate": recovered / total if total else 1.0,
        "unrecoverable_rate": unrecoverable / total if total else 0.0,
        "words": words,
        "confusion": confusion,
        "classes": classes,
    }
