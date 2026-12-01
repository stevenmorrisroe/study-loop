"""visual.py: data checks, the built page's safety and determinism, record and list."""

import copy
import json
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from support import SCRIPTS, StateCase, run_cli

import visual

EXAMPLES = SCRIPTS.parent / "visuals" / "examples"
TEMPLATES = SCRIPTS.parent / "visuals" / "templates"
HOSTILE = "</script><script>alert(1)</script><!--    <img src=x onerror=alert(2)> &amp; \"q\" 'q' ]]> -->"
DATA_BLOCK = re.compile(r'<script type="application/json" id="visual-data">(.*?)</script>', re.S)
SVG_NS = "http://www.w3.org/2000/svg"


def examples():
    found = sorted(EXAMPLES.glob("*.json"))
    return [(p.name.split("-", 1)[0], p) for p in found]


def hostile_copy(spec, value):
    """Replace every free-text string in value (walked with its spec) by HOSTILE, cut to the field's limit."""
    t = spec["t"]
    if t == "text":
        return (HOSTILE * 4)[: spec["max"]].strip() or "x"
    if t == "text_or":
        if isinstance(value, str):
            return hostile_copy({"t": "text", "max": spec["max"]}, value)
        return hostile_copy(spec["obj"], value)
    if t == "list":
        return [hostile_copy(spec["item"], v) for v in value]
    if t == "obj":
        fields = dict(spec["fields"])
        return {k: (hostile_copy(fields[k], v) if k in fields else v) for k, v in value.items()}
    if t == "tagged":
        variant = dict((v[0], v[2]) for v in spec["variants"])[value[spec["tag"]]]
        fields = dict(variant)
        return {k: (hostile_copy(fields[k], v) if k in fields else v) for k, v in value.items()}
    return value


class BuildCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="visual-test-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def visual(self, *argv):
        return run_cli(visual.main, list(argv))

    def write(self, name, obj):
        p = os.path.join(self.tmp, name)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False)
        return p

    def build(self, kind, data, name="page"):
        src = self.write(name + ".json", data)
        out = os.path.join(self.tmp, name + ".html")
        rc, stdout, err = self.visual("build", "--kind", kind, "--data", src, "--out", out)
        page = Path(out).read_text(encoding="utf-8") if os.path.exists(out) else None
        return rc, err, page

    def example(self, kind):
        for k, p in examples():
            data = json.loads(p.read_text(encoding="utf-8"))
            if k == kind and (kind != "pathway" or data.get("shape") == "nephron"):
                return data
        self.fail("no example for %s" % kind)


class KindsAndSchema(BuildCase):
    def test_kinds_lists_all_four(self):
        rc, out, _ = self.visual("kinds")
        self.assertEqual(rc, 0)
        self.assertEqual([line.split()[0] for line in out.splitlines()], ["compare", "network", "pathway", "sheet"])

    def test_schema_example_builds_for_every_kind(self):
        for kind in visual.KINDS:
            rc, out, err = self.visual("schema", "--kind", kind)
            self.assertEqual(rc, 0, err)
            self.assertIn("Fields (* = required):", out)
            example = json.loads(out.split("Minimal example:\n", 1)[1])
            rc, err, page = self.build(kind, example, kind)
            self.assertEqual(rc, 0, "%s: %s" % (kind, err))
            self.assertIn("<title>", page[:8192])

    def test_unknown_kind(self):
        rc, _, err = self.visual("build", "--kind", "poster", "--data", "x.json", "--out", "x.html")
        self.assertEqual(rc, 2)
        self.assertIn("invalid choice", err)
        with self.assertRaises(visual.UserError):
            visual.validate("poster", {})


class Examples(BuildCase):
    def test_every_example_builds(self):
        found = examples()
        self.assertTrue({"pathway", "network", "compare", "sheet"} <= set(k for k, _ in found), found)
        for kind, path in found:
            out = os.path.join(self.tmp, path.stem + ".html")
            rc, _, err = self.visual("build", "--kind", kind, "--data", str(path), "--out", out)
            self.assertEqual(rc, 0, "%s: %s" % (path.name, err))
            self.assertLess(os.path.getsize(out), visual.MAX_PAGE_BYTES)

    def test_nephron_example_present(self):
        shapes = [json.loads(p.read_text(encoding="utf-8")).get("shape") for k, p in examples() if k == "pathway"]
        self.assertIn("nephron", shapes)


class Validation(BuildCase):
    def assertRejected(self, kind, data, *fragments):
        rc, err, page = self.build(kind, data)
        self.assertEqual(rc, 1, "expected a rejection for %s" % kind)
        self.assertIsNone(page, "nothing may be written on a rejection")
        for frag in fragments:
            self.assertIn(frag, err)
        self.assertIn("schema --kind %s" % kind, err)
        return err

    def test_pathway_errors(self):
        good = self.example("pathway")
        d = copy.deepcopy(good)
        del d["title"]
        self.assertRejected("pathway", d, "title: missing")
        d = copy.deepcopy(good)
        d["stations"][0]["segment"] = "loop-of-henle"
        self.assertRejected("pathway", d, "stations[0].segment: expected one of: glomerulus")
        d = copy.deepcopy(good)
        d["stations"][1].pop("segment")
        self.assertRejected("pathway", d, "stations[1].segment: missing")
        d = copy.deepcopy(good)
        d["stations"] = list(reversed(d["stations"]))
        self.assertRejected("pathway", d, "route order")
        d = copy.deepcopy(good)
        d["quiz"][0]["answer"] = "kidney"
        self.assertRejected("pathway", d, "quiz[0].answer: 'kidney' is not a station id")
        d = copy.deepcopy(good)
        d["stations"][0]["colour"] = "red"
        self.assertRejected("pathway", d, "stations[0]: unknown field 'colour'")
        d = copy.deepcopy(good)
        d["stations"][0]["label"] = "x" * 49
        self.assertRejected("pathway", d, "stations[0].label: 49 characters, the limit is 48")
        d = copy.deepcopy(good)
        d["stations"] = "glomerulus"
        self.assertRejected("pathway", d, "stations: expected a list")
        d = copy.deepcopy(good)
        d["stations"][0]["label"] = "Proximal\x07tubule"
        self.assertRejected("pathway", d, "control character")
        d = copy.deepcopy(good)
        d["shape"] = "curve"
        self.assertRejected("pathway", d, "only used with shape nephron")

    def test_network_errors(self):
        good = self.example("network")
        d = copy.deepcopy(good)
        d["links"][0]["to"] = "nowhere"
        self.assertRejected("network", d, "links[0].to: 'nowhere' is not a node id")
        d = copy.deepcopy(good)
        d["links"][0]["type"] = "stimulates"
        self.assertRejected("network", d, "links[0].type: expected one of: activates, inhibits, converts, branches")
        d = copy.deepcopy(good)
        d["nodes"].append({"id": "lonely", "label": "Lonely"})
        self.assertRejected("network", d, "'lonely' has no links")
        d = copy.deepcopy(good)
        d["links"].append({"from": d["nodes"][0]["id"], "to": d["nodes"][0]["id"], "type": "activates"})
        self.assertRejected("network", d, "links a node to itself")
        d = copy.deepcopy(good)
        d["nodes"][1]["id"] = d["nodes"][0]["id"]
        self.assertRejected("network", d, "used twice")

    def test_compare_errors(self):
        good = self.example("compare")
        d = copy.deepcopy(good)
        d["rows"][0]["cells"].pop()
        self.assertRejected("compare", d, "rows[0].cells: has %d cells; there are %d columns" % (len(good["columns"]) - 1, len(good["columns"])))
        d = copy.deepcopy(good)
        d["columns"] = d["columns"] * 3
        self.assertRejected("compare", d, "columns: has")
        d = copy.deepcopy(good)
        d["rows"][0]["cells"][0] = 42
        self.assertRejected("compare", d, "rows[0].cells[0]: expected text up to 240 characters, or an object")

    def test_sheet_errors(self):
        good = self.example("sheet")
        d = copy.deepcopy(good)
        d["sections"].append({"type": "poem", "text": "x"})
        self.assertRejected("sheet", d, "sections[%d].type: expected one of: numbers" % len(good["sections"]))
        d = copy.deepcopy(good)
        d["sections"] = [{"type": "bars", "items": [{"label": "Renal", "value": 140}]}]
        self.assertRejected("sheet", d, "is above max 100")
        d = copy.deepcopy(good)
        d["sections"] = [{"type": "exams", "items": [{"name": "Renal", "date": "2026-02-30"}]}]
        self.assertRejected("sheet", d, "sections[0].items[0].date: expected a date")
        d = copy.deepcopy(good)
        d["sections"] = [{"type": "numbers", "items": [{"label": "Right", "value": 72}]}]
        self.assertRejected("sheet", d, "sections[0].items[0].value: expected text")

    def test_every_fact_needs_a_cite(self):
        # A fact cites its source itself or sits inside a station, node or row that does.
        d = self.example("pathway")
        st = d["stations"][0]
        st.pop("cite", None)
        st["detail"] = "A paragraph with no source."
        st["facts"] = [{"label": "Filters", "text": "Plasma."}]
        st["drugs"] = [{"name": "Some drug", "action": "Acts here."}]
        for q in d["quiz"]:
            if q["answer"] == st["id"]:
                q.pop("cite")
        err = self.assertRejected("pathway", d, "stations[0].detail: no cite", "stations[0].facts[0]: no cite",
                                  "stations[0].drugs[0]: no cite")
        if any(q["answer"] == st["id"] for q in d["quiz"]):
            self.assertRegex(err, r"quiz\[\d+\]: no cite")
        st["cite"] = "Lecture 1, slide 2"
        rc, err, _ = self.build("pathway", d, "covered")
        self.assertEqual(rc, 0, "the station's cite covers its facts, drugs and quiz: %s" % err)

        d = self.example("network")
        first = d["links"][0]
        for nd in d["nodes"]:
            if nd["id"] in (first["from"], first["to"]):
                nd.pop("cite")
                nd["detail"] = "A paragraph with no source."
        self.assertRejected("network", d, "links[0]: no cite", ".detail: no cite")
        first["cite"] = "Lecture 2, slide 3"
        self.assertRejected("network", d, ".detail: no cite")

        d = self.example("compare")
        d["rows"][0].pop("cite")
        d["rows"][0]["cells"] = ["Uncited"] + [{"text": "Cited", "cite": "Lecture 3, slide 4"}] * (len(d["columns"]) - 1)
        d["key"].pop("cite")
        self.assertRejected("compare", d, "rows[0].cells[0]: no cite", "key: no cite")

        d = self.example("sheet")
        d["sections"] = [
            {"type": "cards", "items": [{"front": "Question", "back": "Answer"}]},
            {"type": "steps", "steps": [{"text": "First"}, {"text": "Second", "cite": "Lecture 4, slide 1"}]},
            {"type": "example", "case": "A case.", "steps": [{"text": "Reason"}], "answer": "Answer"},
            {"type": "fixes", "items": [{"title": "Pattern", "evidence": "3 of 4 missed",
                                         "answers": [{"question": "Q", "gave": "A", "correct": "B"}]}]},
            {"type": "compare", "columns": [{"label": "A"}, {"label": "B"}], "rows": [{"label": "R", "cells": ["x", "y"]}]},
            {"type": "numbers", "items": [{"label": "Right", "value": "72%"}]},
            {"type": "list", "title": "Next week", "items": [{"text": "Two blocks of renal"}]},
        ]
        err = self.assertRejected("sheet", d, "sections[0].items[0]: no cite", "sections[1].steps[0]: no cite",
                                  "sections[2]: no cite", "sections[3].items[0].answers[0]: no cite",
                                  "sections[4].rows[0].cells[0]: no cite")
        self.assertNotIn("sections[1].steps[1]", err)
        self.assertNotIn("sections[5]", err, "the student's own numbers need no source")
        self.assertNotIn("sections[6]", err, "the student's own plans need no source")

    def test_data_must_be_an_object_and_valid_json(self):
        self.assertRejected("compare", [1, 2], "must be a JSON object")
        bad = os.path.join(self.tmp, "bad.json")
        with open(bad, "w") as f:
            f.write("{not json")
        rc, _, err = self.visual("build", "--kind", "compare", "--data", bad, "--out", os.path.join(self.tmp, "x.html"))
        self.assertEqual(rc, 1)
        self.assertIn("not valid JSON", err)

    def test_out_must_be_html(self):
        src = self.write("c.json", self.example("compare"))
        rc, _, err = self.visual("build", "--kind", "compare", "--data", src, "--out", os.path.join(self.tmp, "c.sh"))
        self.assertEqual(rc, 1)
        self.assertIn(".html", err)


class Determinism(BuildCase):
    def test_same_input_same_bytes(self):
        for kind, path in examples():
            data = json.loads(path.read_text(encoding="utf-8"))
            _, _, first = self.build(kind, data, "a")
            # Same content with keys in a different order and different whitespace.
            shuffled = json.loads(json.dumps(data), object_pairs_hook=lambda pairs: dict(reversed(pairs)))
            p = os.path.join(self.tmp, "b.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump(shuffled, f, indent=4)
            out = os.path.join(self.tmp, "b.html")
            rc, _, err = self.visual("build", "--kind", kind, "--data", p, "--out", out)
            self.assertEqual(rc, 0, err)
            self.assertEqual(Path(out).read_bytes(), first.encode("utf-8"), path.name)


class Hostile(BuildCase):
    def hostile_pages(self):
        for kind, path in examples():
            data = json.loads(path.read_text(encoding="utf-8"))
            evil = hostile_copy(visual.KINDS[kind]["spec"], data)
            rc, err, page = self.build(kind, evil, "evil-" + path.stem)
            self.assertEqual(rc, 0, "%s: %s" % (path.name, err))
            yield kind, evil, page

    def test_strings_cannot_leave_the_data_block(self):
        for kind, evil, page in self.hostile_pages():
            blocks = DATA_BLOCK.findall(page)
            self.assertEqual(len(blocks), 1, kind)
            block = blocks[0]
            for ch in ("<", ">", "&", " ", " "):
                self.assertNotIn(ch, block, "%s: raw %r in the data block" % (kind, ch))
            clean, errs = visual.validate(kind, evil)
            self.assertEqual(errs, [])
            self.assertEqual(json.loads(block), clean, kind)
            # Exactly the template's own script blocks close: the data cannot add one.
            expected = 3 if visual.KINDS[kind]["three"] else 2
            self.assertEqual(page.lower().count("</script"), expected, kind)
            self.assertEqual(page.count("<!--"), 0, kind)

    def test_no_data_string_reaches_markup(self):
        for kind, _, page in self.hostile_pages():
            # The page title is the one data string in markup, and it is escaped.
            title = re.search(r"<title>(.*?)</title>", page, re.S).group(1)
            self.assertNotIn("<", title)
            self.assertNotIn(">", title)
            self.assertIn("&lt;/script&gt;", title)
            outside = re.sub(r"<title>.*?</title>", "", DATA_BLOCK.sub("", page), flags=re.S)
            self.assertNotIn("alert(", outside, kind)
            self.assertNotIn("onerror", outside, kind)

    def test_templates_render_text_only(self):
        sinks = ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function",
                 "setAttribute('href'", "setAttribute(\"href\"", ".href =", "srcdoc", "javascript:")
        for js in TEMPLATES.glob("*.js"):
            code = js.read_text(encoding="utf-8")
            for sink in sinks:
                self.assertNotIn(sink, code, "%s uses %s" % (js.name, sink))


class Hosts(BuildCase):
    def test_only_allowed_pinned_hosts(self):
        for kind, path in examples():
            out = os.path.join(self.tmp, path.stem + ".html")
            rc, _, err = self.visual("build", "--kind", kind, "--data", str(path), "--out", out)
            self.assertEqual(rc, 0, err)
            page = Path(out).read_text(encoding="utf-8")
            urls = re.findall(r"""https?://[^\s"'<>)`]+""", page)
            for url in urls:
                if url == SVG_NS:
                    continue
                self.assertEqual(url, visual.THREE_URL, "%s loads something else" % kind)
            srcs = re.findall(r"""<script[^>]*\ssrc=["']([^"']+)""", page)
            if visual.KINDS[kind]["three"]:
                self.assertEqual(srcs, [visual.THREE_URL])
                # The library is pinned by content as well as by version.
                tag = re.search(r"<script[^>]*\ssrc=[^>]*>", page).group(0)
                self.assertRegex(tag, r'\sintegrity="sha512-[A-Za-z0-9+/]{86}=="')
                self.assertIn(' crossorigin="anonymous"', tag)
            else:
                self.assertEqual(srcs, [])
            for banned in ("<iframe", "<link", "<img", "fetch(", "XMLHttpRequest", "WebSocket", "import(", "src=\"//", "@import"):
                self.assertNotIn(banned, page, "%s: %s" % (kind, banned))


class Limits(BuildCase):
    def test_page_size_cap(self):
        data = self.example("compare")
        original = visual.MAX_PAGE_BYTES
        visual.MAX_PAGE_BYTES = 2 * 1024
        try:
            rc, err, page = self.build("compare", data)
        finally:
            visual.MAX_PAGE_BYTES = original
        self.assertEqual(rc, 1)
        self.assertIn("the limit is 2 KB", err)
        self.assertIsNone(page)

    def test_data_file_size_cap(self):
        data = self.example("compare")
        data["summary"] = "x" * (visual.MAX_DATA_BYTES + 10)
        rc, err, page = self.build("compare", data)
        self.assertEqual(rc, 1)
        self.assertIn("data file is", err)
        self.assertIsNone(page)

    def test_count_caps(self):
        data = self.example("pathway")
        data["stations"] = data["stations"] * 3
        rc, err, _ = self.build("pathway", data)
        self.assertEqual(rc, 1)
        self.assertIn("expected 2 to 12", err)


class RecordAndList(StateCase):
    def visual(self, *argv):
        return run_cli(visual.main, [argv[0], "--root", self.root] + list(argv[1:]))

    def data_file(self, name, title="Loop or thiazide"):
        src = sorted(EXAMPLES.glob("compare-*.json"))[0]
        os.makedirs(self.path("visuals"), exist_ok=True)
        dest = self.path("visuals", name)
        data = json.loads(src.read_text(encoding="utf-8"))
        data["title"] = title
        with open(dest, "w", encoding="utf-8") as f:
            json.dump(data, f)
        return dest

    def test_round_trip_newest_first(self):
        first = self.data_file("2026-11-30-diuretics.json")
        rc, _, err = run_cli(visual.main, ["build", "--kind", "compare", "--data", first, "--out", first[:-5] + ".html"])
        self.assertEqual(rc, 0, err)
        rc, _, err = self.visual("record", "--kind", "compare", "--topic", "renal",
                                 "--data", first, "--url", "https://claude.ai/artifact/abc123", "--date", "2026-11-30")
        self.assertEqual(rc, 0, err)
        self.data_file("2026-12-02-again.json", title="Second")
        rc, _, err = self.visual("record", "--kind", "compare", "--topic", "renal",
                                 "--data", "visuals/2026-12-02-again.json",
                                 "--url", "https://github.com/owner/repo/blob/main/student/visuals/x.html", "--date", "2026-12-02")
        self.assertEqual(rc, 0, err)
        rc, out, err = self.visual("list", "--json")
        self.assertEqual(rc, 0, err)
        rows = json.loads(out)
        self.assertEqual([r["title"] for r in rows], ["Second", "Loop or thiazide"])
        self.assertEqual(rows[1], {"date": "2026-11-30", "kind": "compare", "title": "Loop or thiazide", "topic": "renal",
                                   "data": "visuals/2026-11-30-diuretics.json", "html": "visuals/2026-11-30-diuretics.html",
                                   "url": "https://claude.ai/artifact/abc123"})
        self.assertEqual(rows[0]["html"], "")
        rc, out, _ = self.visual("list")
        self.assertIn("Loop or thiazide", out)
        # The same link twice is one record.
        rc, out, _ = self.visual("record", "--kind", "compare", "--topic", "renal",
                                 "--data", first, "--url", "https://claude.ai/artifact/abc123")
        self.assertEqual(rc, 0)
        self.assertIn("already recorded", out)
        self.assertEqual(len(self.read("visuals.jsonl").splitlines()), 2)

    def test_the_title_comes_from_the_data_not_the_command_line(self):
        # A title is words from course material; it must never have to pass through a shell.
        good = self.data_file("2026-11-30-diuretics.json", title="Renal $(touch x) `id`")
        rc, _, err = self.visual("record", "--kind", "compare", "--title", "T", "--topic", "renal",
                                 "--data", good, "--url", "https://claude.ai/artifact/x")
        self.assertEqual(rc, 2, "record still takes --title")
        rc, _, err = self.visual("record", "--kind", "compare", "--topic", "renal",
                                 "--data", good, "--url", "https://claude.ai/artifact/x")
        self.assertEqual(rc, 0, err)
        rc, out, _ = self.visual("list", "--json")
        self.assertEqual([r["title"] for r in json.loads(out)], ["Renal $(touch x) `id`"])

    def test_a_topic_ending_in_a_line_break_is_refused(self):
        good = self.data_file("2026-11-30-diuretics.json")
        rc, _, err = self.visual("record", "--kind", "compare", "--topic", "renal\n",
                                 "--data", good, "--url", "https://claude.ai/artifact/x")
        self.assertEqual(rc, 1)
        self.assertIn("--topic", err)
        self.assertFalse(os.path.exists(self.path("visuals.jsonl")))

    def test_a_line_separator_in_a_file_name_does_not_break_the_ledger(self):
        odd = self.data_file("a b\u0085c.json")
        rc, _, err = self.visual("record", "--kind", "compare", "--topic", "renal",
                                 "--data", odd, "--url", "https://claude.ai/artifact/x")
        self.assertEqual(rc, 0, err)
        rc, out, err = self.visual("list", "--json")
        self.assertEqual(rc, 0, err)
        self.assertEqual([r["data"] for r in json.loads(out)], ["visuals/a b\u0085c.json"])

    def test_record_rejects_bad_input(self):
        good = self.data_file("2026-11-30-diuretics.json")
        base = ["record", "--kind", "compare", "--topic", "renal"]
        for url in ("http://claude.ai/artifact/x", "https://evil.example/x", "https://claude.ai.evil.example/x",
                    "https://user@claude.ai/x", "javascript:alert(1)", "https://claude.ai:8443/x"):
            rc, _, err = self.visual(*(base + ["--data", good, "--url", url]))
            self.assertEqual(rc, 1, url)
            self.assertIn("--url", err)
        outside = os.path.join(self.tmp, "outside.json")
        shutil.copy(good, outside)
        rc, _, err = self.visual(*(base + ["--data", outside, "--url", "https://claude.ai/artifact/x"]))
        self.assertEqual(rc, 1)
        self.assertIn("inside the study folder", err)
        rc, _, err = self.visual("record", "--kind", "pathway", "--topic", "renal",
                                 "--data", good, "--url", "https://claude.ai/artifact/x")
        self.assertEqual(rc, 1)
        self.assertIn("not valid pathway data", err)
        self.assertFalse(os.path.exists(self.path("visuals.jsonl")))

    def test_list_empty(self):
        rc, out, _ = self.visual("list")
        self.assertEqual((rc, out.strip()), (0, "no visuals recorded yet"))


if __name__ == "__main__":
    unittest.main()
