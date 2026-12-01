# Connecting Canvas directly

With this, the daily run pulls new lecture files from his Canvas courses by itself, with nobody at a computer. It is the first thing to try when his lectures are on Canvas. When it cannot work, the collector (`docs/collector.md`) fetches the same files through his own browser.

Three things to tell him before starting:

- **His school may have switched this off.** Canvas lets a school stop students creating access tokens, and several have. If step 1 shows no button, that is why, and the collector is the way.
- **It expires.** Canvas limits a student's token to about 30 days. When it runs out the daily run says so in its brief, and he repeats steps 1 and 2.
- **It is his full Canvas access.** The token can do whatever he can do. Study Loop only ever reads with it, and the token is stored with Claude's cloud environment, never in this repository or in a chat. He should check his school's rules on using his account with outside tools.

## 1. Make the token (in Canvas)

1. In Canvas, press **Account** (left edge), then **Settings**.
2. Scroll to **Approved Integrations** and press **+ New Access Token**.
3. Purpose: `Study Loop`. Expiry: the latest date it allows. Press **Generate Token**.
4. Copy the token. Canvas shows it once. Do not paste it into a chat.

## 2. Store it with Claude (in claude.ai/code)

1. Open claude.ai/code on a computer. On the new-session screen, press the first control in the row under the message box. Under **Cloud**, hover over the environment the schedules use (usually **Default**) and press the settings icon on its right.
2. Press **Network secrets**, then **Add secret**.
3. **Allowed websites**: his Canvas address without `https://`, for example `medschool.instructure.com`.
4. **Custom headers**: leave the name `Authorization` and the prefix `Bearer`; paste the token as the **Value**.
5. Press **Add**.

Claude's cloud adds the token to requests for that address after they leave the session, so no session ever sees it.

## 3. Tell Study Loop (in a session)

He says "Canvas is connected" and gives his Canvas address. Then:

1. Run `python3 scripts/canvas.py courses --base-url URL` (for example `https://medschool.instructure.com`). If Canvas refuses, the secret's website or token is wrong: go through step 2 with him again. A network secret reaches new sessions only, so if he added it during this session, the check has to wait for the next one; say so and let the next morning's run confirm it.
2. Show him his course list and ask which ones to follow.
3. Add a route to `sources.routes` in `student/config.json`: `{"kind": "canvas", "name": "Canvas", "base_url": "https://medschool.instructure.com", "course_ids": [123, 456]}`.
4. Look through each followed course now (`modules`, `files`, `announcements`, `assignments`) and tell him what is there: how many lecture files, which exams and dates. Then take material in with `.claude/skills/ingest/SKILL.md`.
5. Commit and push.

## What it reads

Course lists, modules, files, announcements, assignment due dates and his planner. It never opens quizzes or submits anything.

## When the token runs out

The daily run says so in its brief. He repeats steps 1 and 2 with a new token; in step 2 he edits the existing secret instead of adding one. Nothing in the repository changes.
