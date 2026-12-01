"""Regression tests for the security review of 2026-11-30: hostile files, redirects and feeds."""

import hashlib
import os
import tempfile
import threading
import time
import unittest
import zipfile
from http.server import ThreadingHTTPServer

from support import StateCase, recall
from test_canvas import CanvasCase, Handler

import canvas
import extract

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


class ExtractEncodings(unittest.TestCase):
    def docx(self, payload):
        tmp = tempfile.mkdtemp(prefix="extract-test-")
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, ignore_errors=True))
        path = os.path.join(tmp, "notes.docx")
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("word/document.xml", payload)
        return path

    def entity_doc(self):
        return (
            '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE x [<!ENTITY a "%s">]>'
            '<w:document xmlns:w="%s"><w:body><w:p><w:r><w:t>%s</w:t></w:r></w:p></w:body></w:document>'
            % ("A" * 50, W_NS, "&a;" * 20)
        )

    def test_utf16_doctype_is_refused(self):
        for codec in ("utf-16", "utf-16-le", "utf-16-be", "utf-32"):
            path = self.docx(self.entity_doc().encode(codec))
            with self.assertRaises(extract.ExtractError, msg=codec):
                extract.docx_paragraphs(path)
            self.assertEqual(extract.main([path]), 2, codec)

    def test_plain_utf8_with_bom_still_reads(self):
        doc = (
            '<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="%s"><w:body>'
            "<w:p><w:r><w:t>Na⁺ and K⁺</w:t></w:r></w:p></w:body></w:document>" % W_NS
        )
        path = self.docx(b"\xef\xbb\xbf" + doc.encode("utf-8"))
        self.assertEqual(extract.docx_paragraphs(path), ["Na⁺ and K⁺"])


class CanvasRedirects(CanvasCase):
    def setUp(self):
        super().setUp()
        self.other = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.other.requests = []
        self.other.app = lambda srv, path: (200, [], [{"id": 99, "name": "internal"}])
        self.other_base = "http://127.0.0.1:%d" % self.other.server_address[1]
        threading.Thread(target=self.other.serve_forever, daemon=True).start()

    def tearDown(self):
        self.other.shutdown()
        self.other.server_close()
        super().tearDown()

    def test_api_redirect_to_another_origin_is_refused(self):
        self.route({"/api/v1/courses": (302, [("Location", self.other_base + "/latest/meta-data/")], b"")})
        rc, out, err = self.canvas("courses", token="t0k")
        self.assertEqual(rc, 1)
        self.assertEqual(out, "")
        self.assertIn("redirect", err)
        self.assertEqual(self.other.requests, [])

    def test_download_redirect_to_non_http_scheme_is_refused(self):
        self.route({
            "/api/v1/files/7": (200, [], {"id": 7, "display_name": "lec.pdf", "size": 3, "url": self.base + "/files/7/download"}),
            "/files/7/download": (302, [("Location", "ftp://127.0.0.1/lec.pdf")], b""),
        })
        rc, _, err = self.canvas("download", "7", "--out", self.tmp)
        self.assertEqual(rc, 1)
        self.assertIn("redirect", err)
        self.assertEqual([n for n in os.listdir(self.tmp) if not n.startswith(".")], [])

    def test_download_may_follow_a_redirect_to_file_storage_without_the_token(self):
        self.other.app = lambda srv, path: (200, [("Content-Type", "application/pdf")], b"PDF")
        self.route({
            "/api/v1/files/7": (200, [], {"id": 7, "display_name": "lec.pdf", "size": 3, "url": self.base + "/files/7/download"}),
            "/files/7/download": (302, [("Location", self.other_base + "/store/lec.pdf")], b""),
        })
        rc, _, err = self.canvas("download", "7", "--out", self.tmp, token="t0k")
        self.assertEqual(rc, 0, err)
        with open(os.path.join(self.tmp, "lec.pdf"), "rb") as handle:
            self.assertEqual(handle.read(), b"PDF")
        self.assertNotIn("Authorization", self.other.requests[-1][1])

    def test_json_response_size_is_capped(self):
        self.route({"/api/v1/courses": (200, [], [{"id": 1, "name": "x" * 5000}])})
        original = canvas.MAX_JSON
        canvas.MAX_JSON = 1000
        try:
            rc, _, err = self.canvas("courses")
        finally:
            canvas.MAX_JSON = original
        self.assertEqual(rc, 1)
        self.assertIn("too large", err)


class LinkHeader(unittest.TestCase):
    def test_hostile_link_header_parses_quickly(self):
        started = time.monotonic()
        self.assertIsNone(canvas.next_link("<" * 65000))
        self.assertLess(time.monotonic() - started, 2.0)

    def test_normal_link_header_still_works(self):
        header = '<https://c.example/api/v1/x?page=2>; rel="next", <https://c.example/api/v1/x?page=9>; rel="last"'
        self.assertEqual(canvas.next_link(header), "https://c.example/api/v1/x?page=2")


class IcalHostile(StateCase):
    def ics(self, body):
        path = os.path.join(self.tmp, "feed.ics")
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write("BEGIN:VCALENDAR\r\n" + body + "END:VCALENDAR\r\n")
        return path

    def test_out_of_range_dates_are_skipped_not_fatal(self):
        path = self.ics(
            "BEGIN:VEVENT\r\nSUMMARY:Far future\r\nDTSTART;VALUE=DATE:99991231\r\nEND:VEVENT\r\n"
            "BEGIN:VEVENT\r\nSUMMARY:Huge\r\nDTSTART:20261201T100000Z\r\nDURATION:P999999999W\r\nEND:VEVENT\r\n"
            "BEGIN:VEVENT\r\nSUMMARY:Real exam\r\nDTSTART;VALUE=DATE:20261218\r\nEND:VEVENT\r\n"
        )
        data = self.study_json("ical", path, "--date", "2026-11-30")
        self.assertEqual([e["summary"] for e in data["events"]], ["Real exam"])
        self.assertEqual(data["skipped"], 2)

    def test_long_folded_line_is_joined_intact(self):
        pieces = ["x" * 60 for _ in range(2000)]
        folded = "DESCRIPTION:" + "\r\n ".join(pieces) + "\r\n"
        path = self.ics("BEGIN:VEVENT\r\nSUMMARY:Folded\r\nDTSTART;VALUE=DATE:20261205\r\n" + folded + "END:VEVENT\r\n")
        started = time.monotonic()
        data = self.study_json("ical", path, "--date", "2026-11-30")
        self.assertLess(time.monotonic() - started, 5.0)
        self.assertEqual(data["events"][0]["description"], ("x" * 200))


class AnkiOutPath(StateCase):
    def test_out_must_stay_inside_the_study_folder(self):
        self.add_source()
        self.add_items([recall("What is GFR?")])
        outside = os.path.join(self.tmp, "escaped.txt")
        for target in ("../escaped.txt", outside):
            rc, _, err = self.study("anki-export", "--out", target, "--only", "all")
            self.assertEqual(rc, 1, target)
            self.assertIn("inside", err)
        self.assertFalse(os.path.exists(outside))
        rc, _, err = self.study("anki-export", "--out", "decks/all.txt", "--only", "all")
        self.assertEqual(rc, 0, err)

    def test_a_path_that_repeats_the_study_folder_is_refused(self):
        # "student/decks/x.txt" under the root would land in student/student/decks.
        self.add_source()
        self.add_items([recall("What is GFR?")])
        rc, _, err = self.study("anki-export", "--out", "student/decks/all.txt", "--only", "all")
        self.assertEqual(rc, 1)
        self.assertIn("decks/all.txt", err)
        self.assertFalse(os.path.exists(self.path("student")))


class InboxNames(StateCase):
    """File names in the inbox come from course sites and uploads; none may reach a shell as written."""

    SAFE = r"^[A-Za-z0-9][A-Za-z0-9._-]*$"

    def setUp(self):
        super().setUp()
        self.inbox = os.path.join(self.tmp, "inbox")
        os.mkdir(self.inbox)

    def put(self, name, data=b"x"):
        with open(os.path.join(self.inbox, name), "wb") as f:
            f.write(data)

    def test_hostile_names_are_renamed_and_listed_with_hashes(self):
        self.put("README.md", b"readme")
        self.put(".gitkeep", b"")
        self.put("Renal 03 - Diuretics.pdf", b"lecture three")
        self.put("$(touch pwned).pdf", b"dollar")
        self.put("a;b'c\"d`e.PPTX", b"quotes")
        self.put("-rf.docx", b"dash")
        rows = self.study_json("inbox")
        names = [r["name"] for r in rows]
        self.assertEqual(len(rows), 4)
        for n in names:
            self.assertRegex(n, self.SAFE)
        self.assertEqual(sorted(os.listdir(self.inbox)), sorted(names + ["README.md", ".gitkeep"]))
        self.assertIn("Renal-03-Diuretics.pdf", names)
        self.assertIn("touch-pwned.pdf", names)
        self.assertIn("a-b-c-d-e.pptx", names)
        self.assertIn("rf.docx", names)
        by = dict((r["name"], r) for r in rows)
        self.assertEqual(by["touch-pwned.pdf"]["sha256"], hashlib.sha256(b"dollar").hexdigest())
        self.assertTrue(by["touch-pwned.pdf"]["renamed"])
        self.assertTrue(all(r["seen"] is None for r in rows))

    def test_two_names_that_clean_to_the_same_name_both_survive(self):
        self.put("week 1.pdf", b"one")
        self.put("week;1.pdf", b"two")
        self.put("week-1.pdf", b"three")
        rows = self.study_json("inbox")
        self.assertEqual(len(set(r["name"] for r in rows)), 3)
        self.assertEqual(sorted(r["sha256"] for r in rows),
                         sorted(hashlib.sha256(b).hexdigest() for b in (b"one", b"two", b"three")))

    def test_a_file_already_taken_in_is_marked_seen(self):
        self.put("Renal 01.pdf", b"gfr lecture")
        sha = hashlib.sha256(b"gfr lecture").hexdigest()
        rc, _, err = self.study("add-source", "--id", "renal-01-gfr", "--title", "GFR", "--topic", "renal",
                                "--origin", "drive:abc", "--sha256", sha, "--digest", "sources/renal-01-gfr.md")
        self.assertEqual(rc, 0, err)
        rows = self.study_json("inbox")
        self.assertEqual(rows[0]["seen"], "renal-01-gfr")

    def test_links_are_not_followed_and_a_missing_inbox_is_an_error(self):
        outside = os.path.join(self.tmp, "secret.txt")
        with open(outside, "w") as f:
            f.write("secret")
        os.symlink(outside, os.path.join(self.inbox, "link.pdf"))
        self.assertEqual(self.study_json("inbox"), [])
        rc, _, err = self.study("inbox", "--inbox", os.path.join(self.tmp, "nowhere"))
        self.assertEqual(rc, 1)
        self.assertIn("inbox", err)


if __name__ == "__main__":
    unittest.main()
