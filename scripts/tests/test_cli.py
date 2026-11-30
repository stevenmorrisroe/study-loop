"""study.py commands against a temp root."""

import hashlib
import json
import os
import subprocess
import sys
import unittest

from support import SCRIPTS, StateCase, mcq, recall, run_cli, study


class Init(StateCase):
    def test_layout_and_defaults(self):
        for f in ("sources.jsonl", "items.jsonl", "reviews.jsonl"):
            self.assertEqual(self.read(f), "")
        for d in ("sessions", "decks"):
            self.assertTrue(os.path.isdir(self.path(d)))
        cfg = json.loads(self.read("config.json"))
        self.assertEqual((cfg["daily_new"], cfg["daily_review_cap"], cfg["exams"]), (10, 30, []))

    def test_idempotent_and_preserves_config(self):
        self.set_config(timezone="America/New_York", custom={"keep": True})
        before = self.read("config.json")
        rc, out, err = self.study("init")
        self.assertEqual(rc, 0, err)
        self.assertIn("already initialised", out)
        self.assertEqual(self.read("config.json"), before)

    def test_missing_root_is_one_line_error(self):
        rc, _, err = run_cli(study.main, ["due", "--root", os.path.join(self.tmp, "nope")])
        self.assertEqual(rc, 1)
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertIn("run: study.py init", err)


class Sources(StateCase):
    def test_add_and_seen(self):
        sha = hashlib.sha256(b"pdf").hexdigest()
        rc, _, err = self.study("add-source", "--id", "renal-01-gfr", "--title", "GFR", "--topic", "renal",
                                "--origin", "drive:abc", "--sha256", sha, "--digest", "sources/renal-01-gfr.md",
                                "--date", "2026-11-02")
        self.assertEqual(rc, 0, err)
        row = json.loads(self.read("sources.jsonl"))
        self.assertEqual(row, {"id": "renal-01-gfr", "title": "GFR", "topic": "renal", "origin": "drive:abc",
                               "sha256": sha, "added": "2026-11-02", "digest": "sources/renal-01-gfr.md"})
        self.assertEqual(self.study("seen-source", "--sha256", sha)[:2], (0, "renal-01-gfr\n"))
        self.assertEqual(self.study("seen-source", "--origin", "drive:abc")[0], 0)
        self.assertEqual(self.study("seen-source", "--origin", "drive:other")[0], 1)
        self.assertEqual(self.study("seen-source", "--sha256", "0" * 64)[0], 1)

    def test_duplicate_id_rejected(self):
        self.add_source()
        rc, _, err = self.study("add-source", "--id", "renal-01", "--title", "x", "--topic", "renal",
                                "--origin", "o", "--digest", "sources/x.md")
        self.assertEqual(rc, 1)
        self.assertIn("already exists", err)
        self.assertEqual(len(self.read("sources.jsonl").splitlines()), 1)

    def test_bad_digest_and_topic(self):
        for extra in (["--digest", "/abs.md", "--topic", "renal"], ["--digest", "../x.md", "--topic", "renal"],
                      ["--digest", "sources/x.md", "--topic", "Renal Block"]):
            rc, _, err = self.study("add-source", "--id", "x1", "--title", "x", "--origin", "o", *extra)
            self.assertEqual(rc, 1, extra)
        self.assertEqual(self.read("sources.jsonl"), "")


class AddItems(StateCase):
    def setUp(self):
        super().setUp()
        self.add_source()

    def test_id_is_hash_of_normalized_prompt(self):
        res = self.add_items([recall("What does  the Loop of Henle do?")])
        want = "q-" + hashlib.sha256("what does the loop of henle do?".encode()).hexdigest()[:10]
        self.assertEqual(res["added"], [want])
        row = json.loads(self.read("items.jsonl"))
        self.assertEqual(row["created"], "2026-11-01")
        self.assertNotIn("options", row)
        self.assertEqual(list(row), sorted(row))  # keys sorted on disk

    def test_all_or_nothing(self):
        good = [recall("q one"), mcq("q two", ["A", "B", "C"], "B")]
        bad_cases = [
            mcq("q three", ["A", "B"], "Z"),                     # answer not among options
            recall("q three", kind="vignette"),                 # vignette without options
            recall("q three", kind="essay"),                    # bad kind
            recall("q three", source="no-such-source"),         # unknown source
            {k: v for k, v in recall("q three").items() if k != "answer"},  # missing field
            recall("q three", options=["a", "b"]),              # options on a recall item
            recall("q three", id="q-0000000000"),               # caller-supplied id
        ]
        for bad in bad_cases:
            p = self.write_json("bad.json", good + [bad])
            rc, out, err = self.study("add-items", p)
            self.assertEqual(rc, 1, bad)
            self.assertIn("nothing written", err)
            self.assertEqual(len(err.strip().splitlines()), 1)
            self.assertEqual(self.read("items.jsonl"), "", bad)

    def test_duplicates_skipped(self):
        first = self.add_items([recall("Name the  ion"), recall("Other")])
        again = self.add_items([recall("name the ION"), recall("Third")])
        self.assertEqual(again["duplicates"], [first["added"][0]])
        self.assertEqual(len(again["added"]), 1)
        self.assertEqual(len(self.read("items.jsonl").splitlines()), 3)

    def test_retire_rewrites_only_that_line(self):
        ids = self.add_items([recall("a"), recall("b")])["added"]
        lines_before = self.read("items.jsonl").splitlines()
        rc, _, err = self.study("retire", "--item", ids[0])
        self.assertEqual(rc, 0, err)
        lines = self.read("items.jsonl").splitlines()
        self.assertTrue(json.loads(lines[0])["retired"])
        self.assertEqual(lines[1], lines_before[1])
        self.assertEqual(self.study("retire", "--item", "q-nope")[0], 1)


class PlanSession(StateCase):
    """New-item order: nearest exam topic, then weak topics, then oldest, then id."""

    def setUp(self):
        super().setUp()
        self.set_config(exams=[
            {"id": "renal-block", "name": "Renal block exam", "date": "2026-12-18", "topics": ["renal"]},
            {"id": "cardio-block", "name": "Cardio block exam", "date": "2027-01-20", "topics": ["cardio"]},
        ])
        for t in ("renal", "cardio", "neuro", "derm", "gi"):
            self.add_source(t + "-01", t)
        self.ids = {}

        def put(name, topic, created):
            self.ids[name] = self.add_items([recall(name, topic=topic, source=topic + "-01")], date=created)["added"][0]

        put("gi new", "gi", "2026-09-01")
        put("neuro new", "neuro", "2026-10-01")
        put("derm new", "derm", "2026-10-01")
        put("cardio new", "cardio", "2026-11-01")
        put("renal new late", "renal", "2026-11-15")
        put("renal new early", "renal", "2026-11-10")
        put("renal retired", "renal", "2026-11-01")
        put("neuro seen", "neuro", "2026-10-01")
        put("derm seen", "derm", "2026-10-01")
        put("renal seen", "renal", "2026-10-01")
        put("cardio seen", "cardio", "2026-10-01")
        self.study("retire", "--item", self.ids["renal retired"])
        for name, grade, day in (("neuro seen", "again", "2026-11-25"), ("derm seen", "good", "2026-11-29"),
                                 ("renal seen", "good", "2026-11-30"), ("cardio seen", "easy", "2026-11-30")):
            rc, _, err = self.study("record", "--item", self.ids[name], "--grade", grade, "--date", day)
            self.assertEqual(rc, 0, err)

    def names(self, ids):
        rev = dict((v, k) for k, v in self.ids.items())
        return [rev[i] for i in ids]

    def test_order(self):
        s = self.study_json("plan-session", "--date", "2026-12-01")
        self.assertEqual(self.names(i["id"] for i in s["review"]), ["neuro seen", "derm seen", "renal seen"])
        self.assertEqual(self.names(i["id"] for i in s["new"]),
                         ["renal new early", "renal new late", "cardio new", "neuro new", "derm new", "gi new"])
        for it in s["review"] + s["new"]:
            self.assertNotIn("answer", it)
            self.assertNotIn("explanation", it)
        saved = json.loads(self.read("sessions", "2026-12-01.json"))
        self.assertEqual(sorted(saved), ["created_at", "date", "new", "review"])
        self.assertEqual(saved["new"], [i["id"] for i in s["new"]])

    def test_caps(self):
        s = self.study_json("plan-session", "--date", "2026-12-01", "--new", "3", "--review", "2")
        self.assertEqual(self.names(i["id"] for i in s["review"]), ["neuro seen", "derm seen"])
        self.assertEqual(self.names(i["id"] for i in s["new"]), ["renal new early", "renal new late", "cardio new"])
        self.set_config(daily_new=1, daily_review_cap=1)
        s = self.study_json("plan-session", "--date", "2026-12-02")
        self.assertEqual((len(s["review"]), len(s["new"])), (1, 1))

    def test_idempotent_unless_forced(self):
        first = self.study_json("plan-session", "--date", "2026-12-01")
        on_disk = self.read("sessions", "2026-12-01.json")
        self.ids["renal urgent"] = self.add_items([recall("renal urgent", source="renal-01")], date="2026-01-01")["added"][0]
        second = self.study_json("plan-session", "--date", "2026-12-01")
        self.assertTrue(second["reused"])
        self.assertEqual([i["id"] for i in second["new"]], [i["id"] for i in first["new"]])
        self.assertEqual(self.read("sessions", "2026-12-01.json"), on_disk)
        forced = self.study_json("plan-session", "--date", "2026-12-01", "--force")
        self.assertEqual(forced["new"][0]["id"], self.ids["renal urgent"])

    def test_answers_only_on_request_and_session_command(self):
        self.study_json("plan-session", "--date", "2026-12-01")
        s = self.study_json("session", "--date", "2026-12-01", "--with-answers")
        self.assertIn("answer", s["new"][0])
        rc, out, _ = self.study("session", "--date", "2026-12-01")
        self.assertNotIn("Answer:", out)
        self.assertEqual(self.study("session", "--date", "2026-12-09")[0], 1)

    def test_due(self):
        d = self.study_json("due", "--date", "2026-12-01")
        self.assertEqual(d["due_today"]["count"], 3)
        self.assertEqual(d["new"], 6)
        self.assertEqual(d["upcoming"][1], {"date": "2026-12-03", "count": 1, "ids": [self.ids["cardio seen"]]})


class Record(StateCase):
    def setUp(self):
        super().setUp()
        self.add_source()
        self.ids = self.add_items([recall("a"), recall("b"), recall("c")])["added"]

    def test_record_prints_due(self):
        rc, out, err = self.study("record", "--item", self.ids[0], "--grade", "good", "--date", "2026-12-01",
                                  "--note", "  mixed up\nGFR ")
        self.assertEqual(rc, 0, err)
        self.assertIn("next due 2026-12-02", out)
        row = json.loads(self.read("reviews.jsonl"))
        self.assertEqual(row, {"item_id": self.ids[0], "date": "2026-12-01", "grade": "good", "note": "mixed up GFR"})

    def test_record_bad_input(self):
        rc, _, err = self.study("record", "--item", "q-missing", "--grade", "good")
        self.assertEqual(rc, 1)
        self.assertEqual(len(err.strip().splitlines()), 1)
        rc, _, err = self.study("record", "--item", self.ids[0], "--grade", "great")
        self.assertEqual(rc, 2)
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertEqual(self.read("reviews.jsonl"), "")

    def test_batch_bad_id_writes_nothing(self):
        for bad in ({"item_id": "q-nope", "grade": "good"}, {"item_id": self.ids[2], "grade": "meh"},
                    {"item_id": self.ids[0], "grade": "good"}):  # listed twice
            p = self.write_json("grades.json", [{"item_id": self.ids[0], "grade": "good"},
                                                {"item_id": self.ids[1], "grade": "again", "note": "x"}, bad])
            rc, _, err = self.study("record-batch", p, "--date", "2026-12-01")
            self.assertEqual(rc, 1, bad)
            self.assertIn("nothing recorded", err)
            self.assertEqual(self.read("reviews.jsonl"), "")

    def test_batch_records_all(self):
        p = self.write_json("grades.json", [{"item_id": self.ids[0], "grade": "easy"},
                                            {"item_id": self.ids[1], "grade": "again", "note": "forgot"}])
        rc, out, err = self.study("record-batch", p, "--date", "2026-12-01", "--json")
        self.assertEqual(rc, 0, err)
        res = json.loads(out)["recorded"]
        self.assertEqual([r["due"] for r in res], ["2026-12-04", "2026-12-02"])
        self.assertEqual(len(self.read("reviews.jsonl").splitlines()), 2)


class Stats(StateCase):
    def setUp(self):
        super().setUp()
        self.set_config(exams=[{"id": "renal-block", "name": "Renal block exam", "date": "2026-12-18", "topics": ["renal"]}])
        for t in ("renal", "cardio", "neuro"):
            self.add_source(t + "-01", t)
        self.r1, self.r2 = self.add_items([recall("r1"), recall("r2")])["added"]
        self.c1 = self.add_items([recall("c1", topic="cardio", source="cardio-01")])["added"][0]
        self.n1 = self.add_items([recall("n1", topic="neuro", source="neuro-01")])["added"][0]
        grades = [
            (self.r1, "good", "2026-11-28", None), (self.r1, "again", "2026-11-29", "mixed up"), (self.r1, "good", "2026-11-30", None),
            (self.r2, "again", "2026-11-29", None), (self.r2, "hard", "2026-11-30", None), (self.r2, "again", "2026-12-01", "forgot"),
            (self.c1, "good", "2026-11-27", None), (self.c1, "good", "2026-11-28", None), (self.c1, "easy", "2026-11-29", None),
            (self.c1, "good", "2026-11-30", None), (self.c1, "again", "2026-12-01", None),
            (self.n1, "again", "2026-11-30", None), (self.n1, "again", "2026-12-01", None),
        ]
        for iid, g, d, note in grades:
            argv = ["record", "--item", iid, "--grade", g, "--date", d] + (["--note", note] if note else [])
            self.assertEqual(self.study(*argv)[0], 0)

    def test_accuracy_streak_weakest(self):
        s = self.study_json("stats", "--date", "2026-12-01")
        topics = dict((t["topic"], t) for t in s["topics"])
        self.assertEqual((topics["renal"]["reviews"], topics["renal"]["accuracy"], topics["renal"]["lapses"]), (6, 0.3333, 3))
        self.assertEqual((topics["cardio"]["reviews"], topics["cardio"]["accuracy"], topics["cardio"]["lapses"]), (5, 0.8, 1))
        self.assertEqual(topics["renal"]["items"], 2)
        self.assertEqual(topics["renal"]["seen"], 2)
        self.assertEqual(s["streak"], 5)
        self.assertEqual(s["weakest"], ["renal", "cardio"])  # neuro has < 5 reviews
        missed = s["most_missed"]
        self.assertEqual([m["again"] for m in missed], [2, 2, 1, 1])
        self.assertEqual(set(m["item_id"] for m in missed[:2]), {self.r2, self.n1})
        self.assertEqual([m["item_id"] for m in missed[:2]], sorted([self.r2, self.n1]))  # ties by id
        by = dict((m["item_id"], m) for m in missed)
        self.assertEqual(by[self.r2]["notes"], ["2026-12-01: forgot"])
        self.assertEqual(by[self.r1]["notes"], ["2026-11-29: mixed up"])
        exam = s["exams"][0]
        self.assertEqual((exam["days_left"], exam["items"], exam["seen_share"], exam["last_good_share"]), (17, 2, 1.0, 0.5))

    def test_streak_counts_from_yesterday_until_a_day_is_missed(self):
        self.assertEqual(self.study_json("stats", "--date", "2026-12-02")["streak"], 5)
        self.assertEqual(self.study_json("stats", "--date", "2026-12-03")["streak"], 0)
        self.assertEqual(self.study_json("stats", "--date", "2026-11-29")["streak"], 3)

    def test_since_window(self):
        s = self.study_json("stats", "--date", "2026-12-01", "--since", "2026-11-30")
        topics = dict((t["topic"], t) for t in s["topics"])
        self.assertEqual((topics["cardio"]["reviews"], topics["cardio"]["accuracy"]), (2, 0.5))

    def test_weakest_ties_by_lapses(self):
        self.add_source("derm-01", "derm")
        d1 = self.add_items([recall("d1", topic="derm", source="derm-01"), recall("d2", topic="derm", source="derm-01")])["added"]
        for g, d in (("good", "2026-11-26"), ("good", "2026-11-27"), ("again", "2026-11-28"), ("again", "2026-11-29")):
            self.study("record", "--item", d1[0], "--grade", g, "--date", d)
        for g, d in (("good", "2026-11-26"), ("good", "2026-11-27"), ("good", "2026-11-28"), ("good", "2026-11-29"),
                     ("good", "2026-11-30"), ("good", "2026-12-01")):
            self.study("record", "--item", d1[1], "--grade", g, "--date", d)
        # derm: 10 reviews, 8 correct = 0.8 with 2 lapses; cardio: 0.8 with 1 lapse -> derm is weaker
        s = self.study_json("stats", "--date", "2026-12-01")
        self.assertEqual(s["weakest"], ["renal", "derm", "cardio"])


class AnkiExport(StateCase):
    def setUp(self):
        super().setUp()
        self.add_source()
        self.ids = self.add_items([
            mcq('Which drug acts on the <thick> ascending limb & "why"?', ["Furosemide", "HCTZ\tthiazide", "Amiloride"],
                "Furosemide", tags=["loop diuretics", "pharm"], explanation="Blocks NKCC2.\nSecond line", cite="slide 14"),
            recall("GFR normal value?", cite=""),
        ])["added"]

    def test_header_and_escaping(self):
        rc, out, err = self.study("anki-export", "--out", "decks/renal.txt", "--deck", "Study Loop::Renal")
        self.assertEqual(rc, 0, err)
        lines = self.read("decks", "renal.txt").split("\n")
        self.assertEqual(lines[:5], ["#separator:tab", "#html:true", "#notetype:Basic", "#deck:Study Loop::Renal", "#tags column:3"])
        fields = lines[5].split("\t")
        self.assertEqual(len(fields), 3)
        self.assertEqual(fields[0], "Which drug acts on the &lt;thick&gt; ascending limb &amp; &quot;why&quot;?"
                                    "<br>A. Furosemide<br>B. HCTZ thiazide<br>C. Amiloride")
        self.assertEqual(fields[1], "A. Furosemide<br><br>Blocks NKCC2.<br>Second line<br><i>slide 14</i>")
        self.assertEqual(fields[2], "renal loop_diuretics pharm")
        self.assertEqual(lines[6].split("\t")[1], "answer to GFR normal value?<br><br>because")
        self.assertEqual(lines[7], "")

    def test_missed_only(self):
        self.study("record", "--item", self.ids[1], "--grade", "hard", "--date", "2026-11-28")
        self.study("record", "--item", self.ids[0], "--grade", "good", "--date", "2026-11-28")
        d = self.study_json("anki-export", "--out", "decks/missed.txt", "--only", "missed", "--date", "2026-12-01")
        self.assertEqual(d["count"], 1)
        self.assertIn("GFR normal value?", self.read("decks", "missed.txt"))
        d = self.study_json("anki-export", "--out", "decks/missed.txt", "--only", "missed", "--date", "2026-12-08")
        self.assertEqual(d["count"], 0)


class CommandLine(unittest.TestCase):
    def test_help_and_no_traceback_for_bad_input(self):
        r = subprocess.run([sys.executable, str(SCRIPTS / "study.py"), "--help"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        for cmd in ("plan-session", "record-batch", "anki-export", "ical"):
            self.assertIn(cmd, r.stdout)
        r = subprocess.run([sys.executable, str(SCRIPTS / "study.py"), "ical", "--help"], capture_output=True, text=True)
        self.assertIn("NOT expanded", r.stdout.replace("\n", " "))
        r = subprocess.run([sys.executable, str(SCRIPTS / "study.py"), "stats", "--date", "2026-13-45"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)
        self.assertEqual(len(r.stderr.strip().splitlines()), 1)


if __name__ == "__main__":
    unittest.main()
