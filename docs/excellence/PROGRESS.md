# Progress log

Newest entries at the bottom. Each entry: task, state (DONE / BLOCKED / IN PROGRESS), the command and
result that proves it.

## Baseline, 25 December 2026, commit 164cf90 (before any change)

- `venv/bin/python -m pytest tests/ -q -p no:cacheprovider`: 209 passed, 50 subtests passed.
- `venv/bin/python scripts/verify_e2e.py`: PASSED, 19 checks.
- Scores before: reliability 6, usability 5, security and privacy 7, aesthetics 5, code health 6,
  performance 7.

## Stage 0

- T0.1 DONE. Branches `excellence` and `backup/pre-excellence-2026-12-25` created at 164cf90.
  Plan, decisions and this log saved.

## Waiting on Dave

1. Look at the finished app on screen, on the Mac and on Windows, before any tag.
2. Open three generated PDFs in Adobe Reader on Windows, using the real VCAA form.
3. Merge the pull request into `test`, then `main`.
4. Push the release tag.
5. On GitHub, restrict who can create `v*` tags.
6. On GitHub, turn on immutable releases.
7. Optional: apply to SignPath Foundation for free code signing.

Note: `.claude/settings.local.json` still holds the old, looser permission list. The hard limits in
`PLAN.md` are followed regardless.

## Stage 0 results (25 December 2026)

- T0.2 DONE. Opus 5.6 reviewed the plan. Its fixes are in `PLAN.md` under "Amendments from the
  senior review". B4, B7 and D5 were cut on its advice; Dave to be told in the hand-over.
- T0.3 DONE. `PyInstaller BulkPDFGenerator_mac.spec` into a scratch folder: "Build complete!", exit 0,
  140 MB app. The built app was started and was still running after 12 seconds, then closed.
  52 before screenshots are in `docs/excellence/screenshots/before` (half size).
- T0.4 DONE. Removed worktree `festive-pasteur-26cbd6` (clean), local branch `ci/clear-notes-v2.11.1`
  (one obsolete commit, b6268ca) and the `gitlab` remote. Three old plan files moved to
  `docs/archive/plans`. `CLAUDE.md` lists the high-risk files.
- T0.5 DONE for pypdf 7.4.0: 209 passed, 50 subtests passed; `verify_e2e: PASSED`.
  ttkbootstrap 2.2.8 NOT taken (see `DECISIONS.md`).

## Stage 2, stream E (new logic) DONE, merged 25 December 2026

- Branch `worktree-agent-a61300cd6ba851c15` (ec58a49) merged into `excellence`.
- `pytest tests/ -q`: 242 passed, 50 subtests passed (was 209).
- New modules `preflight.py`, `run_summary.py`, `combine_pdf.py`, `sample_files.py`. Nothing calls them
  yet; wiring is in `docs/excellence/wiring/E.md` (Stage 3, S4 and S3).
- Not verified: the combined PDF in Adobe Reader, Preview or Edge; radio groups through `combine`.

## Stage 2, stream D part 1 (build pipeline) DONE, merged 25 December 2026

- Branch `worktree-agent-ac04b3a52770c77bf` (53c7941) merged. `pytest tests/ -q`: 292 passed.
- `release.yml`: five actions pinned to commit hashes, write access on the `release` job only, tag name
  passed through `env`. The coordinator read every changed line; the release body, asset names,
  `latest.json` and trigger are unchanged.
- New `build-check.yml`, `smoke_mode.py`, `tests/test_workflows.py` (9 failed before hardening).
- NOT TESTED: the `release` job (needs a `v*` tag, Dave only) and `build-check.yml` (runs on first push).
- Wiring owed (Stage 2.5): `docs/excellence/wiring/D.md`. Smoke mode MUST be wired into `main()` before
  `excellence` is pushed, or the build check hangs and makes a real update check.
- Still to do in stream D: D1 (update link), D2 (off switch), after Stage 1.

## Stage 2, stream F (design system, icon, preview memory) DONE, merged 25 December 2026

- Branch `worktree-agent-a528e2ac524a0521d` (9fe5ec7) merged. `pytest tests/ -q`: 329 passed,
  122 subtests passed. `verify_e2e: PASSED`.
- School ledger tokens live in `theme.py`; every text pair measures 4.96:1 or better; control border
  darkened to #858F9D (3.06:1 on paper).
- Preview memory through the disk-cache path: 20 pages and 232 MB before, 5 pages and 58 MB after.
  The test failed first.
- New icon: icns 2.3 MB to 200 KB. The coordinator looked at the 16, 32 and 256 px versions and at the
  Analyse and Generate screens in the new look.
- Wiring owed (Stage 2.5 and S6): `docs/excellence/wiring/F.md` (cache folder call sites, `#eff6ff`
  banners, two filled buttons on one screen, emoji status icons, "Sta" heading, loud focus box on a
  clicked tab).
- NOT CHECKED: Tk 8.6 (the packaged app) and Windows.

## Stage 1 (safety net and split) DONE, merged 25 December 2026

- Branch `worktree-agent-a79181eedd565a263` (044b11d) merged; one conflict in
  `tests/test_theme_colours.py` resolved by keeping both changes (all-module scan from Stage 1, the
  approved button styles from stream F).
- `pytest tests/ -q`: 439 passed, 122 subtests passed (baseline 209). `verify_e2e: PASSED`.
- `pdf_generator.py`: 4,538 lines to 3,262. New `updates.py`, `app_paths.py`, `widgets.py`, `dialogs.py`,
  `data_loading.py`, `generation.py`. A script found all 20 moved functions and classes text-identical.
- Source-text tests: 82 in total, 72 unchanged, 10 retargeted, none deleted. Each retargeted test was
  shown failing against a deliberate break (`docs/excellence/source-text-tests.md`).
- v2.19 settings and template fixtures load with every value asserted (`tests/fixtures/v2_19/`).
- NOT DONE: `load_table` was not extracted (the sheet picker runs inside the open workbook). Spreadsheet
  reading stays in `load_data_tab3`; stream B supplies reader functions and the coordinator wires them.

## Stage 2.5 wiring, first part, 25 December 2026

- DONE (cc5c442). Smoke mode wired into `main()`; automatic update check skipped in smoke mode; preview
  cache moved to the local cache folder; Map Fields banners use the theme's info tint.
  439 passed; `verify_e2e: PASSED`; `BULKPDF_SMOKE_DIR=<clean folder> venv/bin/python pdf_generator.py`
  wrote `smoke-ok.txt` with three PDFs and exited 0.
- DONE. Privacy wording corrected in `README.md`, `SECURITY.md` and `docs/index.html`. A search for
  "no network calls", "no internet access", "does not connect to the internet", "100% offline",
  "completely offline" and "entirely offline" in those files finds nothing.
- Blocked once and fixed: the first commit attempt claimed the smoke result in its message before the
  run had finished. The run was done first, then committed.

## Stage 2, stream B (right data in every PDF) modules DONE, merged 25 December 2026; wiring owed

- Branch `worktree-agent-a228d534702ac6274` (cff9a2f) merged. `pytest tests/ -q`: 582 passed, 122
  subtests passed. `verify_e2e: PASSED`. The coordinator read the changes to `generation.py` and
  `field_values.py`.
- B1, B2, B3, B5 built with failing-first tests. Measured on the VCAA sample form: "Łukasz Žižek" and
  "Zoë O’Brien" draw correctly; "Nguyễn Thị Ánh" draws as "Nguy?n Th? Ánh"; "李小龙" draws as "???".
  The app now warns for the last two.
- NOT YET LIVE for a teacher: B1, B5 and the screen side of B6 need `load_data_tab3` wired to
  `data_loading.load_table` (ready patch in `docs/excellence/wiring/B.md`). That waits for S1, which
  owns `pdf_generator.py` now.
- OPEN: row numbers in file names (`Row_2_...`) and in `app.log` still count from 1, not from Excel's
  row number. See DECISIONS.

## Stage 2, stream C and stream D part 2 modules DONE, merged 25 December 2026; wiring owed

- Branch `worktree-agent-a1d297e3c5128e76a` (07b06c2) merged. `pytest tests/ -q`: 821 passed, 122
  subtests passed. `verify_e2e: PASSED`. The coordinator read all of `diagnostics.py` and the whole
  change to `updates.py`.
- C1: a damaged `settings.json` keeps its good values and the original is copied to `.bad`; a file
  that cannot be read right now gives defaults and blocks saving for the session. C4: five new
  settings fields, written only when they differ from the default, so a v2.19 file stays byte-shaped
  as before. C2: logging set-up never raises. C3: `diagnostics.py` logs type names and
  `file.py:line in function` only. D1: the update link is built by the app from a checked tag; the
  manifest's own link is compared and never used. D2: `update_check_enabled` off switch.
- NOT YET LIVE: `pdf_generator.py` does not call any of it until the 13 wiring blocks in
  `docs/excellence/wiring/C.md` are applied (after S1 merges). D1 is live now, because the app already
  calls `check_for_update`.
- One test skips in CI by design: the check that the embedded v2.19 class text matches the v2.19 tag
  (CI clones without tags). It runs locally.

## Stage 3, S1 (Generate tab safety) DONE, merged 25 December 2026

- Branch `worktree-agent-ab9aad82d469fbcd2` (a0564d9) merged. `pytest tests/ -q`: 847 passed, 122
  subtests passed. `verify_e2e: PASSED` (three passes: normal, no manual Analyse, Cancel). Smoke run
  from source in a new folder: exit 0, `smoke-ok.txt`.
- One batch at a time; ticks and dates correct without a manual Analyse; Cancel; inline confirm on
  close mid-batch; old results cleared on load; one status strip above the Generate button; dead
  "Template:" box removed. 21 of 26 new tests failed before the code was written.
- The coordinator opened the mid-batch screenshot (1000x800) and the results screenshot (1000x648):
  strip, progress bar, Cancel and Generate are all visible at both sizes.
- KNOWN WEAK SPOTS: at 1000x648 with results showing, only about 110 px of the scrolling area is left
  and the footer status bar is clipped; a clean load shows an amber strip when any field is unmapped;
  message boxes remain beside the strip (S2); "Skip" in the Tab 1 type dialog leaves guessed date
  types unapplied; "Analyze" spelling and "Excel Data File" label still to fix (S3/S6).

## Stage 2.5 wiring of streams B and C DONE, merged 25 December 2026

- Branch `worktree-agent-ac81fd23b6bbcdc25` (e5b313f) merged. `pytest tests/ -q`: 931 passed, 122
  subtests passed. `verify_e2e: PASSED` (five passes: normal, no manual Analyse, Cancel, refused
  files, damaged settings; each pass searches app.log for the invented names and values). Smoke run
  from source in a new folder: exit 0; its app.log held one line, the start-up line.
- Live for a teacher now: "None"/"N/A" kept as text; Excel date cells; "Nan" as a name; plain loading
  messages in the strip; damaged or locked settings file handled; crash logging with type names only;
  update-check off switch honoured; row numbers everywhere equal Excel's row number.
- The coordinator read every `logger.` call in `pdf_generator.py`: each passes a fixed phrase plus a
  type name, a status word, a row number or a count.
- Test lines changed (numbers only, commit dee8a89, revertable alone): `tests/test_output_naming.py`
  lines 149, 151, 157-158, 167, 357-358. Two source-text tests replaced by behaviour tests after each
  failed against a broken copy (`docs/excellence/source-text-tests.md`); the independent reviewer in
  Stage 4 must confirm them (decision 8).
- OPEN: a refused spreadsheet still shows one message box as well as the strip, because a Stage 1 test
  pins that box. S2 removes it. `models.py` line 272 logs the text of a TypeError from a hand-edited
  template (key names); flagged for the security review. `.claude/skills/verify/SKILL.md` still says
  19 checks.

## Stage 3, S4, S2 and S7 DONE, merged 25 December 2026

- Branch `worktree-agent-ab8e2dd285ef5667f` (69267a4) merged. After the coordinator's test change
  (f9e1c5d): `pytest tests/ -q` 1028 passed, 122 subtests passed; `verify_e2e: PASSED` (six passes, no
  message box allowed in any); smoke run from source exit 0 with the run summary workbook beside the
  three PDFs.
- S4a check-before-generating report with an inline "Generate anyway / Go back" confirm; S4b run
  summary workbook (also on Cancel); S4c optional combined PDF for printing; S2 zero `messagebox.`
  calls left in `pdf_generator.py` and `dialogs.py` (13 existing tests changed from "box shown" to
  "message shown inline", listed in `docs/excellence/s2-changed-tests.md`); S7 the Load button reads
  the spreadsheet on a worker thread with a load token.
- Coordinator's test change: two Stage 1 tests asserted the output folder holds only PDFs. They now
  allow the run summary workbook and still fail on a `.part` file or any other stray file.
- Preflight measured at 100 to 150 ms for 500 rows by 60 fields; rechecks are debounced.
- KNOWN WEAK SPOTS for S6: status bar clipped at 648 px high; results detail shows the full output
  path; two filled buttons on the Analyse tab; the Generate strip often wraps to two lines; the Map
  tab's old amber banner repeats the new strip; `Page.TCheckbutton` style belongs in `theme.py`.

## First push and GitHub results, 25 December 2026

- `excellence` pushed to origin (865bbea, then d41f8ac). Nothing else pushed.
- Build check run 51768397130: `build-check-windows` success, `build-check-macos` success. This is the
  first proof that the packaged app on both systems starts, fills a form and exits.
- Tests run 51768397119: Linux success; Windows 4 failures, all in tests written unportably (three
  compared paths with forward slashes, one used `os.path.relpath` across drives); macOS hung for 47
  minutes at `tests/test_startup_smoke.py` and was cancelled by the coordinator.
- Fix pushed in d41f8ac: the four tests made portable; the cross-platform job gets a 20 minute limit
  and prints where a test is stuck after three minutes. Result of that run: see next entry.

## macOS test hang diagnosed, 25 December 2026

- Run 51774486272: Linux and Windows green; macOS cancelled by the 20 minute limit. The stuck-test
  report showed `root.update()` in `tests/test_startup_smoke.py` line 55.
- Run 51777142144 (diagnosis): the same test run alone on macOS PASSED. So the app does not hang by
  itself under Tk 8.6. The hang needs an earlier test to have opened and closed a Tk window in the
  same process (the in-process window tests in `tests/test_smoke_mode.py`, new in this branch).
- Fix: on the Windows and macOS jobs the window start-up test now runs in a process of its own, and is
  deselected from the main run. The root cause inside Tk 8.6 or ttkbootstrap is NOT found. It does
  not reproduce on this Mac (Tk 9). Any new test that opens a real window needs the same treatment.

## GitHub green on all three systems, 25 December 2026 (commit 97c55e6)

- Tests run 51777354994: Linux success; Windows success (1025 passed, 2 skipped, window test 1 passed
  in its own process); macOS success (1026 passed, 1 skipped, window test 1 passed in its own process).
- Build check run 51777355040: `build-check-windows` success, `build-check-macos` success.
- Skips are by design: the v2.19 tag comparison (CI clones without tags) on all three; one smoke-mode
  subprocess test on Windows; every window test on Linux (no display).

## Stage 3 merged: home screen, keyboard, one look (S3, S5, S6), 25 December 2026

- Builder: Fable 5.2 in a worktree, branch `worktree-agent-aded2d6f6550b9740` (final 4a9472d). No
  high-risk file touched (checked from the diff).
- After the merge, run by the coordinator: 1161 passed, 126 subtests; `verify_e2e` PASSED (7 passes,
  including a first-run pass); smoke run in a new folder exit 0.
- The two new real-window tests (`tests/test_s3_home.py`, `tests/test_s5_keyboard.py`) each start
  their window in a child Python process with a 180 second limit, so they need no extra step in
  `test.yml`.
- Coordinator opened five after-screenshots (first-run home, Generate clean, Map at 150% text,
  problems at 1000x648, mid-batch). Home fits; the status bar is no longer clipped.
- 8 strings in 6 existing tests changed for the Analyse spelling and the tab's new name
  (`docs/excellence/s3-changed-tests.md`). The Stage 4 reviewer must confirm them.
- Fault found by the builder and fixed by the coordinator: after a match was changed on the Map
  Fields tab, the record list kept "Missing: ..." and the old cell values. Failing test first
  (`tests/test_rows_follow_mapping.py`, 3 failed), then the fix in `_apply_row_marks_tab3` with a
  shared helper `_row_cells_tab3`. Then 1164 passed; `verify_e2e` PASSED (312 PASS lines, 0 FAIL).
- Still open from this stage: a value longer than its column runs into the next column in the record
  list; the cancelled and none-selected strips sit above the old results panel; the About text has
  an em-dash; the line under the list ("N have a blank identifier") is not recounted after a match
  changes; Tk 8.6 and Windows key bindings, wheel scrolling and focus rings are untested on screen.

## PAUSED for the night, 25 December 2026, about 11:45 pm

Paused on a relayed request from the ClearView coordinating session quoting Dave. Check with Dave in
this thread before resuming. All background agents and commands were stopped by the coordinator.

State when paused:
- `excellence` is at 0deb38f plus this note, pushed. Main checkout clean.
- GitHub at 0deb38f: Build check green on Windows and macOS. Tests: Linux green, Windows green,
  macOS FAILED (run 51786424412). The failing test was not read before the pause. Before this
  commit it was `tests/test_s5_keyboard.py` on macOS with Tk 8.6: Return on the Home "How it works"
  link did nothing (`help_view` stayed None). The `focus_force()` change in 0deb38f was a guess and
  may not have fixed it.
- Local macOS build (Python 3.14, Tk 9): built, and the built app passed a smoke run (3 PDFs and a
  run summary). The look under Tk 8.6 is still unchecked.
- Coordinator viewed all 96 after-screenshots as contact sheets of six, and five at full size.
  `A_16c_clean_bottom.png` shows the stale "Missing" fault that 63befcd fixed, so that scene needs
  retaking.

Stopped part way, results lost unless noted (each must be started again from the top):
- Review A (data and generation code), review B (window code and changed tests), review C (security
  and privacy): no report received. Briefs are in the session transcript.
- Screenshot checker: no file written.
- Documents writer (Sonnet): partial edits saved as one work-in-progress commit on branch
  `worktree-agent-aa4123899e5642625` (README, CHANGELOG, ARCHITECTURE.md, docs/PROJECT_REFERENCE.md,
  docs/index.html, the verify skill, a new RELEASE_NOTES_DRAFT.md). Unfinished and unreviewed. Not
  merged.
- Stretch builder (file name pattern, find a moved PDF): stopped while still reading. Nothing written.

Exact next steps on resuming:
1. Read the macOS failure: `gh run view 51786424412 --log-failed`, fix it, push, confirm green.
2. Start the three reviews and the screenshot checker again.
3. Finish the documents from the work-in-progress branch (or restart the writer), then fact-check.
4. Start the stretch builder again.
5. Then: fix review findings, retake the stale screenshot, record the keyboard-only run, open the
   draft pull request into `test` (not merged), write the six-part hand-over.

Still open: Dependabot alert 57 (pillow, medium, no fixed version published yet).

## STOPPED by Dave, 26 December 2026

Dave stopped the work for two reasons: the test runs opened app windows on his
Mac and took his keyboard, and one long Fable session was using his credit.

Rules for whoever picks this up:
- Open no app window on Dave's Mac. Do not run the full `pytest tests/`,
  `scripts/verify_e2e.py`, the screenshot harness or the built app there.
  Run window-free tests locally and read real-window results from GitHub.
- Use several small sessions on cheaper models, not one long session.

State at the stop:
- The last commit holds unproven work. The full suite showed 1 failed,
  1163 passed with these changes in place; the failing test was not identified.
  Suspects: `tests/test_release_template.py` (release.yml gained a `check-tag`
  job) or the new probe in `tests/test_s5_keyboard.py`.
- macOS Tests check on GitHub still fails: Return on the Home "How it works"
  link does nothing under Tk 8.6.18. Focus is on the link, the binding exists,
  no grab, no error. Three fixes failed. BLOCKED; may be a real fault in the
  released Mac app. Dave to try it by hand.
- Reviews A (data), C (security) and the screenshot check are finished; their
  findings are NOT fixed. Review B (window code) did not finish.
- Stretch work (file name pattern, moved PDF) is half built on branch
  `worktree-agent-a50c77bd9f2ca0670`, not merged, not reviewed.
- Not done: retake `A_16c_clean_bottom.png`, formal code review, draft pull
  request into `test`.

### Release hook: two gaps still open (automated review of 9b6925c)

Both are real and NOT fixed, in `scripts/hooks/block-release.sh`:
1. GitHub API calls that create a release (the releases endpoint, a
   `tag_name` field, the graphql createRef and createRelease calls) are not
   blocked. Only a tag reference path is.
2. Quotes are removed before git's own options are stripped. A git option
   whose quoted value holds a space, or a long git option placed before the
   verb, still gets a tag command through.
Add failing cases to BLOCKED in tests/test_release_guard_hook.py first, then
fix. The hook guards against slips only. The new check-tag job in release.yml
is the stronger control once it is proven on GitHub.

## Checks on GitHub, 26 December 2026 (later session, Opus 5.6)

Found and fixed:
- The one failing test was `tests/test_workflows.py`
  (`test_only_the_release_job_can_write`). It listed three release jobs; 9b6925c
  added `check-tag` on purpose. The test was out of date. It now expects
  `check-tag`, checks it is read-only, and checks both builds wait for it.
- Both hook gaps are closed in `scripts/hooks/block-release.sh`, with failing
  cases first. Automated reviews of those commits found further cases; the
  realistic ones are fixed too.
- The macOS probe is removed.

**RESOLVED later the same day (see the last section): Return on the Home "How it
works" link, macOS with Tk 8.6.** It was a real fault in the app. What was known then:

What the runs showed: after the batch, Home is the selected tab but its contents
are never put on screen, so the keyboard stays on the Generate button of the
hidden tab. A Return pressed then goes to that button. Once the page does appear,
Return on the link opens the help (run 51901804701, second press). Waiting ten
seconds, with `update()` or with the main loop, did not make it appear (runs
51902116740 and 51902537146). Not known: whether this is only GitHub's Mac, or
also a Mac in normal use. That one step is marked as an expected failure on macOS
with Tk 8.6 only; the test prints a warning when it is not run.

Dave to check by hand in a built Mac app: make the sample PDFs, open the Home tab
(does the page appear at once?), Tab to "How it works", press Return (does the
help open?).

Still open in the hook (it guards against slips only):
- A `gh api` call captured in `$( )`, with a second `$( )` nested in it before the
  tag name or mutation, can pass. So can a branch name placed in another field.
- `gh release -R owner/repo create` was not looked at.
- `check-tag` in release.yml has never run on GitHub: only a real tag starts it.

## Three data faults fixed, 26 December 2026 (Opus 5.6)

- A CSV row with more values than the headings row is refused with its row
  number; it used to load with the last value lost (`data_loading.py`, tests in
  `tests/test_stream_b_loading.py`). Empty extra cells still load, except where
  a later row is wider than the first data row: pandas refuses those, as before.
- "inf", "Infinity" and "1e999" in a Date column are reported as not a date. A
  check that fails now says "The check could not run" and its rows read "Not
  checked" (`tests/test_s4_preflight.py`, `tests/test_stream_b_values.py`).
- A template is always saved inside the templates folder, under a cleaned name,
  and never over a different template: it becomes "name (2)" and the message
  says so. Saving the open template updates its own file
  (`tests/test_template_saving.py`). The stored JSON format is unchanged.

Not seen on screen: the new wording has been tested only without a window.

## Five screen faults fixed, 26 December 2026 (Sonnet 5.6)

Defects 1, 2, 3, 5 and 9 from `screenshots/after/DESCRIPTIONS.md`:
- The "students are invented" line on Home goes once other files are chosen.
- A failed analysis clears the old field list, header and preview.
- The Analyse tab's line updates however the form was read.
- While "Generate anyway?" shows, "Go back and fix the rows" is the one filled
  button, and the count includes rows with a critical field missing. A batch
  with only missing critical fields still does not ask.
- Status bar: plain for information and success, amber for something to check,
  red for a failure. A load with rows to fix is now amber.

Also: a slash in a template name becomes a dash. Tests are in
`tests/test_screen_faults.py`. GitHub: Tests 51905454022 and Build check
51905453935 passed. Nobody has seen these fixes on screen. Screenshots were not
retaken.

## Nine wording and state faults fixed, 26 December 2026 (Sonnet 5.6)

Defects 11, 12, 15, 17, 18, 19, 21, 24 and 27 from
`screenshots/after/DESCRIPTIONS.md`, one commit each. Tests are in
`tests/test_screen_faults_2.py`.
- A later message takes a stopped run's results away. There is no resume.
- "A problem" changes what is printed; anything else is "to check".
- The fields with no column are named (three, then "and N more").
- The status bar returns to "Ready" on another tab, unless work is running.
- A row left out says "No"; a failed load states how many are selected.
- Doubled messages are shown once. The count line under Validation shows only
  when the strip below is saying something else.
- About: "dev" once, "Principal-developed" once on the page. The "stray mark" in
  the GitHub link is not in the text; it looks like the pointer in the shot.

Nobody has seen these on screen. Screenshots were not retaken. Layout faults
4, 6, 7, 8, 13, 14, 16, 25 and 26 are still open.

## Nine faults from the window review fixed, 26 December 2026 (Opus 5.6)

One commit each, failing test first. Tests are in `tests/test_window_review.py`.
1. Generate goes off when another spreadsheet is chosen, until it is loaded.
2. Loading a template or analysing another form lists and checks the rows again.
3. Return presses buttons on Windows with Num Lock on (Tk read Command as Mod1).
4. Command+Q and Quit in the Dock ask first while a batch runs.
5. A page is drawn again when its tab is shown (`ScrollableFrame`, `<Map>`).
6. A template whose PDF cannot be read changes nothing.
7. Save Template refuses when the chosen form has not been analysed.
8. Home step 3 reads the spreadsheet again if it was saved since (time and size).
9. The last form's picture and field names go when the form changes.

**The Home link on macOS with Tk 8.6 is fixed by number 5.** A Tk 8.6 canvas hides
its embedded window with the tab and shows it again only on a redraw. GitHub's Mac
could not do the step at aa93821 (run 51908094374, warning shown) and does it with
the fix (runs 51909064691 and 51909093761). The expected failure is removed.

Left as they are:
- The unused-looking `messagebox` import in `pdf_generator.py` stays. The test
  guards and `scripts/verify_e2e.py` use it to prove that no message box opens.
- A spreadsheet edited after loading is noticed by Home step 3 only. Pressing
  Generate on the Generate tab still uses the rows as they were loaded.

Nobody has seen these on screen, and 3 and 4 have not been tried on a real
Windows computer or Mac.

## Stretch 1 and the moved form (stretch 2), 26 December 2026 (Opus 5.6)

- **File names.** One box, a list of headings and an example line on the Generate
  tab. `generation.check_pattern` decides whether a pattern can be used; an unknown
  heading, an unpaired bracket or one name for every row gives the standard names,
  and the line and the result say so. `{year}` is the school year, so a Year column
  is `{column:Year}`. Setting: `filename_pattern`, written only when not empty.
- **Moved form.** `app_paths.moved_file_folders` and `find_moved_file`. The form is
  offered in the strip, never opened unasked, and the template's file changes only
  when it is saved. The output folder itself is not searched: a filled PDF there can
  have the blank form's name. Its parent folder is.

Tests: `test_filename_pattern.py`, `test_filename_pattern_setting.py`,
`test_names_panel.py`, `test_moved_form.py`, and steps in `test_s5_keyboard.py`.
`tests/conftest.py` keeps every test out of the real Documents, Downloads and Desktop.
Nobody has seen either on screen.
