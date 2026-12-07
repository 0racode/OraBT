# PastQ CBT roadmap

Built in batches. Each batch is pushed, built by GitHub Actions and published as a GitHub Release.

## Decisions made
- **Updates:** every phone checks GitHub Releases and updates itself in-app.
- **Retention:** leaderboard scores kept 31 days (so the monthly board works). Live-session results and personal test histories deleted after 7 days.
- **AI (Gemini):** never invents questions. It explains answers for questions already in the bank, checks answers, and for admin-pasted questions it can tidy the text and add plausible wrong options when the admin pastes a question without options. The admin confirms the correct answer.
- **Admin login:** checked on the server only, never stored in the app or this repo.

## Batch A: updater and exam rework (this batch)
- Permanent signing key and versioned GitHub Releases (needs the three signing secrets, see README)
- In-app updater: asks for install permission first, downloads with the system DownloadManager, resumes after the settings screen
- UTME mode: English 60 + 3 subjects x 40, exactly 4 subjects
- Typed exam duration (hours and minutes, 2 hours maximum)
- Start buttons pinned to the bottom so lists never need scrolling first
- Test history shows mode, subjects and per-subject scores

## Batch B: accounts and leaderboards
- Optional profile: first name, last name (optional), email, password (Supabase Auth)
- Scores graded on the server so they cannot be faked
- Daily, weekly and monthly leaderboards of top scorers, updated when a record is beaten

## Batch C: explanations and answer checking (needs a Gemini API key as a Supabase secret)
- Explanation for the correct option, produced only from questions in the bank
- Independent answer check across the whole bank; disagreements are flagged for review and kept out of exams until fixed

## Batch D: live CBT sessions
- Admin login (server-side check), create a session with chosen subjects and a typed duration up to 2 hours
- Questions from the ALOC bank, or pasted by the admin with AI tidy-up
- Users join with a display name (unique within a session), wait for the admin to start
- Ends when time runs out or the admin ends it; users see corrections with explanations and their position
- Results kept 7 days

## Batch E: more question banks
- Search public repositories for additional past-question banks and merge the usable ones (check licences first)


## Batch D (live sessions) - built
- Server: tables pastq_live_sessions/items/players, admin check via pgcrypto, edge function `pastq-live`
  (join, state, submit, results, admin_*). Questions are snapshotted into the session; grading is server side.
- Sessions, players and results are deleted 7 days after a session ends (daily cron).
- Admin sign-in is checked on the server (name Oracle or the admin email); the password is not in the app or repo.
  The admin token lives in memory only and expires after 12 hours; 5 wrong tries lock the IP for 15 minutes.
- Admin can draw questions from the verified bank, or paste/type their own (AI tidies and adds options only to
  pasted questions; the admin confirms every correct answer).
- Admin can review disputed questions and set the correct key (stored as `confirmed`).
- Known gap: a corrected key is fixed in the cloud library (used for scores and live sessions); phones that
  already bundled the old key pick it up only after the next library refresh.

## Batch E (more question banks) - done
Searched GitHub for Nigerian exam question banks. Findings:
- ALIYUAAM10/NAIJAPREP (MIT): 150 original practice questions with explanations -> merged (type "practice";
  adds Agricultural Science and Further Mathematics). Credit in THIRD_PARTY.md.
- Japhethca/past-questions-api (MIT): code only, no question data.
- croniesng/Sdashapi: docs for a hosted paid API; no data in the repo.
- aliuoluyemi7-prog/ExamWiseNG: CSV questions but no licence, so not reusable without the author's permission.
- brandnova/PastQ-CBT and similar: front-ends over the same ALOC data we already have.
The new questions are marked unchecked, so the nightly AI answer check covers them too.

- aliuoluyemi7-prog/ExamWiseNG: 798 questions imported on 2026-11-14 after the author's verbal permission
  (educational use only, no commercial use). Credit and the condition are in THIRD_PARTY.md.
  TODO: get the permission confirmed in writing (WhatsApp/SMS screenshot is enough).

## Next (agreed 2026-11-15)
1. Import the MySchool JAMB 2021-2025 collection (map jamb->utme, dedupe by question text), credit + link in the app.
2. Collect MySchool WAEC and NECO after the JAMB run finishes (sequential, polite).
3. Other sites checked: WAECONLINE (landing page only), Nigerian Scholars/Ulearngo (questions only inside their apps),
   Erudites (news site). No public past-question pages found, so MySchool is the only web source for now.
4. Study mode: pick several exam bodies at once - done (multi-select chips).
5. Question images: collector keeps image URLs, app shows them with Coil and caches on the phone. MySchool-hosted images
   are loaded from their server once and cached; consider mirroring if their bandwidth is a concern.
6. Live-session notifications (last): choose between a Firebase push (instant, needs a Firebase project) and a
   background check every ~15 minutes (no Firebase, delayed).

## Strict live tests (2026-11-21)

Per-test switch "I may let people back in": a closed-out player can ask to return; the admin decides while online, otherwise the result stands. Strict tests show the rules before the questions open.

Optional "Strict mode" per test: leaving the app (or 60s without a check-in) closes the player out for good, graded as submitted, no rejoin and no admin approval, so it works with the admin offline. One phone can join once (device id). Needs the updated app.

## Scheduled live tests (2026-11-20)
- The admin can set a start time when creating a test, or later with "Set a start time" / "Change start time" on a waiting test.
  The test starts by itself at that moment and ends at start + duration (plus the late-join window in personal-timer mode),
  or earlier when every player has submitted ("End when everyone has submitted").
- Server: `scheduled_start_at` and `auto_approve_late` on `pastq_live_sessions`. The `pastq-live` function applies the start
  when anyone reads the session and through a `tick` action that the `pastq-live-tick` cron job calls every minute, so a
  test still starts with nobody online. The waiting -> running change is one conditional update, so the "Live now" notice is sent once.
- Late joiners: with "Let late joiners in automatically" (on by default for scheduled tests) they go straight in; otherwise
  they still wait for the admin's approval.
- Known gaps: a player who leaves the app during the test is still locked until the admin lets them back in, which blocks
  "end when everyone has submitted" until the time is up. Times are chosen on the admin's phone clock.
- Server code now lives in `supabase/functions/pastq-live/index.ts` and the SQL in `supabase/migrations/`.
  Deploy by pasting the file into the Supabase function (or via the Supabase CLI).

## Teachers (2026-11-29)

Other teachers can run live tests for their own students without getting the main admin's power.

- **Roles:** `pastq_accounts.role` is `student` (default) or `teacher`. Only the main admin's decision changes it
  (`pastq_decide_teacher_request`, `pastq_revoke_teacher`; service role only). Nothing sent from the app can touch it.
- **Request:** Profile > Teacher access > "Become a teacher" (school/organisation, optional phone, short reason) saves a row in
  `pastq_teacher_requests`. One open request per account; after a rejection or removal the person waits 3 days to ask again.
- **Decision:** main admin > Live tests > Teachers. Approve, or reject with an optional note the person sees. Teachers can be removed
  later; their admin sign-ins stop at once.
- **Sign-in:** an approved teacher taps "Admin / teacher sign in" > "Continue as teacher" (their own PastQ account, no shared
  password). The admin token is tied to their account (`pastq_admin_tokens.account_id`; null = main admin).
- **Ownership:** live tests carry `owner_id` (null = main admin, so every existing test stays yours). A teacher only lists, edits,
  starts, ends, deletes and reads results of their own tests; other people's tests look like "not found".
- **Main admin only:** answer-key review, the shared question bank edits, test notices to all phones, and handling teachers
  (`MAIN_ADMIN_ONLY` in `pastq-live`; `pastq-report` accepts the main admin's token only).
- **Teacher limits:** a teacher's tests never push-notify every phone (students join with the code), at most 15 open tests, and
  20 AI-tidy calls per hour (the AI quota is shared).
- **Web:** the web admin page is unchanged and stays main-admin only (web has no accounts).
- **Order to roll out:** 1) run `supabase/migrations/20261129_pastq_teachers.sql`, 2) deploy `pastq-auth`, `pastq-report` and
  `pastq-live`, 3) merge so the app builds. Older app versions keep working at every step.
- **Possible later:** a pause (suspend) switch, an approvals audit log, per-teacher question limits, a class code per teacher.

## Theory & practical past questions (2026-11-30)
Practice-only section, separate from the objective bank and never part of CBT or live tests. Students work the question on
paper, then reveal the answer in the app. Nothing is marked, scored or saved.
- Database: `pastq_theory` (migration `20261130_pastq_theory.sql`, already applied). Public read-only like `pastq_questions`;
  only the service role can write. Each row: subject, exam type, year, theory/practical, number, stem, optional parts with
  marks and answers, model answer, image links, source credit.
- Web: new "Theory & practical" tile (`web/theory.js`). Browse by subject, paper, exam type and year, open a question,
  tap Show answer. Loads from Supabase on demand and keeps a copy for offline use.
- Import: `tools/import_theory.py FILE` (CSV/JSON/JSONL). Dry run by default; `--apply` with `SUPABASE_SERVICE_KEY` writes.
  Safe to re-run (stable ids). Warns when a row has no source credit.
- Sources: MySchool pages checked on 2026-11-30 show no theory questions on the website (only objective), so theory
  content needs a source that has agreed (MySchool's app data, sponsors, or files supplied by the owner). Get written
  permission first and fill `source` on every row.
- Collector: `tools/collect_myschool_theory.py` + workflow "Collect MySchool theory questions" (MySchool lists theory under
  `/classroom/<subject>?type=theory`; question pages carry the question but no model answer).
- Answers: `pastq-theory` edge function drafts answers with Gemini (`answer_status = 'ai_draft'`, students see a warning);
  the main admin reviews them under Theory > Admin: answers (confirm, edit or discard). Questions with pictures are skipped.
- Not done yet: Android screen for theory.

## WAEC e-learning as the source of theory/practical answers and specimen lists (2026-12-03)
WAEC's own public site (waeconline.org.ng/e-learning, robots.txt: none) has, per past paper, the question, the Chief Examiner's
expected answers (the marking scheme), practical specimen lists and the figures. It has NO objective papers (the objective bank can't be
cross-checked against it). Official answers are preferred over AI drafts; the AI only fills what WAEC doesn't have.
- `tools/collect_waec.py` + workflow "Collect WAEC e-learning questions": one request every 3 s, output `waec/run-<id>.jsonl` on the
  `collected` branch. Paper 2 = theory, Paper 3 = practical (older sciences: Paper 1). Run it per batch of subjects (max_minutes up to 330;
  `skip_collected` makes later runs continue where the last stopped).
- `tools/merge_waec.py` + workflow "Merge WAEC into the library" (dry run by default, `apply=yes` writes): matches each WAEC question with
  the copy already in the library (same subject, year, kind, similar text) and adds the expected answer (replaces an empty answer or an AI
  draft; a person-confirmed answer is kept), the specimen list and the figures; questions the library lacks are inserted. Nothing is deleted.
- Database: `pastq_theory.specimens` (list shown above the question, like WAECONLINE) and `answer_image` (marking-scheme figures, shown after
  "Show answer"). Web and Android show both. WAEC figures are linked from WAEC's server (not mirrored yet).
- Practical papers whose specimens are real objects (Biology, Agricultural Science, Animal Husbandry): the student sees the list and works
  with what the school provides; no picture is needed, so those are not "missing pictures".
- Housekeeping done the same day: `build.yml` publishes an APK only for app changes; the `pastq_ai_checks` migration is in the repo.

### WAEC import status (2026-12-04)
- Collected and merged: every subject in the app's list, sessions 2008-2023 (collector now also reads the 2008-2014 table layout).
  Folder list: run the collector with `SUBJECTS=list`. Never leave the "subjects" box empty (it falls back to Biology).
- Matching: `tools/merge_waec.py` uses a symmetric word-sequence similarity, threshold 0.80 (practicals 0.90). Lower thresholds matched
  different questions that share a stem (two Literature questions on one novel, "features of a developing economy" vs "of a Development
  Bank"). Pairs below the threshold are inserted as new rows, so a few questions now exist twice (the MySchool copy without an answer
  and the WAEC copy with one). Nothing is deleted; a later clean-up could hide the unanswered twin.
- Backups before the writes: `pastq_theory_backup_20261203`, `pastq_theory_backup_20261204` (RLS on, no policies).
- Theory/practical table after the merge: 10,513 questions, 5,414 with WAEC's expected answer, 1,132 AI drafts, 3,967 still without an answer
  (the `pastq-theory` drafting job keeps filling those from the Gemini free quota).
- Not on WAEC's site: objective papers (no cross-check possible), subjects outside the app's list, and sessions before 2008.

## Answers drafted on demand (2026-12-05)
- "Show answer" on a theory/practical question with no answer calls `pastq-theory` action `answer` (open to students, no sign-in). The server returns the stored answer, or drafts one (answer_status `ai_draft`, shown with the usual warning), saves it for everybody and returns it. Questions with a picture are not drafted (the AI cannot see it).
- Limits: 12 requests per person per hour (hashed IP in `pastq_theory_asks`), and the last 150 of the 700 daily AI calls stay for the scheduled drafting and the answer checker. When a limit is hit the app says the answer isn't ready yet.
- Saving only fills a row that is still empty, so a confirmed answer is never overwritten and two students asking at once cost one call. The admin "Theory answers" screen lists these drafts like the others; WAEC's answer replaces a draft when it is merged.

## Topic-by-topic study (2026-12-06)
Practice and Theory & practical can now be worked one syllabus topic at a time.
- Database (migrations `20261206_pastq_topics.sql` and `..._rules.sql`, already applied): `topic` on `pastq_questions` and `pastq_theory`,
  the topic list per subject in `pastq_topics` (public read), `pastq_assign_topics(p_all, p_subject)` and `pastq_set_topics(items)` (service role only).
- Rules live in `tools/topics.py` (15 subjects, 168 topics: Mathematics, English, Physics, Chemistry, Biology, Economics, Government, Commerce,
  Accounting, Geography, Civic Education, Agricultural Science, CRS, Literature, Computer Studies). Edit there, run `python3 tools/topics.py`,
  apply the generated SQL, then `select pastq_assign_topics(true);`.
- The assignment is keyword based, a first pass: 8-39% of objective questions per subject land in "Other" (Civic Education, Literature and
  Computer Studies are the weakest) and a few are filed under a neighbouring topic. Fix single questions with `pastq_set_topics`; an AI pass
  over the "Other" rows is the natural next step. Subjects not listed have no topic list and show "All questions" only.
- Web: topic picker with per-topic progress (right/tried for objective, reviewed for theory), "Not tried yet / Got it wrong" filter, a Next topic
  button, progress saved on the device. `tools/build_web_bank.py` includes `topic` (falls back if the column is missing).
- Not done: the Android app (needs a Room migration, a refreshed bundled `questions.json` and the same screens).

- Topic search box and deep links (2026-12-06): `#/practice?subject=biology&topic=basic-ecological-concepts` (also `#/theory?...`) opens a topic directly; "Copy link to this topic" builds it. Same style as MySchool's `?topic=` links.

- Biology topics now follow MySchool's syllabus-style names (2026-12-07). The keyword rules are only a fallback: Biology objective questions are being classified by reading them (pastq_set_topics). Do NOT run `pastq_assign_topics(true)` or `(true,'Biology')` again, it overwrites those AI results; use `pastq_assign_topics(false)` for rows with no topic.

## Topic-by-topic study (2026-12-07/08)
- MySchool's topic names are collected with `tools/collect_myschool_topics.py` (workflow "Collect MySchool topic names", result on the `collected` branch under `myschool-topics/`).
  Only 10 subjects have a topic list there (Biology, Mathematics, Physics, English, Government, Commerce, Chemistry, CRK, Fine Arts, Literature); Economics, Geography, Accounting and the rest have none.
  Their lists are hierarchical (a parent such as "Algebra" followed by its sub-topics) but the page data is flat, so parents have to be picked by hand.
- Decision: use parent-sized topics (about 12-25 per subject), merge sub-topics, drop MySchool's duplicates; write our own syllabus-based lists for the big subjects MySchool lacks.
- Biology is done: MySchool's 24 topics (their umbrella "Science of Living Things" left out). Every question is sorted by Gemini reading it (`tools/ai_topics.py`, hints in `tools/topic_hints.json`, workflow "AI topics").
  Never run `pastq_assign_topics(true)`: it overwrites the AI results. Old Biology topics are in `pastq_topic_backup_20261207`.
- Per subject: add the topic list to `tools/topics.py`, regenerate the SQL, apply it for that subject, add hints to `topic_hints.json`, run "AI topics" for `questions` and `theory`.
