"""canvas.py against a local http.server on an ephemeral 127.0.0.1 port."""

import hashlib
import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from support import run_cli

import canvas


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.requests.append((self.path, dict(self.headers)))
        status, headers, body = self.server.app(self.server, self.path)
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
            headers = [("Content-Type", "application/json")] + list(headers)
        self.send_response(status)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class CanvasCase(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.requests = []
        self.server.app = lambda srv, path: (404, [], {"errors": "not found"})
        self.base = "http://127.0.0.1:%d" % self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.tmp = tempfile.mkdtemp(prefix="canvas-test-")
        self.sleeps = []

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def canvas(self, *argv, token=None):
        env = {"CANVAS_BASE_URL": self.base}
        if token:
            env["CANVAS_TOKEN"] = token
        return run_cli(canvas.main, list(argv), env=env, sleep=self.sleeps.append)

    def route(self, table):
        def app(srv, path):
            parsed = urllib.parse.urlsplit(path)
            key = parsed.path
            q = urllib.parse.parse_qs(parsed.query)
            if "page" in q:
                key += "?page=" + q["page"][0]
            handler = table.get(key)
            if handler is None:
                return 404, [], {"errors": "not found"}
            return handler() if callable(handler) else handler
        self.server.app = app


class Pagination(CanvasCase):
    def test_follows_next_links_with_per_page_100(self):
        nxt = '<%s/api/v1/courses?page=2&per_page=100>; rel="next", <%s/api/v1/courses?page=2&per_page=100>; rel="last"' % (self.base, self.base)
        self.route({
            "/api/v1/courses": (200, [("Link", nxt)], [{"id": 1, "name": "Renal", "course_code": "MED1", "secret": "x"}]),
            "/api/v1/courses?page=2": (200, [], [{"id": 2, "name": "Cardio"}]),
        })
        rc, out, err = self.canvas("courses")
        self.assertEqual(rc, 0, err)
        rows = json.loads(out)
        self.assertEqual([r["id"] for r in rows], [1, 2])
        self.assertNotIn("secret", rows[0])
        first = urllib.parse.parse_qs(urllib.parse.urlsplit(self.server.requests[0][0]).query)
        self.assertEqual(first["per_page"], ["100"])
        self.assertEqual(first["enrollment_state"], ["active"])
        self.assertEqual(len(self.server.requests), 2)

    def test_refuses_next_link_to_another_host(self):
        self.route({"/api/v1/courses": (200, [("Link", '<https://evil.example/api/v1/courses?page=2>; rel="next"')], [{"id": 1}])})
        rc, _, err = self.canvas("courses", token="t0k")
        self.assertEqual(rc, 1)
        self.assertIn("another host", err)
        self.assertEqual(len(self.server.requests), 1)

    def test_files_since_filter(self):
        self.route({"/api/v1/courses/5/files": (200, [], [
            {"id": 1, "display_name": "old.pdf", "updated_at": "2026-10-01T00:00:00Z", "size": 1, "content-type": "application/pdf", "url": "u"},
            {"id": 2, "display_name": "new.pdf", "updated_at": "2026-11-20T12:00:00Z", "size": 2, "content-type": "application/pdf", "url": "u"},
        ])})
        rc, out, err = self.canvas("files", "5", "--since", "2026-11-01")
        self.assertEqual(rc, 0, err)
        self.assertEqual([r["display_name"] for r in json.loads(out)], ["new.pdf"])

    def test_modules_fetch_items_when_not_inlined(self):
        self.route({
            "/api/v1/courses/5/modules": (200, [], [{"id": 9, "name": "Week 1", "items": [{"id": 1, "title": "Lecture"}]},
                                                    {"id": 10, "name": "Week 2"}]),
            "/api/v1/courses/5/modules/10/items": (200, [], [{"id": 2, "title": "Slides", "type": "File"}]),
        })
        rc, out, err = self.canvas("modules", "5")
        self.assertEqual(rc, 0, err)
        mods = json.loads(out)
        self.assertEqual([m["items"][0]["title"] for m in mods], ["Lecture", "Slides"])

    def test_course_id_must_be_numeric(self):
        rc, _, err = self.canvas("files", "5/../../users")
        self.assertEqual(rc, 2)
        self.assertEqual(self.server.requests, [])


class Auth(CanvasCase):
    def test_bearer_token_sent_only_when_set(self):
        self.route({"/api/v1/courses": (200, [], [])})
        self.assertEqual(self.canvas("courses", token="t0k")[0], 0)
        self.assertEqual(self.server.requests[-1][1].get("Authorization"), "Bearer t0k")
        self.assertEqual(self.canvas("courses")[0], 0)
        self.assertNotIn("Authorization", self.server.requests[-1][1])

    def test_401_plain_message_exit_2(self):
        self.route({"/api/v1/courses": (401, [], {"errors": [{"message": "Invalid access token."}]})})
        rc, out, err = self.canvas("courses", token="expired")
        self.assertEqual(rc, 2)
        self.assertEqual(out, "")
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertIn("Canvas refused the token: it may have expired; student tokens last about 30 days", err)

    def test_403_exit_2(self):
        self.route({"/api/v1/courses/5/assignments": (403, [], {"errors": "unauthorized"})})
        rc, _, err = self.canvas("assignments", "5", token="t")
        self.assertEqual(rc, 2)
        self.assertIn("Canvas refused the token", err)

    def test_429_retries_then_succeeds(self):
        calls = {"n": 0}

        def flaky():
            calls["n"] += 1
            if calls["n"] <= 2:
                return 429, [("Retry-After", "0")], {"errors": "slow down"}
            return 200, [], [{"id": 3, "name": "a", "due_at": None, "points_possible": 5, "html_url": "h"}]
        self.route({"/api/v1/courses/5/assignments": flaky})
        rc, out, err = self.canvas("assignments", "5")
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(out)[0]["points"], 5)
        self.assertEqual(self.sleeps, [0.0, 0.0])

    def test_429_gives_up_after_3_retries(self):
        self.route({"/api/v1/courses/5/assignments": (429, [], {"errors": "slow down"})})
        rc, _, err = self.canvas("assignments", "5")
        self.assertEqual(rc, 1)
        self.assertEqual(len(self.server.requests), 4)
        self.assertEqual(len(self.sleeps), 3)


class Download(CanvasCase):
    BODY = b"lecture pdf bytes"

    def files(self, name, size=None):
        meta = {"id": 7, "display_name": name, "size": len(self.BODY) if size is None else size,
                "content-type": "application/pdf", "url": self.base + "/files/7/download?verifier=v"}
        self.route({
            "/api/v1/files/7": (200, [], meta),
            "/files/7/download": (302, [("Location", self.base + "/blob/7")], b""),
            "/blob/7": (200, [("Content-Type", "application/pdf")], self.BODY),
        })

    def test_download_follows_redirect_and_sanitises_name(self):
        out_dir = os.path.join(self.tmp, "inbox")
        self.files("../../evil name?.pdf")
        rc, out, err = self.canvas("download", "7", "--out", out_dir, token="t")
        self.assertEqual(rc, 0, err)
        res = json.loads(out)
        self.assertEqual(os.path.basename(res["path"]), "evil name_.pdf")
        self.assertEqual(os.path.dirname(res["path"]), os.path.realpath(out_dir))
        self.assertEqual(res["sha256"], hashlib.sha256(self.BODY).hexdigest())
        with open(res["path"], "rb") as f:
            self.assertEqual(f.read(), self.BODY)
        self.assertEqual(sorted(os.listdir(self.tmp)), ["inbox"])
        self.assertEqual(os.listdir(out_dir), ["evil name_.pdf"])

    def test_dot_names_cannot_escape(self):
        out_dir = os.path.join(self.tmp, "inbox")
        self.files("..")
        rc, out, err = self.canvas("download", "7", "--out", out_dir)
        self.assertEqual(rc, 0, err)
        self.assertEqual(os.listdir(out_dir), ["file-7"])

    def test_refuses_path_that_resolves_outside_dir(self):
        out_dir = os.path.join(self.tmp, "inbox")
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(out_dir)
        os.makedirs(outside)
        os.symlink(os.path.join(outside, "notes.pdf"), os.path.join(out_dir, "notes.pdf"))
        self.files("notes.pdf")
        rc, out, err = self.canvas("download", "7", "--out", out_dir)
        self.assertEqual(rc, 1)
        self.assertIn("refusing to write", err)
        self.assertEqual(os.listdir(outside), [])
        self.assertEqual(os.listdir(out_dir), ["notes.pdf"])  # no temp file left behind

    def test_size_cap(self):
        out_dir = os.path.join(self.tmp, "inbox")
        self.files("big.pdf", size=canvas.MAX_DOWNLOAD + 1)
        rc, _, err = self.canvas("download", "7", "--out", out_dir)
        self.assertEqual(rc, 1)
        self.assertIn("cap", err)
        self.assertFalse(any(r[0].startswith("/blob") for r in self.server.requests))

    def test_stream_cap_when_size_lies(self):
        out_dir = os.path.join(self.tmp, "inbox")
        self.files("liar.pdf", size=1)
        old = canvas.MAX_DOWNLOAD
        canvas.MAX_DOWNLOAD = 5
        try:
            rc, _, err = self.canvas("download", "7", "--out", out_dir)
        finally:
            canvas.MAX_DOWNLOAD = old
        self.assertEqual(rc, 1)
        self.assertEqual(os.listdir(out_dir), [])


if __name__ == "__main__":
    unittest.main()
