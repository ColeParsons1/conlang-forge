"""Command line interface.

    python3 -m conlang evolve --rules rules/grimm.py --gens 3 --out lexicon.html
    python3 -m conlang trace --rules rules/grimm.py father
    python3 -m conlang trace --rules rules/grimm.py --form kʷetwores
    python3 -m conlang apply "p > f / _V" pater apa
    python3 -m conlang generate --rules rules/grimm.py --count 12 --seed 7
    python3 -m conlang check --rules rules/grimm.py
    python3 -m conlang correspond --rules rules/grimm.py --position first
    python3 -m conlang inventory --rules rules/grimm.py
    python3 -m conlang reconstruct --rules rules/grimm.py
    python3 -m conlang benchmark --rules rules/grimm.py --words 300 --seed 42
"""

import argparse
import json
import sys

from .evolution import (LexEntry, evolve, lexicon_violations, load_lexicon, load_ruleset,
                        order_effects,
                        write_daughter_lexicons)
from .phonemes import Inventory, SegmentError
from .phonotactics import PhonotacticsError, from_spec
from .reconstruct import Corpus, reconstruct, score
from .report import evolution_data, write_csv, write_html, write_markdown
from .soundchange import Rule, RuleError


def _load(args):
    rs = load_ruleset(args.rules)
    lexicon_path = args.lexicon or rs.lexicon_path
    if not lexicon_path:
        raise ValueError("no lexicon: pass --lexicon or set LEXICON in the rule file")
    return rs, load_lexicon(lexicon_path, rs.inventory)


def cmd_evolve(args):
    rs, lexicon = _load(args)
    evo = evolve(rs, lexicon, args.gens)
    langs = evo.languages
    shown = evo.etymologies if args.all else evo.etymologies[:args.show]
    gw = max([len("gloss")] + [len(e.gloss) for e in shown]) + 2
    cols = [rs.proto] + langs
    if args.spell:
        def show(ety, lang):
            return evo.spelling(ety, lang)
    else:
        def show(ety, lang):
            return ety.reflexes[lang].form
    widths = [max([len(c)] + [len(e.proto) + 1 for e in shown]) + 2 if i == 0 else
              max([len(c)] + [len(show(e, c)) for e in shown]) + 2
              for i, c in enumerate(cols)]
    header = "gloss".ljust(gw) + "".join(c.ljust(w) for c, w in zip(cols, widths))
    print(header.rstrip())
    print("-" * len(header.rstrip()))
    for ety in shown:
        cells = ["*" + ety.proto] + [show(ety, n) or "∅" for n in langs]
        print((ety.gloss.ljust(gw) + "".join(c.ljust(w) for c, w in zip(cells, widths))).rstrip())
    if len(shown) < len(evo.etymologies):
        print("... (%d more)" % (len(evo.etymologies) - len(shown)))
    print()
    total = sum(sum(c.values()) for c in evo.rule_counts.values())
    print("%d proto words, %d daughters, %d generation(s), %d cognate groups, "
          "%d rule applications" % (len(lexicon), len(langs),
                                    args.gens if args.gens is not None else
                                    max(len(d.generations) for d in rs.daughters),
                                    len(evo.cognate_sets()), total))
    for n in langs:
        merged = evo.mergers(n)
        if merged:
            print("  %s mergers: %s" % (n, "; ".join("%s (%s)" % (f, ", ".join(g))
                                                     for f, g in sorted(merged.items()))))
    if args.out:
        write_html(evo, args.out)
        print("wrote %s" % args.out)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(evolution_data(evo), fh, ensure_ascii=False, indent=1, sort_keys=True)
        print("wrote %s" % args.json)
    if args.csv:
        write_csv(evo, args.csv)
        print("wrote %s" % args.csv)
    if args.markdown:
        write_markdown(evo, args.markdown, spell=args.spell)
        print("wrote %s" % args.markdown)
    if args.tsv_dir:
        for path in write_daughter_lexicons(evo, args.tsv_dir):
            print("wrote %s" % path)
    return 0


def cmd_check(args):
    rs, lexicon = _load(args)
    evo = evolve(rs, lexicon, args.gens)
    dead = evo.unused_rules()
    total_rules = 0
    for d in rs.daughters:
        gens = d.generations if args.gens is None else d.generations[:args.gens]
        counts = evo.rule_counts[d.name]
        print("%s" % d.name)
        for number, rules in enumerate(gens, 1):
            for rule in rules:
                total_rules += 1
                n = counts.get(rule.text, 0)
                print("  gen %d  %5d  %s%s" % (number, n, rule.name,
                                               "" if n else "   <- never fires"))
    n_dead = sum(len(v) for v in dead.values())
    print()
    print("%d rules checked against %d words: %d never fire"
          % (total_rules, len(lexicon), n_dead))
    bad_forms = lexicon_violations(rs, lexicon)
    if rs.proto_phonotactics:
        print("%d of %d proto-forms break PROTO_PHONOTACTICS"
              % (len(bad_forms), len(lexicon)))
        for entry, problems in bad_forms:
            print("  '%s' *%s: %s" % (entry.gloss, entry.form, "; ".join(problems)))
    if args.order:
        effects = order_effects(rs, lexicon, args.gens)
        mattering = [e for e in effects if e.changed]
        print()
        print("Rule order: %d of %d adjacent pairs change the output if swapped"
              % (len(mattering), len(effects)))
        for e in mattering:
            gloss, kept, alt = e.example
            print("  %s gen %d: %s  before  %s" % (e.language, e.generation,
                                                  e.first.name, e.second.name))
            print("      %d word(s); e.g. '%s' %s, swapped %s" % (e.changed, gloss,
                                                               kept or "∅", alt or "∅"))
    return 1 if ((n_dead or bad_forms) and args.strict) else 0


def cmd_correspond(args):
    rs, lexicon = _load(args)
    evo = evolve(rs, lexicon, args.gens)
    langs = evo.languages
    tables = {lang: evo.correspondences(lang, args.position) for lang in langs}
    protos = sorted({seg for t in tables.values() for seg in t},
                    key=lambda seg: (-sum(tables[langs[0]].get(seg, {}).values()), seg))

    def cell(row):
        ranked = sorted(row.items(), key=lambda kv: (-kv[1], kv[0]))
        return " ".join("%s:%d" % kv for kv in ranked)

    rows = [[rs.proto + " (" + args.position + ")"] + langs]
    for seg in protos:
        rows.append(["*" + seg] + [cell(tables[lang].get(seg, {})) for lang in langs])
    widths = [max(len(r[i]) for r in rows) + 2 for i in range(len(rows[0]))]
    for k, r in enumerate(rows):
        print("".join(c.ljust(w) for c, w in zip(r, widths)).rstrip())
        if k == 0:
            print("-" * (sum(widths) - 2))
    print()
    print("reflex:count, most frequent first; one dominant reflex per row means a "
          "regular change")
    return 0


def cmd_inventory(args):
    rs, lexicon = _load(args)
    evo = evolve(rs, lexicon, args.gens)
    inv = rs.inventory

    def split(segs):
        cons = [x for x in segs if inv[x].is_consonant]
        vows = [x for x in segs if inv[x].is_vowel]
        return " ".join(cons), " ".join(vows)

    proto = evo.phonemes()
    c, v = split(proto)
    print("%s: %d phonemes" % (rs.proto, len(proto)))
    print("  consonants  %s" % c)
    print("  vowels      %s" % v)
    for lang in evo.languages:
        ch = evo.inventory_changes(lang)
        c, v = split(ch["phonemes"])
        print()
        print("%s: %d phonemes" % (lang, len(ch["phonemes"])))
        print("  consonants  %s" % c)
        print("  vowels      %s" % v)
        print("  gained      %s" % (" ".join(ch["gained"]) or "-"))
        print("  lost        %s" % (" ".join(ch["lost"]) or "-"))
    return 0


def cmd_trace(args):
    if (args.gloss is None) == (args.form is None):
        print("conlang: give a gloss from the lexicon or --form, not both",
              file=sys.stderr)
        return 2
    if args.form is not None:
        # An ad-hoc proto-form: no lexicon needed.
        rs = load_ruleset(args.rules)
        form = args.form.lstrip("*")
        lexicon = [LexEntry("(ad hoc)", form, form, rs.inventory.segment(form))]
        evo = evolve(rs, lexicon, args.gens)
        ety = evo.etymologies[0]
    else:
        rs, lexicon = _load(args)
        evo = evolve(rs, lexicon, args.gens)
        try:
            ety = evo.lookup(args.gloss)
        except KeyError:
            print("no gloss %r in the lexicon" % args.gloss, file=sys.stderr)
            return 1
    print("'%s'  %s *%s  (root *%s)" % (ety.gloss, rs.proto, ety.proto, ety.root))
    for lang in evo.languages:
        rx = ety.reflexes[lang]
        print("\n%s: %s" % (lang, " > ".join(rx.chain())))
        for st in rx.stages:
            for rule, before, after in st.fired:
                print("  gen %d  %-44s %s > %s" % (st.generation, rule.text,
                                                   "".join(before), "".join(after) or "∅"))
            if st.replaced:
                regular, reason = st.replaced
                print("  gen %d  %-44s %s > %s" % (st.generation,
                                                   "replaced: " + (reason or "lexical replacement"),
                                                   regular or "∅", "".join(st.after) or "∅"))
    return 0


def _read_words(path):
    """Words from a file (or stdin for "-"): whitespace separated, # comments."""
    if path == "-":
        text = sys.stdin.read()
    else:
        with open(path, "r", encoding="utf-8") as fh:
            text = fh.read()
    words = []
    for line in text.splitlines():
        words.extend(line.split("#", 1)[0].split())
    return [w.lstrip("*") for w in words]


def cmd_apply(args):
    inv = Inventory()
    classes = dict(c.split("=", 1) for c in args.cls) if args.cls else None
    rules = [Rule.parse(r, inv, classes) for r in args.rule]
    words = list(args.words)
    if args.words_file:
        words.extend(_read_words(args.words_file))
    if not words:
        print("conlang: no words given (pass them as arguments or with --words-file)",
              file=sys.stderr)
        return 2
    for word in words:
        segs = inv.segment(word)
        steps = [word]
        for rule in rules:
            segs = rule.apply(segs)
            steps.append("".join(segs) or "∅")
        print(" > ".join(steps))
    return 0


def cmd_generate(args):
    rs = load_ruleset(args.rules)
    spec = rs.phonotactics
    if not spec:
        print("rule file defines no PHONOTACTICS", file=sys.stderr)
        return 1
    ph = from_spec(spec, rs.inventory)
    words = ph.generate_words(args.count, seed=args.seed)
    for w in words:
        sylls = ph.syllabify(rs.inventory.segment(w))
        print("%-14s %s" % (w, ".".join("".join(s) for s in sylls)))
    if args.tsv:
        # A starter lexicon in the seed format: numbered
        # glosses (word01, word02, ...) to rename, each its own root.
        width = len(str(len(words)))
        with open(args.tsv, "w", encoding="utf-8") as fh:
            fh.write("# %d roots generated from %s (seed %d): gloss<TAB>root<TAB>form\n"
                     % (len(words), args.rules, args.seed))
            fh.write("# Rename the glosses, then: python3 -m conlang evolve --rules %s "
                     "--lexicon %s\n" % (args.rules, args.tsv))
            for n, w in enumerate(words, 1):
                fh.write("word%0*d\t%s\t%s\n" % (width, n, w, w))
        print("wrote %s" % args.tsv)
    return 0


def cmd_reconstruct(args):
    rs, lexicon = _load(args)
    evo = evolve(rs, lexicon, args.gens)
    corpora = Corpus.from_evolution(evo)
    r = reconstruct(corpora, rs.inventory, iterations=args.iters)
    s = score(r, evo)
    print("Reconstructed %s from %d daughter lexicons (winning anchor run: %s)"
          % (rs.proto, len(corpora), r.anchor))
    if r.dropped:
        print("non-cognates dropped from %d gloss group(s): %s"
              % (len(r.dropped), ", ".join(r.dropped)))
    print()
    shown = s["words"] if args.all else s["words"][:args.show]
    for gloss, true, est, e_n, r_n, ln in shown:
        print("  %-14s *%-12s -> *%-12s  %d/%d" % (gloss, true, est, e_n, ln))
    if len(shown) < len(s["words"]):
        print("  ... (%d more)" % (len(s["words"]) - len(shown)))
    print()
    print("exact      %d/%d = %.1f%%" % (s["exact"], s["total"], 100 * s["exact_rate"]))
    print("recovered  %d/%d = %.1f%%  (up to the recoverability class)"
          % (s["recovered"], s["total"], 100 * s["recovered_rate"]))
    print("unrecoverable true segments: %.1f%%" % (100 * s["unrecoverable_rate"]))
    errs = [(w, row) for w, row in s["confusion"].items()
            if sum(v for k, v in row.items() if k != w)]
    if errs:
        print()
        print("largest confusions (true -> reconstructed: count):")
        for want, row in sorted(errs, key=lambda kv: -sum(v for k, v in kv[1].items()
                                                          if k != kv[0]))[:6]:
            print("  *%-3s -> %s" % (want, " ".join("%s:%d" % kv for kv in
                                                sorted(row.items(), key=lambda x: -x[1]))))
    return 0


def cmd_benchmark(args):
    rs = load_ruleset(args.rules)
    if not rs.phonotactics:
        print("rule file defines no PHONOTACTICS", file=sys.stderr)
        return 1
    ph = from_spec(rs.phonotactics, rs.inventory)
    words = ph.generate_words(args.words, seed=args.seed)
    width = len(str(len(words)))
    entries = [LexEntry("word%0*d" % (width, n + 1), "r%d" % (n + 1), w,
                        rs.inventory.segment(w)) for n, w in enumerate(words)]
    evo = evolve(rs, entries, args.gens)
    corpora = Corpus.from_evolution(evo)
    r = reconstruct(corpora, rs.inventory, iterations=args.iters)
    s = score(r, evo)
    print("%d words, %d daughters, %d generations, anchor %s (seed %d)"
          % (len(entries), len(corpora),
             args.gens if args.gens is not None else
             max(len(d.generations) for d in rs.daughters), r.anchor, args.seed))
    print("exact      %.1f%%  (%d/%d)" % (100 * s["exact_rate"], s["exact"], s["total"]))
    print("recovered  %.1f%%  (up to the recoverability class)" % (100 * s["recovered_rate"]))
    print("unrecoverable true segments: %.1f%%" % (100 * s["unrecoverable_rate"]))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="python3 -m conlang",
                                description="Constructed-language toolkit")
    sub = p.add_subparsers(dest="command")

    e = sub.add_parser("evolve", help="evolve a proto-lexicon into daughter languages")
    e.add_argument("--rules", required=True, help="rule-set Python file")
    e.add_argument("--lexicon", help="TSV lexicon (default: LEXICON from the rule file)")
    e.add_argument("--gens", type=int, default=None, help="generations to apply")
    e.add_argument("--out", help="write an HTML report here")
    e.add_argument("--json", help="write the evolution data as JSON here")
    e.add_argument("--csv", help="write the lexicon table as CSV here")
    e.add_argument("--markdown", help="write the lexicon table as Markdown here "
                                      "(with --spell, spellings are added)")
    e.add_argument("--spell", action="store_true",
                   help="print daughter words in each daughter's romanization")
    e.add_argument("--tsv-dir", help="write each daughter's lexicon as <name>.tsv here")
    e.add_argument("--show", type=int, default=12, help="rows to print")
    e.add_argument("--all", action="store_true", help="print every row")
    e.set_defaults(func=cmd_evolve)

    t = sub.add_parser("trace", help="show one word's full etymology")
    t.add_argument("gloss", nargs="?", help="a gloss from the lexicon")
    t.add_argument("--form", help="trace an ad-hoc proto-form instead, e.g. --form bʰero")
    t.add_argument("--rules", required=True)
    t.add_argument("--lexicon")
    t.add_argument("--gens", type=int, default=None)
    t.set_defaults(func=cmd_trace)

    c = sub.add_parser("check", help="report how often each rule fires; flag dead rules")
    c.add_argument("--rules", required=True)
    c.add_argument("--lexicon")
    c.add_argument("--gens", type=int, default=None)
    c.add_argument("--strict", action="store_true", help="exit 1 if any rule never fires")
    c.add_argument("--order", action="store_true",
                   help="also report which adjacent rule pairs depend on their order")
    c.set_defaults(func=cmd_check)

    r = sub.add_parser("correspond", help="tabulate sound correspondences at word edges")
    r.add_argument("--rules", required=True)
    r.add_argument("--lexicon")
    r.add_argument("--gens", type=int, default=None)
    r.add_argument("--position", choices=("first", "last"), default="first",
                   help="compare first or last segments (default: first)")
    r.set_defaults(func=cmd_correspond)

    i = sub.add_parser("inventory", help="phoneme inventories, and what each daughter gained or lost")
    i.add_argument("--rules", required=True)
    i.add_argument("--lexicon")
    i.add_argument("--gens", type=int, default=None)
    i.set_defaults(func=cmd_inventory)

    a = sub.add_parser("apply", help="apply ad-hoc rules to words")
    a.add_argument("rule", action="append", help="a rule, e.g. \"p > f / _V\"")
    a.add_argument("words", nargs="*")
    a.add_argument("--words-file", help="read more words from this file ('-' for stdin)")
    a.add_argument("--rule", dest="rule", action="append", help="additional rules, in order")
    a.add_argument("--class", dest="cls", action="append",
                   help="define a class, e.g. --class \"E=e i\"")
    a.set_defaults(func=cmd_apply)

    g = sub.add_parser("generate", help="generate words from the rule file's phonotactics")
    g.add_argument("--rules", required=True)
    g.add_argument("--count", type=int, default=20)
    g.add_argument("--seed", type=int, default=0)
    g.add_argument("--tsv", help="also write the words as a starter lexicon TSV")
    g.set_defaults(func=cmd_generate)

    rc = sub.add_parser("reconstruct",
                        help="rebuild the proto-language from the daughter lexicons alone")
    rc.add_argument("--rules", required=True)
    rc.add_argument("--lexicon")
    rc.add_argument("--gens", type=int, default=None)
    rc.add_argument("--iters", type=int, default=4, help="EM rounds per anchor run")
    rc.add_argument("--show", type=int, default=12, help="rows to print")
    rc.add_argument("--all", action="store_true", help="print every row")
    rc.set_defaults(func=cmd_reconstruct)

    b = sub.add_parser("benchmark",
                       help="generate a lexicon, evolve it, reconstruct it, score it")
    b.add_argument("--rules", required=True)
    b.add_argument("--words", type=int, default=300, help="words to generate")
    b.add_argument("--seed", type=int, default=42)
    b.add_argument("--gens", type=int, default=None)
    b.add_argument("--iters", type=int, default=4, help="EM rounds per anchor run")
    b.set_defaults(func=cmd_benchmark)

    args = p.parse_args(argv)
    if args.command is None:
        p.print_help()
        return 2
    try:
        return args.func(args)
    except (RuleError, SegmentError, PhonotacticsError, ValueError, OSError) as err:
        print("conlang: %s" % err, file=sys.stderr)
        return 1
