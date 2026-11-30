"""Shared helpers for the study-loop script tests (unittest only, no network)."""

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import study  # noqa: E402


def run_cli(main, argv, **kw):
    """Run a CLI main() in-process. Returns (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            rc = main(argv, **kw)
        except SystemExit as e:
            rc = e.code if isinstance(e.code, int) else 1
    return rc, out.getvalue(), err.getvalue()


class StateCase(unittest.TestCase):
    """A temp study root, initialised, with helpers to drive study.py."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="study-test-")
        self.root = os.path.join(self.tmp, "student")
        rc, _, err = self.study("init")
        self.assertEqual(rc, 0, err)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def study(self, *argv):
        return run_cli(study.main, [argv[0], "--root", self.root] + list(argv[1:]))

    def study_json(self, *argv):
        rc, out, err = self.study(*(list(argv) + ["--json"]))
        self.assertEqual(rc, 0, err)
        return json.loads(out)

    def path(self, *parts):
        return os.path.join(self.root, *parts)

    def read(self, *parts):
        with open(self.path(*parts), encoding="utf-8") as f:
            return f.read()

    def write_json(self, name, obj):
        p = os.path.join(self.tmp, name)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(obj, f)
        return p

    def set_config(self, **kw):
        cfg = json.loads(self.read("config.json"))
        cfg.update(kw)
        with open(self.path("config.json"), "w", encoding="utf-8") as f:
            json.dump(cfg, f)

    def add_source(self, sid="renal-01", topic="renal"):
        rc, _, err = self.study("add-source", "--id", sid, "--title", sid.title(), "--topic", topic,
                                "--origin", "inbox/%s.pdf" % sid, "--digest", "sources/%s.md" % sid, "--date", "2026-11-01")
        self.assertEqual(rc, 0, err)

    def add_items(self, items, date="2026-11-01"):
        p = self.write_json("items-%d.json" % len(os.listdir(self.tmp)), items)
        rc, out, err = self.study("add-items", p, "--date", date, "--json")
        self.assertEqual(rc, 0, err)
        return json.loads(out)


def recall(prompt, topic="renal", source="renal-01", **extra):
    item = {"source_id": source, "topic": topic, "kind": "recall", "prompt": prompt,
            "answer": "answer to " + prompt, "explanation": "because", "cite": "slide 1"}
    item.update(extra)
    return item


def mcq(prompt, options, answer, topic="renal", source="renal-01", **extra):
    item = recall(prompt, topic, source, kind="mcq", options=options, answer=answer)
    item.update(extra)
    return item
