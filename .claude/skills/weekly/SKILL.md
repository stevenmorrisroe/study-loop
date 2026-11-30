---
name: weekly
description: The weekly scheduled review. Finds the student's weak spots from the week's answers, writes a report and a one-page review sheet, makes an Anki file of what he missed, adds targeted questions and plans next week. Use when a scheduled run says to do the weekly review, or when the student asks how he is doing or what to focus on.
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
2. **Targeted questions:** 5 to 10 new questions on the patterns from step 2, tagged `remediation`, following `.claude/skills/ingest/question-standard.md`, added with `add-items`. Different angles from the ones he missed, not rewordings.
3. **Anki file**, if `profile.md` says he uses Anki: `python3 scripts/study.py anki-export --only missed --out decks/<date>-missed.txt --deck "Study Loop::Missed"`.
4. **Clean-up:** retire any question he flagged during the week that was not dealt with.

## 4. Plan next week

- Exams in the next 21 days: for each, days left, share of its questions seen, share last answered right. If the share seen is under 60% with less than 10 days to go, raise `daily_new` in `config.json` so every question is seen at least 3 days before the exam, to a ceiling of 25, and say so. Put it back after the exam.
- No exam near: leave `daily_new` alone unless he has answered fewer than half of the week's questions, in which case lower it by a third (floor 5) and say so.
- Lectures on the calendar next week that have no material yet: list them, so he knows what to drop in.
- Check the schedule time: if his clocks changed and the daily run now lands an hour off the study time in `config.json`, update the schedule with your scheduling tool if you have one; otherwise say so in the report.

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

Final message, and nothing after it:

1. The report's first line and "What to fix", in full.
2. The review sheet, in full, so he can read it without opening a file.
3. If an Anki file was made: its link `https://github.com/OWNER/REPO/blob/main/student/decks/FILE` (owner and repo from `git remote get-url origin`) and the three steps: open the link and press Download; in Anki choose File, then Import; pick the file and press Import.
4. What changes next week, one line each.
5. Anything that needs him.

If you have a tool for publishing a private page (an artifact), also publish the review sheet as one and put its link above the sheet; a page is easier to reread on a phone than a chat message. Skip this without comment if you have no such tool.
