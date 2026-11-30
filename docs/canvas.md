# Connecting Canvas directly (optional)

Without this, Study Loop works from the files he drops in his Drive folder and from his calendar. With it, the daily run pulls new lecture files from his Canvas courses by itself.

Three things to tell him before starting:

- **His school may have switched this off.** Canvas lets a school stop students creating access tokens, and several have. If step 1 shows no button, that is why, and the Drive folder is the way.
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

1. Set `sources.canvas_base_url` in `student/config.json` (for example `https://medschool.instructure.com`).
2. Run `python3 scripts/canvas.py courses --base-url URL`. If Canvas refuses, the secret's website or token is wrong: go through step 2 with him again.
3. Show him his course list and ask which ones to follow. Store their ids as `sources.canvas_course_ids`.
4. Commit and push.

## What it reads

Course lists, modules, files, announcements, assignment due dates and his planner. It never opens quizzes or submits anything.
