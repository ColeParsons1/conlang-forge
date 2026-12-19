# conlang-forge

**Constructed-language toolkit: phoneme inventories, phonotactics, sound-change rules, daughter-language evolution.**

conlang-forge is a pure-Python (standard library only) workbench for
constructed languages and historical-linguistics experiments. Describe a
proto-language's words, write ordered sound changes in the notation
linguists use on whiteboards (`p > f / _V`), and watch a family of daughter
languages emerge over several generations, with a full etymology for every
word and cognate sets across the family. Results are rendered as a
self-contained, searchable `lexicon.html`.

The repository ships a Grimm's-law-flavoured family: **Proto-Aurelic**
(75 seed words, PIE-flavoured) and three daughters:

| Daughter   | Flavour | Signature changes |
|------------|---------|-------------------|
| Northwind  | Germanic | Grimm's law chain shift, Verner voicing, syncope, rhotacism |
| Southmarch | Celtic/Italic | initial aspirates → f/h, p-loss *before* kʷ > p |
| Eastreach  | Indo-Iranian | palatalization *before* the e/o → a merger, RUKI |

```
*pater  'father'   → Northwind faðer · Southmarch ater · Eastreach patar
*bʰraːter 'brother' → Northwind broːðer · Southmarch fraːter · Eastreach braːtar
*kentom 'hundred'  → Northwind xenθan · Southmarch kentu · Eastreach tʃantam
```

## Features implemented

- **Feature-based IPA inventory** (`conlang/phonemes.py`): 59 phonemes
  (stops including aspirates and labiovelars, fricatives, affricates,
  sonorants, short and long vowels), each with place/manner/voice/aspiration
  or height/backness/rounding/length features. Greedy longest-match
  segmentation (`bʰraːter` → `bʰ r aː t e r`), natural-class selection and
  feature shifting (`kʷ` + `[manner=fricative]` → `xʷ`).
- **Phonotactics** (`conlang/phonotactics.py`): syllable templates with
  optional parts (`(C)V(C)`, `SLV`), user classes, banned sequences,
  geminate ban, syllable-count limits, dynamic-programming syllabification
  with maximal onsets, and seeded, frequency-weighted word generation that
  re-validates every word, so template violations are never emitted.
- **Sound changes** (`conlang/soundchange.py`): the full
  `target > replacement / environment // exception` notation with segments,
  sequences, class letters, feature bundles, word boundaries `#`, deletion
  `∅`, insertion (`∅ > e / #_sC`), parallel lists (`p t k > f θ x`),
  class-to-class mapping (`T > F`), several environments (`/ #_, V_V`) and
  exceptions (`// s_, T_`). Rules apply simultaneously across a word, so
  contexts always read the input form.
- **Evolution** (`conlang/evolution.py`): rule sets with any number of
  daughters and generations, per-word stage records (form before and after
  each generation plus every rule that fired), cognate sets grouped by proto
  root, per-rule application counts and detection of homophone mergers.
- **Report** (`conlang/report.py`): a single-file `lexicon.html` with a
  filterable lexicon table, a click-through etymology panel showing every
  intermediate form and rule, cognate-group cards and the sound-change
  chains with fire counts. No external assets.
- **Comparative reconstruction** (`conlang/reconstruct.py`): the
  comparative method run backwards. Given nothing but the daughter word
  lists (no etymology, no rules), the engine groups cognates by meaning,
  aligns them with feature-aware Needleman–Wunsch, and infers the
  proto-phonemes by kernel-smoothed expectation-maximization over
  correspondence tables — restarted from every anchor language, with runs
  scored by regularity minus the directional cost of their implied laws
  (lenition is cheap, fortition is expensive, and a law shared by two
  daughters is one innovation, not two). It is graded against the
  seeded proto: 83.6% of Proto-Aurelic's phonemes recovered exactly from
  its three daughters, and 91.4% on a 300-word generated family.
- **CLI** (`conlang/cli.py`): `evolve`, `trace`, `apply`, `generate`,
  `reconstruct` and `benchmark`.

## Requirements

- Python 3.9 or newer (developed against 3.9.6)
- No third-party packages
- Any modern browser to view `lexicon.html`

## Usage

```bash
git clone https://github.com/ColeParsons1/conlang-forge.git
cd conlang-forge
python3 -m conlang evolve --rules rules/grimm.py --gens 3 --out lexicon.html
```

```
gloss     Proto-Aurelic  Northwind  Southmarch  Eastreach
---------------------------------------------------------
father    *pater         faðer      ater        patar
mother    *maːter        moːðer     maːter      maːtar
brother   *bʰraːter      broːðer    fraːter     braːtar
sister    *swesor        swerar     swesur      swasar
daughter  *dʰugter       dukter     fugter      dugtar
son       *sunus         sunu       hunus       hunuʃ
ten       *dekom         teɣan      deku        dakam
hundred   *kentom        xenθan     kentu       tʃantam
two       *dwoː          twoː       dwoː        dwaː
three     *trejes        θreje      trejes      trajah
foot      *pods          fats       ods         padh
on foot   *pedom         fetan      edu         padam
... (63 more)

75 proto words, 3 daughters, 3 generation(s), 64 cognate groups, 410 rule applications
wrote lexicon.html
```

Options: `--gens N` applies only the first N generations (try `--gens 1`
to see Grimm's law alone), `--lexicon FILE` swaps in another proto-lexicon,
`--json FILE` dumps the full evolution data, `--all` prints every row.

`--spell` prints daughter words in each daughter's romanization instead of
IPA (`hundred` comes out as Northwind *henþan*, Southmarch *centu*,
Eastreach *cantam*). A daughter's orthography profile is a `"romanize"`
table in the rule set mapping segments to spellings; unlisted segments are
written as-is. The HTML report shows the spelling next to each reflex.

`--csv FILE` writes the lexicon table for a spreadsheet: gloss, root,
proto-form, then each daughter's form plus a spelling column for daughters
with a romanization profile:

```
$ python3 -m conlang evolve --rules rules/grimm.py --show 0 --csv lexicon.csv
$ head -2 lexicon.csv
gloss,root,Proto-Aurelic,Northwind,Northwind (spelling),Southmarch,Southmarch (spelling),Eastreach,Eastreach (spelling)
father,pater,pater,faðer,faðer,ater,ater,patar,patar
```

`--markdown FILE` writes the same table as GitHub-flavoured Markdown, ready
to paste into a wiki or README; with `--spell` each romanized spelling
follows its IPA form in italics:

```
$ python3 -m conlang evolve --rules rules/grimm.py --show 0 --spell --markdown lexicon.md
$ head -4 lexicon.md
| gloss | Proto-Aurelic | Northwind | Southmarch | Eastreach |
|---|---|---|---|---|
| father | \*pater | faðer | ater | patar |
| mother | \*maːter | moːðer _mooðer_ | maːter _māter_ | maːtar _mātar_ |
```

`--tsv-dir DIR` writes each daughter's lexicon as `DIR/<name>.tsv` in the
same `gloss<TAB>root<TAB>form` format as the seed lexicon, keeping the proto
roots. Feed one back in with `--lexicon` to evolve a daughter of a daughter:

```
$ python3 -m conlang evolve --rules rules/grimm.py --show 0 --tsv-dir out
...
wrote out/Northwind.tsv
wrote out/Southmarch.tsv
wrote out/Eastreach.tsv
$ head -3 out/Eastreach.tsv
# Eastreach lexicon, evolved from Proto-Aurelic: gloss<TAB>root<TAB>form
father	pater	patar
mother	maːter	maːtar
```

### Trace one word

```
$ python3 -m conlang trace --rules rules/grimm.py father
'father'  Proto-Aurelic *pater  (root *pater)

Northwind: pater > faθer > faðer > faðer
  gen 1  p t k kʷ > f θ x xʷ // s_, T_, D_            pater > faθer
  gen 2  f θ x s > β ð ɣ z / V_V                      faθer > faðer

Southmarch: pater > pater > ater > ater
  gen 2  p > ∅ / #_, V_V                              pater > ater

Eastreach: pater > pater > patar > patar
  gen 2  e o > a a                                    pater > patar
```

`--form` traces any proto-form through the rule set, whether or not it is in
the lexicon (a leading `*` is optional):

```
$ python3 -m conlang trace --rules rules/grimm.py --form kʷetwores
'(ad hoc)'  Proto-Aurelic *kʷetwores  (root *kʷetwores)

Northwind: kʷetwores > xʷeθwores > xʷeθwares > heθware
  gen 1  p t k kʷ > f θ x xʷ // s_, T_, D_            kʷetwores > xʷeθwores
  gen 2  o > a                                        xʷeθwores > xʷeθwares
  gen 3  s > ∅ / V_#                                  xʷeθwares > xʷeθware
  gen 3  xʷ > h / #_                                  xʷeθware > heθware
...
```

### Try a rule

```
$ python3 -m conlang apply "e > ∅ / VC_CV" aketa keta
aketa > akta
keta > keta
```

Chain several with `--rule`, and define classes with `--class "E=e i"`.
`--words-file FILE` reads a word list (whitespace separated, `#` comments,
`-` for stdin), so a rule can be tried on a whole list at once:

```
$ printf 'aketa\nketa\n' | python3 -m conlang apply "e > ∅ / VC_CV" --words-file -
aketa > akta
keta > keta
```

### Generate fresh roots

```
$ python3 -m conlang generate --rules rules/grimm.py --count 6 --seed 7
kalka          kal.ka
tetpaprod      tet.pa.prod
plaweprut      pla.we.prut
kretmetrok     kret.me.trok
rotprak        rot.prak
blaktrue       blak.tru.e
```

`--tsv FILE` also saves the words as a starter lexicon (glosses `word01`,
`word02`, ... to rename, each word its own root), which can be evolved
straight away:

```
$ python3 -m conlang generate --rules rules/grimm.py --count 12 --seed 7 --tsv new.tsv
...
$ python3 -m conlang evolve --rules rules/grimm.py --lexicon new.tsv --show 3
gloss   Proto-Aurelic  Northwind  Southmarch  Eastreach
-------------------------------------------------------
word01  *kalka         xalxa      kalka       kalka
word02  *tetpaprod     θeθpafrat  tetpaprud   tatpaprad
word03  *plaweprut     flawefruθ  laweprut    plawaprut
... (9 more)
```

### Check a rule set for dead rules

`check` counts how many words each rule changes and flags any rule that
never fires (usually a typo in its environment, or a change bled away by an
earlier rule). `--strict` makes it exit 1 in that case, handy in CI.

```
$ python3 -m conlang check --rules rules/grimm.py
Northwind
  gen 1     35  Grimm I: stops spirantize
  gen 1     30  Grimm II: voiced stops devoice
  gen 1     11  Grimm III: aspirates deaspirate
  gen 2     10  Verner: fricatives voice between vowels
  gen 2      5  Long a rounds
  ...

31 rules checked against 75 words: 0 never fire
0 of 75 proto-forms break PROTO_PHONOTACTICS
```

When the rule file declares `PROTO_PHONOTACTICS`, `check` also audits every
seed proto-form against it and lists the offenders; `--strict` fails on
those too.

`--order` also swaps every adjacent pair of rules within a generation and
counts the words that would come out differently, which shows where the
ordering is doing real work (one rule feeding or bleeding the next):

```
$ python3 -m conlang check --rules rules/grimm.py --order
...
Rule order: 6 of 22 adjacent pairs change the output if swapped
  Northwind gen 1: Grimm I: stops spirantize  before  Grimm II: voiced stops devoice
      30 word(s); e.g. 'daughter' dukter, swapped duxter
  Northwind gen 1: Grimm II: voiced stops devoice  before  Grimm III: aspirates deaspirate
      11 word(s); e.g. 'brother' braːθer, swapped praːθer
  ...
  Southmarch gen 2: Celtic p-loss  before  P-Celtic: kʷ becomes p
      5 word(s); e.g. 'wheel' peplos, swapped eplos
  ...
```

### Tabulate sound correspondences

`correspond` lines up the first (or, with `--position last`, the final)
segment of every proto-form against its reflex in each daughter. Regular
sound change shows up as one dominant reflex per row: Grimm's law turns `*d`
into Northwind `t` nine times out of nine, and Southmarch loses `*p` entirely
(`∅`).

```
$ python3 -m conlang correspond --rules rules/grimm.py
Proto-Aurelic (first)  Northwind  Southmarch  Eastreach
-------------------------------------------------------
*d                     t:9        d:9         d:9
*s                     s:9        h:5 s:4     h:5 s:4
*g                     k:3 tʃ:3   g:6         dʒ:3 g:3
*w                     w:6        w:6         w:6
*m                     m:5        m:5         m:5
*n                     n:5        n:5         n:5
*p                     f:5        ∅:5         p:5
*bʰ                    b:4        f:4         b:4
*k                     x:4        k:4         k:2 tʃ:2
*dʰ                    d:3        f:3         d:3
...
```

The alignment is intentionally simple: an edge counts as lost (`∅`) when
the reflex is shorter and its edge looks like the proto-form's neighbouring
segment.

### Compare phoneme inventories

`inventory` lists the phonemes each language actually uses and what every
daughter gained or lost relative to the proto-language:

```
$ python3 -m conlang inventory --rules rules/grimm.py
Proto-Aurelic: 25 phonemes
  consonants  p bʰ t d dʰ k g gʰ kʷ gʷ s m n l r w j
  vowels      i u e eː o oː a aː
...

Eastreach: 21 phonemes
  consonants  p b t d k g s ʃ h tʃ dʒ m n l r w j
  vowels      i u a aː
  gained      b ʃ h tʃ dʒ
  lost        bʰ dʰ gʰ kʷ gʷ e eː o oː
```

### Reconstruct the proto-language

`reconstruct` throws the etymology away: it reads only the daughter
lexicons and rebuilds the proto-language, then scores itself against the
seeded truth:

```
$ python3 -m conlang reconstruct --rules rules/grimm.py --show 4
Reconstructed Proto-Aurelic from 3 daughter lexicons (winning anchor run: Southmarch)

  father         *pater        -> *pater         5/5
  mother         *maːter       -> *maːter        5/5
  brother        *bʰraːter     -> *braːter       5/6
  sister         *swesor       -> *swesur        5/6
  ... (70 more)

exact      320/383 = 83.6%
recovered  320/383 = 83.6%  (up to the recoverability class)
unrecoverable true segments: 0.0%
```

`recovered` counts a phoneme as found if the reconstruction lands in the
same *recoverability class*: proto distinctions that merged identically
in every surviving daughter are information-theoretically gone, and no
method can get them back. On this family the daughters jointly preserve
every distinction, so the ceiling is 100% and the engine closes 83.6%
of it. The remaining misses are the context-conditioned laws (Verner
voicing, P-Celtic kʷ > p, final vowel raising) — the next milestone.

`benchmark` generates a fresh family from the rule file's phonotactics,
evolves it, reconstructs it and prints the same score, deterministically
from the seed:

```
$ python3 -m conlang benchmark --rules rules/grimm.py --words 300 --seed 42
300 words, 3 daughters, 3 generations, anchor Southmarch (seed 42)
exact      91.4%  (1469/1608)
recovered  91.4%  (up to the recoverability class)
unrecoverable true segments: 0.0%
```

The tie-break tests in `tests/test_reconstruction.py` encode the
epistemology of the real method: with two daughters that lenited
`p t k > f θ x` and a third that changed nothing, the engine
reconstructs `*pater` — the unchanged daughter is the witness; with
only the two shifted daughters it reconstructs `*faθer`, which is not a
miss but the cheaper, equally valid explanation. Preferring the wrong
label there would be a bug in the other direction.

## Viewing the report in a browser

`lexicon.html` is committed, so you can look at it straight away:

```bash
python3 -m http.server 8000
```

then open http://localhost:8000/lexicon.html. Click any row to see the
word's etymology in every daughter, generation by generation; type in the
filter box to search glosses, roots, forms and spellings. Below the lexicon
are the cognate groups, a sound-correspondence table (switch between first
and last segments), and every daughter's rule chain with firing counts, its
phoneme count and the phonemes it gained and lost.

## Sound-change notation

```
target > replacement / environment // exception
```

| Rule | Meaning |
|------|---------|
| `p > f / _V` | p becomes f before a vowel |
| `k > tʃ / #_` | word-initial k becomes tʃ |
| `s > ∅ / _#` | word-final s is deleted |
| `e > ∅ / VC_CV` | e is lost between VC and CV (syncope) |
| `t > d / V_V` | t voices between vowels |
| `p t k > f θ x` | parallel mapping, unconditioned |
| `T > F / V_` | class T maps member-by-member onto class F after vowels |
| `bʰ dʰ > f / #_` | several targets, one replacement |
| `ns > s` | a sequence target |
| `[manner=stop,voice=voiceless] > [manner=fricative]` | feature-based change |
| `∅ > e / #_sC` | insertion (prothesis) |
| `p > ∅ / #_, V_V` | two environments, either may match |
| `e > i / _(C)#` | optional element: final, or before one final consonant |
| `p t k kʷ > f θ x xʷ // s_, T_` | exceptions: not after s or another stop |

`C` and `V` are built in; rule sets define more single-letter classes,
either by listing members (`"T": "p t k kʷ"`) or with a feature bundle
(`"Z": "[manner=fricative,voice=voiced]"` selects every voiced fricative in
inventory order). Feature classes work in `PHONOTACTICS` too. `#` is
a word boundary and `_` marks the position of the target.

## Writing a rule set

Rule sets are Python files (see `rules/grimm.py`):

```python
PROTO = "Proto-Aurelic"
LEXICON = "../data/proto_lexicon.tsv"     # relative to this file
CLASSES = {"T": "p t k kʷ", "D": "b d g gʷ", "A": "bʰ dʰ gʰ gʷʰ", "E": "e i eː iː"}
DAUGHTERS = [
    {"name": "Northwind",
     "description": "Germanic-flavoured",
     "romanize": {"θ": "þ", "xʷ": "hw", "oː": "oo"},   # optional spelling profile
     "generations": [
         [("Grimm I", "p t k kʷ > f θ x xʷ // s_, T_, D_"),
          ("Grimm II", "D > p t k kʷ"),
          ("Grimm III", "A > b d g gʷ")],
         [("Verner", "f θ x s > β ð ɣ z / V_V")],
     ]},
]
PHONOTACTICS = {"templates": ["CV", "CVC", "V"], "classes": {...},
                "banned": ["ji"], "syllables": [1, 3]}       # for `generate`
PROTO_PHONOTACTICS = {"templates": ["(C)(C)V(C)(C)"],         # audited by `check`
                      "syllables": [1, 4], "no_geminates": True}
```

A daughter with `"parent": "<name>"` is a daughter of a daughter: it runs
its parent's whole chain first, then its own generations, and starts from
the parent's romanization. `rules/tree.py` splits Westmark into Lowmark and
Highmark this way:

```
$ python3 -m conlang evolve --rules rules/tree.py --show 4
gloss    Proto-Aurelic  Westmark  Lowmark  Highmark
---------------------------------------------------
father   *pater         faθer     faðer    faθer
mother   *maːter        maːθer    maːðer   maːθer
brother  *bʰraːter      braːθer   braːðer  braːθer
sister   *swesor        swesor    swezor   swesor
... (71 more)
```

A rule can skip particular words, the irregular leftovers every real sound
law has. Give it a third element with the glosses to exempt:

```python
("Second shift: t affricates", "t > ts / #_, C_", {"exempt": ["two"]})
```

Highmark then keeps *twoː* while *ten* still becomes *tsexon*; the HTML
report lists the exemptions beside the rule.

A daughter can also replace words outright, the way real languages swap
inherited words for borrowings or taboo coinages. Each entry in
`"replacements"` is `(generation, gloss, new form, reason)`; after that
generation's sound changes the word is swapped, later generations act on
the new form, and the replaced word leaves its cognate set:

```python
{"name": "Lowmark", "parent": "Westmark",
 "replacements": [(2, "dog", "rakka", "taboo replacement")],
 "generations": [...]}
```

```
$ python3 -m conlang trace --rules rules/tree.py dog
...
Lowmark: kwon > xwon > rakka
  gen 1  p t k kʷ > f θ x xʷ // s_, T_, D_            kwon > xwon
  gen 2  replaced: taboo replacement                  xwon > rakka
```

The lexicon is a TSV of `gloss<TAB>root<TAB>form`; entries sharing a root
(`carry`, `bearer`, `burden` from `*bʰer`) form one cognate group.

## Library usage

```python
from conlang.evolution import load_ruleset, load_lexicon, evolve
from conlang.soundchange import Rule

print(Rule.parse("k > tʃ / #_").apply_word("kakak"))       # tʃakak

rs = load_ruleset("rules/grimm.py")
evo = evolve(rs, load_lexicon(rs.lexicon_path), generations=3)
ety = evo.lookup("brother")
print(ety.reflexes["Northwind"].chain())   # ['bʰraːter', 'braːθer', 'broːðer', 'broːðer']
```

## Why order matters

Grimm's law is a chain shift. Applied in the historical order, each series
moves one step:

```
p t k → f θ x      then   b d g → p t k      then   bʰ dʰ gʰ → b d g
*bʰraːter → braːθer
```

Applied in reverse, every aspirate is fed all the way down the chain
(bʰ → b → p → f), giving `fraːθer`. The same feeding/bleeding logic is
why Southmarch loses p *before* turning kʷ into p (so `*kʷis` → `pis`
keeps its new p), and why Eastreach palatalizes k before front vowels
*before* merging e and o into a (`*kentom` → `tʃantam`, but
`*kornu` → `karnu`). The test suite checks this explicitly.

## Running the tests

```
$ python3 -m unittest discover -s tests -v
...
----------------------------------------------------------------------
Ran 93 tests in 12.7s

OK
```

Covers every notation form (including word boundaries, exceptions,
insertion, feature bundles and simultaneous application), malformed rules,
template expansion and syllabification, 3000 generated words with zero
violations, seeded determinism, rule-order effects, etymology links that
replay every stage, cognate grouping, the HTML report and the CLI (including
a check that the committed `lexicon.html` is up to date), plus the
reconstruction engine: alignment, the tie-break cases, non-cognate
filtering, accuracy floors on the shipped family, determinism and runtime.

## Roadmap

- Stress and suprasegmentals, so Verner's law can be stress-conditioned
- Analogy (paradigm levelling) alongside regular sound change
- Context-conditioned correspondence tables in the reconstruction engine,
  so Verner voicing and final raising stop costing accuracy
- Sound-law induction: emit the reconstructed rule chains themselves,
  with feeding/bleeding order relations, not just the proto-forms
- Larger families (8+ daughters, extinct branches) and 2,000-word
  lexicons; word-level equivalence scoring against the seeded proto

## License

Released under the MIT License. See [LICENSE](LICENSE).
