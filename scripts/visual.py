#!/usr/bin/env python3
"""study-loop visual kit: interactive study pages from a small JSON data file.

A session writes the content (stations, nodes, a comparison table, a weekly
review) as JSON. This script checks it and builds one self-contained HTML page
from the templates in visuals/templates/, ready to publish as an artifact.
The templates hold all the design and code; the data holds all the medicine.

  visual.py kinds                       list the kinds
  visual.py schema --kind KIND          the data format, with a minimal example
  visual.py build --kind KIND --data FILE.json --out FILE.html
  visual.py record --kind KIND --title T --topic TOPIC --data PATH --url URL
  visual.py list [--json]               what has been made, newest first

Standard library only; runs on Python 3.9+. Output is byte-for-byte
deterministic for the same input.
"""

import argparse
import html
import json
import re
import sys
import unicodedata
import urllib.parse
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import study  # noqa: E402
from study import UserError  # noqa: E402

TEMPLATES = SCRIPT_DIR.parent / "visuals" / "templates"
MAX_DATA_BYTES = 100 * 1024
MAX_PAGE_BYTES = 250 * 1024
MAX_ERRORS = 25
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
THREE_URL = "https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"
ALLOWED_SCRIPT_PREFIXES = (
    "https://cdnjs.cloudflare.com/ajax/libs/",
    "https://cdn.jsdelivr.net/npm/",
    "https://unpkg.com/",
    "https://cdn.tailwindcss.com/",
    "https://code.jquery.com/",
)
RECORD_HOSTS = ("claude.ai", "github.com")
ACCENTS = ("teal", "indigo", "plum")
NEPHRON_SEGMENTS = (
    "glomerulus",
    "proximal-tubule",
    "descending-limb",
    "thin-ascending-limb",
    "thick-ascending-limb",
    "distal-tubule",
    "collecting-duct",
)
LINK_TYPES = ("activates", "inhibits", "converts", "branches")
NODE_ROLES = ("agent", "drug", "outcome")


# --------------------------------------------------------------------------
# A small schema language. Each spec is a dict; check() walks data against it
# and returns a cleaned copy (strings stripped, line ends normalised) or adds
# messages that name the field and say what was expected.


def text(limit, doc, required=True, multiline=False):
    return {"t": "text", "max": limit, "doc": doc, "req": required, "multi": multiline}


def ident(doc, required=True):
    return {"t": "id", "doc": doc, "req": required}


def choice(values, doc, required=True):
    return {"t": "choice", "values": tuple(values), "doc": doc, "req": required}


def date(doc, required=True):
    return {"t": "date", "doc": doc, "req": required}


def number(lo, hi, doc, required=True):
    return {"t": "number", "lo": lo, "hi": hi, "doc": doc, "req": required}


def items(spec, lo, hi, doc, required=True):
    return {"t": "list", "item": spec, "min": lo, "max": hi, "doc": doc, "req": required}


def obj(fields, doc="", required=True):
    return {"t": "obj", "fields": list(fields), "doc": doc, "req": required}


def text_or(limit, objspec, doc):
    return {"t": "text_or", "max": limit, "obj": objspec, "doc": doc, "req": True}


def tagged(tag, variants, doc, required=True):
    """variants: list of (name, doc, fields)."""
    return {"t": "tagged", "tag": tag, "variants": list(variants), "doc": doc, "req": required}


def type_name(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true/false"
    if isinstance(value, (int, float)):
        return "a number"
    if isinstance(value, str):
        return "text"
    if isinstance(value, list):
        return "a list"
    if isinstance(value, dict):
        return "an object"
    return type(value).__name__


def bad_char(s, multiline):
    for ch in s:
        if ch in "\n\t":
            if ch == "\n" and not multiline:
                return "a line break (keep this field on one line)"
            continue
        cat = unicodedata.category(ch)
        if cat in ("Cc", "Cs", "Co") or (cat == "Cf" and ch not in "­‍"):
            return "an invisible control character (U+%04X)" % ord(ch)
    return None


def describe(spec):
    """One-line description of what a spec expects, used in errors and in schema output."""
    t = spec["t"]
    if t == "text":
        return "text, up to %d characters" % spec["max"]
    if t == "id":
        return "an id: lowercase letters, digits and hyphens, up to 40 characters"
    if t == "choice":
        return "one of: " + ", ".join(spec["values"])
    if t == "date":
        return "a date, YYYY-MM-DD"
    if t == "number":
        return "a number from %s to %s" % (spec["lo"], spec["hi"])
    if t == "list":
        lo, hi = spec["min"], spec["max"]
        count = ("%d to %d" % (lo, hi)) if lo else ("up to %d" % hi)
        inner = spec["item"]
        what = "objects" if inner["t"] in ("obj", "tagged") else describe(inner)
        return "a list of %s %s" % (count, what) if inner["t"] in ("obj", "tagged") else "a list of %s items, each %s" % (count, what)
    if t == "obj":
        return "an object"
    if t == "text_or":
        return "text up to %d characters, or an object {text, cite}" % spec["max"]
    if t == "tagged":
        return "an object whose %r is one of: %s" % (spec["tag"], ", ".join(v[0] for v in spec["variants"]))
    return t


def check(spec, value, path, errs):
    t = spec["t"]
    if t in ("text", "id", "choice", "date"):
        if not isinstance(value, str):
            errs.append("%s: expected %s, got %s" % (path, describe(spec), type_name(value)))
            return None
        v = value.replace("\r\n", "\n").replace("\r", "\n").strip()
        if not v:
            errs.append("%s: must not be empty" % path)
            return None
        if t == "text":
            if len(v) > spec["max"]:
                errs.append("%s: %d characters, the limit is %d; shorten it" % (path, len(v), spec["max"]))
                return None
            why = bad_char(v, spec["multi"])
            if why:
                errs.append("%s: contains %s" % (path, why))
                return None
        elif t == "id" and not ID_RE.match(v):
            errs.append("%s: expected %s, got %r" % (path, describe(spec), v[:60]))
            return None
        elif t == "choice" and v not in spec["values"]:
            errs.append("%s: expected %s; got %r" % (path, describe(spec), v[:60]))
            return None
        elif t == "date":
            try:
                study.parse_date(v)
            except UserError:
                errs.append("%s: expected %s, got %r" % (path, describe(spec), v[:60]))
                return None
        return v
    if t == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
            errs.append("%s: expected %s, got %s" % (path, describe(spec), type_name(value)))
            return None
        if value < spec["lo"] or value > spec["hi"]:
            errs.append("%s: expected %s, got %s" % (path, describe(spec), value))
            return None
        return int(value) if float(value).is_integer() else round(float(value), 3)
    if t == "list":
        if not isinstance(value, list):
            errs.append("%s: expected %s, got %s" % (path, describe(spec), type_name(value)))
            return None
        if len(value) < spec["min"] or len(value) > spec["max"]:
            errs.append("%s: has %d entries; expected %s" % (path, len(value), describe(spec).replace("a list of ", "")))
            return None
        out = []
        for i, entry in enumerate(value):
            out.append(check(spec["item"], entry, "%s[%d]" % (path, i), errs))
        return out
    if t == "obj":
        return check_fields(spec["fields"], value, path, errs)
    if t == "text_or":
        if isinstance(value, str):
            return check(text(spec["max"], ""), value, path, errs)
        if isinstance(value, dict):
            return check(spec["obj"], value, path, errs)
        errs.append("%s: expected %s, got %s" % (path, describe(spec), type_name(value)))
        return None
    if t == "tagged":
        if not isinstance(value, dict):
            errs.append("%s: expected %s, got %s" % (path, describe(spec), type_name(value)))
            return None
        names = [v[0] for v in spec["variants"]]
        tag = value.get(spec["tag"])
        if tag not in names:
            errs.append("%s.%s: expected one of: %s; got %r" % (path, spec["tag"], ", ".join(names), tag))
            return None
        fields = [(spec["tag"], choice(names, ""))] + list(dict((v[0], v[2]) for v in spec["variants"])[tag])
        return check_fields(fields, value, path, errs)
    raise AssertionError("unknown spec type %r" % t)


def check_fields(fields, value, path, errs):
    if not isinstance(value, dict):
        errs.append("%s: expected an object, got %s" % (path, type_name(value)))
        return None
    names = [f[0] for f in fields]
    for key in value:
        if key not in names:
            errs.append("%s: unknown field %r (allowed: %s)" % (path, key, ", ".join(names)))
    out = {}
    for name, spec in fields:
        sub = "%s.%s" % (path, name) if path else name
        if name not in value or value[name] is None:
            if spec["req"]:
                errs.append("%s: missing (required: %s)" % (sub, describe(spec)))
            continue
        cleaned = check(spec, value[name], sub, errs)
        if cleaned is not None:
            out[name] = cleaned
    return out


# --------------------------------------------------------------------------
# The kinds


CITE = text(80, "where the fact comes from, e.g. \"Renal 03, slide 14\"", required=False)
COMMON_HEAD = [
    ("title", text(80, "page title, a few words (it names the page)")),
    ("summary", text(240, "one sentence: what this page is and how to use it")),
    ("accent", choice(ACCENTS, "the page's one accent colour", required=False)),
]
COMMON_TAIL = [
    ("sources", items(text(80, ""), 0, 12, "citations for the page as a whole, listed at the foot", required=False)),
]
FACT = obj([
    ("label", text(40, "short heading, e.g. \"Reabsorbs\", \"Transporter\", \"Secretes\"")),
    ("text", text(400, "the fact", multiline=True)),
    ("cite", CITE),
])
DRUG = obj([
    ("name", text(48, "drug or drug class")),
    ("action", text(300, "what it does here", multiline=True)),
    ("cite", CITE),
])


def quiz_spec(target):
    return items(obj([
        ("prompt", text(160, "the question, e.g. \"Where does furosemide act?\"")),
        ("answer", ident("the id of the %s that answers it" % target)),
        ("explanation", text(500, "why, in one or two sentences", multiline=True)),
        ("cite", CITE),
    ]), 0, 20, "Test me questions; each answer is one %s" % target, required=False)


PATHWAY = obj(COMMON_HEAD + [
    ("shape", choice(("nephron", "curve"), "nephron draws the hairpin loop with cortex and medulla; "
                     "curve lays out any other ordered route")),
    ("stations", items(obj([
        ("id", ident("unique id")),
        ("label", text(48, "name shown on the model")),
        ("segment", choice(NEPHRON_SEGMENTS, "where on the nephron (shape nephron only; required there)",
                           required=False)),
        ("role", text(90, "a few words under the name, e.g. \"Bulk reabsorption\"", required=False)),
        ("detail", text(600, "a short paragraph", required=False, multiline=True)),
        ("facts", items(FACT, 0, 8, "labelled facts", required=False)),
        ("drugs", items(DRUG, 0, 6, "drugs that act here", required=False)),
        ("cite", CITE),
    ]), 2, 12, "the stops, in route order")),
    ("quiz", quiz_spec("station")),
] + COMMON_TAIL)

NETWORK = obj(COMMON_HEAD + [
    ("nodes", items(obj([
        ("id", ident("unique id")),
        ("label", text(40, "name shown on the model")),
        ("role", choice(NODE_ROLES, "agent (default), drug (drawn distinct) or outcome", required=False)),
        ("group", text(40, "optional family, e.g. \"Extrinsic pathway\"", required=False)),
        ("detail", text(600, "a short paragraph", required=False, multiline=True)),
        ("facts", items(FACT, 0, 6, "labelled facts", required=False)),
        ("cite", CITE),
    ]), 2, 40, "the parts")),
    ("links", items(obj([
        ("from", ident("node id")),
        ("to", ident("node id")),
        ("type", choice(LINK_TYPES, "how from acts on to")),
        ("note", text(120, "a phrase, e.g. \"cleaves angiotensinogen\"", required=False)),
        ("cite", CITE),
    ]), 1, 80, "directed links")),
    ("quiz", quiz_spec("node")),
] + COMMON_TAIL)

COLUMN = obj([
    ("label", text(40, "what is being compared, e.g. \"Loop\"")),
    ("note", text(80, "a few words under it, e.g. \"furosemide, bumetanide\"", required=False)),
])
CELL = text_or(240, obj([("text", text(240, "the cell", multiline=True)), ("cite", CITE)]), "")
ROW = obj([
    ("label", text(48, "the feature, e.g. \"Effect on calcium\"")),
    ("cells", items(CELL, 1, 5, "one per column, in column order")),
    ("cite", CITE),
])
KEY = obj([
    ("text", text(240, "the one thing that tells them apart", multiline=True)),
    ("cite", CITE),
], required=False)
COMPARE_FIELDS = [
    ("columns", items(COLUMN, 2, 5, "the things being compared")),
    ("rows", items(ROW, 1, 16, "the features")),
    ("key", KEY),
]
COMPARE = obj(COMMON_HEAD + COMPARE_FIELDS + COMMON_TAIL)

STEP = obj([("text", text(240, "one step", multiline=True)), ("cite", CITE)])
SECTION_TITLE = ("title", text(60, "section heading", required=False))
SECTIONS = tagged("type", [
    ("numbers", "headline numbers", [
        SECTION_TITLE,
        ("items", items(obj([
            ("label", text(40, "e.g. \"Right\"")),
            ("value", text(16, "e.g. \"72%\" or \"61 of 84\"")),
            ("detail", text(80, "e.g. \"last week 64%\"", required=False)),
            ("trend", choice(("up", "down", "flat"), "drawn as an arrow beside the detail", required=False)),
        ]), 1, 4, "the numbers")),
    ]),
    ("fixes", "what to fix, with evidence and the student's own wrong answers", [
        SECTION_TITLE,
        ("items", items(obj([
            ("title", text(80, "the pattern, e.g. \"Loop vs thiazide diuretics\"")),
            ("evidence", text(400, "what shows it, with numbers", multiline=True)),
            ("answers", items(obj([
                ("question", text(300, "the question that was missed", multiline=True)),
                ("gave", text(200, "what the student answered")),
                ("correct", text(200, "the right answer")),
                ("cite", CITE),
            ]), 0, 6, "the student's wrong answers", required=False)),
            ("cite", CITE),
        ]), 1, 5, "patterns, most important first")),
    ]),
    ("compare", "a comparison table with cover-and-recall", [SECTION_TITLE] + COMPARE_FIELDS),
    ("steps", "a decision rule as ordered steps", [
        SECTION_TITLE,
        ("intro", text(240, "when to use the rule", required=False, multiline=True)),
        ("steps", items(STEP, 2, 10, "the steps, in order")),
    ]),
    ("example", "a worked example", [
        SECTION_TITLE,
        ("case", text(600, "the case or question", multiline=True)),
        ("steps", items(STEP, 1, 8, "the reasoning, in order")),
        ("answer", text(240, "the conclusion", multiline=True)),
        ("cite", CITE),
    ]),
    ("bars", "a bar chart, e.g. percent right by topic", [
        SECTION_TITLE,
        ("max", number(1, 100000, "the scale's top value (default 100)", required=False)),
        ("suffix", text(4, "shown after each value, e.g. \"%\"", required=False)),
        ("previous_label", text(30, "what the previous mark means (default \"Last week\")", required=False)),
        ("items", items(obj([
            ("label", text(40, "e.g. \"Renal\"")),
            ("value", number(0, 100000, "the bar")),
            ("previous", number(0, 100000, "drawn as a tick", required=False)),
            ("note", text(60, "e.g. \"23 answered\"", required=False)),
        ]), 1, 16, "one per bar")),
    ]),
    ("exams", "exam countdowns (days left are counted on the viewer's device)", [
        SECTION_TITLE,
        ("items", items(obj([
            ("name", text(60, "the exam")),
            ("date", date("the exam day")),
            ("seen", number(0, 100, "percent of its questions seen", required=False)),
            ("right", number(0, 100, "percent last answered right", required=False)),
            ("note", text(120, "one line", required=False)),
        ]), 1, 6, "exams")),
    ]),
    ("cards", "flip cards of missed questions", [
        SECTION_TITLE,
        ("items", items(obj([
            ("front", text(400, "the question", multiline=True)),
            ("back", text(300, "the answer", multiline=True)),
            ("explanation", text(500, "why", required=False, multiline=True)),
            ("gave", text(200, "what the student answered", required=False)),
            ("cite", CITE),
        ]), 1, 20, "cards")),
    ]),
    ("list", "a short list, e.g. next week's changes", [
        ("title", text(60, "section heading")),
        ("items", items(STEP, 1, 10, "the lines")),
    ]),
], "one section")

SHEET = obj(COMMON_HEAD + [
    ("period", text(40, "e.g. \"Week of 2026-11-30\"", required=False)),
    ("sections", items(SECTIONS, 1, 12, "the sections, top to bottom")),
] + COMMON_TAIL)


def check_quiz(data, ids, what, errs):
    for i, q in enumerate(data.get("quiz") or []):
        if q and q.get("answer") and q["answer"] not in ids:
            errs.append("quiz[%d].answer: %r is not a %s id (ids: %s)" % (i, q["answer"], what, ", ".join(sorted(ids))))


def unique_ids(entries, field, errs):
    seen = set()
    for i, e in enumerate(entries or []):
        if not e or "id" not in e:
            continue
        if e["id"] in seen:
            errs.append("%s[%d].id: %r is used twice; ids must be unique" % (field, i, e["id"]))
        seen.add(e["id"])
    return seen


def need_cite(entry, path, errs, holder=None, inherited=()):
    """A fact needs a source: its own cite, or one on what holds it (a station, node, row or fix)."""
    if entry.get("cite") or any(inherited):
        return
    errs.append("%s: no cite; give it one%s" % (path, " or cite its %s" % holder if holder else ""))


def cite_quiz(data, entries, what, errs):
    """A quiz answer is a fact too: its own cite, or the cite of the station or node that answers it."""
    cites = dict((e.get("id"), e.get("cite")) for e in entries)
    for i, q in enumerate(data.get("quiz") or []):
        need_cite(q, "quiz[%d]" % i, errs, "answer's %s" % what, [cites.get(q.get("answer"))])


def cite_facts(entries, field, errs):
    """detail needs the station's or node's own cite; each fact or drug may carry its own instead."""
    for i, e in enumerate(entries):
        if e.get("detail"):
            need_cite(e, "%s[%d].detail" % (field, i), errs)
        for sub in ("facts", "drugs"):
            for j, f in enumerate(e.get(sub) or []):
                need_cite(f, "%s[%d].%s[%d]" % (field, i, sub, j), errs, field[:-1], [e.get("cite")])


def rules_pathway(data, errs):
    stations = data.get("stations") or []
    ids = unique_ids(stations, "stations", errs)
    cite_facts(stations, "stations", errs)
    cite_quiz(data, stations, "station", errs)
    nephron = data.get("shape") == "nephron"
    last = -1
    for i, s in enumerate(stations):
        if not s:
            continue
        if not (s.get("detail") or s.get("facts") or s.get("drugs")):
            errs.append("stations[%d]: has nothing to show; give it detail, facts or drugs" % i)
        seg = s.get("segment")
        if nephron and not seg:
            errs.append("stations[%d].segment: missing (required for shape nephron: %s)" % (i, ", ".join(NEPHRON_SEGMENTS)))
        elif not nephron and seg:
            errs.append("stations[%d].segment: only used with shape nephron; remove it" % i)
        elif nephron and seg:
            idx = NEPHRON_SEGMENTS.index(seg)
            if idx < last:
                errs.append("stations[%d].segment: %r comes before %r on the nephron; list stations in route order"
                            % (i, seg, NEPHRON_SEGMENTS[last]))
            last = max(last, idx)
    check_quiz(data, ids, "station", errs)


def rules_network(data, errs):
    nodes = data.get("nodes") or []
    ids = unique_ids(nodes, "nodes", errs)
    cite_facts(nodes, "nodes", errs)
    cite_quiz(data, nodes, "node", errs)
    cites = dict((n.get("id"), n.get("cite")) for n in nodes)
    for i, link in enumerate(data.get("links") or []):
        need_cite(link, "links[%d]" % i, errs, "from or to node", [cites.get(link.get("from")), cites.get(link.get("to"))])
    touched, pairs = set(), set()
    for i, link in enumerate(data.get("links") or []):
        if not link:
            continue
        for end in ("from", "to"):
            if link.get(end) and link[end] not in ids:
                errs.append("links[%d].%s: %r is not a node id" % (i, end, link[end]))
        if link.get("from") and link.get("from") == link.get("to"):
            errs.append("links[%d]: links a node to itself" % i)
        key = (link.get("from"), link.get("to"), link.get("type"))
        if key in pairs:
            errs.append("links[%d]: the same link appears twice" % i)
        pairs.add(key)
        touched.update([link.get("from"), link.get("to")])
    for i, n in enumerate(nodes):
        if n and n.get("id") in ids and n["id"] not in touched:
            errs.append("nodes[%d]: %r has no links; link it or leave it out" % (i, n["id"]))
    groups = sorted(set(n.get("group") for n in nodes if n and n.get("group")))
    if len(groups) > 6:
        errs.append("nodes: %d groups; use at most 6" % len(groups))
    check_quiz(data, ids, "node", errs)


def rules_matrix(section, path, errs):
    ncol = len(section.get("columns") or [])
    for i, row in enumerate(section.get("rows") or []):
        if row and "cells" in row and len(row["cells"]) != ncol:
            errs.append("%srows[%d].cells: has %d cells; there are %d columns" % (path, i, len(row["cells"]), ncol))
        for j, cell in enumerate(row.get("cells") or []):
            if cell:
                need_cite(cell if isinstance(cell, dict) else {}, "%srows[%d].cells[%d]" % (path, i, j), errs,
                          "row", [row.get("cite")])
    if section.get("key"):
        need_cite(section["key"], path + "key", errs)


def rules_compare(data, errs):
    rules_matrix(data, "", errs)


def rules_sheet(data, errs):
    for i, sec in enumerate(data.get("sections") or []):
        if not sec:
            continue
        kind, path = sec.get("type"), "sections[%d]" % i
        if kind == "compare":
            rules_matrix(sec, path + ".", errs)
        elif kind == "cards":
            for j, card in enumerate(sec.get("items") or []):
                need_cite(card, "%s.items[%d]" % (path, j), errs)
        elif kind == "steps":
            for j, step in enumerate(sec.get("steps") or []):
                need_cite(step, "%s.steps[%d]" % (path, j), errs)
        elif kind == "example":
            need_cite(sec, path, errs)
        elif kind == "fixes":
            for j, fix in enumerate(sec.get("items") or []):
                for k, ans in enumerate(fix.get("answers") or []):
                    need_cite(ans, "%s.items[%d].answers[%d]" % (path, j, k), errs, "fix", [fix.get("cite")])
        if sec.get("type") == "bars":
            top = sec.get("max", 100)
            for j, bar in enumerate(sec.get("items") or []):
                for f in ("value", "previous"):
                    if bar and isinstance(bar.get(f), (int, float)) and bar[f] > top:
                        errs.append("sections[%d].items[%d].%s: %s is above max %s" % (i, j, f, bar[f], top))


KINDS = {
    "pathway": {
        "summary": "3D route with stations (the nephron, or any ordered sequence), with a Test me mode",
        "spec": PATHWAY, "rules": rules_pathway, "three": True, "accent": "teal",
        "notes": [
            "Station ids must be unique; every quiz answer must be a station id.",
            "Every fact needs a source: detail needs the station's cite; each fact, drug and quiz question "
            "needs its own cite or its station's.",
            "Each station needs at least one of detail, facts or drugs.",
            "shape nephron: every station needs a segment, in route order (%s)." % " > ".join(NEPHRON_SEGMENTS),
            "The model always draws the whole nephron; stations mark the segments you give.",
            "shape curve: stations are spaced along a smooth 3D route in the order given.",
        ],
        "example": {
            "title": "Where diuretics act",
            "summary": "The nephron from glomerulus to collecting duct. Tap a station; Test me asks where each drug acts.",
            "shape": "nephron",
            "stations": [
                {"id": "pct", "label": "Proximal tubule", "segment": "proximal-tubule", "role": "Bulk reabsorption",
                 "facts": [{"label": "Reabsorbs", "text": "About two thirds of filtered sodium and water.", "cite": "Renal 03, slide 6"}],
                 "drugs": [{"name": "Acetazolamide", "action": "Inhibits carbonic anhydrase.", "cite": "Renal 03, slide 9"}]},
                {"id": "tal", "label": "Thick ascending limb", "segment": "thick-ascending-limb",
                 "facts": [{"label": "Transporter", "text": "Na-K-2Cl cotransporter (NKCC2).", "cite": "Renal 03, slide 14"}],
                 "drugs": [{"name": "Furosemide", "action": "Blocks NKCC2.", "cite": "Renal 03, slide 14"}]},
            ],
            "quiz": [{"prompt": "Where does furosemide act?", "answer": "tal",
                      "explanation": "Loop diuretics block NKCC2 in the thick ascending limb.", "cite": "Renal 03, slide 14"}],
        },
    },
    "network": {
        "summary": "3D cascade or branching structure with typed links (RAAS, coagulation, complement), with a recall mode",
        "spec": NETWORK, "rules": rules_network, "three": True, "accent": "indigo",
        "notes": [
            "Node ids must be unique; links name nodes by id; every node needs at least one link.",
            "Every fact needs a source: detail needs the node's cite; each fact needs its own cite or its node's; "
            "each link and quiz question needs its own cite or one on a node it names.",
            "Layout is automatic: layered top to bottom by link direction; drugs float in front of what they act on.",
            "type: activates (arrow), inhibits (dashed, bar end), converts (thick arrow, A becomes B), branches (dotted, no arrow).",
            "Optional quiz works as in pathway; the answer is a node id.",
        ],
        "example": {
            "title": "Renin-angiotensin system",
            "summary": "From angiotensinogen to aldosterone, with the drugs that block each step.",
            "nodes": [
                {"id": "ang1", "label": "Angiotensin I", "detail": "Inactive decapeptide.", "cite": "Renal 05, slide 3"},
                {"id": "ang2", "label": "Angiotensin II", "detail": "Constricts arterioles and releases aldosterone.", "cite": "Renal 05, slide 4"},
                {"id": "acei", "label": "ACE inhibitors", "role": "drug", "detail": "Block conversion of angiotensin I.", "cite": "Renal 05, slide 9"},
            ],
            "links": [
                {"from": "ang1", "to": "ang2", "type": "converts", "note": "by ACE"},
                {"from": "acei", "to": "ang2", "type": "inhibits"},
            ],
        },
    },
    "compare": {
        "summary": "table of confusable things (loop vs thiazide, nephritic vs nephrotic), with cover-and-recall",
        "spec": COMPARE, "rules": rules_compare, "three": False, "accent": "plum",
        "notes": [
            "Every row has exactly one cell per column, in column order.",
            "Every fact needs a source: each filled cell needs its own cite or its row's; key needs its own.",
            "A cell is text, or {\"text\": ..., \"cite\": ...} when it has its own source.",
            "key is the one line that tells them apart; it is shown above the table.",
        ],
        "example": {
            "title": "Loop or thiazide",
            "summary": "Two diuretic classes side by side. Cover the cells and recall them.",
            "columns": [{"label": "Loop", "note": "furosemide"}, {"label": "Thiazide", "note": "hydrochlorothiazide"}],
            "rows": [
                {"label": "Site", "cells": ["Thick ascending limb", "Distal convoluted tubule"], "cite": "Renal 03, slide 14"},
                {"label": "Urine calcium", "cells": ["Raised", {"text": "Lowered", "cite": "Renal 03, slide 18"}],
                 "cite": "Renal 03, slide 17"},
            ],
            "key": {"text": "Calcium: loops lose it, thiazides keep it.", "cite": "Renal 03, slide 17"},
        },
    },
    "sheet": {
        "summary": "the weekly review page: numbers, what to fix, a table, a rule, a worked example, a chart, exams, flip cards",
        "spec": SHEET, "rules": rules_sheet, "three": False, "accent": "teal",
        "notes": [
            "Each section is an object with a \"type\"; choose the ones that help this week, in any order.",
            "Every fact needs a source: each card and step needs a cite; an example needs its own; a fix's answers "
            "need their own cite or the fix's; compare sections as in the compare kind. numbers, bars, exams and "
            "list hold the student's own results and plans and need none.",
            "compare sections use the same columns/rows/key as the compare kind.",
            "bars: every value and previous must be within max (default 100).",
            "exams: days left are worked out on the viewer's device from the date, so the page stays right later in the week.",
        ],
        "example": {
            "title": "Week of 30 November",
            "summary": "This week's numbers and the one thing to fix first.",
            "period": "Week of 2026-11-30",
            "sections": [
                {"type": "numbers", "items": [{"label": "Answered", "value": "61 of 84"},
                                              {"label": "Right", "value": "72%", "detail": "last week 64%", "trend": "up"}]},
                {"type": "cards", "title": "Questions you missed", "items": [
                    {"front": "Where does furosemide act?", "back": "Thick ascending limb",
                     "explanation": "It blocks NKCC2.", "gave": "Distal convoluted tubule", "cite": "Renal 03, slide 14"}]},
            ],
        },
    },
}


def validate(kind, data):
    """Return (cleaned data, list of error messages)."""
    if kind not in KINDS:
        raise UserError("unknown kind %r (kinds: %s)" % (kind, ", ".join(sorted(KINDS))))
    errs = []
    spec = KINDS[kind]["spec"]
    if not isinstance(data, dict):
        return None, ["the data must be a JSON object, got %s" % type_name(data)]
    clean = check_fields(spec["fields"], data, "", errs)
    if not errs:
        KINDS[kind]["rules"](clean, errs)
    return clean, errs


def load_data(path):
    p = Path(path)
    try:
        size = p.stat().st_size
    except OSError as e:
        raise UserError("cannot read data file %s: %s" % (path, e.strerror or e))
    if size > MAX_DATA_BYTES:
        raise UserError("data file is %d KB; the limit is %d KB. Shorten the text or split it into two pages"
                        % (size // 1024, MAX_DATA_BYTES // 1024))
    return study.read_json_file(p, "data file")


def report_errors(kind, path, errs):
    lines = ["%s is not valid %s data (%d problem%s):" % (path, kind, len(errs), "" if len(errs) == 1 else "s")]
    lines += ["  " + e for e in errs[:MAX_ERRORS]]
    if len(errs) > MAX_ERRORS:
        lines.append("  ... and %d more" % (len(errs) - MAX_ERRORS))
    lines.append("Run: python3 scripts/visual.py schema --kind %s" % kind)
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Building the page


def read_template(name):
    try:
        return (TEMPLATES / name).read_text(encoding="utf-8")
    except OSError as e:
        raise UserError("template %s is missing (%s); the visuals/ folder is incomplete" % (name, e.strerror or e))


def embed_json(data):
    """JSON for a <script type="application/json"> block that no string can break out of.

    ensure_ascii turns U+2028/2029 and every other non-ASCII character into \\u escapes;
    escaping < > & means no "</script", "<!--" or "]]>" can appear in the block. JSON.parse
    reads the escapes back to the same strings.
    """
    text = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def page_title(title):
    return html.escape(" ".join(title.split()), quote=True)


def render(kind, clean):
    info = KINDS[kind]
    accent = clean.get("accent") or info["accent"]
    css = read_template("base.css") + "\n:root{--accent:var(--%s);--accent-soft:var(--%s-soft);--accent-ink:var(--%s-ink)}\n" % (
        accent, accent, accent)
    parts = ["core.js"]
    if info["three"]:
        parts.append("scene.js")
    if kind in ("compare", "sheet"):
        parts.append("matrix.js")
    parts.append(kind + ".js")
    js = "(function () {\n'use strict';\n" + "\n".join(read_template(p) for p in parts) + "\n})();\n"
    libs = ('<script id="three-js" src="%s" async></script>' % THREE_URL) if info["three"] else ""
    values = {
        "TITLE": page_title(clean["title"]),
        "CSS": css,
        "LIBS": libs,
        "KIND": kind,
        "DATA": embed_json(clean),
        "JS": js,
    }
    page = re.sub(r"@(TITLE|CSS|LIBS|KIND|DATA|JS)@", lambda m: values[m.group(1)], read_template("page.html"))
    for frag in ("</script", "<!--"):
        if js.lower().count(frag) or css.lower().count(frag):
            raise UserError("template error: %r inside inline code" % frag)
    return page


def build(kind, data_path, out_path):
    if kind not in KINDS:
        raise UserError("unknown kind %r (kinds: %s)" % (kind, ", ".join(sorted(KINDS))))
    if not str(out_path).endswith(".html"):
        raise UserError("--out must end in .html, got %r" % str(out_path))
    data = load_data(data_path)
    clean, errs = validate(kind, data)
    if errs:
        raise UserError(report_errors(kind, data_path, errs))
    page = render(kind, clean)
    size = len(page.encode("utf-8"))
    if size > MAX_PAGE_BYTES:
        raise UserError("the page would be %d KB; the limit is %d KB. Shorten the text or split it into two pages"
                        % (size // 1024, MAX_PAGE_BYTES // 1024))
    study.atomic_write(out_path, page)
    return size


# --------------------------------------------------------------------------
# Schema output


def schema_lines(spec, indent, lines):
    fields = spec["fields"] if spec["t"] == "obj" else []
    width = max([len(n) for n, _ in fields] + [8])
    for name, f in fields:
        mark = "*" if f["req"] else " "
        doc = f["doc"]
        what = describe(f)
        lines.append("%s%s %-*s  %s%s" % (" " * indent, mark, width, name, what, (". " + doc) if doc else ""))
        inner = f["item"] if f["t"] == "list" else f
        if inner["t"] == "obj":
            schema_lines(inner, indent + 4, lines)
        elif inner["t"] == "text_or":
            schema_lines(inner["obj"], indent + 4, lines)
        elif inner["t"] == "tagged":
            for vname, vdoc, vfields in inner["variants"]:
                lines.append("%s  %s = %s: %s" % (" " * (indent + 4), inner["tag"], vname, vdoc))
                schema_lines(obj(vfields), indent + 8, lines)


def schema_text(kind):
    info = KINDS[kind]
    lines = ["%s: %s" % (kind, info["summary"]), "", "Fields (* = required):"]
    schema_lines(info["spec"], 2, lines)
    lines += ["", "Rules:"] + ["  - " + n for n in info["notes"]]
    lines += [
        "  - Text is shown exactly as written (no HTML, no Markdown). Line breaks are kept in long fields.",
        "  - Unknown fields are rejected, so a typo is caught rather than ignored.",
        "  - Data file at most %d KB; built page at most %d KB." % (MAX_DATA_BYTES // 1024, MAX_PAGE_BYTES // 1024),
        "",
        "Minimal example:",
        json.dumps(info["example"], indent=2, ensure_ascii=False),
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Record and list


def check_url(url):
    url = url.strip()
    parts = urllib.parse.urlsplit(url)
    if (len(url) > 300 or any(c.isspace() for c in url) or parts.scheme != "https"
            or parts.hostname not in RECORD_HOSTS or parts.port is not None or "@" in parts.netloc):
        raise UserError("--url must be an https link on %s, got %r" % (" or ".join(RECORD_HOSTS), url[:80]))
    return url


def resolve_data(root, given):
    p = Path(given)
    if not p.is_absolute():
        p = p if p.exists() else root / p
    try:
        real, base = p.resolve(), root.resolve()
        rel = real.relative_to(base)
    except (OSError, ValueError):
        raise UserError("--data must be a file inside the study folder, for example visuals/2026-12-06-nephron.json")
    if not real.is_file():
        raise UserError("--data file not found: %s" % given)
    return real, rel.as_posix()


def cmd_kinds(args, out):
    rows = [{"kind": k, "summary": KINDS[k]["summary"], "three_d": KINDS[k]["three"]} for k in sorted(KINDS)]
    out.emit(rows, "\n".join("%-8s  %s" % (r["kind"], r["summary"]) for r in rows))


def cmd_schema(args, out):
    sys.stdout.write(schema_text(args.kind) + "\n")


def cmd_build(args, out):
    size = build(args.kind, args.data, args.out)
    out.emit({"kind": args.kind, "out": str(args.out), "bytes": size},
             "built %s (%s, %d KB)" % (args.out, args.kind, max(1, size // 1024)))


def cmd_record(args, out):
    root = study.need_root(args)
    cfg = study.load_config(root)
    title = " ".join(args.title.split())
    if not title or len(title) > 80:
        raise UserError("--title must be 1 to 80 characters")
    if not study.TOPIC_RE.match(args.topic):
        raise UserError("--topic must be a lowercase slug such as 'renal', got %r" % args.topic)
    url = check_url(args.url)
    real, rel = resolve_data(root, args.data)
    clean, errs = validate(args.kind, load_data(real))
    if errs:
        raise UserError(report_errors(args.kind, args.data, errs))
    html_rel = rel[:-5] + ".html" if rel.endswith(".json") else ""
    path = root / "visuals.jsonl"
    rows = study.read_jsonl(path)
    for r in rows:
        if r.get("url") == url:
            out.emit(r, "already recorded: %s" % url)
            return 0
    rec = {
        "date": study.day_of(args, cfg).isoformat(),
        "kind": args.kind,
        "title": title,
        "topic": args.topic,
        "data": rel,
        "html": html_rel if html_rel and (root / html_rel).is_file() else "",
        "url": url,
    }
    study.append_jsonl(path, [rec])
    out.emit(rec, "recorded %s %r: %s" % (rec["kind"], rec["title"], rec["url"]))


def cmd_list(args, out):
    root = study.need_root(args)
    rows = study.read_jsonl(root / "visuals.jsonl")
    ordered = [r for _, r in sorted(enumerate(rows), key=lambda p: (str(p[1].get("date", "")), p[0]), reverse=True)]
    if not ordered:
        out.emit([], "no visuals recorded yet")
        return
    lines = []
    for r in ordered:
        lines.append("%s  %-8s %s (%s)" % (r.get("date", "?"), r.get("kind", "?"), r.get("title", ""), r.get("topic", "")))
        lines.append("            %s" % r.get("url", ""))
    out.emit(ordered, "\n".join(lines))


# --------------------------------------------------------------------------
# CLI


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", default=argparse.SUPPRESS, help="state directory (default: student/ beside scripts/)")
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="print exact JSON")
    p = study.Parser(
        prog="visual.py",
        description="study-loop visual kit: check a JSON data file and build one self-contained HTML study page.",
    )
    p.add_argument("--root", default=None, help="state directory (default: student/ beside scripts/)")
    p.add_argument("--json", action="store_true", default=False, help="print exact JSON")
    sub = p.add_subparsers(dest="command", metavar="COMMAND", parser_class=study.Parser)

    def add(name, func, help_text):
        sp = sub.add_parser(name, help=help_text, description=help_text, parents=[common])
        sp.set_defaults(func=func)
        return sp

    add("kinds", cmd_kinds, "list the kinds of page, one line each")
    sp = add("schema", cmd_schema, "print a kind's data format and a minimal example")
    sp.add_argument("--kind", required=True, choices=sorted(KINDS))
    sp = add("build", cmd_build, "check the data and write the page (nothing is written if the data has a problem)")
    sp.add_argument("--kind", required=True, choices=sorted(KINDS))
    sp.add_argument("--data", required=True, help="the JSON data file")
    sp.add_argument("--out", required=True, help="the .html file to write")
    sp = add("record", cmd_record, "add a published page to visuals.jsonl")
    sp.add_argument("--kind", required=True, choices=sorted(KINDS))
    sp.add_argument("--title", required=True)
    sp.add_argument("--topic", required=True, help="lowercase slug, e.g. renal")
    sp.add_argument("--data", required=True, help="the data file, e.g. student/visuals/2026-12-06-nephron.json")
    sp.add_argument("--url", required=True, help="the artifact link (https://claude.ai/...) or GitHub link")
    sp.add_argument("--date", type=study.date_arg, help="the day to record (default: today in config timezone)")
    add("list", cmd_list, "what has been made, newest first")
    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help(sys.stderr)
        return 2
    out = study.Out(args.json)
    try:
        rc = args.func(args, out)
    except UserError as e:
        sys.stderr.write("visual.py %s: %s\n" % (args.command, e))
        return e.code
    return rc or 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
