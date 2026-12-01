---
name: setup
description: First-time setup of Study Loop for a student. Interviews him, asks where his lecture material lives and fetches what it can reach, writes his profile, gives him a first quiz and creates the daily and weekly schedules. Use when the student says "set me up", pastes the setup line from the README, or when student/profile.md does not exist.
---

# Set him up

He is a medical student, not a programmer, and he is here now. Aim for fifteen minutes. Ask one thing at a time, offer choices where you can, and never show him a command or a file path. If he already answered something, don't ask it again.

## 1. Check the ground

Do these silently and only speak if one fails:

1. `git remote get-url origin`. If it is `stevenmorrisroe/study-loop`, he opened the public template instead of his own copy, and nothing can be saved there. Tell him: open github.com/stevenmorrisroe/study-loop, press **Use this template**, then **Create a new repository**, choose **Private**, press **Create repository**, and start a new session on that repository. Stop here.
2. Check that his copy is private, because his school's lecture files are about to go into it. Use your GitHub tools to read the repository's visibility. If it is public, stop and tell him: on github.com open the repository, **Settings**, scroll to **Danger Zone**, press **Change visibility** and choose **Private**; then say "try again". If you cannot tell, ask him whether the word **Private** shows beside the repository's name on github.com, and go on only when he says yes.
3. `python3 scripts/study.py init`.
4. Commit the result and push to `main`. If the push is refused, the Claude GitHub app has no write access to this repository. Tell him: open github.com/apps/claude, press **Configure**, pick his account, and under **Repository access** add this repository; then say "try again".

## 2. Interview

Say in two sentences what this is: every morning a short quiz built from his own lectures appears as a new session here, he answers from his phone, and it keeps track of what he knows. Then ask, in this order:

1. School year and what he is in right now (block, system or rotation).
2. Exams in the next two months, with dates. Include boards (Step 1, Step 2, COMLEX, a shelf) if one is scheduled. "I'll check" is fine; the calendar step may fill these in.
3. Time zone, and what time he would like the quiz waiting for him each day. Default 6:30 am.
4. How many questions a day he will really do. Offer 8, 12 or 20; default 12.
5. Question style. Offer: mostly recall, an even mix, or mostly board-style cases. Default by year: first and second year before boards get an even mix; clerkship years get mostly cases.
6. Whether he uses Anki, so missed questions can come to him as a deck each week.
7. Whether he wants a notification on his phone when the quiz is ready. It comes from the Claude app, so he needs the app installed, signed in and allowed to send notifications. Default yes.
8. Anything about how he learns that a tutor should know. One free answer; skip is fine.

## 3. Find his material

Questions come only from his own course material, so this step decides how good everything after it is. The aim is that by the end of this session some lectures are in, and new ones keep arriving without him moving files. Read `.claude/skills/setup/sources.md` before you start; it has every route and the exact steps.

1. **Ask where it lives.** "Where do your lecture slides come from?" Offer: Canvas; Blackboard, Brightspace or Moodle; a Google Drive or OneDrive folder; the school's own website; email from faculty; somewhere else. Then one follow-up in a single message: are lectures recorded (and where), and does he already keep any of it in Drive or on his computer? Keep his answer in his own words as `sources.described`.
2. **Look at what you can reach.** Which connectors are connected, and whether this session can drive a browser or his computer (`sources.md`, "What you can reach from here"). Do this silently.
3. **Set up a route for every place he named**, the first one in `sources.md` that can work. Do the reaching yourself: search, list and show him what you found ("I found 31 lecture files in three folders") instead of asking him to gather things. If a route needs a minute of clicking from him (connecting Drive, making a Canvas token, allowing a website), give him the steps and carry on with another route meanwhile, so he is never waiting on a quiz.
4. **Pull now.** Show him what you found by course or folder with counts and ask one question: "Take all of these in?" Then follow `.claude/skills/ingest/SKILL.md`: the lectures for his nearest exam first, up to five in this session, and tell him the rest come in over the next mornings.
5. **Calendar.** If he wants exam dates picked up by themselves and has Google Calendar connected: in Canvas he opens **Calendar**, presses **Calendar Feed** at the bottom of the right-hand sidebar and copies the link (other course sites have a similar "subscribe" or "export calendar" link); in Google Calendar he presses **+** beside "Other calendars", chooses **From URL**, pastes and presses **Add calendar**. Store the calendar's name as `sources.calendar`. Google refreshes these feeds about once a day.
6. **Say what happens from here**: what now arrives by itself, and what needs him and how often.

If nothing can be reached today (he is on his phone, nothing is connected, the site needs the collector), take whatever he can upload to the inbox now: on github.com, in this repository, open the `inbox` folder, press **Add file**, then **Upload files**, drag the slides in and press **Commit changes**. Photos of slides count. Leave him with the one thing to do at his computer.

## 4. Write his files

- `student/config.json`: keep what `init` wrote and set `timezone`, `daily_new` (about 60% of his daily number), `daily_review_cap` (his daily number), `study_time` (`"06:30"`), `exams` (each with `id`, `name`, `date`, `topics`), `nudge` (`push` or `none`), and `sources`: `described`, `calendar` if set, and `routes`, the list of route entries exactly as `sources.md` gives them.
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

If step 3 brought in any lecture, ask him five questions from it right away (save the planned set before you post the questions, so nothing is left unsaved when your message ends), then grade them with `.claude/skills/grade/SKILL.md`. This shows him the whole loop in the first session. If he has no material to hand, skip this and tell him the first quiz arrives the morning after he adds some.

## 6. Create the schedules

A scheduled task made from inside a session cannot open a repository by itself: a task that starts a fresh session each time starts it empty, with no repository and no way to attach one. So the tasks wake one small session, the scheduler, and the scheduler starts each run as a new session with this repository attached. The tools are the `mcp__claude-code-remote__*` tools every cloud session has.

**Ask him first.** These are new things on his Claude account, and the permission check refuses to create them on a file's say-so; it needs his. Say: "To have your quiz arrive by itself I need to create one small helper session and two scheduled tasks on your Claude account: a daily quiz at <time> and a weekly review on Sundays. Then I will start one test run so we both see it work. Shall I?" Wait for his yes, then make the three pieces in this order. His yes has to cover the test run as well, or the check refuses that step.

**1. The scheduler session.** Call `create_session` with only these values, and keep the session id it returns:

- `title`: `Study Loop scheduler (leave this here)`
- `model`: `sonnet`
- `prompt`: `You are the Study Loop scheduler. Scheduled messages will arrive in this session, each telling you to start one run. Do exactly what each message says and nothing more. Reply now with the single word: ready.`

**2. Two scheduled tasks.** Call `create_trigger` for each, with `persistent_session_id` set to the scheduler's session id and `initiation` set to `human_request`. Pass nothing else beyond `name`, `cron_expression` and `prompt`: these tasks do not take connectors or notification settings.

| `name` | `cron_expression` | Run prompt |
|---|---|---|
| Study Loop: daily quiz | `CRON_TZ=<his time zone> <minute> <hour> * * *`, 15 minutes before `study_time` | the whole text of `routines/daily.md` |
| Study Loop: weekly review | `CRON_TZ=<his time zone> 50 16 * * 0` (Sundays, 4:50 pm) | the whole text of `routines/weekly.md` |

The `prompt` of each task is this message, with the three blanks filled in and the run prompt pasted in whole. Write it so it stands alone; the scheduler will have forgotten everything else by the time it fires.

```
Scheduled Study Loop run. Nobody is watching, so do not ask anything.
Call create_session once, with exactly these values:
- source_url: https://github.com/<owner>/<repository>
- outcome_branch: main
- model: sonnet
- title: "<Quiz or Weekly review> " and today's date in <his time zone>, like "Quiz Tue 1 Dec"
- prompt: the text between the two lines of dashes below, unchanged
Then reply "Started." and stop. If the call fails, send a push notification that says "Study Loop could not start today's run" with the reason, reply with the reason, and stop.
-----
<the run prompt>
-----
```

**3. Prove it before you tell him it works.** Call `fire_trigger` on the daily task. Within about two minutes `list_sessions` must show a new session whose title starts with "Quiz", and `get_session` on it must show this repository as its source. Then read that session's events (`list_events`) until its turn has ended (a run takes about a minute, so pause twenty seconds between looks and keep him waiting in this same reply rather than promising to report later): its last message must be a quiz, a note that today's questions are already answered, or (when he has given no material yet) a note on how to add some. Do not wait for a new commit; a run that had nothing new to save makes none. If no session appears, read the scheduler session's latest events, fix what they report and fire once more. If the permission check refuses the test run, do not look for another way to start it: tell him it was refused, ask him to say "run the test", and fire it when he does. A task that was created but never seen to produce that message is not set up.

Store the scheduler's session id, the two task ids and their cron expressions in `config.json` under `schedules`, and save.

If this session has no `create_session` or `create_trigger` tool, do not improvise. Give him this instead, with each of the two run prompts in a copy block: open claude.ai/code/routines, press **New task**, paste the prompt, choose this repository, pick the time, press **Create**. Twice. A task made on that page gets the repository directly and needs no scheduler.

## 7. Hand over

Tell him, in five short lines:

1. Where quizzes appear: the Claude app, Code tab, a new session each morning titled "Quiz" and the date. The one you just started as the proof is there now; he can answer it or leave it. The session called "Study Loop scheduler" is what starts them, so he should leave it alone and not delete it.
2. How to answer: reply in that session, in any form.
3. Where his material comes from now: what arrives by itself, and the one thing that needs him if there is one (running the collector, renewing a Canvas token next month). Anything else can always be uploaded to the inbox.
4. He can say things like "fewer questions", "move it to 7 am", "explain this lecture", "I have an exam on the 18th" in any session here and it will adjust.
5. Never put real patient details here.

Commit and push anything left.
