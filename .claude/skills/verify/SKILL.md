---
name: verify
description: End-to-end check of a Bulk PDF Generator change before saying it is done. Use after any change to analysis (pdf_analyzer.py), mapping, field filling (field_values.py, combed_filler.py, _generate_single_pdf, format_value_tab3), data loading, generation, logging, the results panel, or a dependency bump, and whenever Dave asks to verify, check, or prove a change works. It runs real batches through the app window with invented students, checks every output PDF and app.log, and reports the evidence. Never report such a change as done without it.
---

# Verify a change end to end

Unit and source-text tests guard each silent trap in `CLAUDE.md` on its own. `scripts/verify_e2e.py` checks that a teacher's whole path still works: Analyse a form, Load a spreadsheet, Generate, and get correctly filled PDFs with no student data in `app.log`. It runs seven passes in under a minute and costs nothing.

## 1. Run it

```bash
venv/bin/python scripts/verify_e2e.py
```

Add `--keep` to keep the scratch folder (form, workbook, output PDFs, `app.log`) for a closer look. Read the exit code: 0 passed, 1 a check failed.

It uses only invented students in a fresh temp folder. Never point it, or any check, at `samples/`, a teacher's spreadsheet or `~/Documents/BulkPDFGenerator`.

## 2. What it checks

Seven passes, each a fresh window:

1. Analyse, Load (read on a worker thread), Generate with the combined PDF ticked, pressing Generate again mid-batch.
2. Load and Generate with no Analyse step: the form is read automatically.
3. Cancel during the batch.
4. Spreadsheets that cannot be read (not a workbook, password-protected, headings only), then a good one.
5. Start with a damaged `settings.json`.
6. A value too long for its boxes: Generate asks first ("Go back" and "Generate anyway").
7. First run: "Not now" on the school card, "Try it with a sample form", Generate.

Across these it checks:

- Analysis finds all 9 fields; `Name` and `Student_ID` are identifiers; `Date_of_Birth` is a date and the split `DOB_Day` box is not.
- Every output PDF field by field (accents, apostrophes, a leading-zero ID, dates, the split day, dropdown, comb, ticked and unticked checkbox, the words "None" and "N/A").
- The run summary workbook, the combined PDF, and that a cancelled batch leaves exactly the files it finished.
- `app.log` contains no invented name, ID or cell value.
- Results and questions show inline, with no message box, stray dialog or Tk callback error.

The docstring at the top of the script describes each pass in full.

If the change adds a behaviour the script does not exercise (a new field type, a new column rule), extend `scripts/verify_e2e.py` in the same change, run it, and break the new behaviour once on purpose to see it fail. Don't loosen an existing check to make a change pass.

## 3. What it cannot see, so say so

- **How the window looks.** For a ttkbootstrap, Pillow or theme change, compare style dumps (memory: `project_style_fingerprint.md`) and ask Dave to look at the app on screen before merging. Screen control was declined twice; do not ask for it.
- **macOS dialogs opening behind the window.** Message boxes are patched out here. Any dialog change needs Dave to check it live on macOS.
- **Radio groups.** PyMuPDF cannot author one; `tests/test_field_types.py` covers them.
- **The packaged `.app` / `.exe` and Windows.** CI builds them (`build-check.yml` on `excellence` or by hand, `release.yml` from a `v*` tag). `tests/test_verify_e2e.py` runs this script on the Windows and macOS CI jobs after a push to `test`, `main` or `excellence`.

## 4. Report

Report only what the output in this turn shows:

```
Verify, <date>, commit <sha>
verify_e2e: PASSED (<number of PASS lines> checks) | FAILED: <the FAIL lines>
Extended: <checks added for this change, and the deliberate break that failed them> | none
Not covered: <looks / live macOS dialogs / radio / packaged build, as relevant>
Verdict: PASSED | FAILED
```

If the verdict is not PASSED, the change is not done. Say what failed and fix it; don't re-run hoping for a different answer.
