# Wiring note: stream E

Four new modules, none of which imports Tk, logs or touches the network. Nothing calls them yet.

## Threads

| Function | Thread |
|---|---|
| `run_preflight` | any (pandas only) |
| `write_summary` | any; fine on the generation worker |
| `combine` | any (pypdf only); fine on the generation worker |
| `create_sample` | **main thread only** (uses PyMuPDF) |

## Privacy

`Finding.message`, the summary rows, output file names and exception text from these calls can all hold
student data. Show them on screen or put them in the output folder; never write them to `app.log`.
Log at most `type(e).__name__`.

## `run_preflight`

`run_preflight(df, fields, *, output_names=None, encodable=None, format_value=None) -> list[Finding]`

`format_value` is an addition to the planned signature. **Pass it**, or date-typed fields are not
checked at all (neither date nor length).

Call from `validate_data_tab3`, or a Check button on Tab 3:

| Parameter | Value |
|---|---|
| `df` | `self.df`, or `self.df.loc[selected_indices]` to check only ticked rows. Row numbers come from the index label (label + 2), so keep the index; never `reset_index()`. |
| `fields` | `self.analyzed_fields`, after `_auto_map_fields()` and the field-type dialog. Identifiers are the fields with `is_critical`. |
| `format_value` | `self.format_value_tab3` (or stream B's `generation.format_value`). |
| `encodable` | stream B's B3 test for the form's font, as `str -> bool`. Omit for the cp1252 default. |
| `output_names` | one name per row of the `df` passed, same order; `''` for a row that will not be generated. `None` skips the check. |

Output names must come from the same code generation uses. That is inline in `run_generation_tab3`
today (identifiers, template, school, year, 120-character cap); stream B's `build_output_name` should
replace it for both callers. Pass the name **before** the `(n)` suffix is added.

Row numbers assume the data rows follow the header with no skipped lines. `read_csv` skips blank
lines by default, so CSV row numbers are only right once A3's `skip_blank_lines=False` is wired.

Severities and codes:

| Code | Severity | Meaning |
|---|---|---|
| `too_long` | error | comb field would be cut off |
| `bad_tick` | error | checkbox or radio would be left unticked |
| `bad_choice` | warning | dropdown value not in the list (generation still writes it) |
| `bad_date` | warning | date field will print the text as typed |
| `cannot_draw` | warning | characters outside what the font can draw |
| `duplicate_filename` | warning | `(n)` will be added |
| `missing_identifier` | warning | identifier blank or not mapped |

Findings are sorted by row, then field name. Wholly blank rows are ignored.

## `write_summary`

`write_summary(output_dir, rows, *, template_name, generated_at) -> str`

In `run_generation_tab3`, collect one dict per selected row inside the loop, then call after the loop:

| Key | Value |
|---|---|
| `row` | `idx + 2` (Excel row number; the app's `Row_{idx+1}` label is the data-row count, not this) |
| `identifier` | `'_'.join(name_parts)` |
| `status` | `'failed'` in the `except`; else `'check'` if `row_warnings`; else `'created'`. `'skipped'` for selected rows not reached after Cancel. |
| `file` | `os.path.basename(output_path)`, not `filename`, which lacks the `(n)` suffix. `''` if failed or skipped. |
| `note` | `'; '.join(row_warnings)`, or `str(e)` for a failure, else `''` |

`output_dir=output_folder`, `template_name=ctx['template_name']`, `generated_at=datetime.now()`.
Wrap in `try` so a summary that cannot be written does not report the batch as failed. An unknown
status raises `ValueError`. Returns the path written (never overwrites).

The loop returns early when the window is closing; decide whether a summary is still wanted then.

## `combine`

`combine(pdf_paths, out_path) -> str`

After the loop: `pdf_paths` = the `output_path` of each row that succeeded, in order;
`out_path = os.path.join(output_folder, f"{safe_template} - all for printing.pdf")`.
Skip when the list is empty (it raises `ValueError`). Use the returned path: it gains `(1)` rather
than overwrite. Field names inside the combined file are `s0.<name>`, `s1.<name>`, so it is for
printing, not for re-reading by field name. The `.pdf` name must not be fed back in as a template.

It runs `compress_identical_objects()` five times, not once: each pass only merges one level, and one
call left a shared image copied into every student's page.

## `create_sample`

`create_sample(folder) -> (pdf_path, xlsx_path)`

For "Try with sample": on the main thread, pass a folder inside the app's data folder (for example
`os.path.join(data_dir, "Sample")`), set `pdf_template_path` and `excel_file_path` to the returned
paths, then analyse and load as usual. Every call writes a new pair and never overwrites, adding
`(1)`, `(2)`, so an edited sample is kept. Headings match field names with spaces for underscores,
so Auto-Map maps all six. Suggested identifiers: `First_Name`, `Last_Name`.
