# Tests changed in step S2 (no message boxes)

Step S2 replaced every `messagebox.*` call in `pdf_generator.py` and
`dialogs.py` with an inline message: the status strip of the tab the teacher
is on, or a line inside the open dialog. Thirteen existing tests asserted that
a box was shown. Each was changed in one way only: the assertion that a box
was shown became an assertion that the message appears inline, with
`assert not boxes.mock_calls` (no box of any kind was opened) beside it.
Nothing else in these tests changed, and none was deleted, skipped or weakened.

Where the old box text held a full path or the library's own error text, the
inline message does not, so the wording differs; both are given below.

`app._strip_state` is the Generate tab's strip, `app._notices['analyse']` is
the Analyse tab's strip. Each is `(kind, text)`.

| # | File | Test | Old assertion | New assertion |
| --- | --- | --- | --- | --- |
| 1 | `tests/test_loading_spreadsheets.py` | `TestLoadRefusals::test_missing_pdf` | `boxes.showerror.assert_called_once_with('Error', 'Please select a valid PDF template file.')` | `app._strip_state == ('error', 'The PDF form could not be found. Choose it with Browse, then load again.')` |
| 2 | `tests/test_loading_spreadsheets.py` | `TestLoadRefusals::test_missing_spreadsheet` | `boxes.showerror.assert_called_once_with('Error', 'Please select a valid Excel data file.')` | `app._strip_state == ('error', 'The spreadsheet could not be found. Choose it with Browse, then load again.')` |
| 3 | `tests/test_loading_spreadsheets.py` | `TestLoadRefusals::test_pdf_with_no_form_fields` | `boxes.showerror.assert_called_once_with('Error', 'The PDF template has no fillable form fields.')` | `app._strip_state == ('error', 'This PDF has no fillable form fields.')` |
| 4 | `tests/test_loading_spreadsheets.py` | `TestLoadRefusals::test_unreadable_spreadsheet_is_reported_not_raised` | `boxes.showerror.call_count == 1`; title `'Error'`; message starts `'Failed to load data:\n'` | kind is `'error'`; message starts `'broken.xlsx could not be loaded. '` |
| 5 | `tests/test_output_naming.py` | `TestRowFailuresAndTheLog::test_nothing_selected_generates_nothing` | `boxes.showwarning.assert_called_once_with('No Selection', 'Please select at least one record to generate.')` | `app._strip_state == ('warning', 'No rows are selected. Click a row to select it, or press Select All, then press Generate.')` |
| 6 | `tests/test_saved_files.py` | `TestAppLoadsAV219Template::test_load_restores_every_saved_setting_onto_the_fields` | `boxes.showinfo.assert_called_once_with('Template Loaded', 'Loaded template: Sample Exam Form 2026')` | `app._notices['analyse'] == ('success', 'Loaded the template Sample Exam Form 2026. Choose your spreadsheet, then press Load & Preview Data.')` |
| 7 | `tests/test_saved_files.py` | `TestAppLoadsAV219Template::test_saving_from_the_app_writes_the_same_template_back` | `boxes.showinfo.assert_called_once_with('Saved', f'Template configuration saved to:\n{saved_path}\n\nIncludes your custom field mappings.')` | `app._notices['analyse'] == ('success', 'The template was saved as Sample Exam Form 2026.json, with your column mappings.')` |
| 8 | `tests/test_saved_files.py` | `TestAppLoadsAV219Template::test_a_template_whose_pdf_has_gone_is_an_error_and_loads_nothing` | `boxes.showerror.call_args[0][0] == 'PDF Not Found'`; `not boxes.showinfo.called` | kind is `'error'`; message holds `'was not loaded: its PDF'` and `'is no longer where it was'` |
| 9 | `tests/test_saved_files.py` | `TestAppLoadsAV219Template::test_a_damaged_template_file_is_reported_not_raised` | `boxes.showerror.call_args[0][0] == 'Error'` | kind is `'error'`; message starts `'The template was not loaded. '` |
| 10 | `tests/test_saved_files.py` | `TestAppSaveTemplateGuards::test_nothing_is_saved_before_analysis_or_without_a_name` | `boxes.showwarning.call_args[0][0] == 'No Data'`, then `== 'No Name'` | `app._notices['analyse'] == ('warning', 'There is nothing to save yet. Choose a PDF form and press Analyze Fields first.')`, then `== ('warning', 'This template has no name. Press Analyze Fields again and give it one, then save.')` |
| 11 | `tests/test_wiring_c.py` | `TestCaughtErrorsAreLoggedSafely::test_a_damaged_template_file` | `message = boxes.showerror.call_args[0][1]`; starts `'Failed to load template:\n'` | `kind, message = app._notices['analyse']`; kind `'error'`; starts `'The template was not loaded. '`. The line after it (the invented name is not in the message) is unchanged. |
| 12 | `tests/test_wiring_c.py` | `TestCaughtErrorsAreLoggedSafely::test_a_failed_template_save` | `boxes.showerror.call_count == 1` | `app._notices['analyse'] == ('error', 'The template could not be saved. Check that the templates folder can be written to, then try again.')` |
| 13 | `tests/test_gui_audit_fixes.py` | `TestTemplateLoadWithMissingPdf::test_missing_pdf_is_an_error_not_a_success` (source text) | success marker `'messagebox.showinfo("Template Loaded"'`; `"showerror"` between the existence check and it | success marker `'f"Loaded the template {self.current_template.template_name}. "'`; `"self._notify_template(\n                    'error',"` between the existence check and it |

Row 13 is the only source-text test among them. It was proved after the change
by breaking the rule (the missing-PDF message's kind set to `'success'` in
`load_template_config`), running the test, and restoring the file. It failed
with: `AssertionError: "self._notify_template(\n                    'error'," not found in 'os.path.exists(pdf_path): …`.

`scripts/verify_e2e.py` was tightened in the same step: the `refused` pass
used to allow one "Failed to load data" box per unreadable file and now allows
none, in any pass.

## Still imported

`pdf_generator.py` keeps `from tkinter import filedialog, messagebox`. Nothing
in the file calls it. It stays because `tests/_headless.py::patched_messagebox`
patches `pdf_generator.messagebox`, and about 40 tests use that to prove no
box opens. `dialogs.py` no longer imports it.
