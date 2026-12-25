# Wiring note: stream B (right data in every PDF)

Written 25 December 2026 by the stream B builder (Fable 5.2). `pdf_generator.py`, `preflight.py`,
`scripts/verify_e2e.py` and every existing test are untouched. Line numbers are `pdf_generator.py`
at `ea96894`.

## What already works with no wiring

These live in `generation.py` / `field_values.py`, which the app already calls:

- **B2** `format_value_tab3` prints an exact `YYYY-MM-DD 00:00:00` cell as DD/MM/YYYY in text and
  number fields. Serials are still converted only in date fields.
- **B3** `_generate_single_pdf` returns one more warning per affected field:
  `<field>: the value is stored correctly, but some letters (ễị) may print as "?"; check this PDF
  before sending it`. It goes through the existing warnings list, so the caller adds the row label
  and `app.log` gets only the count.
- **B6** `build_output_name` treats a cell as blank only when it is really blank, so "Nan" goes in
  the file name.
- **A3** tick and dropdown columns use `field_values.is_blank_choice`.

**B1, B5 and the rest of B6 do nothing until the load is wired (section 1).** Today's
`pd.read_csv` / `xl.parse` calls still turn "None" and "N/A" into blanks.

## What the readers return

`dtype=str` throughout. A cell with something in it is a `str`, exactly as typed ("None", "N/A",
"nan", "00123"). **A truly blank cell is `NaN`** (float), the same as today, so `row_is_blank`,
`find_missing_fields`, `build_output_name`, `format_value_tab3` and `preflight` keep working.
Test blankness with `data_loading.is_blank(value)` or `pd.isna`, never with `== 'nan'`.

The index label is the row's position in the file: label 0 is Excel row 2. A CSV with blank lines
above the headings gets labels starting higher, so `label + 2` is still the line Excel shows. The
app already looks rows up by label (`.loc`), and `preflight` already assumes this.

## 1. `load_data_tab3` (lines 2594 to 2637, and 2667)

Replace the read block with `data_loading.load_table`, and catch `SpreadsheetError` before the
general `except`. The full patch is in section 6; I applied it, ran the checks and reversed it.

```python
            loaded = data_loading.load_table(excel_path)
            if loaded.df is None:                       # several sheets: ask which
                chosen_sheet = self._pick_excel_sheet(loaded.sheet_names)
                if chosen_sheet is None:
                    return  # User cancelled the dialog
                loaded = data_loading.load_table(excel_path, sheet=chosen_sheet)
            self.df = loaded.df
            self._duplicate_headers = loaded.duplicate_headers
```

```python
        except data_loading.SpreadsheetError as e:
            # A plain sentence written for the teacher; holds no file contents.
            messagebox.showerror("Error", f"Failed to load data:\n{e}")
        except Exception as e:
```

`str(e)` is safe to show as it is (S2 can show it inline with no prefix). Do not log it at more
than `type(e).__name__`. The prefix is kept only because
`tests/test_loading_spreadsheets.py::test_unreadable_spreadsheet_is_reported_not_raised` asserts it.

`load_table` uses no Tk and no PyMuPDF, so S7 can run it off the main thread; `_pick_excel_sheet`
stays on the main thread between the two calls.

**Two source-text tests fail once this is applied** (they read `load_data_tab3` for `read_csv`
text that has moved). Replace them under decision 8:

| Test | Rule | Behaviour test that now guards it |
|---|---|---|
| `tests/test_data_fidelity.py::TestCsvLeadingZeroPreservation::test_csv_load_matches_excel_dtype_str` | CSV cells load as text | `tests/test_stream_b_loading.py::TestNaWordsStayText::test_values_are_text_and_leading_zeros_survive`, and `tests/test_loading_spreadsheets.py` (leading zeros through `load_data_tab3`) |
| `tests/test_gui_audit_fixes.py::TestWindowsCsvEncoding::test_csv_fallback_is_cp1252_everywhere` | cp1252 fallback for data and headings | `test_stream_b_loading.py::TestNaWordsStayText::test_cp1252_fallback_keeps_curly_quotes`, and `test_loading_spreadsheets.py::test_windows_cp1252_falls_back_and_keeps_curly_quotes` / `test_duplicate_headers_are_noticed_in_both_encodings` |

With the section 6 patch applied, those two were the only failures (580 passed) and
`verify_e2e` passed.

Behaviour changes a teacher will see after wiring:

- A file with headings and no students is refused with a message. Today it loads an empty table.
- A CSV whose rows end in a stray comma no longer shifts every value one column to the left
  (`index_col=False`). Today pandas silently uses the first column as row labels.
- An empty CSV line is a blank row, skipped by `row_is_blank` in the preview and validation, so no
  PDF is made for it and later rows keep their file line number.
- An Excel error cell (`#N/A` from a failed lookup) still loads as blank. That is openpyxl, not pandas.

## 2. Blank checks: stop comparing with the text "nan" (B6)

| Line | Now | Replace with |
|---|---|---|
| 2697 (`validate_data_tab3`) | `if pd.isna(val) or str(val).strip() == '' or str(val).lower() == 'nan':` | `if data_loading.is_blank(val):` |
| 2839 to 2841 (`show_preview_tab3`) | `val = str(raw).strip() if not pd.isna(raw) else ''` then `if val.lower() == 'nan': val = ''` | `val = '' if data_loading.is_blank(raw) else str(raw).strip()` |
| 2854 (`show_preview_tab3`) | `if pd.isna(val) or ... .lower() == 'nan':` | `if data_loading.is_blank(val):` |

Until these change, a student called "Nan" is shown as "Missing" and blank in the preview, though
the PDF and file name are already right.

## 3. Row numbers (B6): every `idx + 1`

`data_loading.excel_row_number(idx)` returns `int(idx) + 2`. Six places compute `idx + 1`:

| Where | Line | What it is | Status |
|---|---|---|---|
| `validate_data_tab3` | 2702 | `row_label = f'Row {idx+1}'` in the "missing critical fields" list | in the patch; no test encodes it |
| `show_preview_tab3` | 2870 | the "#" column of the preview table | in the patch; no test encodes it. Consider heading the column "Row" in S6, since it now starts at 2 |
| `run_generation_tab3` | 3075 | `app.log`: "Generation warnings for spreadsheet row %s" | **blocked**, see below |
| `run_generation_tab3` | 3082 | `app.log`: "Generation failed for spreadsheet row %s" | **blocked**, see below |
| `run_generation_tab3` | 3077 | `f'Row_{idx+1}'` fallback label | dead: `name_parts` is never empty. Change with the others |
| `generation.build_output_name` | `generation.py` | file name and label `Row_{idx+1}` when a row has no identifier | **blocked**, see below |

**Blocked by existing tests, left unchanged for the coordinator to decide.** I did not edit them.

- `tests/test_output_naming.py::TestRowFailuresAndTheLog::test_app_log_gets_row_numbers_only` asserts
  `'Generation failed for spreadsheet row 1: OSError'` and `'... row 2: 1'` for the first and second
  data rows. With `excel_row_number` these become 2 and 3.
- `tests/test_output_naming.py` asserts the file names `Row_1_...`, `Row_2_...` and `Row_12_...`
  (index label 11) in `test_row_with_no_identifier_at_all_is_named_by_its_position`,
  `test_no_identifier_fields_at_all_names_every_file_by_position` and
  `test_row_number_follows_the_table_index_label`, and the warning label `Row_2: no value for ...`.
  Changing `build_output_name` to `Row_{excel_row_number(idx)}` is one line in `generation.py`
  (`name_parts = [f"Row_{idx+1}"]`), but it changes the names of files teachers get, so it needs
  those four expectations changed on purpose. `preflight` and the run summary already use `+ 2`,
  so until this is decided the summary says row 3 for a file called `Row_2_...`.

## 4. Preflight hook-up (B3 and A3)

- Pass `encodable=generation.can_draw` to `preflight.run_preflight`. `can_draw(text)` is
  `undrawable_chars(text) == ''`.
- `preflight._check_cell` lists the odd letters by calling `encodable` on one letter at a time.
  pypdf judges the **whole value**: "Ştefan Ğ ő" fails as a whole although each letter passes alone.
  For such values preflight's message falls back to "unusual characters". To name them, preflight
  can call `generation.undrawable_chars(value)` instead (a change inside `preflight.py`).
- `preflight._check_cell` still uses the old blank rule for tick and dropdown fields
  (`text.lower() in ("", "nan")`), so after section 1 it would report "N/A" in a tick column as
  `bad_tick` while generation leaves the box alone. Change it to
  `field_values.is_blank_choice(raw, field.on_states)` for CheckBox/RadioButton and
  `is_blank_choice(raw, field.options)` for ComboBox/ListBox, as `generation.py` now does.

### What B3 measured

On `Evidence Application sample PDF from VCAA.pdf` (font `/Helv`, Helvetica, not embedded) and on
the test fixture form, with pypdf 7.4.0, drawn text read back with PyMuPDF:

| Value | Drawn |
|---|---|
| Łukasz Žižek | Łukasz Žižek |
| Zoë O’Brien | Zoë O’Brien |
| Nguyễn Thị Ánh | Nguy?n Th? Ánh |
| 李小龙 | ??? |
| Şule Ğ | Şule Ğ |
| Ştefan Ğ ő ı | ?tefan ? ? ı (VCAA form), ?tefan ? ? ? (fixture) |

cp1252 alone is too strict (it would warn about Łukasz). pypdf 7.4.0 draws a value when all of it
fits one of cp1250, cp1252, cp1254, cp1257 or iso8859_15, or the font's own table; otherwise it
draws "?" for each letter outside the font's own table. `undrawable_chars` is that rule without the
font's own table, which differs per form. So it can over-warn for a few symbols the VCAA form's
font happens to hold (the true minus sign "−", the ligatures "ﬁ" "ﬂ"); it did not under-warn for any value tried on
either form. Limits: a form whose text font is an embedded TrueType font follows that font instead,
and when a row also fills a tick box or single-field comb the PDF asks the viewer to redraw fields,
so some viewers (PyMuPDF among them) then draw every letter. Printing from a viewer that honours the
stored drawing still shows "?", which is why the warning says "may".

## 5. New end-to-end checks for `scripts/verify_e2e.py`

Add after section 1 is wired:

- **B1** Add a text field `Medication` to `build_form` and a `Medication` column to `HEADERS`. Give
  the three students `'None'`, `'N/A'` and `'Ibuprofen'`. In `inspect_outputs` expect
  `values['Medication']` to equal the cell exactly. Field count checks go from 7 to 8 (9 with B2).
  Today the first two come out empty.
- **B1 / A3** Change one student's `Approved` cell to `'N/A'`: expect the box not ticked and the
  existing "no value warnings (0)" check still passing.
- **B2** Add a text field `Assessed_On` (the name must not start a word with date, dob, birth, born,
  expiry, issued or due, or it is typed as a date) and a column `Assessed On` holding real date
  cells, e.g. `dt.datetime(2026, 3, 9)`. Expect `'09/03/2026'`, and add a check that
  `fields['Assessed_On'].data_type != 'date'` so the test proves the non-date path. `DOB_Day`
  staying `'21'` is already checked and proves serial-like numbers are not converted.
- **B6** Name one student `'Nan Fixture'` with identifier `Name`: expect a file starting `Nan` and
  no "no value for Name" warning.
- **B5** After the main run, set `excel_file_path` to a CSV holding only a headings line and call
  `load_data_tab3()`: expect exactly one `messagebox.showerror` whose text contains
  "headings but no rows" (or the inline message once S2 lands), and no Tk callback error.

## 6. The patch for sections 1 to 3 (applied, checked, reversed)

Covers lines 2594 to 2637, 2667, 2697, 2702, 2839 to 2841, 2854 and 2870. It leaves 3075, 3077 and
3082 alone (blocked above).

```diff
diff --git a/pdf_generator.py b/pdf_generator.py
index 4244eda..f096d0f 100644
--- a/pdf_generator.py
+++ b/pdf_generator.py
@@ -2591,50 +2591,17 @@ class BulkPDFGenerator:
                 messagebox.showerror("Error", "The PDF template has no fillable form fields.")
                 return
 
-            # Load Excel data (case-insensitive extension check)
-            chosen_sheet = None
-            if excel_path.lower().endswith('.csv'):
-                # dtype=str mirrors the Excel path — preserves leading zeros on
-                # student IDs and prevents pandas from silently re-formatting
-                # Excel-serial-style date columns.
-                try:
-                    self.df = pd.read_csv(excel_path, dtype=str, encoding='utf-8-sig')
-                except UnicodeDecodeError:
-                    # Excel on Windows writes cp1252. latin-1 never fails to
-                    # decode, but turns curly quotes (O’Brien) and dashes into
-                    # control characters that reach the PDF and the filename.
-                    self.df = pd.read_csv(excel_path, dtype=str, encoding='cp1252')
-            else:
-                with pd.ExcelFile(excel_path) as xl:
-                    sheet_names = xl.sheet_names
-                    if len(sheet_names) == 1:
-                        chosen_sheet = sheet_names[0]
-                    else:
-                        chosen_sheet = self._pick_excel_sheet(sheet_names)
-                        if chosen_sheet is None:
-                            return  # User cancelled the dialog
-                    self.df = xl.parse(chosen_sheet, dtype=str)
-
-            # Clean column names (strip whitespace, lowercase for matching)
-            self.df.columns = [str(col).strip() for col in self.df.columns]
-
-            # pandas has already de-duplicated the headers by now ('Name.1'), so
-            # re-read the raw header row to see what the teacher actually typed.
-            try:
-                if excel_path.lower().endswith('.csv'):
-                    try:
-                        raw_header = pd.read_csv(excel_path, dtype=str, header=None,
-                                                 nrows=1, encoding='utf-8-sig')
-                    except UnicodeDecodeError:
-                        raw_header = pd.read_csv(excel_path, dtype=str, header=None,
-                                                 nrows=1, encoding='cp1252')
-                else:
-                    raw_header = pd.read_excel(excel_path, sheet_name=chosen_sheet,
-                                               dtype=str, header=None, nrows=1)
-                self._duplicate_headers = self.find_duplicate_headers(
-                    list(raw_header.iloc[0]) if not raw_header.empty else [])
-            except Exception:
-                self._duplicate_headers = []   # never block a load over a warning
+            # Load the spreadsheet. data_loading keeps words like "None" and
+            # "N/A" as text, reads UTF-16 CSVs, and raises SpreadsheetError
+            # with a plain sentence when the file cannot be read.
+            loaded = data_loading.load_table(excel_path)
+            if loaded.df is None:
+                chosen_sheet = self._pick_excel_sheet(loaded.sheet_names)
+                if chosen_sheet is None:
+                    return  # User cancelled the dialog
+                loaded = data_loading.load_table(excel_path, sheet=chosen_sheet)
+            self.df = loaded.df
+            self._duplicate_headers = loaded.duplicate_headers
 
             # Create lowercase mapping for field matching
             self.column_mapping = {col.lower(): col for col in self.df.columns}
@@ -2664,6 +2631,9 @@ class BulkPDFGenerator:
 
             self._refresh_tab2_mappings()
 
+        except data_loading.SpreadsheetError as e:
+            # A plain sentence written for the teacher; holds no file contents.
+            messagebox.showerror("Error", f"Failed to load data:\n{e}")
         except Exception as e:
             messagebox.showerror("Error", f"Failed to load data:\n{str(e)}")
 
@@ -2694,12 +2664,12 @@ class BulkPDFGenerator:
 
             for display_name, col_name in critical_names.items():
                 val = row_dict.get(col_name.lower(), '') if col_name else ''
-                if pd.isna(val) or str(val).strip() == '' or str(val).lower() == 'nan':
+                if data_loading.is_blank(val):
                     row_warnings.append(display_name)
 
             if row_warnings:
                 # Use the first dynamic preview column value as row identifier
-                row_label = f'Row {idx+1}'
+                row_label = f'Row {data_loading.excel_row_number(idx)}'
                 if self._preview_columns and self._preview_columns[0].excel_column:
                     first_col = self._preview_columns[0].excel_column.lower()
                     first_val = row_dict.get(first_col, '')
@@ -2836,9 +2806,7 @@ class BulkPDFGenerator:
             for field in self._preview_columns:
                 col_key = (field.excel_column or '').lower()
                 raw = row_dict.get(col_key, '') if col_key else ''
-                val = str(raw).strip() if not pd.isna(raw) else ''
-                if val.lower() == 'nan':
-                    val = ''
+                val = '' if data_loading.is_blank(raw) else str(raw).strip()
                 dyn_values.append(val)
 
             # Skip only rows that are completely empty (trailing formatted rows
@@ -2851,7 +2819,7 @@ class BulkPDFGenerator:
             missing = []
             for display_name, col_name in critical_names.items():
                 val = row_dict.get(col_name.lower(), '') if col_name else ''
-                if pd.isna(val) or str(val).strip() == '' or str(val).strip().lower() == 'nan':
+                if data_loading.is_blank(val):
                     missing.append(display_name)
 
             if missing:
@@ -2867,7 +2835,7 @@ class BulkPDFGenerator:
             status_tag = 'warning_row' if missing else 'success_row'
 
             # Insert with dynamic values
-            values = ('', idx+1) + tuple(dyn_values) + (status,)
+            values = ('', data_loading.excel_row_number(idx)) + tuple(dyn_values) + (status,)
             item_id = self.tree_tab3.insert('', tk.END,
                 values=values,
                 tags=(row_tag, status_tag),
```

## Public functions

`data_loading`: `load_table(path, sheet=None) -> LoadResult(df, sheet_names, warnings, sheet,
duplicate_headers)`, `read_csv_table(path)`, `read_csv_header(path)`, `open_workbook(path)`,
`parse_sheet(xl, sheet)`, `read_sheet_header(xl, sheet)`, `is_blank(value)`,
`excel_row_number(idx)`, `SpreadsheetError`, plus the existing `find_duplicate_headers` and
`row_is_blank`.

`generation`: `undrawable_chars(text) -> str`, `can_draw(text) -> bool`; `format_value_tab3`,
`build_output_name` and `_generate_single_pdf` keep their signatures.

`field_values`: `is_blank_choice(raw, allowed) -> bool`, `NA_WORDS`.

`SpreadsheetError` is raised for: a password-protected workbook, a file that is not a workbook, a
damaged workbook, an `.xls` file (xlrd is not installed), an empty file, an empty sheet, headings
with no rows, a CSV row with more columns than the headings, a CSV that is not text, and a file
that cannot be opened (for example open in Excel on Windows).
