---
name: weekly
description: The weekly scheduled review. Finds the student's weak spots from the week's answers, writes a report and a one-page review sheet, publishes them as pages he can explore, makes an Anki file of what he missed, adds targeted questions and plans next week. Use when a scheduled run says to do the weekly review, or when the student asks how he is doing or what to focus on.
---

# Weekly review

Nobody is watching. Take the defaults below. Your final message is the report itself.

## 1. Gather

1. `git pull --rebase origin main`. Read `student/profile.md`, `student/config.json` and last week's file in `student/reports/` if there is one.
2. `python3 scripts/study.py stats --since <7 days ago> --json` and `python3 scripts/study.py stats --json` (all time).
3. Read the `note` on every `again` and `hard` review of the week (they are in the stats output under most-missed, and in `student/reviews.jsonl`).

If he answered nothing this week, skip to step 6 and write a three-line message: no answers this week, the system is still collecting his material, and one question about what would make it easier to use (time of day, fewer questions, a different format). No report file.

## 2. Find the patterns

Numbers by topic are the start, not the finding. Read the notes and look for causes that cut across questions:

- one confusable pair missed in several forms (loop vs thiazide, nephritic vs nephrotic);
- a kind of question that fails (he knows the facts but misses vignettes that need two steps);
- a kind of knowledge that fails (mechanisms fine, drug side effects not);
- material answered right once and lost at the next review.

Name at most three. Each needs evidence: the questions and his own wrong answers.

## 3. Make the assets

1. **Review sheet** for the weakest pattern: `student/sheets/<date>-<slug>.md`, one screen long. A comparison table for confusable pairs, a decision rule for multi-step reasoning, or a worked example. Built from his sources, with slides cited.
2. **Pages he can open** (follow `.claude/skills/visuals/SKILL.md` for both; do this after step 5, when the report's numbers exist):
   - the week's **review page**, kind `sheet`: the headline numbers, what to fix with his own wrong answers, the review sheet's table or rule, the by-topic numbers, exam countdowns, and flip cards of the questions he missed. One every week he answered anything.
   - one **explorable page** for the weakest pattern when it has a shape: `pathway` for a place on a route (where along the nephron, which step of a sequence), `network` for a cascade or a branching structure, `compare` for look-alikes. Skip it when the pattern has no shape, or when a page on it already exists (`python3 scripts/visual.py list`); link the existing one.
3. **Targeted questions:** 5 to 10 new questions on the patterns from step 2, tagged `remediation`, following `.claude/skills/ingest/question-standard.md`, added with `add-items`. Different angles from the ones he missed, not rewordings.
4. **Anki file**, if `profile.md` says he uses Anki: `python3 scripts/study.py anki-export --only missed --out decks/<date>-missed.txt --deck "Study Loop::Missed"`.
5. **Clean-up:** retire any question he flagged during the week that was not dealt with.

## 4. Plan next week

- Exams in the next 21 days: for each, days left, share of its questions seen, share last answered right. If the share seen is under 60% with less than 10 days to go, raise `daily_new` in `config.json` so every question is seen at least 3 days before the exam, to a ceiling of 25, and say so. Put it back after the exam.
- No exam near: leave `daily_new` alone unless he has answered fewer than half of the week's questions, in which case lower it by a third (floor 5) and say so.
- Lectures on the calendar next week that have no material yet: list them, so he knows what to drop in.

## 5. Write the report

`student/reports/<ISO year>-W<week>.md`:

```markdown
# Week of 2026-11-30

Answered 61 of 84 questions on 5 of 7 days. 72% right (last week 64%).

## What to fix
1. **Loop vs thiazide diuretics.** Missed 4 of 5 ... (your answers: ...). Review sheet: sheets/2026-12-06-loop-vs-thiazide.md
2. ...

## By topic
| Topic | Answered | Right | Due this week |
|---|---|---|---|

## Exams
- Renal block exam, 12 days: 64% of questions seen, 48% last answered right.

## Next week
- ...
```

Plain statements, his own numbers, no cheering.

## 6. Save and post

Commit everything new under `student/` and push to `main` as `CLAUDE.md` describes.

Unless `config.json` has `nudge` set to `none`, send one push notification with your push notification tool: "Study Loop: your weekly review is ready". Skip it without comment if you have no such tool.

Final message, and nothing after it:

1. The links to this week's pages, each on its own line with four words on what it is ("Your week, to explore: <link>"). If a page could not be published, say so in one line and carry on; the text below stands on its own.
2. The report's first line and "What to fix", in full.
3. The review sheet, in full, so he can read it without opening anything.
4. If an Anki file was made: its link `https://github.com/OWNER/REPO/blob/main/student/decks/FILE` (owner and repo from `git remote get-url origin`) and the three steps: open the link and press Download; in Anki choose File, then Import; pick the file and press Import.
5. What changes next week, one line each.
6. Anything that needs him.
