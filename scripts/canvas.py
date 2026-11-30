#!/usr/bin/env python3
"""Read-only Canvas LMS client for study-loop.

Base URL: --base-url or env CANVAS_BASE_URL (e.g. https://school.instructure.com).
Auth: env CANVAS_TOKEN is sent as "Authorization: Bearer"; when it is unset no auth
header is sent (in the cloud a proxy injects it).

Every request is a GET, every list follows Link rel="next" pagination with
per_page=100, and every result is printed as JSON. Everything Canvas returns is
treated as untrusted data: it is never evaluated, and file names are reduced to a
basename of safe characters before touching the disk.

Exit codes: 0 ok, 1 error, 2 Canvas refused the token (401/403) or bad usage.
Standard library only; runs on Python 3.9+.
"""

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

MAX_DOWNLOAD = 100 * 1024 * 1024
MAX_JSON = 20 * 1024 * 1024
MAX_DOWNLOAD_SECONDS = 15 * 60
MAX_PAGES = 500
MAX_RETRIES = 3
MAX_RETRY_WAIT = 60
TIMEOUT = 60
USER_AGENT = "study-loop-canvas/1"
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
SAFE_CHARS = re.compile(r"[^A-Za-z0-9._ -]")
TOKEN_MSG = "Canvas refused the token: it may have expired; student tokens last about 30 days"


class CanvasError(Exception):
    def __init__(self, message, code=1):
        super().__init__(message)
        self.code = code


# --------------------------------------------------------------------------
# HTTP


def parse_base(url):
    if not url:
        raise CanvasError("no Canvas base URL: pass --base-url or set CANVAS_BASE_URL", 2)
    p = urllib.parse.urlsplit(url.strip())
    host = (p.hostname or "").lower()
    if not host:
        raise CanvasError("Canvas base URL has no host: %r" % url, 2)
    if p.scheme == "https" or (p.scheme == "http" and host in LOCAL_HOSTS):
        return "%s://%s" % (p.scheme, p.netloc)
    raise CanvasError("Canvas base URL must start with https://", 2)


def same_origin(a, b):
    pa, pb = urllib.parse.urlsplit(a), urllib.parse.urlsplit(b)
    return (pa.scheme, (pa.netloc or "").lower()) == (pb.scheme, (pb.netloc or "").lower())


def next_link(header):
    """The rel="next" URL from a Link header, or None."""
    if not header:
        return None
    for m in re.finditer(r"<([^<>]*)>\s*((?:;\s*[^,;]+)*)", header):
        rels = re.findall(r'rel\s*=\s*"?([^";,]+)"?', m.group(2))
        if any("next" in r.split() for r in rels):
            return m.group(1)
    return None


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    """Follow at most five redirects, only to https (or local http in tests).

    With same_origin_only set, a redirect may not leave the Canvas host at all:
    API calls have no reason to, and a hostile response must not be able to
    point the client at another address.
    """

    max_redirections = 5

    def __init__(self, same_origin_only):
        self.same_origin_only = same_origin_only

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        p = urllib.parse.urlsplit(newurl)
        if not (p.scheme == "https" or (p.scheme == "http" and (p.hostname or "") in LOCAL_HOSTS)):
            raise CanvasError("refusing a redirect to a %s address" % (p.scheme or "non-https"))
        if self.same_origin_only and not same_origin(newurl, req.full_url):
            raise CanvasError("refusing a redirect away from the Canvas host")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Client(object):
    def __init__(self, base_url, token=None, sleep=time.sleep):
        self.base = parse_base(base_url)
        self.token = token or None
        self.sleep = sleep

    def _request(self, url, auth=True, same_origin_only=True):
        """Open url with retries on rate limiting. Returns an open response."""
        opener = urllib.request.build_opener(SafeRedirect(same_origin_only))
        attempt = 0
        while True:
            req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": USER_AGENT})
            if auth and self.token:
                # Unredirected: a redirect to another host (file storage) never carries the token.
                req.add_unredirected_header("Authorization", "Bearer " + self.token)
            try:
                return opener.open(req, timeout=TIMEOUT)
            except urllib.error.HTTPError as e:
                body = b""
                try:
                    body = e.read(2048)
                except Exception:
                    pass
                finally:
                    e.close()
                limited = e.code == 429 or (e.code == 403 and b"rate limit" in body.lower())
                if limited:
                    if attempt >= MAX_RETRIES:
                        raise CanvasError("Canvas kept rate-limiting the requests (HTTP %d) after %d retries; try again later" % (e.code, MAX_RETRIES))
                    self.sleep(self._retry_wait(e.headers.get("Retry-After") if e.headers else None, attempt))
                    attempt += 1
                    continue
                raise self._http_error(e.code)
            except urllib.error.URLError as e:
                raise CanvasError("cannot reach Canvas at %s: %s" % (urllib.parse.urlsplit(url).netloc, e.reason))
            except (OSError, ValueError) as e:
                raise CanvasError("cannot reach Canvas at %s: %s" % (urllib.parse.urlsplit(url).netloc, e))

    @staticmethod
    def _retry_wait(header, attempt):
        try:
            wait = float(header)
        except (TypeError, ValueError):
            wait = 2.0 ** attempt
        return max(0.0, min(wait, MAX_RETRY_WAIT))

    def _http_error(self, code):
        if code == 401:
            if not self.token:
                return CanvasError("Canvas refused the request: no CANVAS_TOKEN is set and no proxy added one", 2)
            return CanvasError(TOKEN_MSG, 2)
        if code == 403:
            return CanvasError(TOKEN_MSG + ", or this account cannot see that course page (HTTP 403)", 2)
        if code == 404:
            return CanvasError("Canvas has no such resource (HTTP 404): check the course or file id")
        return CanvasError("Canvas returned HTTP %d" % code)

    def url(self, path, params=None):
        q = urllib.parse.urlencode(params or [], doseq=True)
        return self.base + path + ("?" + q if q else "")

    def get_json(self, url):
        if not same_origin(url, self.base):
            raise CanvasError("refusing to send a request to %s: it is not the Canvas host" % urllib.parse.urlsplit(url).netloc)
        with self._request(url) as resp:
            raw = resp.read(MAX_JSON + 1)
            link = resp.headers.get("Link")
        if len(raw) > MAX_JSON:
            raise CanvasError("Canvas sent a response that is too large (over %d MB)" % (MAX_JSON // (1024 * 1024)))
        try:
            data = json.loads(raw.decode("utf-8")) if raw else None
        except ValueError:
            raise CanvasError("Canvas sent a response that is not JSON")
        return data, link

    def paginate(self, path, params=None):
        params = list(params or []) + [("per_page", "100")]
        url = self.url(path, params)
        out = []
        for _ in range(MAX_PAGES):
            data, link = self.get_json(url)
            if not isinstance(data, list):
                raise CanvasError("Canvas sent something other than a list for %s" % path)
            out.extend(data)
            nxt = next_link(link)
            if not nxt:
                return out
            if not same_origin(nxt, self.base):
                raise CanvasError("Canvas pagination link points to another host; refusing to follow it")
            url = nxt
        raise CanvasError("more than %d pages from %s; stopping" % (MAX_PAGES, path))


# --------------------------------------------------------------------------
# Helpers


def course_id(value):
    if not re.match(r"^\d{1,20}$", str(value)):
        raise CanvasError("course id must be a number, got %r" % value, 2)
    return str(value)


def parse_iso(value):
    """Parse YYYY-MM-DD or an ISO date-time (Z or offset) to an aware UTC datetime."""
    v = str(value).strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", v):
        d = dt.date.fromisoformat(v)
        return dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc)
    if v.endswith("Z") or v.endswith("z"):
        v = v[:-1] + "+00:00"
    t = dt.datetime.fromisoformat(v)
    if t.tzinfo is None:
        t = t.replace(tzinfo=dt.timezone.utc)
    return t.astimezone(dt.timezone.utc)


def since_arg(value):
    try:
        return parse_iso(value)
    except ValueError:
        raise argparse.ArgumentTypeError("--since must be YYYY-MM-DD or an ISO date-time, got %r" % value)


def after(value, since):
    if since is None:
        return True
    try:
        return parse_iso(value) >= since
    except (ValueError, TypeError):
        return False


def pick(obj, keys):
    obj = obj if isinstance(obj, dict) else {}
    return dict((k, obj.get(k)) for k in keys)


def safe_name(raw, fallback):
    """A file name from untrusted text: basename only, safe characters, no leading dots."""
    name = os.path.basename(str(raw or "").replace("\\", "/"))
    name = SAFE_CHARS.sub("_", name).strip().lstrip(".").strip()
    return name[:180] or fallback


# --------------------------------------------------------------------------
# Commands


def cmd_courses(c, args):
    rows = c.paginate("/api/v1/courses", [("enrollment_state", "active")])
    return [pick(r, ("id", "name", "course_code", "workflow_state", "start_at", "end_at")) for r in rows]


ITEM_KEYS = ("id", "title", "type", "position", "indent", "content_id", "html_url", "page_url", "external_url")


def cmd_modules(c, args):
    cid = course_id(args.course_id)
    mods = c.paginate("/api/v1/courses/%s/modules" % cid, [("include[]", "items")])
    out = []
    for m in mods:
        row = pick(m, ("id", "name", "position", "unlock_at", "state", "items_count"))
        items = m.get("items") if isinstance(m, dict) else None
        if items is None and isinstance(row["id"], int):
            items = c.paginate("/api/v1/courses/%s/modules/%d/items" % (cid, row["id"]))
        row["items"] = [pick(i, ITEM_KEYS) for i in (items or [])]
        out.append(row)
    return out


def cmd_files(c, args):
    cid = course_id(args.course_id)
    rows = c.paginate("/api/v1/courses/%s/files" % cid, [("sort", "updated_at"), ("order", "desc")])
    keys = ("id", "display_name", "updated_at", "size", "content-type", "url")
    return [pick(r, keys) for r in rows if isinstance(r, dict) and after(r.get("updated_at"), args.since)]


def cmd_download(c, args):
    if not re.match(r"^\d{1,20}$", args.file_id):
        raise CanvasError("file id must be a number, got %r" % args.file_id, 2)
    meta, _ = c.get_json(c.url("/api/v1/files/%s" % args.file_id))
    if not isinstance(meta, dict):
        raise CanvasError("Canvas sent no file details for %s" % args.file_id)
    size = meta.get("size")
    if isinstance(size, int) and size > MAX_DOWNLOAD:
        raise CanvasError("file %s is %d bytes, over the %d MB cap; not downloading" % (args.file_id, size, MAX_DOWNLOAD // (1024 * 1024)))
    src = meta.get("url")
    if not isinstance(src, str) or not src:
        raise CanvasError("Canvas gave no download URL for file %s (it may be locked)" % args.file_id)
    sp = urllib.parse.urlsplit(src)
    if not (sp.scheme == "https" or (sp.scheme == "http" and (sp.hostname or "") in LOCAL_HOSTS)):
        raise CanvasError("refusing download URL that is not https")

    out_dir = os.path.realpath(args.out)
    os.makedirs(out_dir, exist_ok=True)
    name = safe_name(meta.get("display_name") or meta.get("filename"), "file-%s" % args.file_id)
    target = os.path.join(out_dir, name)
    real_target = os.path.realpath(target)
    if os.path.dirname(real_target) != out_dir or os.path.isdir(real_target):
        raise CanvasError("refusing to write %r: it resolves outside %s" % (name, out_dir))

    h = hashlib.sha256()
    total = 0
    fd, tmp = tempfile.mkstemp(prefix=".canvas-", suffix=".part", dir=out_dir)
    try:
        with os.fdopen(fd, "wb") as f:
            deadline = time.monotonic() + MAX_DOWNLOAD_SECONDS
            with c._request(src, auth=same_origin(src, c.base), same_origin_only=False) as resp:
                while True:
                    chunk = resp.read(1024 * 1024)
                    if not chunk:
                        break
                    if time.monotonic() > deadline:
                        raise CanvasError("file %s took over %d minutes; download stopped" % (args.file_id, MAX_DOWNLOAD_SECONDS // 60))
                    total += len(chunk)
                    if total > MAX_DOWNLOAD:
                        raise CanvasError("file %s is over the %d MB cap; download stopped" % (args.file_id, MAX_DOWNLOAD // (1024 * 1024)))
                    h.update(chunk)
                    f.write(chunk)
        os.replace(tmp, real_target)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return {
        "id": meta.get("id"),
        "display_name": meta.get("display_name"),
        "content-type": meta.get("content-type"),
        "path": real_target,
        "size": total,
        "sha256": h.hexdigest(),
    }


def cmd_announcements(c, args):
    params = [("context_codes[]", "course_%s" % course_id(x)) for x in args.course_ids]
    if args.since is not None:
        now = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=1)
        params += [("start_date", args.since.strftime("%Y-%m-%dT%H:%M:%SZ")), ("end_date", now.strftime("%Y-%m-%dT%H:%M:%SZ"))]
    rows = c.paginate("/api/v1/announcements", params)
    keys = ("id", "title", "posted_at", "context_code", "html_url", "message")
    return [pick(r, keys) for r in rows if isinstance(r, dict) and after(r.get("posted_at"), args.since)]


def cmd_assignments(c, args):
    cid = course_id(args.course_id)
    rows = c.paginate("/api/v1/courses/%s/assignments" % cid, [("order_by", "due_at")])
    out = []
    for r in rows:
        row = pick(r, ("id", "name", "due_at", "html_url"))
        row["points"] = r.get("points_possible") if isinstance(r, dict) else None
        out.append(row)
    return out


def cmd_planner(c, args):
    if args.days < 1:
        raise CanvasError("--days must be at least 1", 2)
    start = dt.datetime.now(dt.timezone.utc).date()
    end = start + dt.timedelta(days=args.days)
    rows = c.paginate("/api/v1/planner/items", [("start_date", start.isoformat()), ("end_date", end.isoformat())])
    out = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        p = r.get("plannable") if isinstance(r.get("plannable"), dict) else {}
        out.append({
            "type": r.get("plannable_type"),
            "id": r.get("plannable_id"),
            "title": p.get("title") or p.get("name"),
            "date": r.get("plannable_date"),
            "due_at": p.get("due_at"),
            "course_id": r.get("course_id"),
            "context_name": r.get("context_name"),
            "html_url": r.get("html_url"),
        })
    return out


# --------------------------------------------------------------------------
# CLI


class Parser(argparse.ArgumentParser):
    def error(self, message):
        sys.stderr.write("%s: error: %s\n" % (self.prog, message))
        sys.exit(2)


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--base-url", default=argparse.SUPPRESS, help="Canvas URL (default: env CANVAS_BASE_URL)")
    p = Parser(prog="canvas.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--base-url", default=None, help="Canvas URL (default: env CANVAS_BASE_URL)")
    sub = p.add_subparsers(dest="command", metavar="COMMAND", parser_class=Parser)

    def add(name, func, help_text):
        sp = sub.add_parser(name, help=help_text, description=help_text, parents=[common])
        sp.set_defaults(func=func)
        return sp

    add("courses", cmd_courses, "courses with an active enrollment")
    sp = add("modules", cmd_modules, "a course's modules with their items")
    sp.add_argument("course_id")
    sp = add("files", cmd_files, "a course's files, newest first")
    sp.add_argument("course_id")
    sp.add_argument("--since", type=since_arg, help="only files updated on or after this (YYYY-MM-DD or ISO)")
    sp = add("download", cmd_download, "download one file into DIR (100 MB cap); prints path and sha256")
    sp.add_argument("file_id")
    sp.add_argument("--out", required=True, help="directory to write into")
    sp = add("announcements", cmd_announcements, "announcements for one or more courses")
    sp.add_argument("course_ids", nargs="+")
    sp.add_argument("--since", type=since_arg, help="only announcements posted on or after this (default: Canvas's last 14 days)")
    sp = add("assignments", cmd_assignments, "a course's assignments with due dates")
    sp.add_argument("course_id")
    sp = add("planner", cmd_planner, "planner items (to-dos, due work) from today")
    sp.add_argument("--days", type=int, default=14)
    return p


def main(argv=None, env=None, sleep=time.sleep):
    env = os.environ if env is None else env
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help(sys.stderr)
        return 2
    try:
        client = Client(args.base_url or env.get("CANVAS_BASE_URL", ""), env.get("CANVAS_TOKEN"), sleep=sleep)
        result = args.func(client, args)
    except CanvasError as e:
        sys.stderr.write("canvas.py %s: %s\n" % (args.command, e))
        return e.code
    except OSError as e:
        sys.stderr.write("canvas.py %s: %s\n" % (args.command, e.strerror or e))
        return 1
    sys.stdout.write(json.dumps(result, sort_keys=True, ensure_ascii=False, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
