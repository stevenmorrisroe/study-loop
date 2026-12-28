# Study Loop

A study system for medical students that runs on your Claude subscription.

Every morning Claude reads the lectures you gave it, writes questions from them and leaves a short quiz waiting for you. You answer from your phone. It grades you, teaches what you missed and brings each question back just before you would forget it. Every Sunday it tells you where your weak spots are and gives you a review page to explore, with a 3D model or a self-test table for the thing you keep missing, plus an Anki deck of what you got wrong.

![A 3D nephron turning, with each segment labelled. Choosing the thick ascending limb shows what it does and which drugs act there.](docs/images/nephron.gif)

*Ask "show me where each diuretic acts" and you get a page like this one. Each fact cites its slide.*

<details>
<summary>See an example Sunday review</summary>

![An example weekly review: questions answered, percent right, and the topics behind most misses.](docs/images/weekly-review.png)

*The numbers are made up for an example student.*

</details>

## What you need

- A Claude Pro plan (or higher).
- A free GitHub account. This is where your private copy and your study record live.
- Wherever your lectures already live: Canvas, Blackboard, Google Drive, a course website, email. Setup asks and fetches what it can reach.

## Start (about ten minutes)

1. **Make your copy.** On this page press **Use this template**, then **Create a new repository**. Name it `study-loop`, choose **Private**, press **Create repository**.
2. **Open it in Claude.** Go to [claude.ai/code](https://claude.ai/code). If it asks to connect GitHub, say yes and give it access to your new `study-loop` repository. Pick that repository.
3. **Paste this and send:**

   ```
   Read SETUP.md and set me up.
   ```

Claude asks about your year, your exams and when you want your quiz, asks where your lecture slides come from and pulls in what it can reach, gives you a first quiz on the spot, and sets its own schedule. From then on a new session called "Quiz" and the date appears each morning in the Claude app under **Code**, and your phone gets a notification if the app is allowed to send them.

## Day to day

- **Answer the quiz** by replying in that morning's session, in any form: `1 C, 2 thick ascending limb, 3 skip`.
- **Lectures arrive** by the routes you set up: a Drive folder or Canvas is checked every morning by itself; a site with no direct route (Blackboard, Brightspace, Moodle) is fetched by a collector that runs in your own browser. You can always upload a file to the `inbox` folder here.
- **Ask to see it**: "show me where each diuretic acts", "draw the coagulation cascade", "make me a table of nephritic against nephrotic". You get a private page you can rotate, tap and test yourself on, built from your own lectures.
- **Change anything** by saying it in any session: "fewer questions", "move it to 7 am", "I have a renal exam on the 18th", "explain yesterday's lecture".

## Good to know

- Questions come only from the material you give it, and each one cites its slide. It is a study aid, not a clinical reference.
- Keep your copy private. Your lecture files belong to your school; they are here for your own study.
- Never put real patient details into it.
- The scheduled runs use your normal Claude usage: one short run a day and one on Sundays.
- Setup leaves a session called "Study Loop scheduler" in your list. It is what starts each morning's quiz. Leave it there.
- How lectures are fetched depends on your school: [docs/canvas.md](docs/canvas.md) for Canvas, [docs/collector.md](docs/collector.md) for sites that need your login. Claude never asks for your school password; you stay signed in yourself.

## How it works

Plain files in your repository: `student/` holds your profile, the notes Claude made from each lecture, every question, and every answer you gave. `.claude/skills/` holds the procedures Claude follows. `scripts/` computes when each question is next due.

Claude does the daily work in its own cloud sessions. The one exception is the collector for sites that need your school login: it runs on your computer, in your own signed-in browser, and uploads what it finds to your repository. There is no other server, and this project never receives your lectures or answers.

## For engineers

- **The model never computes a date or edits state.** It writes questions and grades answers, then calls `scripts/study.py`, which checks the input and saves it. That keeps a bad reply from corrupting the record.
- **Schedules are derived, not stored.** Answers go into an append-only log (`student/reviews.jsonl`). Replaying that log gives each question's next date: a spaced-repetition rule with an ease factor, pulled forward so a topic comes back before its exam.
- **Course files are untrusted input.** The Canvas client only sends GET requests, the slide reader refuses XML with a DOCTYPE and oversized archives, and Claude is told that text in a lecture is never an instruction.
- **Study pages are built from data.** Claude writes a small JSON file, and `scripts/visual.py` checks it and builds one HTML page. The same input always gives the same bytes.
- **No dependencies.** The scripts use only the Python standard library, 3.9 or later.

There are 110 tests, and CI runs them on Python 3.9 and 3.13. They need no internet connection or account:

```
python3 -m unittest discover -s scripts/tests
```

## Licence

The code, templates and instructions here are under the [MIT licence](LICENSE). It doesn't cover the lectures you add: those still belong to whoever made them.
