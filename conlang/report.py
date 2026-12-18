"""Render an Evolution as a self-contained lexicon.html."""

import csv
import html
import json


def evolution_data(evo):
    """Plain-JSON view of an evolution (also used by tests and --json)."""
    rs = evo.ruleset
    languages = []
    for d in rs.daughters:
        gens = d.generations if evo.generations is None else d.generations[:evo.generations]
        counts = evo.rule_counts[d.name]
        languages.append({
            "name": d.name,
            "description": d.description,
            "romanization": d.romanization,
            "parent": d.parent,
            "inherited": d.inherited,
            "lineage": d.lineage(rs),
            "generations": [[_rule_data(r, counts) for r in rules] for rules in gens],
        })
    entries = []
    for ety in evo.etymologies:
        reflexes = {}
        for lang, rx in ety.reflexes.items():
            reflexes[lang] = {
                "form": rx.form,
                "spelling": evo.spelling(ety, lang),
                "chain": rx.chain(),
                "stages": [_stage_data(st) for st in rx.stages],
            }
        entries.append({"gloss": ety.gloss, "root": ety.root, "proto": ety.proto,
                        "reflexes": reflexes})
    cognates = [{"root": cs.root, "members": [list(m) for m in cs.members]}
                for cs in evo.cognate_sets()]
    return {
        "proto": rs.proto,
        "generations": evo.generations,
        "languages": languages,
        "entries": entries,
        "cognates": cognates,
        "mergers": {lang: evo.mergers(lang) for lang in evo.languages},
        "proto_phonemes": evo.phonemes(),
        "inventories": {lang: evo.inventory_changes(lang) for lang in evo.languages},
        "correspondences": {lang: {pos: evo.correspondences(lang, pos)
                                   for pos in ("first", "last")}
                            for lang in evo.languages},
    }


def _rule_data(rule, counts):
    out = {"name": rule.name, "text": rule.text, "count": counts.get(rule.text, 0)}
    if rule.exempt:
        out["exempt"] = sorted(rule.exempt)
    return out


def _stage_data(st):
    out = {
        "generation": st.generation,
        "before": "".join(st.before),
        "after": "".join(st.after),
        "fired": [{"name": r.name, "text": r.text,
                   "before": "".join(b), "after": "".join(a)}
                  for (r, b, a) in st.fired],
    }
    if st.replaced:
        out["replaced"] = {"regular": st.replaced[0], "reason": st.replaced[1]}
    return out


def write_csv(evo, path):
    """One row per proto word: gloss, root, proto form, then each daughter's
    form (and its spelling, for daughters with a romanization profile)."""
    langs = evo.languages
    spelled = [n for n in langs if evo.daughter(n).romanization]
    header = ["gloss", "root", evo.ruleset.proto]
    for n in langs:
        header.append(n)
        if n in spelled:
            header.append(n + " (spelling)")
    with open(path, "w", encoding="utf-8", newline="") as fh:
        out = csv.writer(fh)
        out.writerow(header)
        for ety in evo.etymologies:
            row = [ety.gloss, ety.root, ety.proto]
            for n in langs:
                row.append(ety.reflexes[n].form)
                if n in spelled:
                    row.append(evo.spelling(ety, n))
            out.writerow(row)
    return path


def _md_cell(text):
    return text.replace("|", "\\|").replace("*", "\\*")


def render_markdown(evo, spell=False):
    """The lexicon as a GitHub-flavoured Markdown table.

    With spell=True each daughter's romanized spelling follows its IPA form
    in italics, for daughters that have a romanization profile.
    """
    langs = evo.languages
    lines = ["| gloss | %s | %s |" % (_md_cell(evo.ruleset.proto),
                                      " | ".join(_md_cell(n) for n in langs)),
             "|" + "---|" * (len(langs) + 2)]
    for ety in evo.etymologies:
        cells = [_md_cell(ety.gloss), _md_cell("*" + ety.proto)]
        for n in langs:
            form = ety.reflexes[n].form or "∅"
            cell = _md_cell(form)
            if spell and evo.daughter(n).romanization:
                spelled = evo.spelling(ety, n)
                if spelled and spelled != form:
                    cell += " _%s_" % _md_cell(spelled)
            cells.append(cell)
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def write_markdown(evo, path, spell=False):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(render_markdown(evo, spell))
    return path


def render_html(evo, title=None):
    data = evolution_data(evo)
    title = title or "%s and its daughters" % data["proto"]
    payload = json.dumps(data, ensure_ascii=False, sort_keys=True).replace("</", "<\\/")
    return (_PAGE
            .replace("__TITLE__", html.escape(title))
            .replace("__DATA__", payload))


def write_html(evo, path, title=None):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(render_html(evo, title))
    return path


_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
  :root {
    --bg: #12141a; --panel: #1b1e27; --panel2: #232734; --text: #e6e8ef;
    --muted: #9aa0b4; --accent: #f2b84b; --line: #2e3344;
    --l0: #7cc6fe; --l1: #9be39b; --l2: #f49fbc;
  }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--bg); color: var(--text);
         font: 15px/1.5 -apple-system, "Segoe UI", Helvetica, Arial, sans-serif; }
  header { padding: 28px 32px 12px; border-bottom: 1px solid var(--line); }
  h1 { margin: 0 0 4px; font-size: 24px; }
  h2 { font-size: 18px; margin: 32px 0 12px; }
  .sub { color: var(--muted); }
  main { padding: 0 32px 48px; max-width: 1300px; }
  .ipa { font-family: "Charis SIL", "Doulos SIL", "Gentium Plus", "DejaVu Sans", serif;
         font-size: 16px; }
  .stats { display: flex; gap: 12px; flex-wrap: wrap; margin: 16px 0; }
  .stat { background: var(--panel); border: 1px solid var(--line); border-radius: 8px;
          padding: 10px 14px; min-width: 130px; }
  .stat b { display: block; font-size: 20px; color: var(--accent); }
  .legend { display: flex; gap: 18px; flex-wrap: wrap; margin: 6px 0 0; color: var(--muted); }
  .sw { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 6px; }
  .layout { display: grid; grid-template-columns: minmax(0, 3fr) minmax(320px, 2fr); gap: 20px; }
  @media (max-width: 900px) { .layout { grid-template-columns: 1fr; } }
  input[type=search] { width: 100%; padding: 9px 12px; border-radius: 6px; border: 1px solid var(--line);
         background: var(--panel); color: var(--text); font-size: 15px; margin-bottom: 10px; }
  table { width: 100%; border-collapse: collapse; background: var(--panel); border-radius: 8px;
          overflow: hidden; }
  th, td { text-align: left; padding: 7px 10px; border-bottom: 1px solid var(--line); }
  th { background: var(--panel2); color: var(--muted); font-weight: 600; font-size: 13px;
       position: sticky; top: 0; }
  tbody tr { cursor: pointer; }
  tbody tr:hover { background: var(--panel2); }
  tbody tr.sel { background: #3a3220; }
  .proto { color: var(--accent); }
  .card { background: var(--panel); border: 1px solid var(--line); border-radius: 8px; padding: 14px 16px; }
  .detail { position: sticky; top: 12px; }
  .chain { margin: 4px 0 2px; }
  .chain .arrow { color: var(--muted); margin: 0 6px; }
  .fired { margin: 2px 0 10px 0; padding-left: 18px; color: var(--muted); font-size: 13px; }
  .fired code { color: var(--text); background: var(--panel2); padding: 0 4px; border-radius: 3px; }
  .lang { font-weight: 600; }
  .spelling { color: var(--muted); font-style: italic; }
  .cognates { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 12px; }
  .cognates .card h3 { margin: 0 0 6px; font-size: 15px; }
  .cognates td { padding: 3px 6px; border: none; }
  .rules { display: grid; grid-template-columns: repeat(auto-fit, minmax(330px, 1fr)); gap: 12px; }
  .rules ol { margin: 4px 0 10px; padding-left: 22px; }
  .rules li { margin: 3px 0; }
  .count { float: right; color: var(--accent); font-variant-numeric: tabular-nums; }
  .gen { color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: .06em; margin-top: 8px; }
  .merge { color: var(--muted); margin-top: 4px; }
  .gain { color: var(--l1); }
  .loss { color: var(--l2); }
  table.corr { width: auto; min-width: 50%; }
  table.corr tbody tr { cursor: default; }
  .corr .n { color: var(--muted); font-size: 12px; margin: 0 10px 0 2px; }
  .corr .minor { opacity: .6; }
  select { background: var(--panel); color: var(--text); border: 1px solid var(--line);
           border-radius: 4px; padding: 1px 4px; font-size: 14px; }
  footer { color: var(--muted); padding: 20px 32px; border-top: 1px solid var(--line); font-size: 13px; }
</style>
</head>
<body>
<header>
  <h1>__TITLE__</h1>
  <div class="sub" id="subtitle"></div>
  <div class="legend" id="legend"></div>
</header>
<main>
  <div class="stats" id="stats"></div>
  <h2>Lexicon</h2>
  <div class="layout">
    <div>
      <input type="search" id="filter" placeholder="Filter by gloss, root or form...">
      <table><thead id="thead"></thead><tbody id="tbody"></tbody></table>
    </div>
    <div><div class="card detail" id="detail"><span class="sub">Click a word to see its etymology:
      every intermediate form and each sound change that fired, generation by generation.</span></div></div>
  </div>
  <h2>Cognate groups</h2>
  <p class="sub">Words that descend from the same proto root, across the proto-language and every daughter.</p>
  <div class="cognates" id="cognates"></div>
  <h2>Sound correspondences</h2>
  <p class="sub">How the <select id="corr-pos"><option value="first">first</option>
    <option value="last">last</option></select> segment of each proto-form surfaces in each
    daughter, most frequent reflex first. One dominant reflex per row is a regular sound change;
    <span class="ipa">\u2205</span> means the segment was lost.</p>
  <table class="corr"><thead id="corr-head"></thead><tbody id="corr-body"></tbody></table>
  <h2>Sound-change chains</h2>
  <p class="sub">Ordered rules per daughter and generation, with how many words each rule changed.</p>
  <div class="rules" id="rules"></div>
</main>
<footer>Generated by conlang-forge. Rule notation: <code>target &gt; replacement / environment // exception</code>,
  where <code>_</code> marks the target, <code>#</code> a word boundary and <code>∅</code> nothing.</footer>
<script type="application/json" id="data">__DATA__</script>
<script>
(function () {
  "use strict";
  var data = JSON.parse(document.getElementById("data").textContent);
  var langs = data.languages.map(function (l) { return l.name; });
  var colors = ["var(--l0)", "var(--l1)", "var(--l2)", "#c6a7ff", "#ffd27f"];

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }
  function langLabel(name, i) {
    var s = el("span", "lang", name);
    s.style.color = colors[i % colors.length];
    return s;
  }

  document.getElementById("subtitle").textContent =
    data.proto + " evolved through " + data.generations + " generation(s) into " +
    langs.length + " daughter languages.";
  var legend = document.getElementById("legend");
  data.languages.forEach(function (l, i) {
    var item = el("span");
    var sw = el("span", "sw"); sw.style.background = colors[i % colors.length];
    item.appendChild(sw);
    item.appendChild(document.createTextNode(l.name + (l.parent ? " (from " + l.parent + ")" : "") +
                                             " - " + l.description));
    legend.appendChild(item);
  });

  var fired = 0;
  data.languages.forEach(function (l) {
    l.generations.forEach(function (g) { g.forEach(function (r) { fired += r.count; }); });
  });
  var mergers = 0;
  langs.forEach(function (n) { mergers += Object.keys(data.mergers[n]).length; });
  [["Proto words", data.entries.length], ["Daughters", langs.length],
   ["Cognate groups", data.cognates.length], ["Rule applications", fired],
   ["Homophone mergers", mergers]].forEach(function (s) {
    var d = el("div", "stat"); d.appendChild(el("b", null, String(s[1])));
    d.appendChild(document.createTextNode(s[0]));
    document.getElementById("stats").appendChild(d);
  });

  var thead = document.getElementById("thead");
  var hr = el("tr");
  ["Gloss", "Root", data.proto].forEach(function (h) { hr.appendChild(el("th", null, h)); });
  langs.forEach(function (n, i) { var th = el("th"); th.appendChild(langLabel(n, i)); hr.appendChild(th); });
  thead.appendChild(hr);

  var tbody = document.getElementById("tbody");
  var rows = [];
  data.entries.forEach(function (e, idx) {
    var tr = el("tr");
    tr.appendChild(el("td", null, e.gloss));
    tr.appendChild(el("td", "ipa sub", "*" + e.root));
    tr.appendChild(el("td", "ipa proto", "*" + e.proto));
    langs.forEach(function (n) { tr.appendChild(el("td", "ipa", e.reflexes[n].form || "∅")); });
    tr.addEventListener("click", function () { select(idx); });
    tbody.appendChild(tr);
    var hay = [e.gloss, e.root, e.proto].concat(langs.map(function (n) {
      return e.reflexes[n].form + " " + e.reflexes[n].spelling; }));
    rows.push({ tr: tr, hay: hay.join(" ").toLowerCase() });
  });

  document.getElementById("filter").addEventListener("input", function (ev) {
    var q = ev.target.value.trim().toLowerCase();
    rows.forEach(function (r) { r.tr.style.display = !q || r.hay.indexOf(q) >= 0 ? "" : "none"; });
  });

  function select(idx) {
    rows.forEach(function (r, i) { r.tr.classList.toggle("sel", i === idx); });
    var e = data.entries[idx];
    var d = document.getElementById("detail");
    d.textContent = "";
    var h = el("h3", null, "\\u201c" + e.gloss + "\\u201d");
    h.style.margin = "0 0 4px";
    d.appendChild(h);
    var p = el("div", "sub");
    p.appendChild(document.createTextNode("from " + data.proto + " "));
    p.appendChild(el("span", "ipa proto", "*" + e.proto));
    p.appendChild(document.createTextNode(", root *" + e.root));
    d.appendChild(p);
    langs.forEach(function (n, i) {
      var rx = e.reflexes[n];
      var block = el("div");
      block.style.marginTop = "12px";
      block.appendChild(langLabel(n, i));
      if (rx.spelling && rx.spelling !== rx.form) {
        block.appendChild(el("span", "spelling", "  \u201c" + rx.spelling + "\u201d"));
      }
      var chain = el("div", "chain ipa");
      rx.chain.forEach(function (f, k) {
        if (k) chain.appendChild(el("span", "arrow", "\\u2192"));
        chain.appendChild(el("span", k === 0 ? "proto" : "", (k === 0 ? "*" : "") + (f || "\\u2205")));
      });
      block.appendChild(chain);
      var ul = el("ul", "fired");
      rx.stages.forEach(function (st) {
        st.fired.forEach(function (f) {
          var li = el("li");
          li.appendChild(document.createTextNode("gen " + st.generation + ": " + f.name + " "));
          li.appendChild(el("code", "ipa", f.text));
          li.appendChild(document.createTextNode(" \\u00a0" + f.before + " \\u2192 " + (f.after || "\\u2205")));
          ul.appendChild(li);
        });
        if (st.replaced) {
          var rep = el("li");
          rep.appendChild(document.createTextNode("gen " + st.generation + ": replaced (" +
            (st.replaced.reason || "lexical replacement") + ") \\u00a0" +
            (st.replaced.regular || "\\u2205") + " \\u2192 "));
          rep.appendChild(el("b", "ipa", st.after || "\\u2205"));
          ul.appendChild(rep);
        }
      });
      if (!ul.children.length) ul.appendChild(el("li", null, "no sound changes applied"));
      block.appendChild(ul);
      d.appendChild(block);
    });
  }

  var cog = document.getElementById("cognates");
  data.cognates.forEach(function (c) {
    var card = el("div", "card");
    card.appendChild(el("h3", "ipa proto", "*" + c.root));
    var t = el("table");
    c.members.forEach(function (m) {
      var tr = el("tr");
      var li = langs.indexOf(m[0]);
      var td = el("td");
      if (li >= 0) td.appendChild(langLabel(m[0], li)); else td.appendChild(el("span", "proto", m[0]));
      tr.appendChild(td);
      tr.appendChild(el("td", "ipa", (li < 0 ? "*" : "") + (m[2] || "\\u2205")));
      tr.appendChild(el("td", "sub", "\\u2018" + m[1] + "\\u2019"));
      t.appendChild(tr);
    });
    card.appendChild(t);
    cog.appendChild(card);
  });

  var rules = document.getElementById("rules");
  data.languages.forEach(function (l, i) {
    var card = el("div", "card");
    card.appendChild(langLabel(l.name, i));
    l.generations.forEach(function (g, gi) {
      card.appendChild(el("div", "gen", "Generation " + (gi + 1) +
                          (gi < l.inherited ? " (inherited from " + l.parent + ")" : "")));
      var ol = el("ol");
      g.forEach(function (r) {
        var li = el("li");
        li.appendChild(el("span", "count", r.count + "\\u00d7"));
        li.appendChild(document.createTextNode(r.name + " "));
        li.appendChild(el("code", "ipa", r.text));
        if (r.exempt) li.appendChild(el("span", "merge", " except " + r.exempt.join(", ")));
        ol.appendChild(li);
      });
      card.appendChild(ol);
    });
    var inv = data.inventories[l.name];
    var invLine = el("div", "merge");
    invLine.appendChild(document.createTextNode(inv.phonemes.length + " phonemes (proto " +
                                                data.proto_phonemes.length + ")"));
    [["gained", "+", "gain"], ["lost", "\u2212", "loss"]].forEach(function (g) {
      if (!inv[g[0]].length) return;
      invLine.appendChild(document.createTextNode(" \u00b7 " + g[0] + " "));
      invLine.appendChild(el("span", "ipa " + g[2], inv[g[0]].join(" ")));
    });
    card.appendChild(invLine);
    var m = data.mergers[l.name];
    var keys = Object.keys(m);
    card.appendChild(el("div", "merge", keys.length
      ? "Mergers: " + keys.map(function (k) { return k + " (" + m[k].join(", ") + ")"; }).join("; ")
      : "No homophone mergers."));
    rules.appendChild(card);
  });

  var corrHead = document.getElementById("corr-head");
  var hrow = el("tr");
  hrow.appendChild(el("th", null, data.proto));
  langs.forEach(function (n, i) { var th = el("th"); th.appendChild(langLabel(n, i)); hrow.appendChild(th); });
  corrHead.appendChild(hrow);
  function drawCorrespondences(pos) {
    var body = document.getElementById("corr-body");
    body.textContent = "";
    var tables = langs.map(function (n) { return data.correspondences[n][pos]; });
    var segs = Object.keys(tables[0]);
    function total(seg) {
      var row = tables[0][seg] || {};
      return Object.keys(row).reduce(function (a, k) { return a + row[k]; }, 0);
    }
    segs.sort(function (a, b) { return total(b) - total(a) || (a < b ? -1 : 1); });
    segs.forEach(function (seg) {
      var tr = el("tr");
      tr.appendChild(el("td", "ipa proto", "*" + seg));
      tables.forEach(function (t) {
        var td = el("td", "ipa");
        var row = t[seg] || {};
        Object.keys(row).sort(function (a, b) { return row[b] - row[a] || (a < b ? -1 : 1); })
          .forEach(function (k, j) {
            var span = el("span", j ? "minor" : null, k);
            td.appendChild(span);
            td.appendChild(el("span", "n", "\u00d7" + row[k]));
          });
        tr.appendChild(td);
      });
      body.appendChild(tr);
    });
  }
  var corrPos = document.getElementById("corr-pos");
  corrPos.addEventListener("change", function () { drawCorrespondences(corrPos.value); });
  drawCorrespondences("first");

  if (data.entries.length) select(0);
})();
</script>
</body>
</html>
"""
