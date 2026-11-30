---
name: morning
description: The daily scheduled study run. Takes in new material, checks the calendar for exams, plans today's questions and ends by posting the quiz for the student to answer in this session. Use when a scheduled run says to do the morning or daily run, or when the student asks for today's quiz.
---

# Daily run

Nobody is watching. Do not ask and wait; take the defaults below and report what you assumed. Your final message is the quiz itself, because that message is what he opens on his phone.

## 1. Start

1. `git pull --rebase origin main`.
2. Read `student/profile.md` and `student/config.json`. If the profile is missing, he has not finished setup: post one short message asking him to open this session and say "set me up", then stop.
3. `python3 scripts/study.py stats --json` and look at yesterday: was there a session, and did he answer it?

## 2. New material

Follow `.claude/skills/ingest/SKILL.md` (at most 3 documents). If nothing is new, move on.

## 3. Calendar

If `sources.calendar` is set, read the next 21 days from that calendar with the Calendar connector (or `python3 scripts/study.py ical URL` when `sources.ical_url` is set and reachable).

- An event that is plainly an exam (its title has exam, midterm, final, shelf, NBME, practical, OSCE or quiz) and is not yet in `config.json` under `exams`: add it with its date, and with `topics` set to the topic slugs you can match from its title. If you cannot tell which topics it covers, add it with an empty list and ask him in the brief.
- Do not remove or move an exam he entered himself. If the calendar disagrees with it, say so in the brief.

## 4. Plan today's set

`python3 scripts/study.py plan-session` prints today's review questions and new questions without answers. It is safe to run twice; the second run returns the same set.

Adjust only in these cases:

- **No questions exist at all.** Skip the quiz. The message is a short note on how to add material (drop slides in his Drive folder, or upload to the inbox) and nothing else.
- **He has not answered for three days or more.** Use `plan-session --force --new 3 --review 5` so the set is small, and ask in one line whether a different time of day or fewer questions would suit him. Never scold and never mention a broken streak.
- **An exam is 7 days away or closer.** The planner already weights that exam's topics. Add one line with the days left and the share of that exam's questions he has answered correctly at least once (from `stats`).
- **An exam is exactly 3 days away.** After today's set, add a mock block: 20 questions from that exam's topics, mixed, the ones he has missed most first (`stats --json` lists them), presented as one timed block ("30 minutes, no notes").

## 5. Save before you post

Commit `student/` changes (new sources, questions, the session file, config changes) and push to `main` as `CLAUDE.md` describes.

## 6. Nudge him, if he asked for one

`config.json` key `nudge`:

- `calendar`: create a 15-minute event at his study time today on his primary calendar, titled like "Study Loop: 14 questions (renal)", with this session's link in the description and a notification at start. The link is `https://claude.ai/code/` followed by `$CLAUDE_CODE_REMOTE_SESSION_ID` with its `cse_` prefix replaced by `session_`.
- `email`: send him (and only him, at `nudge_email`) a three-line email with the same title and link.
- `none` or missing: nothing.

If the connector is missing or refuses, skip the nudge and say so at the very end of the quiz message.

## 7. Post the quiz

One message, in this order, and nothing after it:

1. **Brief**, four lines at most: what today covers; yesterday's result if there was one ("Yesterday: 9 of 12; acid-base is still the weak spot"); exam countdown if one is within 21 days; anything that needs him (a document you skipped, an expired Canvas token, an exam with unknown topics).
2. **How to answer**, one line: "Reply with your answers in any form, for example `1 C, 2 thick ascending limb, 3 skip`. Say `explain 4` whenever you want one taught."
3. **The questions**, numbered 1 to N, reviews and new ones mixed so he cannot tell which is which. Multiple-choice options lettered A to E. No answers, no hints, no citations (a citation gives the answer away).

Keep a private note of which number maps to which question id by writing `student/sessions/<date>.map.json` (`{"1": "q-…", …}`) before you post, and commit it with the rest. The grading step depends on it.
