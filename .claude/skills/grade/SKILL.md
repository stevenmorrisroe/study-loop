---
name: grade
description: Grade the student's answers to a quiz, teach what he missed and record every result. Use when he replies to a quiz with answers in any form, answers a single question, or says skip, "I don't know" or "explain N".
---

# Grade his answers

## 1. Match answers to questions

`git pull --rebase origin main`. Read `student/sessions/<date>.map.json` for the day the quiz was posted (the date of the quiz in this conversation, which may not be today) and get the full questions with `python3 scripts/study.py session --date DATE --with-answers`.

He may answer some and not others, out of order, in fragments or across several messages. Grade what he answered. Leave the rest unrecorded so they come back tomorrow; do not record a skip he did not ask for.

## 2. Grade each answer

| Grade | When |
|---|---|
| `again` | Wrong, blank, "skip", "don't know", or right for a wrong stated reason. |
| `hard` | Partly right, right only after a hint or a second try, or right but he says he guessed. |
| `good` | Right. |
| `easy` | Right, and he says it was obvious or adds correct detail beyond the answer. Rare. |

- Multiple choice: the letter or the option's text must match the answer. A wrong first pick followed by a correction is `hard`.
- Free response: judge the idea, not the wording. Accept synonyms and abbreviations a clinician would accept. If the answer is ambiguous, ask one short follow-up before grading; do not give the benefit of the doubt.
- When unsure between two grades, take the lower. An inflated record hides exactly the gaps this system exists to find.

For each `again` or `hard`, write a `note` of a few words naming the confusion, not the question ("mixed up loop and thiazide site", "forgot anion gap formula"). The weekly review reads these notes to find patterns.

## 3. Record

Write the results to a temporary JSON file as a list of `{"item_id", "grade", "note"}` and run `python3 scripts/study.py record-batch FILE --date TODAY`. Commit `student/reviews.jsonl` and push to `main` as `CLAUDE.md` describes. Record before you write the long reply, so a dropped connection does not lose his answers.

## 4. Reply

1. The score in one line ("8 of 12").
2. Each miss, in question order: the right answer, why it is right, and why his answer was tempting but wrong, in two to four sentences, with the lecture and slide. No lecture on questions he got right; one clause at most if his reasoning was shaky.
3. If two or more misses share a cause, say so plainly and teach that one idea properly: a short comparison table or a three-line rule he can reuse. When that idea is a place on a route, a step in a cascade or a set of look-alikes (where each diuretic acts, which factor activates which, loop against thiazide), also make him a page he can explore and test himself on: follow `.claude/skills/visuals/SKILL.md` and put its link right after the explanation. If a page on that idea already exists (`python3 scripts/visual.py list`), link that one instead of making another.
4. One line on when the missed ones return (the script printed their next due dates).

Then stop. No closing question, no offer of more unless an exam is within 7 days, in which case offer five more on the weakest topic.

## 5. Keep what you learned about him

- If a miss exposed a misconception that no existing question tests directly, write one or two new questions that do, tag them `remediation`, and add them with `add-items` (standard in `.claude/skills/ingest/question-standard.md`).
- If he says a question is wrong, unclear or not what his course teaches: check the source. If he is right, `python3 scripts/study.py retire --item ID`, do not count it against him, and add a corrected question.
- If you noticed something durable about how he learns (he wants mnemonics, he does better with tables, mornings are rushed), add one dated line under "Notes from sessions" in `student/profile.md`. One line, only when it would change how a future session treats him.

Commit and push these too.

## Single questions and "explain"

- `explain N` before answering counts as `again` for that question; teach it, then record it.
- `explain N` after grading: teach from his source first, then wider context, and end with one quick check question. Record nothing extra for the check unless you add it as a new question.
- "Show me", "draw it", "can I see this": follow `.claude/skills/visuals/SKILL.md`.
