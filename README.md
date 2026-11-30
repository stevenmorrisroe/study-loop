# Study Loop

A study system for medical students that runs on your Claude subscription.

Every morning Claude reads the lectures you gave it, writes questions from them and leaves a short quiz waiting for you. You answer from your phone. It grades you, teaches what you missed and brings each question back just before you would forget it. Every Sunday it tells you where your weak spots are, writes a one-page review sheet for the worst one and makes an Anki deck of what you missed.

## What you need

- A Claude Pro plan (or higher).
- A free GitHub account. This is where your private copy and your study record live.
- Optional: Google Drive, so you can add lectures by dropping them in a folder.

## Start (about ten minutes)

1. **Make your copy.** On this page press **Use this template**, then **Create a new repository**. Name it `study-loop`, choose **Private**, press **Create repository**.
2. **Open it in Claude.** Go to [claude.ai/code](https://claude.ai/code). If it asks to connect GitHub, say yes and give it access to your new `study-loop` repository. Pick that repository.
3. **Paste this and send:**

   ```
   Read SETUP.md and set me up.
   ```

Claude asks about your year, your exams and when you want your quiz, gives you a first one on the spot if you have a lecture to hand, and sets its own schedule. From then on a new session called "Quiz" and the date appears each morning in the Claude app under **Code**, and your phone gets a notification if the app is allowed to send them.

## Day to day

- **Answer the quiz** by replying in that morning's session, in any form: `1 C, 2 thick ascending limb, 3 skip`.
- **Add lectures** by dropping slides into your Study Loop folder in Drive (or uploading them to the `inbox` folder here).
- **Change anything** by saying it in any session: "fewer questions", "move it to 7 am", "I have a renal exam on the 18th", "explain yesterday's lecture".

## Good to know

- Questions come only from the material you give it, and each one cites its slide. It is a study aid, not a clinical reference.
- Keep your copy private. Your lecture files belong to your school; they are here for your own study.
- Never put real patient details into it.
- The scheduled runs use your normal Claude usage: one short run a day and one on Sundays.
- Setup leaves a session called "Study Loop scheduler" in your list. It is what starts each morning's quiz. Leave it there.
- Pulling lectures straight from Canvas is optional and depends on your school; see [docs/canvas.md](docs/canvas.md).

## How it works

Plain files in your repository: `student/` holds your profile, the notes Claude made from each lecture, every question, and every answer you gave. `.claude/skills/` holds the procedures Claude follows. `scripts/` computes when each question is next due. Nothing runs anywhere except Claude's own cloud sessions.
