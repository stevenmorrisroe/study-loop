#!/usr/bin/env python3
"""study-loop state tool.

Every change to the student's study state goes through this script, so agents
never hand-edit state files or compute schedules themselves.

State lives under --root (default: the student/ directory beside scripts/):
  config.json      timezone, daily_new, daily_review_cap, exams
  sources.jsonl    one line per ingested lecture or document
  items.jsonl      one line per question
  reviews.jsonl    append-only answer log
  sessions/        one planned set per day (YYYY-MM-DD.json)
  decks/           Anki export files

Schedules are derived by replaying reviews.jsonl; they are never stored.
Standard library only; runs on Python 3.9+.
"""

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import re
import sys
import tempfile
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

try:
    import zoneinfo
except ImportError:  # pragma: no cover - Python < 3.9
    zoneinfo = None

GRADES = ("again", "hard", "good", "easy")
KINDS = ("recall", "mcq", "vignette", "cloze")
OPTION_KINDS = ("mcq", "vignette")
DEFAULT_CONFIG = {
    "timezone": "UTC",
    "daily_new": 10,
    "daily_review_cap": 30,
    "exams": [],
}
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_ROOT = SCRIPT_DIR.parent / "student"
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*\Z")
TOPIC_RE = re.compile(r"^[a-z0-9][a-z0-9-]*\Z")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}\Z")
SHA_RE = re.compile(r"^[0-9a-f]{64}\Z")
ITEM_FIELDS_REQUIRED = ("source_id", "topic", "kind", "prompt", "answer", "explanation")
ITEM_FIELDS_ALLOWED = set(ITEM_FIELDS_REQUIRED) | {"cite", "tags", "options"}
ICAL_MAX_BYTES = 20 * 1024 * 1024
START_EASE = 2.5
MIN_EASE = 1.3


class UserError(Exception):
    """Bad input or bad state: reported as one line on stderr, never a traceback."""

    def __init__(self, message, code=1):
        super().__init__(message)
        self.code = code


# --------------------------------------------------------------------------
# Files


def dumps_line(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False)


def _new_file_mode(path):
    try:
        return os.stat(str(path)).st_mode & 0o777
    except OSError:
        mask = os.umask(0)
        os.umask(mask)
        return 0o666 & ~mask


def atomic_write(path, text):
    """Write text to path through a temp file in the same directory and os.replace."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = _new_file_mode(path)
    fd, tmp = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, str(path))
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def read_jsonl(path):
    path = Path(path)
    if not path.exists():
        return []
    rows = []
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise UserError("cannot read %s: %s" % (path, e))
    # Split on "\n" only: splitlines() also breaks on U+2028, U+2029 and U+0085, which may sit inside a value.
    for n, line in enumerate(text.split("\n"), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            raise UserError("%s line %d is not valid JSON" % (path.name, n))
        if not isinstance(row, dict):
            raise UserError("%s line %d is not a JSON object" % (path.name, n))
        rows.append(row)
    return rows


def append_jsonl(path, records):
    """Append records to a JSONL file atomically (old content + new lines, then replace)."""
    if not records:
        return
    path = Path(path)
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    if existing and not existing.endswith("\n"):
        existing += "\n"
    atomic_write(path, existing + "".join(dumps_line(r) + "\n" for r in records))


def write_json(path, obj):
    atomic_write(path, json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=2) + "\n")


def read_json_file(path, what):
    try:
        with open(str(path), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        raise UserError("%s not found: %s" % (what, path))
    except (OSError, UnicodeDecodeError) as e:
        raise UserError("cannot read %s %s: %s" % (what, path, e))
    except ValueError as e:
        raise UserError("%s %s is not valid JSON: %s" % (what, path, e))


# --------------------------------------------------------------------------
# Dates and config


def parse_date(value, what="date"):
    if not isinstance(value, str) or not DATE_RE.match(value):
        raise UserError("%s must be YYYY-MM-DD, got %r" % (what, value))
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        raise UserError("%s is not a real date: %r" % (what, value))


def date_arg(value):
    try:
        return parse_date(value)
    except UserError as e:
        raise argparse.ArgumentTypeError(str(e))


def positive_int_arg(value):
    try:
        n = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("expected a whole number, got %r" % value)
    if n < 0:
        raise argparse.ArgumentTypeError("must be 0 or more, got %d" % n)
    return n


def get_tz(name):
    if zoneinfo is not None and isinstance(name, str) and name:
        try:
            return zoneinfo.ZoneInfo(name)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError, OSError):
            pass
    return dt.timezone.utc


class Exam(object):
    def __init__(self, raw, n):
        if not isinstance(raw, dict):
            raise UserError("config.json exams[%d] is not an object" % n)
        self.id = raw.get("id")
        if not isinstance(self.id, str) or not self.id:
            raise UserError("config.json exams[%d] needs a string id" % n)
        self.name = raw.get("name") if isinstance(raw.get("name"), str) else self.id
        self.date = parse_date(raw.get("date"), "config.json exam %r date" % self.id)
        topics = raw.get("topics")
        if not isinstance(topics, list) or not all(isinstance(t, str) for t in topics):
            raise UserError("config.json exam %r needs topics as a list of strings" % self.id)
        self.topics = set(topics)


class Config(object):
    def __init__(self, data):
        self.data = data
        self.timezone = data.get("timezone") or "UTC"
        self.tz = get_tz(self.timezone)
        for key in ("daily_new", "daily_review_cap"):
            v = data.get(key)
            if isinstance(v, bool) or not isinstance(v, int) or v < 0:
                raise UserError("config.json %s must be a whole number >= 0" % key)
        self.daily_new = data["daily_new"]
        self.daily_review_cap = data["daily_review_cap"]
        exams = data.get("exams") or []
        if not isinstance(exams, list):
            raise UserError("config.json exams must be a list")
        self.exams = sorted((Exam(e, i) for i, e in enumerate(exams)), key=lambda e: (e.date, e.id))

    def today(self):
        return dt.datetime.now(self.tz).date()


def load_config(root):
    data = dict(DEFAULT_CONFIG)
    data["exams"] = []
    p = Path(root) / "config.json"
    if p.exists():
        raw = read_json_file(p, "config")
        if not isinstance(raw, dict):
            raise UserError("config.json must be a JSON object")
        data.update(raw)
    return Config(data)


def nearest_exam(topic, after, exams):
    """The earliest exam that covers topic and falls strictly after the given date."""
    found = [e for e in exams if e.date > after and topic in e.topics]
    return min(found, key=lambda e: (e.date, e.id)) if found else None


# --------------------------------------------------------------------------
# State


def load_sources(root):
    return read_jsonl(Path(root) / "sources.jsonl")


def load_items(root):
    items = read_jsonl(Path(root) / "items.jsonl")
    for n, it in enumerate(items, 1):
        if not isinstance(it.get("id"), str) or not isinstance(it.get("topic"), str):
            raise UserError("items.jsonl entry %d has no id or topic" % n)
    return items


def load_reviews(root):
    rows = read_jsonl(Path(root) / "reviews.jsonl")
    for n, r in enumerate(rows, 1):
        if not isinstance(r.get("item_id"), str) or r.get("grade") not in GRADES:
            raise UserError("reviews.jsonl entry %d has a bad item_id or grade" % n)
        r["_date"] = parse_date(r.get("date"), "reviews.jsonl entry %d date" % n)
    return rows


def strip_private(row):
    return {k: v for k, v in row.items() if not k.startswith("_")}


def round_half_up(x):
    return int(math.floor(x + 0.5))


def replay(topic, reviews, exams):
    """Replay one item's reviews (any order; sorted here by date, stable) into its schedule."""
    ease, interval, reps, lapses = START_EASE, 0, 0, 0
    due = last = last_grade = None
    counts = dict((g, 0) for g in GRADES)
    for r in sorted(reviews, key=lambda r: r["_date"]):
        g, d = r["grade"], r["_date"]
        counts[g] += 1
        if g == "again":
            lapses += 1
            reps = 0
            interval = 1
            ease = max(MIN_EASE, round(ease - 0.2, 2))
        elif g == "hard":
            interval = 1 if interval == 0 else max(1, round_half_up(interval * 1.2))
            ease = max(MIN_EASE, round(ease - 0.15, 2))
            reps += 1
        elif g == "good":
            if reps == 0:
                interval = 1
            elif reps == 1:
                interval = 3
            else:
                interval = max(1, round_half_up(interval * ease))
            reps += 1
        else:  # easy
            if reps == 0:
                interval = 3
            elif reps == 1:
                interval = 7
            else:
                interval = max(1, round_half_up(interval * ease * 1.3))
            ease = round(ease + 0.15, 2)
            reps += 1
        due = d + dt.timedelta(days=interval)
        exam = nearest_exam(topic, d, exams)
        if exam is not None:
            due = min(due, exam.date - dt.timedelta(days=1))
        last, last_grade = d, g
    return {
        "ease": ease,
        "interval": interval,
        "reps": reps,
        "lapses": lapses,
        "due": due,
        "last_review": last,
        "last_grade": last_grade,
        "reviews": len(reviews),
        "grades": counts,
    }


def group_reviews(reviews, upto=None, since=None):
    by_item = {}
    for r in reviews:
        if upto is not None and r["_date"] > upto:
            continue
        if since is not None and r["_date"] < since:
            continue
        by_item.setdefault(r["item_id"], []).append(r)
    return by_item


def schedules(items, reviews, exams, upto):
    """Schedule state per reviewed item, from reviews dated on or before upto."""
    by_item = group_reviews(reviews, upto=upto)
    out = {}
    for it in items:
        revs = by_item.get(it["id"])
        if revs:
            out[it["id"]] = replay(it["topic"], revs, exams)
    return out


def state_json(state):
    if state is None:
        return {"status": "new"}
    s = dict(state)
    s["status"] = "review"
    for k in ("due", "last_review"):
        if s[k] is not None:
            s[k] = s[k].isoformat()
    return s


def topic_accuracy(items, reviews, start, end):
    topic_of = dict((i["id"], i["topic"]) for i in items)
    tally = {}
    for r in reviews:
        if start <= r["_date"] <= end and r["item_id"] in topic_of:
            t = tally.setdefault(topic_of[r["item_id"]], [0, 0])
            t[1] += 1
            if r["grade"] in ("good", "easy"):
                t[0] += 1
    return dict((k, v[0] / v[1]) for k, v in tally.items() if v[1])


# --------------------------------------------------------------------------
# Item normalisation and rendering


def normalize_prompt(prompt):
    text = unicodedata.normalize("NFKC", prompt).casefold()
    return " ".join(text.split())


def item_id_for(prompt):
    return "q-" + hashlib.sha256(normalize_prompt(prompt).encode("utf-8")).hexdigest()[:10]


def letter(n):
    return chr(ord("A") + n) if n < 26 else str(n + 1)


def public_item(item, with_answers):
    out = strip_private(item)
    if not with_answers:
        out.pop("answer", None)
        out.pop("explanation", None)
    return out


def render_item(item, with_answers, number=None, extra=""):
    head = "%s[%s] %s / %s%s" % (
        ("%d. " % number) if number is not None else "",
        item["id"],
        item.get("topic", "?"),
        item.get("kind", "?"),
        extra,
    )
    lines = [head]
    for pl in str(item.get("prompt", "")).splitlines() or [""]:
        lines.append("   " + pl)
    for n, opt in enumerate(item.get("options") or []):
        lines.append("   %s. %s" % (letter(n), opt))
    if with_answers:
        lines.append("   Answer: %s" % answer_display(item))
        if item.get("explanation"):
            lines.append("   Why: %s" % item["explanation"])
        if item.get("cite"):
            lines.append("   Source: %s (%s)" % (item.get("cite"), item.get("source_id", "")))
    return "\n".join(lines)


def answer_display(item):
    opts = item.get("options") or []
    ans = item.get("answer", "")
    if ans in opts:
        return "%s. %s" % (letter(opts.index(ans)), ans)
    return ans


# --------------------------------------------------------------------------
# Output


class Out(object):
    def __init__(self, as_json):
        self.as_json = as_json

    def emit(self, data, text):
        if self.as_json:
            sys.stdout.write(json.dumps(data, sort_keys=True, ensure_ascii=False, indent=2) + "\n")
        else:
            sys.stdout.write(text.rstrip("\n") + "\n")


def need_root(args):
    root = Path(args.root) if args.root else DEFAULT_ROOT
    if not root.is_dir():
        raise UserError("no study state at %s (run: study.py init --root %s)" % (root, root))
    return root


def day_of(args, cfg):
    return args.date if getattr(args, "date", None) else cfg.today()


# --------------------------------------------------------------------------
# Commands


def cmd_init(args, out):
    root = Path(args.root) if args.root else DEFAULT_ROOT
    created = []
    if not root.exists():
        created.append(str(root) + "/")
    root.mkdir(parents=True, exist_ok=True)
    for d in ("sessions", "decks", "sources"):
        p = root / d
        if not p.exists():
            p.mkdir()
            created.append(d + "/")
    for f in ("sources.jsonl", "items.jsonl", "reviews.jsonl"):
        p = root / f
        if not p.exists():
            atomic_write(p, "")
            created.append(f)
    cfg_path = root / "config.json"
    if not cfg_path.exists():
        cfg = dict(DEFAULT_CONFIG)
        cfg["exams"] = []
        write_json(cfg_path, cfg)
        created.append("config.json")
    load_config(root)  # validate what is there
    text = ("initialised %s: created %s" % (root, ", ".join(created))) if created else ("%s already initialised" % root)
    out.emit({"root": str(root), "created": created}, text)


def cmd_add_source(args, out):
    root = need_root(args)
    cfg = load_config(root)
    if not SLUG_RE.match(args.id):
        raise UserError("--id must be a lowercase slug (a-z, 0-9, '.', '_', '-'), got %r" % args.id)
    if not TOPIC_RE.match(args.topic):
        raise UserError("--topic must be a lowercase slug such as 'renal', got %r" % args.topic)
    sha = (args.sha256 or "").strip().lower()
    if sha and not SHA_RE.match(sha):
        raise UserError("--sha256 must be 64 hex characters")
    digest = args.digest
    if not digest or os.path.isabs(digest) or ".." in Path(digest).parts:
        raise UserError("--digest must be a relative path inside the root, such as sources/renal-01.md")
    for label, v in (("--title", args.title), ("--origin", args.origin)):
        if not v.strip():
            raise UserError("%s must not be empty" % label)
    sources = load_sources(root)
    if any(s.get("id") == args.id for s in sources):
        raise UserError("source %r already exists" % args.id)
    rec = {
        "id": args.id,
        "title": args.title.strip(),
        "topic": args.topic,
        "origin": args.origin.strip(),
        "sha256": sha,
        "added": day_of(args, cfg).isoformat(),
        "digest": digest,
    }
    append_jsonl(root / "sources.jsonl", [rec])
    out.emit(rec, "added source %s (%s)" % (rec["id"], rec["topic"]))


def cmd_seen_source(args, out):
    root = need_root(args)
    if args.sha256 is not None:
        key, val = "sha256", args.sha256.strip().lower()
    else:
        key, val = "origin", args.origin.strip()
    if not val:
        raise UserError("--%s must not be empty" % key)
    for s in load_sources(root):
        if s.get(key) == val:
            out.emit({"seen": True, "id": s.get("id")}, s.get("id"))
            return 0
    if out.as_json:
        out.emit({"seen": False, "id": None}, "")
    return 1


def safe_file_name(name):
    """Reduce a file name from a course site or an upload to letters, digits, dot, dash and underscore.

    Inbox names end up in commands and in git, so nothing that a shell reads specially may survive.
    """
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    stem, dot, ext = name.rpartition(".")
    if not dot or not stem:
        stem, ext = name, ""
    stem = re.sub(r"[^A-Za-z0-9_]+", "-", stem).strip("-_")[:100].strip("-_") or "file"
    ext = re.sub(r"[^A-Za-z0-9]", "", ext)[:10].lower()
    return stem + ("." + ext if ext else "")


def file_sha256(path):
    h = hashlib.sha256()
    with open(str(path), "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def cmd_inbox(args, out):
    root = need_root(args)
    inbox = Path(args.inbox) if args.inbox else root.parent / "inbox"
    if not inbox.is_dir():
        raise UserError("no inbox folder at %s" % inbox)
    sources = load_sources(root)
    by_sha = dict((s.get("sha256"), s.get("id")) for s in sources if s.get("sha256"))
    by_origin = dict((s.get("origin"), s.get("id")) for s in sources)
    rows = []
    for p in sorted(inbox.iterdir(), key=lambda q: q.name):
        if p.name.startswith(".") or p.name == "README.md" or p.is_symlink() or not p.is_file():
            continue
        safe = safe_file_name(p.name)
        renamed = safe != p.name
        if renamed:
            stem, dot, ext = safe.rpartition(".")
            if not dot:
                stem, ext = safe, ""
            target, n = inbox / safe, 2
            while target.exists() or target.is_symlink():
                target = inbox / ("%s-%d%s" % (stem, n, "." + ext if ext else ""))
                n += 1
            os.rename(str(p), str(target))
            p = target
        sha = file_sha256(p)
        rows.append({
            "name": p.name,
            "renamed": renamed,
            "sha256": sha,
            "size": p.stat().st_size,
            "seen": by_sha.get(sha) or by_origin.get("inbox:" + p.name),
        })
    text = "\n".join(
        "%s  %s  %s" % (r["name"], r["sha256"], "seen as " + r["seen"] if r["seen"] else "new") for r in rows
    )
    out.emit(rows, text or "the inbox is empty")
    return 0


def validate_item(raw, n, source_ids):
    errs = []
    if not isinstance(raw, dict):
        return ["item %d is not an object" % n]
    for k in sorted(set(raw) - ITEM_FIELDS_ALLOWED):
        errs.append("item %d: unexpected field %r" % (n, k))
    for k in ITEM_FIELDS_REQUIRED:
        v = raw.get(k)
        if not isinstance(v, str) or not v.strip():
            errs.append("item %d: %s must be a non-empty string" % (n, k))
    if not isinstance(raw.get("cite"), str):
        errs.append("item %d: cite must be a string (where in the source, e.g. 'slide 14'; may be empty)" % n)
    if errs:
        return errs
    if raw["kind"] not in KINDS:
        errs.append("item %d: kind must be one of %s" % (n, ", ".join(KINDS)))
    if not TOPIC_RE.match(raw["topic"]):
        errs.append("item %d: topic must be a lowercase slug, got %r" % (n, raw["topic"]))
    if raw["source_id"] not in source_ids:
        errs.append("item %d: source_id %r is not in sources.jsonl" % (n, raw["source_id"]))
    tags = raw.get("tags", [])
    if not isinstance(tags, list) or not all(isinstance(t, str) and t.strip() for t in tags):
        errs.append("item %d: tags must be a list of non-empty strings" % n)
    if raw["kind"] in OPTION_KINDS:
        opts = raw.get("options")
        if not isinstance(opts, list) or len(opts) < 2 or not all(isinstance(o, str) and o.strip() for o in opts):
            errs.append("item %d: %s needs options, a list of at least 2 non-empty strings" % (n, raw["kind"]))
        elif len(set(opts)) != len(opts):
            errs.append("item %d: options must be distinct" % n)
        elif raw["answer"] not in opts:
            errs.append("item %d: answer must equal one of the options exactly" % n)
    elif "options" in raw:
        errs.append("item %d: options are only allowed for mcq and vignette" % n)
    return errs


def cmd_add_items(args, out):
    root = need_root(args)
    cfg = load_config(root)
    data = read_json_file(args.file, "items file")
    if not isinstance(data, list) or not data:
        raise UserError("items file must be a non-empty JSON list of item objects")
    source_ids = set(s.get("id") for s in load_sources(root))
    errs = []
    for n, raw in enumerate(data, 1):
        errs.extend(validate_item(raw, n, source_ids))
    if errs:
        more = " (+%d more)" % (len(errs) - 5) if len(errs) > 5 else ""
        raise UserError("nothing written: " + "; ".join(errs[:5]) + more)
    existing = set(i["id"] for i in load_items(root))
    today = day_of(args, cfg).isoformat()
    added, dupes, new_rows = [], [], []
    for raw in data:
        iid = item_id_for(raw["prompt"])
        if iid in existing:
            dupes.append(iid)
            continue
        existing.add(iid)
        row = {
            "id": iid,
            "source_id": raw["source_id"],
            "topic": raw["topic"],
            "tags": [t.strip() for t in raw.get("tags", [])],
            "kind": raw["kind"],
            "prompt": raw["prompt"].strip(),
            "answer": raw["answer"] if raw["kind"] in OPTION_KINDS else raw["answer"].strip(),
            "explanation": raw["explanation"].strip(),
            "cite": raw["cite"].strip(),
            "created": today,
        }
        if raw["kind"] in OPTION_KINDS:
            row["options"] = list(raw["options"])
        new_rows.append(row)
        added.append(iid)
    append_jsonl(root / "items.jsonl", new_rows)
    lines = ["added %d item(s)" % len(added)] + ["  " + i for i in added]
    if dupes:
        lines.append("skipped %d duplicate(s): %s" % (len(dupes), ", ".join(dupes)))
    out.emit({"added": added, "duplicates": dupes}, "\n".join(lines))


def cmd_retire(args, out):
    root = need_root(args)
    path = root / "items.jsonl"
    items = read_jsonl(path)
    hit = None
    for it in items:
        if it.get("id") == args.item:
            hit = it
    if hit is None:
        raise UserError("no item %r" % args.item)
    if hit.get("retired") is True:
        out.emit({"id": args.item, "retired": True, "changed": False}, "%s was already retired" % args.item)
        return
    hit["retired"] = True
    atomic_write(path, "".join(dumps_line(i) + "\n" for i in items))
    out.emit({"id": args.item, "retired": True, "changed": True}, "retired %s" % args.item)


def session_path(root, day):
    return Path(root) / "sessions" / ("%s.json" % day.isoformat())


def load_session(path):
    s = read_json_file(path, "session file")
    if not isinstance(s, dict) or not isinstance(s.get("review"), list) or not isinstance(s.get("new"), list):
        raise UserError("session file %s is malformed" % path)
    return s


def emit_session(out, sess, items_by_id, states, with_answers, reused):
    data = {"date": sess.get("date"), "created_at": sess.get("created_at"), "reused": reused, "review": [], "new": [], "missing": []}
    lines = ["Session %s%s" % (sess.get("date"), " (already planned)" if reused else "")]
    for part, title in (("review", "Review"), ("new", "New")):
        ids = sess.get(part) or []
        lines.append("")
        lines.append("%s (%d):" % (title, len(ids)))
        for n, iid in enumerate(ids, 1):
            it = items_by_id.get(iid)
            if it is None:
                data["missing"].append(iid)
                lines.append("%d. [%s] missing from items.jsonl" % (n, iid))
                continue
            st = states.get(iid)
            pub = public_item(it, with_answers)
            pub["schedule"] = state_json(st)
            data[part].append(pub)
            extra = ("  (due %s)" % st["due"].isoformat()) if st and st.get("due") else ""
            lines.append(render_item(it, with_answers, n, extra))
    out.emit(data, "\n".join(lines))


def cmd_plan_session(args, out):
    root = need_root(args)
    cfg = load_config(root)
    day = day_of(args, cfg)
    items = load_items(root)
    by_id = dict((i["id"], i) for i in items)
    reviews = load_reviews(root)
    states = schedules(items, reviews, cfg.exams, day)
    spath = session_path(root, day)
    if spath.exists() and not args.force:
        emit_session(out, load_session(spath), by_id, states, args.with_answers, True)
        return
    review_cap = cfg.daily_review_cap if args.review is None else args.review
    new_cap = cfg.daily_new if args.new is None else args.new
    active = [i for i in items if i.get("retired") is not True]
    due = sorted(
        (states[i["id"]]["due"], i["id"])
        for i in active
        if i["id"] in states and states[i["id"]]["due"] <= day
    )
    review_ids = [iid for _, iid in due[:review_cap]]
    acc = topic_accuracy(items, reviews, day - dt.timedelta(days=13), day)

    def new_key(it):
        exam = nearest_exam(it["topic"], day, cfg.exams)
        a = (0, (exam.date - day).days) if exam else (1, 0)
        t = acc.get(it["topic"])
        b = (0, t) if t is not None else (1, 0.0)
        return (a, b, it.get("created", ""), it["id"])

    fresh = sorted((i for i in active if i["id"] not in states), key=new_key)
    new_ids = [i["id"] for i in fresh[:new_cap]]
    sess = {
        "date": day.isoformat(),
        "review": review_ids,
        "new": new_ids,
        "created_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
    }
    write_json(spath, sess)
    emit_session(out, sess, by_id, states, args.with_answers, False)


def cmd_session(args, out):
    root = need_root(args)
    cfg = load_config(root)
    day = day_of(args, cfg)
    spath = session_path(root, day)
    if not spath.exists():
        raise UserError("no session planned for %s (run plan-session)" % day.isoformat())
    items = load_items(root)
    states = schedules(items, load_reviews(root), cfg.exams, day)
    emit_session(out, load_session(spath), dict((i["id"], i) for i in items), states, args.with_answers, True)


def cmd_show(args, out):
    root = need_root(args)
    cfg = load_config(root)
    items = load_items(root)
    it = next((i for i in items if i["id"] == args.item), None)
    if it is None:
        raise UserError("no item %r" % args.item)
    day = day_of(args, cfg)
    st = schedules([it], load_reviews(root), cfg.exams, day).get(it["id"])
    pub = public_item(it, args.with_answers)
    pub["schedule"] = state_json(st)
    extra = ("  (due %s, %d review(s))" % (st["due"].isoformat(), st["reviews"])) if st else "  (new)"
    if it.get("retired"):
        extra += "  RETIRED"
    out.emit(pub, render_item(it, args.with_answers, None, extra))


def build_review(item_id, grade, note, day):
    rec = {"item_id": item_id, "date": day.isoformat(), "grade": grade}
    if note is not None:
        if not isinstance(note, str):
            raise UserError("note must be a string")
        note = " ".join(note.split())
        if note:
            rec["note"] = note
    return rec


def record_reviews(root, cfg, items_by_id, recs):
    append_jsonl(root / "reviews.jsonl", recs)
    reviews = load_reviews(root)
    by_item = group_reviews(reviews)
    results = []
    for r in recs:
        st = replay(items_by_id[r["item_id"]]["topic"], by_item[r["item_id"]], cfg.exams)
        results.append({
            "item_id": r["item_id"],
            "grade": r["grade"],
            "date": r["date"],
            "due": st["due"].isoformat(),
            "interval": st["interval"],
            "ease": st["ease"],
        })
    return results


def cmd_record(args, out):
    root = need_root(args)
    cfg = load_config(root)
    items_by_id = dict((i["id"], i) for i in load_items(root))
    if args.item not in items_by_id:
        raise UserError("no item %r" % args.item)
    rec = build_review(args.item, args.grade, args.note, day_of(args, cfg))
    res = record_reviews(root, cfg, items_by_id, [rec])[0]
    out.emit(res, "%s: %s on %s, next due %s" % (res["item_id"], res["grade"], res["date"], res["due"]))


def cmd_record_batch(args, out):
    root = need_root(args)
    cfg = load_config(root)
    items_by_id = dict((i["id"], i) for i in load_items(root))
    data = read_json_file(args.file, "grades file")
    if not isinstance(data, list) or not data:
        raise UserError("grades file must be a non-empty JSON list of {item_id, grade, note?}")
    day = day_of(args, cfg)
    errs, recs, seen = [], [], set()
    for n, e in enumerate(data, 1):
        if not isinstance(e, dict):
            errs.append("entry %d is not an object" % n)
            continue
        extra = sorted(set(e) - {"item_id", "grade", "note"})
        if extra:
            errs.append("entry %d: unexpected field(s) %s" % (n, ", ".join(extra)))
        iid, grade = e.get("item_id"), e.get("grade")
        if not isinstance(iid, str) or iid not in items_by_id:
            errs.append("entry %d: no item %r" % (n, iid))
        elif iid in seen:
            errs.append("entry %d: item %s is listed twice" % (n, iid))
        if grade not in GRADES:
            errs.append("entry %d: grade must be one of %s" % (n, ", ".join(GRADES)))
        if "note" in e and not isinstance(e["note"], str):
            errs.append("entry %d: note must be a string" % n)
        if isinstance(iid, str):
            seen.add(iid)
        if not errs:
            recs.append(build_review(iid, grade, e.get("note"), day))
    if errs:
        more = " (+%d more)" % (len(errs) - 5) if len(errs) > 5 else ""
        raise UserError("nothing recorded: " + "; ".join(errs[:5]) + more)
    results = record_reviews(root, cfg, items_by_id, recs)
    lines = ["recorded %d review(s) on %s" % (len(results), day.isoformat())]
    lines += ["  %s %-5s next due %s" % (r["item_id"], r["grade"], r["due"]) for r in results]
    out.emit({"recorded": results}, "\n".join(lines))


def cmd_due(args, out):
    root = need_root(args)
    cfg = load_config(root)
    day = day_of(args, cfg)
    items = [i for i in load_items(root) if i.get("retired") is not True]
    states = schedules(items, load_reviews(root), cfg.exams, day)
    today_ids = sorted((states[i]["due"], i) for i in states if states[i]["due"] <= day)
    upcoming = []
    for k in range(1, 8):
        d = day + dt.timedelta(days=k)
        ids = sorted(i for i in states if states[i]["due"] == d)
        upcoming.append({"date": d.isoformat(), "count": len(ids), "ids": ids})
    new_count = sum(1 for i in items if i["id"] not in states)
    data = {
        "date": day.isoformat(),
        "due_today": {"count": len(today_ids), "ids": [i for _, i in today_ids]},
        "upcoming": upcoming,
        "new": new_count,
    }
    lines = ["%s: %d due (including overdue), %d new available" % (day.isoformat(), len(today_ids), new_count)]
    if today_ids:
        lines.append("  due: " + ", ".join(i for _, i in today_ids))
    lines.append("next 7 days:")
    for u in upcoming:
        lines.append("  %s  %d" % (u["date"], u["count"]))
    out.emit(data, "\n".join(lines))


def cmd_stats(args, out):
    root = need_root(args)
    cfg = load_config(root)
    day = day_of(args, cfg)
    since = args.since
    if since is not None and since > day:
        raise UserError("--since is after --date")
    items = load_items(root)
    active = [i for i in items if i.get("retired") is not True]
    all_reviews = [r for r in load_reviews(root) if r["_date"] <= day]
    window = [r for r in all_reviews if since is None or r["_date"] >= since]
    states = schedules(active, all_reviews, cfg.exams, day)
    item_by_id = dict((i["id"], i) for i in items)

    topics = {}
    for it in active:
        t = topics.setdefault(it["topic"], {"topic": it["topic"], "items": 0, "seen": 0, "reviews": 0, "correct": 0, "lapses": 0, "due_now": 0})
        t["items"] += 1
        st = states.get(it["id"])
        if st:
            t["seen"] += 1
            if st["due"] <= day:
                t["due_now"] += 1
    missed = {}
    for r in window:
        it = item_by_id.get(r["item_id"])
        if it is None or it.get("retired") is True:
            continue
        t = topics[it["topic"]]
        t["reviews"] += 1
        if r["grade"] in ("good", "easy"):
            t["correct"] += 1
        if r["grade"] == "again":
            t["lapses"] += 1
            m = missed.setdefault(it["id"], {"item_id": it["id"], "topic": it["topic"], "prompt": it.get("prompt", ""), "again": 0, "notes": []})
            m["again"] += 1
        if r.get("note") and r["grade"] in ("again", "hard"):
            m = missed.setdefault(it["id"], {"item_id": it["id"], "topic": it["topic"], "prompt": it.get("prompt", ""), "again": 0, "notes": []})
            m["notes"].append("%s: %s" % (r["date"], r["note"]))
    topic_rows = []
    for name in sorted(topics):
        t = topics[name]
        acc = (t["correct"] / t["reviews"]) if t["reviews"] else None
        row = dict((k, v) for k, v in t.items() if k != "correct")
        row["accuracy"] = round(acc, 4) if acc is not None else None
        topic_rows.append(row)
    weakest = sorted(
        (r for r in topic_rows if r["reviews"] >= 5),
        key=lambda r: (r["accuracy"], -r["lapses"], r["topic"]),
    )[:5]
    most_missed = sorted((m for m in missed.values() if m["again"] > 0), key=lambda m: (-m["again"], m["item_id"]))[:10]

    days = set(r["_date"] for r in all_reviews)
    cursor = day if day in days else day - dt.timedelta(days=1)
    streak = 0
    while cursor in days:
        streak += 1
        cursor -= dt.timedelta(days=1)

    exams = []
    for e in cfg.exams:
        ex_items = [i for i in active if i["topic"] in e.topics]
        seen = [i for i in ex_items if i["id"] in states]
        good = [i for i in seen if states[i["id"]]["last_grade"] in ("good", "easy")]
        n = len(ex_items)
        exams.append({
            "id": e.id,
            "name": e.name,
            "date": e.date.isoformat(),
            "days_left": (e.date - day).days,
            "items": n,
            "seen_share": round(len(seen) / n, 4) if n else 0.0,
            "last_good_share": round(len(good) / n, 4) if n else 0.0,
        })
    total_reviews = sum(r["reviews"] for r in topic_rows)
    total_correct = sum(topics[t]["correct"] for t in topics)
    data = {
        "date": day.isoformat(),
        "since": since.isoformat() if since else None,
        "reviews": total_reviews,
        "accuracy": round(total_correct / total_reviews, 4) if total_reviews else None,
        "streak": streak,
        "topics": topic_rows,
        "weakest": [r["topic"] for r in weakest],
        "most_missed": most_missed,
        "exams": exams,
    }

    def pct(x):
        return "-" if x is None else "%d%%" % round_half_up(x * 100)

    lines = ["Stats as of %s%s: %d review(s), accuracy %s, streak %d day(s)" % (
        day.isoformat(), (" since %s" % since.isoformat()) if since else "", total_reviews, pct(data["accuracy"]), streak)]
    lines.append("")
    lines.append("%-16s %5s %5s %7s %6s %6s %4s" % ("topic", "items", "seen", "reviews", "acc", "lapses", "due"))
    for r in topic_rows:
        lines.append("%-16s %5d %5d %7d %6s %6d %4d" % (r["topic"][:16], r["items"], r["seen"], r["reviews"], pct(r["accuracy"]), r["lapses"], r["due_now"]))
    lines.append("")
    lines.append("weakest topics (min 5 reviews): " + (", ".join("%s %s" % (r["topic"], pct(r["accuracy"])) for r in weakest) or "none yet"))
    if most_missed:
        lines.append("most missed:")
        for m in most_missed:
            note = ("  notes: " + " | ".join(m["notes"])) if m["notes"] else ""
            lines.append("  %s again x%d  %s%s" % (m["item_id"], m["again"], m["prompt"][:60], note))
    for e in exams:
        lines.append("exam %s (%s): %d day(s) left, %d item(s), %s seen, %s last good" % (
            e["name"], e["date"], e["days_left"], e["items"], pct(e["seen_share"]), pct(e["last_good_share"])))
    out.emit(data, "\n".join(lines))


def anki_escape(text):
    s = str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    s = s.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "<br>")
    return s.replace("\t", " ")


def anki_line(item):
    front = anki_escape(item.get("prompt", ""))
    opts = item.get("options") or []
    if opts:
        front += "<br>" + "<br>".join("%s. %s" % (letter(n), anki_escape(o)) for n, o in enumerate(opts))
    back = anki_escape(answer_display(item))
    if item.get("explanation"):
        back += "<br><br>" + anki_escape(item["explanation"])
    if item.get("cite"):
        back += "<br><i>" + anki_escape(item["cite"]) + "</i>"
    tags = []
    for t in [item.get("topic", "")] + list(item.get("tags") or []):
        t = "_".join(str(t).split())
        if t and t not in tags:
            tags.append(t)
    return "\t".join([front, back, " ".join(tags)])


def cmd_anki_export(args, out):
    root = need_root(args)
    cfg = load_config(root)
    day = day_of(args, cfg)
    since = args.since if args.since is not None else day - dt.timedelta(days=7)
    items = [i for i in load_items(root) if i.get("retired") is not True]
    if args.only == "missed":
        missed_ids = set(r["item_id"] for r in load_reviews(root) if since <= r["_date"] <= day and r["grade"] in ("again", "hard"))
        chosen = [i for i in items if i["id"] in missed_ids]
    elif args.only == "new-since":
        chosen = [i for i in items if i.get("created", "") >= since.isoformat()]
    else:
        chosen = items
    deck = " ".join(args.deck.split())
    if not deck:
        raise UserError("--deck must not be empty")
    out_path = Path(args.out)
    if not out_path.is_absolute():
        # A relative path is under the study folder already; one that names the folder again
        # ("student/decks/x.txt") would land in student/student/decks.
        if len(out_path.parts) > 1 and out_path.parts[0] == root.name and not (root / root.name).exists():
            raise UserError("--out is relative to the study folder: use %s" % Path(*out_path.parts[1:]).as_posix())
        out_path = root / out_path
    # The deck is written by an agent that may be following text from a hostile
    # file, so it may only land inside the study folder (symlinks resolved).
    if root.resolve() not in out_path.resolve().parents:
        raise UserError("--out must be a file inside the study folder, for example decks/missed.txt")
    header = ["#separator:tab", "#html:true", "#notetype:Basic", "#deck:%s" % deck, "#tags column:3"]
    body = [anki_line(i) for i in chosen]
    atomic_write(out_path, "\n".join(header + body) + "\n")
    data = {"path": str(out_path), "count": len(body), "deck": deck, "only": args.only,
            "since": since.isoformat() if args.only != "all" else None}
    out.emit(data, "wrote %d card(s) to %s (deck %s)" % (len(body), out_path, deck))


# --------------------------------------------------------------------------
# iCalendar


def ical_unfold(text):
    # Collect the pieces of each logical line and join once: appending to a
    # growing string is quadratic on a feed with one very long folded line.
    lines = []
    for line in re.split(r"\r\n|\n|\r", text):
        if line[:1] in (" ", "\t") and lines:
            lines[-1].append(line[1:])
        else:
            lines.append([line])
    return ["".join(parts) for parts in lines]


def ical_split(line):
    """Split a content line into (NAME, {PARAM: value}, value), respecting quoted params."""
    in_q = False
    colon = -1
    semis = []
    for i, ch in enumerate(line):
        if ch == '"':
            in_q = not in_q
        elif not in_q and ch == ";":
            semis.append(i)
        elif not in_q and ch == ":":
            colon = i
            break
    if colon < 0:
        return None
    head, value = line[:colon], line[colon + 1:]
    cuts = [-1] + [s for s in semis if s < colon] + [colon]
    parts = [head[cuts[k] + 1:cuts[k + 1]] for k in range(len(cuts) - 1)]
    name = parts[0].strip().upper()
    params = {}
    for p in parts[1:]:
        if "=" in p:
            k, v = p.split("=", 1)
            params[k.strip().upper()] = v.strip().strip('"')
    return name, params, value


def ical_unescape(value):
    return re.sub(r"\\([\\,;nN])", lambda m: "\n" if m.group(1) in "nN" else m.group(1), value)


def ical_when(value, params, tz):
    """Return (aware datetime or date, all_day)."""
    v = value.strip()
    if params.get("VALUE", "").upper() == "DATE" or re.match(r"^\d{8}$", v):
        return dt.datetime.strptime(v[:8], "%Y%m%d").date(), True
    m = re.match(r"^(\d{8}T\d{6})(Z?)$", v)
    if not m:
        raise ValueError("bad date-time %r" % v)
    naive = dt.datetime.strptime(m.group(1), "%Y%m%dT%H%M%S")
    if m.group(2):
        return naive.replace(tzinfo=dt.timezone.utc).astimezone(tz), False
    zone = get_tz(params["TZID"]) if params.get("TZID") else tz
    if params.get("TZID") and zone is dt.timezone.utc and params["TZID"].upper() not in ("UTC", "GMT", "ETC/UTC"):
        zone = tz  # unknown TZID (e.g. a Windows zone name): read as the configured timezone
    return naive.replace(tzinfo=zone).astimezone(tz), False


def ical_duration(value):
    m = re.match(r"^([+-])?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$", value.strip())
    if not m:
        raise ValueError("bad duration %r" % value)
    sign = -1 if m.group(1) == "-" else 1
    w, d, h, mi, s = (int(g) if g else 0 for g in m.groups()[1:])
    return sign * dt.timedelta(weeks=w, days=d, hours=h, minutes=mi, seconds=s)


class HttpsOnlyRedirect(urllib.request.HTTPRedirectHandler):
    """A calendar feed may redirect, but only to another https address, five times at most."""

    max_redirections = 5

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith("https://"):
            raise ValueError("the calendar address redirects to a non-https address")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def ical_read_source(source):
    if source.lower().startswith("https://"):
        req = urllib.request.Request(source, headers={"User-Agent": "study-loop-ical/1", "Accept": "text/calendar, */*"})
        try:
            with urllib.request.build_opener(HttpsOnlyRedirect).open(req, timeout=30) as resp:
                raw = resp.read(ICAL_MAX_BYTES + 1)
        except urllib.error.HTTPError as e:
            raise UserError("calendar fetch failed: HTTP %d" % e.code)
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise UserError("calendar fetch failed: %s" % getattr(e, "reason", e))
        if len(raw) > ICAL_MAX_BYTES:
            raise UserError("calendar is larger than %d MB" % (ICAL_MAX_BYTES // (1024 * 1024)))
        return raw.decode("utf-8", errors="replace")
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*://", source):
        raise UserError("only https:// calendar URLs are supported (for webcal:// use https:// with the same address)")
    try:
        with open(source, "rb") as f:
            raw = f.read(ICAL_MAX_BYTES + 1)
    except OSError as e:
        raise UserError("cannot read calendar file %s: %s" % (source, e.strerror or e))
    if len(raw) > ICAL_MAX_BYTES:
        raise UserError("calendar file is larger than %d MB" % (ICAL_MAX_BYTES // (1024 * 1024)))
    return raw.decode("utf-8", errors="replace")


def ical_events(text, tz):
    """Parse VEVENTs. Returns (events, skipped). Sub-components such as VALARM are ignored."""
    events, skipped = [], 0
    cur = None
    depth = 0
    for line in ical_unfold(text):
        parsed = ical_split(line)
        if parsed is None:
            continue
        name, params, value = parsed
        if name == "BEGIN":
            if cur is not None:
                depth += 1
            elif value.strip().upper() == "VEVENT":
                cur = {}
            continue
        if name == "END":
            if cur is not None and depth:
                depth -= 1
            elif cur is not None and value.strip().upper() == "VEVENT":
                try:
                    events.append(ical_event(cur, tz))
                except (ValueError, KeyError, OverflowError):
                    skipped += 1
                cur = None
            continue
        if cur is not None and not depth and name not in cur:
            cur[name] = (params, value)
    return events, skipped


def ical_event(props, tz):
    sp, sv = props["DTSTART"]
    start, all_day = ical_when(sv, sp, tz)
    if "DTEND" in props:
        end, _ = ical_when(props["DTEND"][1], props["DTEND"][0], tz)
    elif "DURATION" in props:
        end = start + ical_duration(props["DURATION"][1])
    else:
        end = start + dt.timedelta(days=1) if all_day else start
    if all_day and isinstance(end, dt.datetime):
        end = end.date()
    text = lambda k: ical_unescape(props[k][1]) if k in props else ""
    return {
        "start": start,
        "end": end,
        "all_day": all_day,
        "summary": text("SUMMARY").strip(),
        "description": text("DESCRIPTION").strip()[:200],
        "location": text("LOCATION").strip(),
        "url": props["URL"][1].strip() if "URL" in props else "",
        "recurring": "RRULE" in props,
    }


def cmd_ical(args, out):
    root = Path(args.root) if args.root else DEFAULT_ROOT
    cfg = load_config(root) if root.is_dir() else Config(dict(DEFAULT_CONFIG))
    day = day_of(args, cfg)
    if args.days < 1:
        raise UserError("--days must be at least 1")
    events, skipped = ical_events(ical_read_source(args.source), cfg.tz)
    stop = day + dt.timedelta(days=args.days)

    def local_start(e):
        s = e["start"]
        return dt.datetime.combine(s, dt.time(0), tzinfo=cfg.tz) if e["all_day"] else s

    def start_day(e):
        return e["start"] if e["all_day"] else e["start"].date()

    chosen = sorted((e for e in events if day <= start_day(e) < stop), key=lambda e: (local_start(e), e["summary"]))
    rows = []
    for e in chosen:
        r = dict(e)
        r["start"] = e["start"].isoformat()
        r["end"] = e["end"].isoformat()
        rows.append(r)
    data = {"from": day.isoformat(), "to": (stop - dt.timedelta(days=1)).isoformat(), "timezone": cfg.timezone, "events": rows, "skipped": skipped}
    lines = ["%d event(s) from %s to %s (%s)" % (len(rows), data["from"], data["to"], cfg.timezone)]
    for r in rows:
        when = r["start"] if r["all_day"] else r["start"][:16].replace("T", " ") + "-" + r["end"][11:16]
        lines.append("  %s  %s%s" % (when, r["summary"], "  (repeats; only first shown)" if r["recurring"] else ""))
    if skipped:
        lines.append("skipped %d malformed event(s)" % skipped)
    out.emit(data, "\n".join(lines))


# --------------------------------------------------------------------------
# CLI


class Parser(argparse.ArgumentParser):
    def error(self, message):
        sys.stderr.write("%s: error: %s\n" % (self.prog, message))
        sys.exit(2)


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", default=argparse.SUPPRESS, help="state directory (default: student/ beside scripts/)")
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="print exact JSON")
    dated = argparse.ArgumentParser(add_help=False)
    dated.add_argument("--date", type=date_arg, help="the day to act as (YYYY-MM-DD; default: today in config timezone)")

    p = Parser(
        prog="study.py",
        description="study-loop state tool: the only way agents change study state. "
        "Schedules are derived by replaying reviews.jsonl. Every command takes --root and --json.",
    )
    p.add_argument("--root", default=None, help="state directory (default: student/ beside scripts/)")
    p.add_argument("--json", action="store_true", default=False, help="print exact JSON")
    sub = p.add_subparsers(dest="command", metavar="COMMAND", parser_class=Parser)

    def add(name, func, help_text, parents=(common,), **kw):
        sp = sub.add_parser(name, help=help_text, description=help_text, parents=list(parents), **kw)
        sp.set_defaults(func=func)
        return sp

    add("init", cmd_init, "create the state layout and a default config.json if absent (idempotent)")

    sp = add("add-source", cmd_add_source, "record an ingested lecture or document", (common, dated))
    sp.add_argument("--id", required=True, help="slug, e.g. renal-01-gfr")
    sp.add_argument("--title", required=True)
    sp.add_argument("--topic", required=True, help="lowercase slug, e.g. renal")
    sp.add_argument("--origin", required=True, help="Drive file id, Canvas file id or inbox path")
    sp.add_argument("--sha256", default="", help="sha256 of the original file")
    sp.add_argument("--digest", required=True, help="relative path of the notes file, e.g. sources/renal-01-gfr.md")

    sp = add("seen-source", cmd_seen_source, "exit 0 and print the id if a source matches, exit 1 if not")
    g = sp.add_mutually_exclusive_group(required=True)
    g.add_argument("--sha256")
    g.add_argument("--origin")

    sp = add("inbox", cmd_inbox, "list the files waiting in the inbox with their sha256 and whether each was "
             "already taken in; renames any file whose name has characters other than letters, digits, . - _")
    sp.add_argument("--inbox", default=None, help="inbox folder (default: inbox/ beside the state directory)")

    sp = add("add-items", cmd_add_items, "validate and append questions from a JSON list (all or nothing; duplicates skipped)", (common, dated))
    sp.add_argument("file", help="JSON file: list of items without id/created")

    sp = add("retire", cmd_retire, "mark an item retired (it never appears in due lists or sessions again)")
    sp.add_argument("--item", required=True)

    sp = add("plan-session", cmd_plan_session, "plan the day's review and new items (re-running prints the existing plan)", (common, dated))
    sp.add_argument("--new", type=positive_int_arg, help="cap on new items (default: config daily_new)")
    sp.add_argument("--review", type=positive_int_arg, help="cap on reviews (default: config daily_review_cap)")
    sp.add_argument("--force", action="store_true", help="replace an existing plan for the day")
    sp.add_argument("--with-answers", action="store_true", help="include answer and explanation")

    sp = add("session", cmd_session, "print a planned session", (common, dated))
    sp.add_argument("--with-answers", action="store_true")

    sp = add("show", cmd_show, "print one item and its schedule", (common, dated))
    sp.add_argument("--item", required=True)
    sp.add_argument("--with-answers", action="store_true")

    sp = add("record", cmd_record, "log one answer and print the item's next due date", (common, dated))
    sp.add_argument("--item", required=True)
    sp.add_argument("--grade", required=True, choices=GRADES)
    sp.add_argument("--note", help="what he got wrong, in a phrase")

    sp = add("record-batch", cmd_record_batch, "log a whole quiz from a JSON list of {item_id, grade, note?} (all or nothing)", (common, dated))
    sp.add_argument("file")

    add("due", cmd_due, "what is due today, the next 7 days, and how many new items wait", (common, dated))

    sp = add("stats", cmd_stats, "per-topic accuracy, streak, weakest topics, most-missed items, exam readiness", (common, dated))
    sp.add_argument("--since", type=date_arg, help="only count reviews on or after this date (default: all)")

    sp = add("anki-export", cmd_anki_export, "write an Anki text-import file", (common, dated))
    sp.add_argument("--out", required=True, help="output path; relative paths are under --root, e.g. decks/renal.txt")
    sp.add_argument("--only", choices=("all", "missed", "new-since"), default="all",
                    help="missed: again/hard since --since; new-since: created on or after --since")
    sp.add_argument("--since", type=date_arg, help="default: 7 days before --date")
    sp.add_argument("--deck", default="Study Loop", help='deck name, e.g. "Study Loop::Renal"')

    sp = add("ical", cmd_ical,
             "list calendar events from an .ics URL (https only) or file. Recurrence rules (RRULE) are NOT "
             "expanded: a repeating event shows only its first occurrence, marked recurring.",
             (common, dated))
    sp.add_argument("source", help="https:// URL or path to an .ics file")
    sp.add_argument("--days", type=int, default=60, help="window length in days from --date (default 60)")
    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help(sys.stderr)
        return 2
    out = Out(args.json)
    try:
        rc = args.func(args, out)
    except UserError as e:
        sys.stderr.write("study.py %s: %s\n" % (args.command, e))
        return e.code
    return rc or 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
