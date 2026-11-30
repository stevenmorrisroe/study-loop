"""ical parsing from a fixture file: folding, time zones, escapes, window, sub-components."""

import json
import os
import unittest

from support import SCRIPTS, StateCase

FIXTURE = str(SCRIPTS / "tests" / "fixtures" / "calendar.ics")


class Ical(StateCase):
    def setUp(self):
        super().setUp()
        self.set_config(timezone="America/New_York")

    def events(self, path=FIXTURE, *extra):
        d = self.study_json("ical", path, "--date", "2026-11-30", *extra)
        return d, dict((e["summary"], e) for e in d["events"])

    def test_window_order_and_skips(self):
        d, by = self.events()
        self.assertEqual([e["summary"] for e in d["events"]],
                         ["Renal physiology, part 2; GFR", "Small group", "Cardio lab", "Renal block exam"])
        self.assertEqual(d["skipped"], 1)
        self.assertEqual((d["from"], d["to"]), ("2026-11-30", "2027-01-28"))

    def test_timezones(self):
        _, by = self.events()
        lec = by["Renal physiology, part 2; GFR"]
        self.assertEqual((lec["start"], lec["end"]), ("2026-12-01T10:00:00-05:00", "2026-12-01T11:30:00-05:00"))
        lab = by["Cardio lab"]
        self.assertEqual((lab["start"], lab["end"]), ("2026-12-03T09:00:00-05:00", "2026-12-03T10:30:00-05:00"))
        exam = by["Renal block exam"]
        self.assertEqual((exam["start"], exam["end"], exam["all_day"]), ("2026-12-18", "2026-12-19", True))
        self.assertEqual(by["Small group"]["start"], "2026-12-02T08:00:00-05:00")

    def test_folding_escapes_and_alarm(self):
        _, by = self.events()
        lec = by["Renal physiology, part 2; GFR"]
        self.assertEqual(lec["description"], "Bring notes.\nRead chapter 3 before class.")
        self.assertEqual(lec["url"], "https://school.instructure.com/courses/1/assignments/2")
        self.assertEqual(by["Cardio lab"]["description"], "")
        self.assertTrue(by["Small group"]["recurring"])
        self.assertFalse(lec["recurring"])

    def test_crlf_and_long_description(self):
        body = ("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nDTSTART:20261205T150000Z\r\nSUMMARY:Long\r\n"
                "DESCRIPTION:" + "x" * 70 + "\r\n " + "y" * 300 + "\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
        p = os.path.join(self.tmp, "crlf.ics")
        with open(p, "w", newline="") as f:
            f.write(body)
        d, by = self.events(p)
        self.assertEqual(by["Long"]["description"], "x" * 70 + "y" * 130)
        self.assertEqual(by["Long"]["start"], "2026-12-05T10:00:00-05:00")

    def test_days_window(self):
        d, _ = self.events(FIXTURE, "--days", "2")
        self.assertEqual([e["summary"] for e in d["events"]], ["Renal physiology, part 2; GFR"])

    def test_bad_sources(self):
        for src in ("http://example.com/cal.ics", "webcal://example.com/cal.ics", os.path.join(self.tmp, "missing.ics")):
            rc, _, err = self.study("ical", src)
            self.assertEqual(rc, 1, src)
            self.assertEqual(len(err.strip().splitlines()), 1)


if __name__ == "__main__":
    unittest.main()
