# Decision log

Reversible choices the coordinator made for Dave during the unattended build. Dave's own decisions
are in `PLAN.md`. Each entry: date, choice, why, how to undo.

- 25 Dec 2026. The restore point is a branch, not a tag. Why: the release guard treats tag pushes with
  care and a branch does the same job. Undo: `git branch -D backup/pre-excellence-2026-12-25` (Dave only).
- 25 Dec 2026. The detailed task list lives in `PLAN.md` itself, not a second file. Why: one place to
  resume from.
- 25 Dec 2026. ttkbootstrap 2.2.8 is left for Dave's Dependabot PR #36. Why: this branch restyles the
  whole app, so a before-and-after style comparison of the library bump alone would prove nothing
  here, and a second visual variable makes Dave's on-screen check harder. Undo: merge PR #36 later.
- 25 Dec 2026. B4 (bracketed comb names), B7 ("1.0" in text) and D5 (spec trims) are cut, on the senior
  review's advice. Why: B4 reverses a deliberate test and risks saved mappings; B7 has nothing to fix;
  D5 saves 2 to 4 MB of 70 MB at the cost of touching high-risk files.
- 25 Dec 2026. "Try with sample" builds an invented form and spreadsheet at run time and bundles
  nothing. Why: no `.spec` change and no redistributed VCAA form.
- 25 Dec 2026. Documents (stream G) are rewritten after the screens change, not before. Only the
  privacy wording is corrected early.
- 25 Dec 2026. In the check-before-generating report, only "value too long for its boxes" and "tick
  value not understood" are errors; the rest are warnings. Why: those two lose data in the PDF.
- 25 Dec 2026. `combine` runs pypdf's duplicate-object pass five times, not once. Why: measured; one
  pass left shared images copied per student (369 KB against 128 KB).
- 25 Dec 2026. `test.yml` installs `pyyaml==6.0.3` beside pytest, for `tests/test_workflows.py`. It is a
  test-only tool and is not in `requirements.txt`, so it is not shipped. Dependabot will not bump it.
- 25 Dec 2026. `theme.font()` raises any size under 10 pt to 10 pt. Why: nothing smaller than 10 pt in
  the design system. Undo: remove the clamp in `theme.py`.
- 25 Dec 2026. The Inter typeface preference is dropped: Segoe UI on Windows, Helvetica Neue on macOS.
- 25 Dec 2026. Comb-field rows in tables are ink, not teal. Why: teal rows read as links.
- 25 Dec 2026. Row numbers. Stage 1 wrote tests that pin today's numbering (`Row_1_...` file names,
  "spreadsheet row 1" in app.log). The plan (B6) says every row number a teacher sees must equal the
  row number Excel shows. Decision: the coordinator changes those expected values during wiring, in a
  commit of its own, so the summary file, the screen, the log and the fallback file name all agree.
  Why: a summary that says row 3 for a file called `Row_2_` sends a teacher to the wrong student.
  This only affects the fallback file name used when a row has no name or ID. Undo: revert that commit.
- 25 Dec 2026. A spreadsheet with headings and no rows is now refused with a plain message (it used to
  load an empty table). A CSV whose rows end in a stray comma no longer shifts every value one column.
- 25 Dec 2026. S2 (message boxes to inline messages) changes behaviour that Stage 1 tests pin on
  purpose. The S2 builder may change an assertion that a message box was shown into an assertion that
  the same message appears inline, and nothing else; each changed test is listed for the Stage 4
  reviewer. Why: the plan replaces these boxes because they can freeze the app on macOS.
