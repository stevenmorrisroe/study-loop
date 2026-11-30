# Question standard

Read this before writing any question.

## What each question must be

- **Grounded.** The tested fact is in the source's notes file, with a slide or page. Put that in `cite` ("Renal 03, slide 14").
- **One idea.** One question tests one fact or one step of reasoning. Split anything that tests two.
- **Answerable without the options.** For multiple choice, a student who knows the material could answer before reading the choices. No "which of the following is true".
- **Application over recognition.** Prefer "a patient has X; what happens to Y?" to "define Y". Keep plain recall for lists, names and numbers he simply has to know.
- **Self-contained.** No "as discussed in lecture" and no reference to a figure he can't see in the quiz.

## Kinds

- `recall`: a short free-response question. `answer` is the model answer in one or two sentences.
- `cloze`: a sentence with one blank written as `____`. `answer` is the missing word or phrase.
- `mcq`: a direct question with four or five options, one best answer.
- `vignette`: a board-style case (age, presentation, key findings, then one question) with five options. Use the lead-ins boards use: most likely diagnosis, mechanism, next step, most likely finding, drug of choice and its adverse effect.

For `mcq` and `vignette`:

- `options` holds the full text of each choice, and `answer` is exactly equal to one of them.
- Distractors are things a student really confuses with the answer: the neighbouring nephron segment, the sister drug, the look-alike disease. Take them from the "Easily confused" section of the notes file.
- All options are the same kind of thing and about the same length. No "all of the above", "none of the above" or "A and C".
- The right answer's position varies.

## Explanations

`explanation` says why the answer is right in one or two sentences, then, for `mcq` and `vignette`, one clause on why each wrong option is wrong. This is what he reads after a miss, so it has to teach.

## Mix and number

- Per lecture: 8 to 12 questions, covering every learning objective at least once. Fewer for a short document. Never pad.
- Default mix: about 40% `recall` or `cloze`, 40% `vignette`, 20% `mcq`. `student/profile.md` may set a different mix (first-years before boards often want more recall; clerkship students want nearly all vignettes).
- `topic` is the lowercase block or system slug used in `student/config.json` exam topics (`renal`, `cardio`, `micro`). `tags` carry finer labels (`acid-base`, `diuretics`).

## Leave out

- Anything under "Check with faculty" in the notes file.
- Doses, cutoffs and percentages that are not in the source.
- Trivia: the lecturer's anecdotes, slide numbers, history.
- Questions whose answer depends on an image you cannot show.

## Format for `add-items`

Write a JSON list to a temporary file and run `python3 scripts/study.py add-items FILE`:

```json
[
  {
    "source_id": "renal-03-loop-diuretics",
    "topic": "renal",
    "tags": ["diuretics"],
    "kind": "vignette",
    "prompt": "A 68-year-old man with heart failure is started on a drug for leg swelling. A week later he has muscle cramps and his potassium is low. The drug acts on a transporter that moves sodium, potassium and two chloride ions together. Where in the nephron does it act?",
    "options": ["Proximal convoluted tubule", "Thin descending limb", "Thick ascending limb", "Distal convoluted tubule", "Collecting duct"],
    "answer": "Thick ascending limb",
    "explanation": "Loop diuretics block the Na-K-2Cl transporter in the thick ascending limb. The proximal tubule is where carbonic anhydrase inhibitors act; the thin descending limb has no such transporter; the distal tubule's Na-Cl transporter is the thiazide target; the collecting duct is where potassium-sparing drugs act.",
    "cite": "Renal 03, slide 14"
  }
]
```
