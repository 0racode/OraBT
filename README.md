# PastQ CBT

Offline-first Android app for Nigerian past questions (UTME, WASSCE, Post-UTME) with a timed CBT exam mode.

## Features
- **Practice mode**: pick a subject, optionally filter by exam type and year, get instant correct/wrong feedback and solutions.
- **CBT exam mode**: choose up to 4 subjects, questions per subject, and a time limit. Countdown timer, question jump grid, submit confirmation, auto-submit at zero.
- **Results and review**: score, time used, full answer review. Past results saved on the device.
- **Offline by default**: 9,844 questions in 34 subjects are bundled (`app/src/main/assets/questions.json`) and imported into a local Room database on first launch.
- **Live top-up**: "Fetch more questions online" pulls extra questions from the ALOC API.

## Setup
1. Install Android Studio (Koala or newer) and open this folder. Let it sync; it will create the Gradle wrapper.
2. Get a free token at https://questions.aloc.com.ng
3. Create `local.properties` in the project root (Android Studio creates it for the SDK path) and add:
   ```
   ALOC_TOKEN=your_token_here
   ```
   The token is read at build time and `local.properties` is git-ignored, so it never reaches GitHub.
4. Run on a device or emulator (Android 7.0+).

The app works without a token; only "Fetch more questions online" needs it.

## Structure
- `data/`: Room entities and DAOs, ALOC Retrofit client, repository (first-run import, API top-up).
- `ui/`: Compose screens, view models, shared `QuestionCard`.
- `MainActivity.kt`: navigation and theme.

## Data notes
- The bundled questions come from the public ALOC repo's 2020 database backup. Image-based questions were left out because their images are hosted by ALOC.
- Maths (74) and Physics (128) are thin in the backup; top up from the API for more.
- ALOC API response parsing is written from their docs and is lenient, but check one real response if "Fetch more" returns 0.

## Data sources and permissions
PastQ CBT is free, with no ads and no fees. Every question source below is used with the owner's permission or an open
licence. Full terms, conditions and changes made are in [THIRD_PARTY.md](THIRD_PARTY.md), and the written confirmations are
kept with the project records. Content is removed on request.

| Source | Content | Permission |
|---|---|---|
| [MySchool](https://myschool.ng/) | JAMB/UTME, WAEC and NECO past questions, answers, explanations and pictures | Written permission for this free educational app. Credit and link to myschool.ng. |
| [Nigerianscholar (Ulearngo)](https://app.ulearngo.com) | Question banks, answers and explanations from the web app | Written permission and written confirmation by email. Credit and link to app.ulearngo.com. Web app only, not the mobile apps. |
| ALOC | Past questions (2020 database backup and API) | Permission of the data owner. |
| [ExamWiseNG](https://github.com/aliuoluyemi7-prog/ExamWiseNG) | 798 practice questions with explanations | Written permission from the author, for educational use only and not commercial use. |
| [NAIJAPREP](https://github.com/ALIYUAAM10/NAIJAPREP) | 150 practice questions | MIT licence. |

Thank you to MySchool, Nigerianscholar (Ulearngo), ALOC, ExamWiseNG and NAIJAPREP for making these questions available.

## Ideas for next versions
Leaderboards or accounts, per-subject progress charts, bookmarks, a UTME preset (English 60 + 3 subjects x 40, 2 hours), dark-mode polish, Play Store release signing.

## Releases and in-app updates
Every push builds a signed APK. When the signing secrets exist, the build is also published as a GitHub Release (tag `build-N`), and installed apps offer it as an in-app update.

Add these three repository secrets (Settings, Secrets and variables, Actions) and keep a private backup of them. If the signing key is ever lost, phones would have to uninstall and reinstall to get updates.
- `KEYSTORE_BASE64`
- `KEYSTORE_PASSWORD`
- `KEY_ALIAS`

## Web version (iPhone and any browser)
`web/` is a free, installable web app with practice mode, the CBT exam (UTME preset or custom), results and answer review. It works offline after the first visit. Unlike the Android app (which bundles a smaller set and downloads the rest), the web app uses the whole cloud library: `tools/build_web_bank.py` builds `questions.json` from Supabase at every deploy and every Sunday (questions whose answer key is disputed or unverifiable are left out until the admin confirms them). If the library cannot be read, the bundled questions are published instead. Every push to `main` that touches `web/` publishes it to GitHub Pages (Settings, Pages, Source: GitHub Actions). On iPhone: open the link in Safari, tap Share, then Add to Home Screen. It also has live tests: students join with a code (or a shared link), take the timed test, and see the scoreboard and corrections; an admin can sign in to create tests from the question bank, start or end them, schedule them and let late joiners in. It talks to the same Supabase function as the Android app. Leaving the page during a live test closes it for that student, like leaving the Android app. Not included yet: accounts, the leaderboard, typed or imported live questions and push notices.
