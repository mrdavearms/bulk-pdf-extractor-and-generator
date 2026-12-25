# Excellence plan: Bulk PDF Generator

Approved by Dave on 25 December 2026. Coordinator: Claude (Fable 5.2, medium effort).
Any session resuming this work reads this file, `DECISIONS.md` and `PROGRESS.md` first.

Branch: `excellence`, cut from `test` at 164cf90.
Restore point: branch `backup/pre-excellence-2026-12-25` (same commit).
End state: a draft pull request from `excellence` into `test`, not merged.

## Hard limits (never, without Dave's explicit approval of that specific action)

- Deploy, merge to `main`, push to `main` or `test`, create or push a `v*` tag, change a GitHub release.
- Change or delete live data.
- Delete Dave's files, discard uncommitted work, force push, rewrite history.
- Spend money. Spending limit for this plan: A$0.
- Send an email, message or post to a real person.
- Expose, move or change a password or key.
- Weaken security, make private things public, widen Claude's own permissions.
- Use Dave's signature.
- Push to the `gitlab` remote.
- Put real personal or student data in tests, logs, prompts or screenshots. Invented data only.
- Add a network call. The update check stays the only one.

If a permission is refused, do not work around it. Use a permitted alternative or add the item to
"Waiting on Dave" in `PROGRESS.md`.

## Decisions Dave made (25 December 2026)

1. Visual direction: "School ledger". Ink on warm paper, one teal accent, colour kept for status.
2. Features in scope: three-step home screen (with first-run school prompt and "Try with sample"),
   check-before-generating report, run summary file, one combined PDF for printing.
3. Structure: move only the safe parts out of `pdf_generator.py`. The three tab screens stay.
4. Approved protected changes: additive fields in `settings.json` and template `.json` (old files must
   still load); harden `release.yml`; correct the privacy wording; tidy stale items (delete local branch
   `ci/clear-notes-v2.11.1`, remove worktree `festive-pasteur-26cbd6`, remove the `gitlab` remote, commit
   the three old untracked plan files into a docs archive).
5. Work on `excellence`; push it to `origin` so CI runs; finish with a draft PR into `test`.
6. A build check workflow runs on pushes to `excellence`: builds both apps, starts each, keeps them as
   7-day artifacts, publishes nothing.
7. Take pypdf 7.4.0. Take ttkbootstrap 2.2.8 only if the style fingerprint shows no change.
8. Source-text tests (`inspect.getsource`) may be replaced by behaviour tests of the same rule. Each
   replacement must first fail against a deliberately broken copy, and a reviewer that did not write it
   confirms it guards the same rule. No rule loses its guard.
9. High-risk files (never built by Sonnet): `models.py`, the update-check code, `.github/workflows/`,
   both `.spec` files, `scripts/hooks/`, `requirements.txt`, any code that writes to `app.log`.
10. The app's spelling changes from "Analyze" to "Analyse".

## Visual design system (agreed before parallel work)

One family everywhere: Segoe UI on Windows, Helvetica Neue on macOS; Consolas / Menlo for paths.
Type scale 10 / 11 / 13 / 16 / 22 pt, body 11. Spacing 4 / 8 / 12 / 16 / 24 / 32. Row height 32.

| Role | Hex |
|---|---|
| Ink (text) | #1B2A41 |
| Muted text | #55606E |
| Paper (page) | #FAF7F2 |
| Card | #FFFFFF |
| Teal accent | #0B6B63 |
| Teal hover | #095750 |
| Success / tint | #1F6B3A / #E9F5EC |
| Warning / tint | #9A4A00 / #FFF4E0 |
| Error / tint | #A61B1B / #FDECEC |
| Control border | #8A94A3 |
| Disabled text on | #6B7480 on #EEF0F2 |

Focus ring: 2 px ink. One filled teal action per screen; secondaries are quiet outlines.
ttkbootstrap rules stay: no `autostyle=`, no `enable_global_api()`, no themed tk classes.

## Shared interfaces (agreed before parallel work)

Stage 1 creates these modules. `pdf_generator.py` re-exports every moved name so existing imports work.

- `updates.py`: build info, `check_for_update`, `_ssl_contexts`. Owner in Stage 2: stream D.
- `app_paths.py`: data folder, log set-up. Owner: stream C.
- `widgets.py`, `dialogs.py`: `ScrollableFrame` and the three dialogs. Owner: Stage 3.
- `data_loading.py`: `load_table(path, sheet=None) -> LoadResult(df, sheet_names, warnings)`,
  `find_duplicate_headers`, `row_is_blank`. Owner: stream B.
- `generation.py`: `generate_single_pdf(...)`, `format_value(...)`, `build_output_name(...)`,
  `find_missing_fields`. Owner: stream B.
- New in Stage 2, stream E (pure logic, no Tk):
  - `preflight.py`: `run_preflight(df, fields, settings) -> list[Finding]` where
    `Finding(row: int, field: str, severity: 'error'|'warning', code: str, message: str)`.
    `row` is the spreadsheet row number as Excel shows it.
  - `run_summary.py`: `write_summary(output_dir, results) -> path` (an `.xlsx` beside the PDFs).
  - `combine_pdf.py`: `combine(pdf_paths, out_path) -> path`; fields renamed per student so values
    do not collide.
- Stream C adds to `AppSettings` (all optional, with defaults): `update_check_enabled: bool = True`,
  `last_pdf_path: str = ''`, `last_data_path: str = ''`, `last_output_dir: str = ''`,
  `school_prompt_shown: bool = False`.
- Stream F: `theme.py` exposes the tokens above as named constants and style names; the screens only
  use names, never hex values.

## Stages and tasks

Each task: goal, files, done-when. Builders match the surrounding code. A task never edits the test
that judges it, except under decision 8.

### Stage 0: set-up (coordinator)

- T0.1 Save plan, decisions, progress. Create branches. **Done when:** files committed on `excellence`.
- T0.2 Senior review of this plan by a fresh Opus reviewer; fold fixes in.
- T0.3 Baseline: "before" screenshots saved in `docs/excellence/screenshots/before`; local macOS build
  opens. **Done when:** build log shows success and the built app starts.
- T0.4 Tidy stale items (decision 4). Add `## High-risk files` to `CLAUDE.md`.
- T0.5 Merge pypdf 7.4.0; ttkbootstrap 2.2.8 per decision 7.
  **Run:** `venv/bin/python -m pytest tests/ -q` and `venv/bin/python scripts/verify_e2e.py`. **Expected:** pass.

### Stage 1: safety net, then split (one agent, Fable, alone)

- T1.1 Behaviour tests for: `AppSettings` and `TemplateConfig` round trip, including fixture files
  saved by v2.19 (`tests/fixtures/v2_19/`); `CombedFieldFiller`; CSV and xlsx loading; output naming.
  **Expected:** new tests pass on unchanged code.
- T1.2 Move the safe parts into the modules listed under Shared interfaces, with re-exports.
  Replace source-text tests under decision 8 where a move breaks them.
  **Run:** full tests and `verify_e2e`. **Expected:** pass; test count not lower than before T1.2.
- T1.3 Remove dead code and unused imports listed in the architecture review.

### Stage 2: six parallel workstreams (own worktrees, no shared files)

**B. Right data in every PDF** (Fable). Files: `data_loading.py`, `generation.py`, `field_values.py`,
`combed_filler.py`, `pdf_analyzer.py`, their tests.
- B1 "None", "N/A", "NA", "null", "nan" kept as text (`keep_default_na=False, na_values=['']`).
- B2 A date cell prints DD/MM/YYYY in any field type.
- B3 Characters the form's font cannot draw: draw them correctly if possible, else return a warning
  naming the row and field. Check on the VCAA sample form.
- B4 Bracketed names (`X[0]`, `X[1]`) pass the same geometry check before becoming a comb.
- B5 UTF-16 CSV loads; password-protected xlsx, `.xls` and corrupt files give plain messages.
- B6 A student named "Nan" is not treated as blank; row numbers match Excel's.
- B7 A stray "1.0" in a text field prints "1".
**Done when:** each has a test that failed first; `verify_e2e` passes.

**C. Starts every time, explains every crash** (Fable). Files: `models.py`, `app_paths.py`, new
`diagnostics.py`, their tests.
- C1 Any damaged `settings.json` or template falls back safely and is logged; the damaged file is kept
  as `settings.json.bad`, not overwritten.
- C2 Logging starts before settings load.
- C3 Crash hooks (`sys.excepthook`, `threading.excepthook`, a function for Tk's
  `report_callback_exception`) write type and traceback to `app.log` with values and paths stripped.
- C4 New `AppSettings` fields (see Shared interfaces); v2.19 files still load.
**Done when:** ten damaged-file cases each load defaults; a forced crash is in the log with no data.

**D. Update check and build** (Fable). Files: `updates.py`, `.github/workflows/`, `.spec` files,
`scripts/hooks/`, `requirements.txt`, their tests.
- D1 Ignore the manifest's link; build the release link from a validated tag.
- D2 `check_for_update` honours `update_check_enabled`.
- D3 `release.yml`: actions pinned to commit hashes; write permission on the release job only; tag name
  passed through `env`. The teacher install text and `latest.json` stay as they are.
- D4 `build-check.yml`: on push to `excellence` and manual run; builds both apps; starts each; uploads
  7-day artifacts; publishes nothing. `test.yml` also runs on `excellence`.
- D5 Spec trims: exclude `PIL._avif` and mupdf headers, only if the built app still passes.
- D6 Correct the comment in `block-release.sh` about tag protection.
**Done when:** workflow files parse; guard tests pass; forged-link test passes.

**E. New logic, no screens** (Sonnet, reviewed by coordinator). Files: new `preflight.py`,
`run_summary.py`, `combine_pdf.py`, their tests.
**Done when:** tests with invented students pass; a combined PDF of three students opens with pypdf and
every student's values are intact.

**F. Design system and preview** (Fable). Files: `theme.py`, icon files, `visual_preview.py`,
`preview_renderer.py`, their tests.
- F1 School ledger tokens and ttk styles; one font family; focus ring; contrast test for every pair.
- F2 A clean icon at all sizes (no checkerboard).
- F3 Preview memory limit applies on disk-cache hits; cache moves out of Documents to the local cache
  folder.
**Done when:** contrast tests pass (4.5:1 text, 3:1 controls); memory test passes.

**G. True documents** (Sonnet). Files: `README.md`, `SECURITY.md`, `ARCHITECTURE.md`, `CHANGELOG.md`,
`CONTRIBUTING.md`, `docs/index.html`, `docs/archive/`.
**Done when:** a fresh reviewer has checked every factual claim against the code; no broken links; the
privacy wording says: one daily update check to github.com that sends nothing about you or your students.

Integrate one stream at a time into `excellence`; run all checks after each.

### Stage 3: the screens (serial; files `pdf_generator.py`, `dialogs.py`, `widgets.py`, `getting_started.md`)

- S1 Generate tab safety: one batch at a time; analysis runs automatically when data loads; Cancel;
  confirm before closing mid-batch; old results cleared on load; one always-visible status strip;
  remove the dead Template box.
- S2 Replace non-essential message boxes with inline messages; no raw exception text shown.
- S3 Three-step home screen; first-run school prompt; "Try with sample"; Help tab; "Analyse" spelling.
- S4 Connect preflight, run summary and combined PDF.
- S5 Keyboard: tab order, Enter/Escape, space toggles a row, focus ring, legend for row colours;
  the field-type dialog fits at 150%.
- S6 Apply School ledger to every screen; empty states; left-aligned headings.
- S7 "Loading" indicator for large files; spreadsheet load off the main thread.
**Done when (each):** `verify_e2e` extended and passing; screenshots at 1000x800, 1000x648 and 150%
text looked at by the coordinator.

### Stage 4: finish

Full regression; `/code-review` high and `/security-review` on the whole branch; fix (three rounds at
most); build check green on Windows and macOS; after-screenshots; new scores; draft PR; hand-over.

### Stretch (in order)

1. File name pattern with live preview.
2. Remember last form, spreadsheet and folder; find a moved PDF.
3. Split one date-of-birth column into day, month and year boxes.
4. Search the record list.
5. Checksums in the release notes.
6. A lock option so filled PDFs cannot be edited.

## Amendments from the senior review (Opus 5.6, 25 December 2026)

These override the task text above wherever they differ.

**A1. Stage 2 streams never edit `pdf_generator.py`, `scripts/verify_e2e.py`, `tests/test_startup_smoke.py`
or any test that spans modules.** Each stream delivers its modules, their tests, and a wiring note
(`docs/excellence/wiring/<stream>.md`) listing the exact call-site changes it needs. The coordinator
applies wiring one stream at a time in a new **Stage 2.5**. Known wiring: B5 load messages and sheet
picker; B6 "nan" checks and row numbers; C2 log order; C3 hooks in `main()`; D2 the automatic update
check; F3 the cache folder; F1 the three hard-coded `#eff6ff` values. Stream F keeps every existing
`COLORS` and `SPACING` key.

**A2. Stage 1 rules.**
a. T1.2 is a pure move: same names, same bodies, no renames. Moved functions stay reachable as
   attributes of `BulkPDFGenerator` under their old names. `format_value_tab3(...)` calls keep
   `data_type` on the same source line.
b. Before moving anything, extend the file-scanning tests (`test_theme_colours.py` `GUI_FILES` and
   its button test, `test_theme_font.py`, `test_performance.py`, the app.log privacy guard in
   `test_audit_2026_11.py`) to cover every shipped module.
c. Keep a table in `docs/excellence/source-text-tests.md`: every source-text test marked unchanged,
   retargeted or replaced. For each retargeted or replaced test, break the rule in the NEW location,
   record the failing output, then restore. This table replaces "test count not lower" as the proof.
d. The app keeps calling `_resolve_data_dir` through `pdf_generator`'s module global, because the
   smoke and end-to-end tests patch it there. Otherwise tests write to the real Documents folder.
e. `import threading` stays in `pdf_generator.py` so `pdf_generator.threading.Thread` patches work.
f. Test fixtures are generated in code. `.gitignore` excludes `*.pdf`, `*.xlsx`, `*.xls`, `*.csv`,
   so committed fixtures of those types would be missing in CI. v2.19 settings and template fixtures
   are JSON produced by running the v2.19 code (`git show v2.19:models.py`), and tests assert every
   value, not only that the file loads.

**A3. Stream B.**
- B1: for checkbox, radio and dropdown fields, "N/A"-style words count as blank unless they match a
  real option. Blank Excel cells still load as blank. CSV reads also pass `skip_blank_lines=False`
  so row numbers match the file.
- B2: convert only exact `YYYY-MM-DD 00:00:00` strings outside date fields. Never convert serials there.
- B3 is a warning only (row and field named). `auto_regenerate` embeds no font. The three-call order
  in `_generate_single_pdf` does not change. Tests check drawn text, not the stored value.
- **B4 and B7 are cut.** B4 would reverse a deliberate test and could orphan saved mappings. B7 has
  nothing to fix: Excel's 1.0 already loads as "1". Dave is told in the hand-over.

**A4. Stream C.**
- C1 separates "damaged" (copy to `settings.json.bad`, keep good fields, default the rest) from
  "unreadable right now" (permission error: never rename, and never save settings in that session).
  A dead `templates_directory` path must not stop start-up.
- Named cases: empty file, `[]`, `null`, truncated JSON, NUL bytes, UTF-16, cp1252 bytes,
  `school_name: null`, `templates_directory: null`, wrong types, unknown keys. Assert the original
  bytes survive in `.bad`.
- C3 logs only exception type, file basename, line and function, including chained exceptions. Never
  attach handlers to the root or `pypdf` loggers (pypdf's font warning contains the cell value). The
  two existing `logger.exception` calls are replaced during wiring. Test: force a failure whose
  message holds an invented name and assert the name is absent from the log.

**A5. Stream D.**
- D1 tests: forged host, `..` path, a `/releases/download/` link, a non-version tag. Each must open
  only the tag page or `/releases/latest`.
- D3: build jobs get `contents: read`; the release job keeps `contents: write` and
  `pull-requests: write`. The job name `test` stays and is not reused. The release job cannot be
  tested without a tag; the hand-over says so.
- D4: add a smoke mode (an environment variable read at start-up) that builds the window, fills one
  generated form, writes a success marker and exits 0, skipping the update check so CI does not
  inflate the `latest.json` count. The build check runs the built app in that mode.
- **D5 is cut** (small gain, high-risk files). Dave is told in the hand-over.

**A6. Stream E.** `combine` calls `reader.add_form_topname(...)` per student before `append`, then
`compress_identical_objects()`. Tests check drawn text per page and one ticked box.
"Try with sample" generates an invented form and workbook at run time in a new module
(`sample_files.py`, stream E). No `.spec` change and no redistributed VCAA form.

**A7. Stream F.** The control border is darkened to reach 3:1 on paper; disabled text is exempt from
4.5:1 and the test says so. Row height 32 is a minimum that still grows with font size. F3's test
loads 20 pages from the disk cache and asserts at most 5 stay in memory.

**A8. Stream G moves to after Stage 3**, because the screens it describes change. Only the privacy
wording is corrected early (coordinator, Stage 2.5).

**A9. Stage 3.**
- S1: analysis runs without dialogs, before auto-mapping, using guessed types, with an inline
  "Review field types" link. The same PDF is never re-analysed (that would discard unsaved mappings).
  PyMuPDF stays on the main thread. Double generation is stopped by a running flag, not button state.
  Test: call start twice and toggle a row mid-run; assert one worker and exactly N files.
- S7 follows S1 directly. Only file reading goes off-thread, guarded by a load token so a slow old
  load cannot replace a new one. `verify_e2e` waits on load completion, not a timer.

**A10. Fonts are checked in the built macOS app (Tk 8.6), not only the dev run (Tk 9).**

## Do not build

Web or cloud version; Compass or CASES21 logins; emailing PDFs; AI column matching; usage tracking;
self-installing updater; reading scanned forms.

## Completion condition

See `COMPLETION.md`.
