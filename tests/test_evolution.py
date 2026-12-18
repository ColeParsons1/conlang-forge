import json
import os
import subprocess
import sys
import tempfile
import unittest

from conlang.evolution import (build_ruleset, evolve, load_lexicon, load_ruleset,
                               write_daughter_lexicons, LexEntry, order_effects,
                               lexicon_violations)
from conlang.report import evolution_data, render_html, render_markdown
from conlang.soundchange import apply_rules

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RULES = os.path.join(ROOT, "rules", "grimm.py")


def grimm():
    rs = load_ruleset(RULES)
    return rs, load_lexicon(rs.lexicon_path, rs.inventory)


class SeedDataTests(unittest.TestCase):
    def test_lexicon_size_and_roots(self):
        rs, lex = grimm()
        self.assertGreaterEqual(len(lex), 60)
        self.assertEqual(len({e.gloss for e in lex}), len(lex))
        roots = {}
        for e in lex:
            roots.setdefault(e.root, []).append(e.gloss)
        self.assertEqual(sorted(roots["bʰer"]), ["bearer", "burden", "carry"])

    def test_seed_lexicon_obeys_proto_phonotactics(self):
        rs, lex = grimm()
        self.assertEqual(rs.proto_phonotactics["templates"], ["(C)(C)V(C)(C)"])
        self.assertEqual(lexicon_violations(rs, lex), [])
        # A malformed form is reported with its problems.
        bad = LexEntry("bad", "bad", "strkta", rs.inventory.segment("strkta"))
        [(entry, problems)] = lexicon_violations(rs, lex + [bad])
        self.assertIs(entry, bad)
        self.assertTrue(problems)
        # No PROTO_PHONOTACTICS means nothing to audit.
        self.assertEqual(lexicon_violations(build_ruleset("P", []), [bad]), [])

    def test_three_daughters_three_generations(self):
        rs, _ = grimm()
        self.assertEqual([d.name for d in rs.daughters], ["Northwind", "Southmarch", "Eastreach"])
        for d in rs.daughters:
            self.assertEqual(len(d.generations), 3)


class EvolutionTests(unittest.TestCase):
    def setUp(self):
        self.rs, self.lex = grimm()
        self.evo = evolve(self.rs, self.lex, 3)

    def test_known_reflexes(self):
        father = self.evo.lookup("father")
        self.assertEqual(father.reflexes["Northwind"].form, "faðer")   # Grimm + Verner
        self.assertEqual(father.reflexes["Southmarch"].form, "ater")   # Celtic p-loss
        self.assertEqual(father.reflexes["Eastreach"].form, "patar")   # e/o merger
        self.assertEqual(self.evo.lookup("brother").reflexes["Northwind"].form, "broːðer")
        self.assertEqual(self.evo.lookup("hundred").reflexes["Eastreach"].form, "tʃantam")
        self.assertEqual(self.evo.lookup("cloud").reflexes["Northwind"].form, "nebloː")

    def test_etymology_links(self):
        by_gloss = {e.gloss: e for e in self.lex}
        for ety in self.evo.etymologies:
            entry = by_gloss[ety.gloss]
            self.assertIs(ety.entry, entry)
            self.assertEqual(ety.proto, entry.form)
            self.assertEqual(ety.root, entry.root)
            for d in self.rs.daughters:
                rx = ety.reflexes[d.name]
                chain = rx.chain()
                self.assertEqual(chain[0], entry.form)
                self.assertEqual(chain[-1], rx.form)
                self.assertEqual(len(chain), 4)
                # Each stage links to the previous one and replays exactly.
                current = entry.segs
                for st, rules in zip(rx.stages, d.generations):
                    self.assertEqual(st.before, current)
                    replay, trace = apply_rules(rules, current)
                    self.assertEqual(st.after, replay)
                    self.assertEqual([r.text for r, _, _ in st.fired],
                                     [r.text for r, _, _ in trace])
                    current = st.after

    def test_cognate_sets_group_by_root(self):
        sets = {cs.root: cs for cs in self.evo.cognate_sets()}
        self.assertEqual(len(sets), len({e.root for e in self.lex}))
        carry = sets["bʰer"]
        glosses = {g for (_, g, _) in carry.members}
        self.assertEqual(glosses, {"carry", "bearer", "burden"})
        # proto + 3 daughters for each of the 3 glosses
        self.assertEqual(len(carry.members), 12)
        langs = {lang for (lang, _, _) in carry.members}
        self.assertEqual(langs, {"Proto-Aurelic", "Northwind", "Southmarch", "Eastreach"})
        for lang, gloss, form in carry.members:
            ety = self.evo.lookup(gloss)
            expected = ety.proto if lang == "Proto-Aurelic" else ety.reflexes[lang].form
            self.assertEqual(form, expected)

    def test_generations_limit(self):
        one = evolve(self.rs, self.lex, 1)
        father = one.lookup("father").reflexes["Northwind"]
        self.assertEqual(father.form, "faθer")    # Grimm only, no Verner yet
        self.assertEqual(len(father.stages), 1)

    def test_determinism(self):
        a = render_html(evolve(self.rs, self.lex, 3))
        b = render_html(evolve(*grimm(), generations=3))
        self.assertEqual(a, b)

    def test_unused_rules(self):
        rs, lex = grimm()
        self.assertEqual(evolve(rs, lex).unused_rules(), {})
        # Rules a lexicon never exercises are reported with their generation.
        rs = build_ruleset("P", [{"name": "D", "generations": [["p > f"], ["x > h / _#"]]}])
        dead = evolve(rs, lex).unused_rules()
        self.assertEqual([(g, r.text) for g, r in dead["D"]], [(2, "x > h / _#")])
        self.assertEqual(evolve(rs, lex, generations=1).unused_rules(), {})

    def test_daughter_lexicons_round_trip(self):
        rs, lex = grimm()
        evo = evolve(rs, lex)
        with tempfile.TemporaryDirectory() as tmp:
            paths = write_daughter_lexicons(evo, os.path.join(tmp, "out"))
            self.assertEqual([os.path.basename(p) for p in paths],
                             ["Northwind.tsv", "Southmarch.tsv", "Eastreach.tsv"])
            north = load_lexicon(paths[0], rs.inventory)
            self.assertEqual([e.gloss for e in north], [e.gloss for e in lex])
            self.assertEqual([e.root for e in north], [e.root for e in lex])
            self.assertEqual(north[0].form, evo.lookup("father").reflexes["Northwind"].form)

    def test_daughter_lexicon_skips_lost_words(self):
        rs = build_ruleset("P", [{"name": "D", "generations": [["a > ∅"]]}])
        lex = [LexEntry(g, g, f, rs.inventory.segment(f))
               for g, f in (("one", "a"), ("two", "ta"))]
        with tempfile.TemporaryDirectory() as tmp:
            path = write_daughter_lexicons(evolve(rs, lex), tmp)[0]
            text = open(path, encoding="utf-8").read()
            self.assertIn("two\ttwo\tt\n", text)
            self.assertIn("# lost entirely: one", text)
            self.assertEqual([e.gloss for e in load_lexicon(path)], ["two"])

    def test_romanization_profiles(self):
        rs, lex = grimm()
        evo = evolve(rs, lex)
        father = evo.lookup("father")
        self.assertEqual(father.reflexes["Northwind"].form, "faðer")
        self.assertEqual(evo.spelling(father, "Northwind"), "faðer")
        self.assertEqual(evo.spelling(evo.lookup("hundred"), "Northwind"), "henþan")
        self.assertEqual(evo.spelling(evo.lookup("hundred"), "Eastreach"), "cantam")
        self.assertEqual(evo.spelling(evo.lookup("son"), "Eastreach"), "hunuṣ")
        # Unlisted segments pass through; profiles are per daughter.
        rs2 = build_ruleset("P", [{"name": "D", "generations": [], "romanize": {"ʃ": "sh"}}])
        self.assertEqual(rs2.daughters[0].spell(["ʃ", "a", "k"]), "shak")
        with self.assertRaises(ValueError):
            build_ruleset("P", [{"name": "D", "generations": [], "romanize": {"Q": "q"}}])
        data = evolution_data(evo)
        self.assertEqual(data["entries"][0]["reflexes"]["Northwind"]["spelling"], "faðer")
        self.assertEqual(data["languages"][2]["romanization"]["ʃ"], "ṣ")

    def test_branching_daughters(self):
        rs = load_ruleset(os.path.join(ROOT, "rules", "tree.py"))
        lex = load_lexicon(rs.lexicon_path, rs.inventory)
        west, low, high = rs.daughters
        self.assertEqual((low.parent, low.inherited, len(low.generations)), ("Westmark", 1, 2))
        self.assertIs(low.generations[0], west.generations[0])
        self.assertEqual(high.lineage(rs), ["Proto-Aurelic", "Westmark", "Highmark"])
        # Romanization is inherited and can be extended.
        self.assertEqual(high.romanization["θ"], "th")
        self.assertEqual(high.romanization["ts"], "z")
        evo = evolve(rs, lex)
        for ety in evo.etymologies:
            west_rx = ety.reflexes["Westmark"]
            for child in ("Lowmark", "Highmark"):
                rx = ety.reflexes[child]
                # The child's chain passes through the parent's final form.
                self.assertEqual(rx.chain()[:2], west_rx.chain(), ety.gloss)
        father = evo.lookup("father")
        self.assertEqual(father.reflexes["Westmark"].form, "faθer")
        self.assertEqual(father.reflexes["Lowmark"].form, "faðer")
        self.assertEqual(evo.spelling(father, "Lowmark"), "fadher")
        self.assertEqual(evo.lookup("ten").reflexes["Highmark"].form, "tsexon")
        # --gens 1 stops every branch at the split.
        evo1 = evolve(rs, lex, generations=1)
        self.assertEqual(evo1.lookup("ten").reflexes["Highmark"].form,
                         evo1.lookup("ten").reflexes["Westmark"].form)

    def test_lexical_replacement(self):
        rs = load_ruleset(os.path.join(ROOT, "rules", "tree.py"))
        lex = load_lexicon(rs.lexicon_path, rs.inventory)
        evo = evolve(rs, lex)
        dog = evo.lookup("dog")
        low = dog.reflexes["Lowmark"]
        self.assertEqual(low.form, "rakka")
        self.assertTrue(low.replaced)
        self.assertEqual(low.stages[1].replaced, ("xwon", "taboo replacement"))
        self.assertEqual(low.chain(), ["kwon", "xwon", "rakka"])
        # Other daughters keep the inherited word.
        self.assertFalse(dog.reflexes["Highmark"].replaced)
        self.assertEqual(dog.reflexes["Highmark"].form, "xwon")
        # The replacement drops out of the cognate set.
        [kwon] = [c for c in evo.cognate_sets() if c.root == "kwon"]
        self.assertNotIn("Lowmark", [m[0] for m in kwon.members])
        self.assertIn("Highmark", [m[0] for m in kwon.members])
        # Exported to the report data, only where it happened.
        data = evolution_data(evo)
        entry = [e for e in data["entries"] if e["gloss"] == "dog"][0]
        self.assertEqual(entry["reflexes"]["Lowmark"]["stages"][1]["replaced"],
                         {"regular": "xwon", "reason": "taboo replacement"})
        self.assertNotIn("replaced", entry["reflexes"]["Highmark"]["stages"][1])
        # Stopping before the replacement's generation leaves the word alone.
        self.assertEqual(evolve(rs, lex, 1).lookup("dog").reflexes["Lowmark"].form, "xwon")

    def test_replacement_inherited_and_validated(self):
        lex = [LexEntry("dog", "kwon", "kwon", ["k", "w", "o", "n"])]
        rs = build_ruleset("P", [
            {"name": "A", "generations": [["k > x"]], "replacements": [(1, "dog", "hund")]},
            {"name": "B", "parent": "A", "generations": [["u > o"]]},
        ])
        evo = evolve(rs, lex)
        self.assertEqual(evo.lookup("dog").reflexes["B"].form, "hond")
        with self.assertRaises(ValueError):   # generation out of range
            build_ruleset("P", [{"name": "A", "generations": [["k > x"]],
                                 "replacements": [(2, "dog", "hund")]}])
        rs = build_ruleset("P", [{"name": "A", "generations": [["k > x"]],
                                  "replacements": [(1, "cat", "kat")]}])
        with self.assertRaises(ValueError):   # unknown gloss
            evolve(rs, lex)

    def test_rule_exemptions(self):
        rs = load_ruleset(os.path.join(ROOT, "rules", "tree.py"))
        lex = load_lexicon(rs.lexicon_path, rs.inventory)
        shift = rs.daughters[2].generations[1][0]
        self.assertEqual(shift.exempt, frozenset(["two"]))
        evo = evolve(rs, lex)
        # "two" keeps t in Highmark; other words still shift.
        self.assertEqual(evo.lookup("two").reflexes["Highmark"].form, "twoː")
        self.assertEqual(evo.lookup("ten").reflexes["Highmark"].form, "tsexon")
        rules = evolution_data(evo)["languages"][2]["generations"][1]
        self.assertEqual(rules[0]["exempt"], ["two"])
        self.assertNotIn("exempt", rules[1])
        lex1 = [LexEntry("dog", "kwon", "kwon", ["k", "w", "o", "n"])]
        with self.assertRaises(ValueError):   # unknown option
            build_ruleset("P", [{"name": "A", "generations": [[("r", "k > x", {"skip": []})]]}])
        rs = build_ruleset("P", [{"name": "A",
                                  "generations": [[("r", "k > x", {"exempt": ["cat"]})]]}])
        with self.assertRaises(ValueError):   # exempting a gloss not in the lexicon
            evolve(rs, lex1)

    def test_bad_parents(self):
        with self.assertRaises(ValueError):
            build_ruleset("P", [{"name": "B", "parent": "A", "generations": []},
                                {"name": "A", "generations": []}])
        with self.assertRaises(ValueError):
            build_ruleset("P", [{"name": "A", "generations": []},
                                {"name": "A", "generations": []}])

    def test_correspondences(self):
        rs, lex = grimm()
        evo = evolve(rs, lex)
        north = evo.correspondences("Northwind")
        # Grimm's law shows up as regular first-segment correspondences.
        self.assertEqual(north["d"], {"t": 9})
        self.assertEqual(north["p"], {"f": 5})
        self.assertEqual(north["bʰ"], {"b": 4})
        # Southmarch loses p at the start of a word: counted as ∅.
        self.assertEqual(evo.correspondences("Southmarch")["p"], {"∅": 5})
        # Every proto word is counted once per table.
        for lang in evo.languages:
            for pos in ("first", "last"):
                table = evo.correspondences(lang, pos)
                self.assertEqual(sum(sum(r.values()) for r in table.values()), len(lex))
        # Final s is lost in Northwind after a vowel.
        self.assertIn("∅", evo.correspondences("Northwind", "last")["s"])
        with self.assertRaises(ValueError):
            evo.correspondences("Northwind", "middle")

    def test_order_effects(self):
        rs, lex = grimm()
        effects = order_effects(rs, lex)
        # One entry per adjacent pair in every generation of every daughter.
        expected_pairs = sum(max(len(g) - 1, 0) for d in rs.daughters for g in d.generations)
        self.assertEqual(len(effects), expected_pairs)
        by_name = {(e.language, e.first.name): e for e in effects}
        grimm_1 = by_name[("Northwind", "Grimm I: stops spirantize")]
        self.assertEqual(grimm_1.changed, 30)
        self.assertEqual(grimm_1.example, ("daughter", "dukter", "duxter"))
        # p-loss must precede kʷ > p, or the new p is lost too.
        p_loss = by_name[("Southmarch", "Celtic p-loss")]
        self.assertEqual(p_loss.example, ("wheel", "peplos", "eplos"))
        # Pairs that touch disjoint sounds commute.
        vowels = by_name[("Eastreach", "Short e, o merge into a")]
        self.assertEqual((vowels.changed, vowels.example), (0, None))
        # Limiting generations limits the pairs examined.
        self.assertTrue(all(e.generation == 1 for e in order_effects(rs, lex, 1)))

    def test_report_includes_correspondences(self):
        rs, lex = grimm()
        evo = evolve(rs, lex)
        data = evolution_data(evo)
        self.assertEqual(data["correspondences"]["Northwind"]["first"]["d"], {"t": 9})
        self.assertEqual(data["correspondences"]["Southmarch"]["last"]["m"],
                         evo.correspondences("Southmarch", "last")["m"])
        html = render_html(evo)
        self.assertIn("Sound correspondences", html)
        self.assertIn('id="corr-pos"', html)

    def test_inventory_changes(self):
        rs, lex = grimm()
        evo = evolve(rs, lex)
        proto = evo.phonemes()
        self.assertEqual(len(proto), 25)
        self.assertIn("bʰ", proto)
        east = evo.inventory_changes("Eastreach")
        # The law of palatals: e and o merge into a, new palatal affricates.
        self.assertEqual([v for v in east["phonemes"] if rs.inventory[v].is_vowel],
                         ["i", "u", "a", "aː"])
        self.assertEqual(east["lost"], ["bʰ", "dʰ", "gʰ", "kʷ", "gʷ", "e", "eː", "o", "oː"])
        self.assertIn("tʃ", east["gained"])
        north = evo.inventory_changes("Northwind")
        # Grimm's law: aspirates are gone, a fricative series appears.
        for seg in ("f", "θ", "x"):
            self.assertIn(seg, north["gained"])
        self.assertTrue(set(north["lost"]) >= {"bʰ", "dʰ", "gʰ"})
        # gained/lost are exactly the set differences.
        for lang in evo.languages:
            ch = evo.inventory_changes(lang)
            self.assertEqual(set(ch["gained"]), set(ch["phonemes"]) - set(proto))
            self.assertEqual(set(ch["lost"]), set(proto) - set(ch["phonemes"]))

    def test_report_includes_inventories(self):
        rs, lex = grimm()
        evo = evolve(rs, lex)
        data = evolution_data(evo)
        self.assertEqual(len(data["proto_phonemes"]), 25)
        self.assertEqual(data["inventories"]["Eastreach"], evo.inventory_changes("Eastreach"))
        self.assertIn('"gained"', render_html(evo))

    def test_order_effects_follow_replacements(self):
        lex = [LexEntry("dog", "kwon", "kwon", ["k", "w", "o", "n"])]
        rs = build_ruleset("P", [{
            "name": "A",
            "replacements": [(1, "dog", "pat")],
            "generations": [["k > x"], ["p > f / _a", "a > o"]],
        }])
        [effect] = order_effects(rs, lex)
        # Generation 2 sees the replacement "pat", where the order matters.
        self.assertEqual((effect.generation, effect.changed), (2, 1))
        self.assertEqual(effect.example, ("dog", "fot", "pot"))
        self.assertEqual(evolve(rs, lex).lookup("dog").reflexes["A"].form, "fot")

    def test_markdown_table(self):
        rs, lex = grimm()
        evo = evolve(rs, lex)
        lines = render_markdown(evo).splitlines()
        self.assertEqual(lines[0], "| gloss | Proto-Aurelic | Northwind | Southmarch | Eastreach |")
        self.assertEqual(lines[1], "|---|---|---|---|---|")
        self.assertEqual(lines[2], "| father | \\*pater | faðer | ater | patar |")
        self.assertEqual(len(lines), 2 + len(lex))
        spelled = render_markdown(evo, spell=True).splitlines()
        self.assertIn("| hundred | \\*kentom | xenθan _henþan_ | kentu _centu_ | tʃantam _cantam_ |",
                      spelled)
        # Pipes in content are escaped so the table stays intact.
        self.assertEqual(lines[2].count("|"), 6)

    def test_mergers_detected(self):
        rs = build_ruleset("Proto", [{"name": "D", "generations": [["e o > a a"]]}])
        from conlang.evolution import LexEntry
        lex = [LexEntry("one", "pet", "pet", ["p", "e", "t"]),
               LexEntry("two", "pot", "pot", ["p", "o", "t"]),
               LexEntry("three", "pat", "pat", ["p", "a", "t"])]
        evo = evolve(rs, lex)
        self.assertEqual(evo.mergers("D"), {"pat": ["one", "two", "three"]})

    def test_report_contents(self):
        data = evolution_data(self.evo)
        self.assertEqual(len(data["entries"]), len(self.lex))
        self.assertEqual(data["generations"], 3)
        html = render_html(self.evo)
        self.assertTrue(html.startswith("<!DOCTYPE html>"))
        self.assertIn("Proto-Aurelic", html)
        self.assertIn("faðer", html)
        self.assertNotIn("</script><", html.split('id="data">')[1].split("</script>")[0])


class CliTests(unittest.TestCase):
    def run_cli(self, *args, stdin=None):
        return subprocess.run([sys.executable, "-m", "conlang"] + list(args), cwd=ROOT,
                              input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, timeout=60)

    def test_evolve_writes_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "lex.html")
            js = os.path.join(tmp, "lex.json")
            proc = self.run_cli("evolve", "--rules", "rules/grimm.py", "--gens", "3",
                                "--out", out, "--json", js)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("faðer", proc.stdout)
            with open(js, encoding="utf-8") as fh:
                self.assertEqual(len(json.load(fh)["entries"]), 75)
            self.assertTrue(os.path.getsize(out) > 10000)

    def test_evolve_writes_csv(self):
        import csv
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "lex.csv")
            proc = self.run_cli("evolve", "--rules", "rules/grimm.py", "--csv", out)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            with open(out, encoding="utf-8", newline="") as fh:
                rows = list(csv.reader(fh))
        self.assertEqual(rows[0], ["gloss", "root", "Proto-Aurelic",
                                   "Northwind", "Northwind (spelling)",
                                   "Southmarch", "Southmarch (spelling)",
                                   "Eastreach", "Eastreach (spelling)"])
        self.assertEqual(len(rows), 76)
        hundred = [r for r in rows if r[0] == "hundred"][0]
        self.assertEqual(hundred[2:], ["kentom", "xenθan", "henþan", "kentu", "centu",
                                       "tʃantam", "cantam"])

    def test_evolve_writes_markdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "lex.md")
            proc = self.run_cli("evolve", "--rules", "rules/grimm.py", "--markdown", out)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            with open(out, encoding="utf-8") as fh:
                self.assertEqual(len(fh.read().splitlines()), 77)

    def test_committed_report_is_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "lex.html")
            self.run_cli("evolve", "--rules", "rules/grimm.py", "--gens", "3", "--out", out)
            with open(out, encoding="utf-8") as a, \
                    open(os.path.join(ROOT, "lexicon.html"), encoding="utf-8") as b:
                self.assertEqual(a.read(), b.read())

    def test_trace_and_apply(self):
        proc = self.run_cli("trace", "--rules", "rules/grimm.py", "father")
        self.assertIn("pater > faθer > faðer > faðer", proc.stdout)
        proc = self.run_cli("apply", "k > tʃ / #_", "kakak")
        self.assertIn("kakak > tʃakak", proc.stdout)

    def test_trace_ad_hoc_form(self):
        proc = self.run_cli("trace", "--rules", "rules/grimm.py", "--form", "*pater")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        # Same chain as the lexicon entry for "father".
        self.assertIn("pater > faθer > faðer > faðer", proc.stdout)
        self.assertIn("(ad hoc)", proc.stdout)
        proc = self.run_cli("trace", "--rules", "rules/grimm.py", "father", "--form", "pater")
        self.assertEqual(proc.returncode, 2)
        proc = self.run_cli("trace", "--rules", "rules/grimm.py")
        self.assertEqual(proc.returncode, 2)

    def test_apply_words_from_file_and_stdin(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "words.txt")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("# a word list\naketa keta\n*aketo  # starred proto-forms are fine\n")
            proc = self.run_cli("apply", "e > ∅ / VC_CV", "--words-file", path)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout.splitlines(),
                             ["aketa > akta", "keta > keta", "aketo > akto"])
        proc = self.run_cli("apply", "p > f", "apa", "--words-file", "-", stdin="pa\npi\n")
        self.assertEqual(proc.stdout.splitlines(), ["apa > afa", "pa > fa", "pi > fi"])
        proc = self.run_cli("apply", "p > f")
        self.assertEqual(proc.returncode, 2)

    def test_generate(self):
        proc = self.run_cli("generate", "--rules", "rules/grimm.py", "--count", "5", "--seed", "2")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(len(proc.stdout.strip().splitlines()), 5)

    def test_check_flags_dead_rules(self):
        proc = self.run_cli("check", "--rules", "rules/grimm.py", "--strict")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("0 never fire", proc.stdout)
        self.assertIn("0 of 75 proto-forms break PROTO_PHONOTACTICS", proc.stdout)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "dead.py")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("PROTO = 'P'\nLEXICON = %r\n" % os.path.join(ROOT, "data", "proto_lexicon.tsv"))
                fh.write("DAUGHTERS = [{'name': 'D', 'generations': [[('live', 'p > f'), "
                         "('dead', 'x > h / _#')]]}]\n")
            proc = self.run_cli("check", "--rules", path, "--strict")
            self.assertEqual(proc.returncode, 1)
            self.assertIn("dead   <- never fires", proc.stdout)
            self.assertIn("2 rules checked against 75 words: 1 never fire", proc.stdout)

    def test_correspond_command(self):
        proc = self.run_cli("correspond", "--rules", "rules/grimm.py")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Proto-Aurelic (first)", proc.stdout)
        self.assertRegex(proc.stdout, r"\*d\s+t:9\s+d:9\s+d:9")
        proc = self.run_cli("correspond", "--rules", "rules/grimm.py", "--position", "last")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Proto-Aurelic (last)", proc.stdout)

    def test_check_strict_fails_on_bad_proto_forms(self):
        with tempfile.TemporaryDirectory() as tmp:
            lex = os.path.join(tmp, "lex.tsv")
            with open(lex, "w", encoding="utf-8") as fh:
                fh.write("good\tpa\tpata\nbad\tstrk\tstrkta\n")
            rules = os.path.join(tmp, "r.py")
            with open(rules, "w", encoding="utf-8") as fh:
                fh.write("PROTO = 'P'\nLEXICON = 'lex.tsv'\n"
                         "PROTO_PHONOTACTICS = {'templates': ['(C)V(C)']}\n"
                         "DAUGHTERS = [{'name': 'D', 'generations': [['p > f', 't > θ']]}]\n")
            proc = self.run_cli("check", "--rules", rules, "--strict")
            self.assertEqual(proc.returncode, 1)
            self.assertIn("1 of 2 proto-forms break PROTO_PHONOTACTICS", proc.stdout)
            self.assertIn("'bad' *strkta: does not fit templates (C)V(C)", proc.stdout)

    def test_check_order_report(self):
        proc = self.run_cli("check", "--rules", "rules/grimm.py", "--order")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Rule order: 6 of 22 adjacent pairs change the output if swapped",
                      proc.stdout)
        self.assertIn("'wheel' peplos, swapped eplos", proc.stdout)

    def test_inventory_command(self):
        proc = self.run_cli("inventory", "--rules", "rules/grimm.py")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Proto-Aurelic: 25 phonemes", proc.stdout)
        self.assertIn("Eastreach: 21 phonemes", proc.stdout)
        self.assertRegex(proc.stdout, r"gained +b f h iː")

    def test_generate_writes_starter_lexicon(self):
        rs = load_ruleset(RULES)
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "new.tsv")
            proc = self.run_cli("generate", "--rules", "rules/grimm.py", "--count", "12",
                                "--seed", "7", "--tsv", out)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            lex = load_lexicon(out, rs.inventory)
            self.assertEqual([e.gloss for e in lex][:2], ["word01", "word02"])
            self.assertEqual(len(lex), 12)
            self.assertEqual(lex[0].form, "kalka")
            self.assertTrue(all(e.root == e.form for e in lex))
            # The starter lexicon evolves like the seed lexicon does.
            proc = self.run_cli("evolve", "--rules", "rules/grimm.py", "--lexicon", out)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("word01  *kalka         xalxa", proc.stdout)

    def test_bad_rule_reports_error(self):
        proc = self.run_cli("apply", "p > f / V", "pa")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("conlang:", proc.stderr)


if __name__ == "__main__":
    unittest.main()
