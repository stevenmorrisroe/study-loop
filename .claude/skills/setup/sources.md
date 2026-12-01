# Routes to his material

Read this in setup step 3, and again whenever he says his material lives somewhere new.

The goal is that lectures arrive without him moving files. For every place he names, set up the first route below that can work, pull what is there now, and tell him plainly which routes run by themselves and which need him. Use more than one route when his material is in more than one place. The `inbox` folder always works and is always checked, so nothing here can leave him stuck.

What Claude can reach changes often. Trust what this session actually has over this page: look at your own tools before you promise anything.

## What you can reach from here

1. **Connectors.** Load your connector-listing tool if you have one (search your tools for "connectors") and see which are connected. Otherwise look for tools named after a service (Google Drive, Gmail, Google Calendar, Microsoft 365, Notion, Box). A connector he has not connected yet takes him one minute: claude.ai/customize/connectors, press **Connect**, sign in. A connector added now reaches new sessions, not this one, so after he connects, carry on with another route here and tell him the next run will use it.
2. **A browser or his computer.** If this session has tools that drive a browser or his screen (names with `chrome`, `browser` or `computer`), you can collect from a signed-in site yourself; see "The collector" below. A cloud session normally has none, and the collector prompt in `docs/collector.md` is how his own browser does the work instead.
3. **The open web.** A cloud session reaches only a short list of sites unless he allows more. A page that fails with a 403 from the proxy is blocked, not broken; "A public page" below has the fix.

## By where his material lives

| He says | Route that runs by itself | If that cannot work |
|---|---|---|
| Google Drive: his own folders, or a drive his school or class shares | Google Drive connector | Upload to the inbox |
| Canvas | Canvas access token (`docs/canvas.md`) | The collector |
| Blackboard, Brightspace (D2L), Moodle, Sakai, a school portal, anything behind a school login | The collector, on a schedule | The collector by hand; or he saves lecture files into a Drive folder |
| OneDrive, SharePoint or Teams on a school account | Usually none: the Microsoft 365 connector needs the school's administrator to approve it | The collector; or he saves files into a Drive folder |
| OneDrive on a personal Microsoft account | Microsoft 365 connector | Upload to the inbox |
| A public course page (no login) | The open web, once the site is allowed | The collector |
| Faculty email the files | Gmail connector, when his school mail is Google and the school permits it | He forwards or uploads them |
| Notion, Box | That connector | Export and upload to the inbox |
| Lecture recordings (Panopto, Echo360, Zoom, YuJa) | None directly. The collector can download the captions or transcript file | He uploads the transcript; without one, slides only |
| Files on his own computer | A folder synced by Google Drive for desktop, then the Drive connector | Upload to the inbox |
| Paper, or photos of slides | Photos uploaded to the inbox or Drive | |

Canvas, Blackboard, Brightspace and Moodle have no connector in Claude's directory. Do not go looking for one or tell him one exists.

## Google Drive

1. Ask once: "May I look through your Drive for lecture files?" Then search rather than making him point: file types PDF, PowerPoint, Google Slides and Word; names holding the block, course or system he is in, "lecture", "slides", "handout", "syllabus", "objectives"; and shared drives. Look at recent files too.
2. Group what you find by folder and show him the folders with counts, not a file list: "Renal block (14 lectures), Pharm shared drive (31), Syllabus 2026". Ask which to follow; "all of them" is a fine answer.
3. Store each followed folder as a route: `{"kind": "drive", "name": "Renal block", "folder_id": "..."}`. Follow subfolders.
4. If he keeps nothing in Drive yet, offer the automatic version of dragging: he makes a folder named **Study Loop** in Drive and saves lecture downloads into it (with Google Drive for desktop the folder is on his computer, so "save as" is all it takes). Store that folder.

If a school Google account refuses to connect, the school has blocked outside apps. Say so, and use his personal Google account for a Study Loop folder.

## Canvas

Try the token first, because it is the only Canvas route that runs with nobody at a computer. Follow `docs/canvas.md` with him; it is five minutes of clicking. Three honest warnings before he starts: his school may have removed the button, the token lasts about a month, and it carries his full Canvas access (Study Loop only reads).

When it works, pull broadly and show him what you found: courses, then for the ones he follows the modules, files, announcements and assignment dates. Store `{"kind": "canvas", "name": "Canvas", "base_url": "https://...", "course_ids": [123, 456]}`.

If there is no token button, go to the collector, and still set up the calendar feed (setup step 3) so exam dates arrive.

## A public page

For a course site that needs no login:

1. Try to read it (your web fetch tool, then `curl -sSL`). If it works, go to step 3.
2. If the proxy refuses, the site has to be allowed once. Tell him: at claude.ai/code on a computer, on the new-session screen, press the first control under the message box; under **Cloud** hover over the environment the schedules use (usually **Default**) and press the settings icon; under **Network access** choose **Limited** if it is not already chosen and add the site's address on its own line (for example `medschool.example.edu`); save. New sessions can read it; this one cannot, so use another route today.
3. Store `{"kind": "web", "name": "Course site", "url": "https://..."}`. Only that page, the pages it links to on exactly that host, and files on that host are ever read. Do not use this route for his Canvas address or any site he signs in to.

## Mail

Only if he says faculty send files by email, and only after he agrees to it in those words: "May I search your mail for lecture files sent by your lecturers?" A school's address domain also sends him things that are nobody's business (the registrar, health services, financial aid, classmates), so never search the whole domain. Ask who sends the lectures (the lecturers' addresses, or the course mailing list) and build the search from those senders and from document types: `from:(dr.a@school.edu OR renal-course@school.edu) filename:(pdf OR pptx OR docx)`. Show him the five newest results by sender and file name, and store the search only when he says it is right: `{"kind": "mail", "name": "Lecturer email", "query": "..."}`. Never copy the text of a message into this repository; only the attached course files are taken in.

## Other connectors

Notion, Box, personal OneDrive: find the place the lectures live with that connector's search, show him, store `{"kind": "connector", "name": "...", "connector": "Notion", "where": "the page, database or folder, by name and id"}`.

## The collector

For anything behind a school login with no connector, his own signed-in browser does the fetching. It is a prompt he pastes into Claude in Chrome (the Claude extension's side panel) on his computer, or into the Claude desktop app if he uses that. It looks through his course site, downloads what is new and uploads it to this repository's inbox, where the next run finds it. He stays signed in himself; Claude never types a password.

1. Read `docs/collector.md`. Fill in its prompt with his site's address, his course names and this repository's address (`git remote get-url origin`), and give it to him in one copy block with the three lines on how to run it.
2. If he is at his computer now, have him run it while you wait, then take in what lands in the inbox. If he is on his phone, tell him it is the one thing to do when he is next at his computer, and carry on with whatever he can upload today.
3. Ask whether he wants it to run on a schedule (the page says how). Store `{"kind": "collector", "name": "Blackboard", "url": "https://...", "courses": ["..."], "runs": "by hand"}` or `"runs": "weekdays 5:30 am"`.

If this session itself has browser or computer tools, do the collecting yourself now, by the same rules as the prompt in `docs/collector.md`: he signs in, you only look and download, you never open graded work, and you ask before each batch of downloads.

## What counts as material

Take everything that helps him study, not only slide decks: lecture slides and handouts, syllabi and schedules, learning objectives, faculty practice questions that come with their answers, announcements about exams, and transcripts or captions of recordings. `.claude/skills/ingest/SKILL.md` says what is done with each. Never take an open quiz, an exam, graded work, grades or anything about another person.

## What to tell him at the end

Two short lists in his words, no file names: what now arrives by itself ("anything added to your Renal folder in Drive; new files in your two Canvas courses"), and what needs him and how often ("Blackboard: run the collector when you are at your computer; I will remind you when I expect new lectures").
