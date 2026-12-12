---
name: verify
description: End-to-end check of a Bulk PDF Generator change before saying it is done. Use after any change to analysis (pdf_analyzer.py), mapping, field filling (field_values.py, combed_filler.py, _generate_single_pdf, format_value_tab3), data loading, generation, logging, the results panel, or a dependency bump, and whenever Dave asks to verify, check, or prove a change works. It runs one real batch through the app window with invented students, checks every output PDF and app.log, and reports the evidence. Never report such a change as done without it.
---

# Verify a change end to end

Unit and source-text tests guard each silent trap in `CLAUDE.md` on its own. `scripts/verify_e2e.py` checks that a teacher's whole path still works: Analyse a form, Load a spreadsheet, Generate, and get correctly filled PDFs with no student data in `app.log`. It runs in about 4 seconds and costs nothing.

## 1. Run it

```bash
venv/bin/python scripts/verify_e2e.py
```

Add `--keep` to keep the scratch folder (form, workbook, output PDFs, `app.log`) for a closer look. Read the exit code: 0 passed, 1 a check failed.

It uses only invented students in a fresh temp folder. Never point it, or any check, at `samples/`, a teacher's spreadsheet or `~/Documents/BulkPDFGenerator`.

## 2. What it checks

- Analysis finds all 7 fields; auto-map maps them all; `Name` and `Student_ID` are identifiers; `Date_of_Birth` is a date and the split `DOB_Day` box is not.
- Every output PDF has the right text (including a curly apostrophe and accents), a leading-zero ID, DD/MM/YYYY from an Excel serial, the split day unchanged, the dropdown value, the comb value, and a ticked or unticked checkbox.
- `app.log` contains no invented name, ID or code.
- The result showed inline in `results_frame_tab3`, with no message box, stray dialog or Tk callback error.

If the change adds a behaviour the script does not exercise (a new field type, a new column rule), extend `scripts/verify_e2e.py` in the same change, run it, and break the new behaviour once on purpose to see it fail. Don't loosen an existing check to make a change pass.

## 3. What it cannot see, so say so

- **How the window looks.** For a ttkbootstrap, Pillow or theme change, compare style dumps (memory: `project_style_fingerprint.md`) and ask Dave to look at the app on screen before merging. Screen control was declined twice; do not ask for it.
- **macOS dialogs opening behind the window.** Message boxes are patched out here. Any dialog change needs Dave to check it live on macOS.
- **Radio groups.** PyMuPDF cannot author one; `tests/test_field_types.py` covers them.
- **The packaged `.app` / `.exe` and Windows.** Those are built only by CI from a `v*` tag. `tests/test_verify_e2e.py` runs this script on the Windows and macOS CI jobs after a push to `test`.

## 4. Report

Report only what the output in this turn shows:

```
Verify, <date>, commit <sha>
verify_e2e: PASSED (19 checks) | FAILED: <the FAIL lines>
Extended: <checks added for this change, and the deliberate break that failed them> | none
Not covered: <looks / live macOS dialogs / radio / packaged build, as relevant>
Verdict: PASSED | FAILED
```

If the verdict is not PASSED, the change is not done. Say what failed and fix it; don't re-run hoping for a different answer.
