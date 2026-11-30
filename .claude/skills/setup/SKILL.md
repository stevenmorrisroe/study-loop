---
name: setup
description: First-time setup of Study Loop for a student. Interviews him, connects his material, writes his profile, gives him a first quiz and creates the daily and weekly schedules. Use when the student says "set me up", pastes the setup line from the README, or when student/profile.md does not exist.
---

# Set him up

He is a medical student, not a programmer, and he is here now. Aim for ten minutes. Ask one thing at a time, offer choices where you can, and never show him a command or a file path. If he already answered something, don't ask it again.

## 1. Check the ground

Do these silently and only speak if one fails:

1. `git remote get-url origin`. If it is `stevenmorrisroe/study-loop`, he opened the public template instead of his own copy, and nothing can be saved there. Tell him: open github.com/stevenmorrisroe/study-loop, press **Use this template**, then **Create a new repository**, choose **Private**, press **Create repository**, and start a new session on that repository. Stop here.
2. `python3 scripts/study.py init`.
3. Commit the result and push to `main`. If the push is refused, the Claude GitHub app has no write access to this repository. Tell him: open github.com/apps/claude, press **Configure**, pick his account, and under **Repository access** add this repository; then say "try again".

## 2. Interview

Say in two sentences what this is: every morning a short quiz built from his own lectures appears as a new session here, he answers from his phone, and it keeps track of what he knows. Then ask, in this order:

1. School year and what he is in right now (block, system or rotation).
2. Exams in the next two months, with dates. Include boards (Step 1, Step 2, COMLEX, a shelf) if one is scheduled. "I'll check" is fine; the calendar step may fill these in.
3. Time zone, and what time he would like the quiz waiting for him each day. Default 6:30 am.
4. How many questions a day he will really do. Offer 8, 12 or 20; default 12.
5. Question style. Offer: mostly recall, an even mix, or mostly board-style cases. Default by year: first and second year before boards get an even mix; clerkship years get mostly cases.
6. Whether he uses Anki, so missed questions can come to him as a deck each week.
7. How he wants to be told the quiz is ready: a calendar event with a phone alert, an email, or nothing (he opens the app himself).
8. Anything about how he learns that a tutor should know. One free answer; skip is fine.

## 3. Connect his material

Explain that questions come only from what he gives it. Offer the inputs in this order and set up each one he wants:

**Google Drive folder (recommended).** Check whether you have a Google Drive connector in this session.
- If you do: ask him to make a folder in Drive named **Study Loop** and drop this week's lecture slides into it. Find it with the connector and store its id as `sources.drive_folder_id`.
- If you don't: tell him to open claude.ai/customize/connectors, press **Connect** next to Google Drive (and Google Calendar and Gmail if he chose those nudges), then come back and start a new session saying "continue setup". Meanwhile carry on with the inbox so he gets a quiz today.

**Upload here.** He can add files without Drive: on github.com, in this repository, open the `inbox` folder, press **Add file**, then **Upload files**, drag the slides in and press **Commit changes**. Mention it once as the fallback.

**School calendar.** If he chose the calendar connector or wants exams picked up automatically: in Canvas, open **Calendar**, press **Calendar Feed** at the bottom of the right-hand sidebar and copy the link; in Google Calendar press **+** beside "Other calendars", choose **From URL**, paste and press **Add calendar**. Store the calendar's name as `sources.calendar`. Google refreshes these feeds about once a day.

**Canvas, direct (optional, later).** Only if he asks for lectures to be pulled without him moving files. It takes about five minutes of clicking, his school may have switched it off, and the token must be renewed every month. Follow `docs/canvas.md` with him. Do not start this in the first session unless he asks.

## 4. Write his files

- `student/config.json`: keep what `init` wrote and set `timezone`, `daily_new` (about 60% of his daily number), `daily_review_cap` (his daily number), `study_time` (`"06:30"`), `exams` (each with `id`, `name`, `date`, `topics`), `nudge` (`calendar`, `email` or `none`), `nudge_email` if email, and `sources`.
- `student/profile.md`:

```markdown
# Profile
- Year and stage: ...
- Studying now: ...
- Boards: ...
- Question mix: ...
- Anki: yes/no
- How he learns: ...

## Notes from sessions
```

Commit and push to `main`.

## 5. First quiz, now

If he has put material in Drive or the inbox, follow `.claude/skills/ingest/SKILL.md` on one lecture and ask him five questions from it right away, then grade them with `.claude/skills/grade/SKILL.md`. This shows him the whole loop in the first session. If he has no material to hand, skip this and tell him the first quiz arrives the morning after he adds some.

## 6. Create the schedules

Create two scheduled cloud tasks on this repository with your scheduling tool (the `schedule` skill or the `RemoteTrigger` tool). For both: this repository as the only source, the same cloud environment this session runs in, model `claude-sonnet-5-5`, and his connected connectors left on.

| Name | When (his local time) | Prompt |
|---|---|---|
| Study Loop: daily quiz | every day, 15 minutes before `study_time` | the text of `routines/daily.md` |
| Study Loop: weekly review | Sundays at 5:00 pm | the text of `routines/weekly.md` |

Schedules are stored in UTC: convert from his time zone, and tell him the local time you set. Store the two schedule ids and the UTC expressions in `config.json` under `schedules`.

If you have no scheduling tool in this session, do not improvise one. Give him this instead, with each prompt in a copy block: open claude.ai/code/routines, press **New task**, paste the prompt, choose this repository, pick the time, press **Create**. Twice.

## 7. Hand over

Tell him, in five short lines:

1. When the first quiz arrives and where to find it (the Claude app, Code tab, a new session each morning).
2. How to answer: reply in that session, in any form.
3. How to add material: drop slides into the Study Loop folder.
4. He can say things like "fewer questions", "move it to 7 am", "explain this lecture", "I have an exam on the 18th" in any session here and it will adjust.
5. Never put real patient details here.

Commit and push anything left.
