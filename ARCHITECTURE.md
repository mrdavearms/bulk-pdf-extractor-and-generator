# Architecture: Bulk PDF Generator

How the code is put together: the modules, how data moves, threads, caching, file safety and platform differences.

---

## Module overview

The entry point is `pdf_generator.py`. Most other modules have no Tk (window) code, so they can be tested without a screen.

| Module | What it holds | Uses Tk |
|---|---|:---:|
| `pdf_generator.py` | `BulkPDFGenerator` (the window and tabs) and `main()` | Yes |
| `dialogs.py` | `SchoolSetupDialog`, `TemplateNameDialog`, `FieldTypeAuditDialog` | Yes |
| `widgets.py` | `ScrollableFrame`, `StatusStrip`, `PathEntry`, `LinkLabel`, `Tooltip`, `EmptyNote`, `install_keyboard`, `shortcut_table` | Yes |
| `theme.py` | Colours, fonts, spacing, `apply_dark_theme` (the name is historical; the theme is light) | Yes |
| `markdown_renderer.py` | `MarkdownRenderer`, `load_and_render` for the in-app guide | Yes |
| `preview_renderer.py` | `PreviewRenderer`, the field preview drawn off the main thread | Yes |
| `visual_preview.py` | `VisualPreviewGenerator` and its cache, `default_cache_dir` | No |
| `pdf_analyzer.py` | `PDFAnalyzer`, `PDFPasswordProtected`, `auto_name_template` | No |
| `data_loading.py` | `load_table` and helpers that read Excel and CSV | No |
| `generation.py` | `build_output_name`, `unique_output_path`, `format_value_tab3`, `_generate_single_pdf`, `assign_export_columns` | No |
| `preflight.py` | `run_preflight` and `Finding`: the check before generating | No |
| `combed_filler.py` | `CombedFieldFiller`: one character per box | No |
| `field_values.py` | Cell value to tick box, radio button or list value | No |
| `run_summary.py` | `write_summary`: the run summary workbook | No |
| `combine_pdf.py` | `combine`: one PDF for printing | No |
| `sample_files.py` | `create_sample`: the practice form and spreadsheet | No |
| `models.py` | `PDFField`, `TemplateConfig`, `AppSettings` and their JSON files | No |
| `updates.py` | `check_for_update` and build information | No |
| `app_paths.py` | Data folder, templates folder, resource paths, `app.log` set-up | No |
| `diagnostics.py` | Error logging that records no student data | No |
| `smoke_mode.py` | Lets CI start a built app and fill a test form | Yes |

`_generate_version.py` runs at build time and writes `_version.py`.

Several functions in `generation.py` take a `self` argument because `BulkPDFGenerator` binds them as methods under their old names.

---

## Main window

Tabs, in order: **Home**, **1 Analyse Form**, **2 Map Fields**, **3 Generate PDFs**, **About**. They are built by `setup_tab0_home`, `setup_tab1_analyze`, `setup_tab2_mapping`, `setup_tab3_generate` and `setup_tab_about`. Map Fields is disabled until a form has been read.

Messages and questions are shown inside the window (status strips and inline buttons), not as message boxes. On macOS a message box can open behind the window and freeze the app.

---

## Data flow

### Reading a form

```
Choose PDF, press "Analyse Fields"
  → analyze_pdf_fields()
    → _compute_analysis()
      → PDFAnalyzer (context manager) reads every widget with PyMuPDF
      → _merge_widgets_by_name() makes one record per field name
      → _detect_combed_fields() groups character boxes
    → display_analyzed_fields()
  → FieldTypeAuditDialog ("Review field types")
  → on_field_selected() → PreviewRenderer draws the field on the page
```

If the Generate tab loads data for a form that has not been read, `_analyse_for_generate()` reads it with guessed types and offers a review button.

**Comb detection.** Only text fields can form a comb. Names matching `Field[N]`, `Field_N` or `FieldN` are grouped by base name when the numbers run in order; loose suffix names must also sit on one line. A single field with the PDF comb flag and a maximum length is a comb too.

### Loading data

```
load_data_tab3()
  → worker thread: data_loading.load_table()   (no Tk)
  → main thread: asks which sheet if there are several
  → _auto_map_fields() fills only fields with no column yet
  → validate_data_tab3(), show_preview_tab3()
  → _run_preflight_tab3() → preflight.run_preflight()
```

`data_loading` keeps words such as "None" and "N/A" as text, reads UTF-8, Windows-1252 and UTF-16 CSVs, keeps blank CSV lines so row numbers match Excel, and raises `SpreadsheetError` with a plain sentence for password-protected, damaged, `.xls`, empty and headings-only files.

### Generating

```
start_generation_tab3()
  → if the check found problems, ask "Generate anyway" / "Go back"
  → snapshot the state into a dict (ctx): paths, a copy of the DataFrame,
    selected rows, a deep copy of the fields, school, year, combine flag
  → worker thread: run_generation_tab3(ctx)
      for each row:
        generation.build_output_name()
        generation.unique_output_path()
        _generate_single_pdf()      (written to .part, then renamed)
        check for Cancel between rows
      run_summary.write_summary()     (also after a cancel)
      combine_pdf.combine()           (if asked, and not cancelled)
  → root.after → generation_complete_tab3() on the main thread
```

Only one batch can run at a time. Closing the window during a batch asks "Keep going" or "Stop and close".

---

## Threading

- **Generation** and **data loading** run on worker threads. They read only their own snapshot or arguments, and hand results back with `root.after()`.
- **PyMuPDF is not thread-safe.** `fitz.Document` is used only on the main thread, including `_get_page_image()`. `PreviewRenderer` lets only pure Pillow work (copy, draw, resize) run off-thread.
- **Preview renders** are debounced by 150 ms. A request counter (`_request_id`) makes old renders give up. A fast BILINEAR pass is followed by a LANCZOS pass.
- **The update check** runs on a daemon thread.

---

## Caching

| Tier | Where | Limit |
|---|---|---|
| Memory | `OrderedDict` of page images, least recently used dropped | 5 pages, including pages read from disk |
| Disk | PNG files in the folder from `default_cache_dir()` | 200 MB, oldest removed first (`_prune_disk_cache`) |

`default_cache_dir()` is a local folder that is not synced: under `%LOCALAPPDATA%` on Windows, `~/Library/Caches` on macOS, and `$XDG_CACHE_HOME` or `~/.cache` elsewhere.

---

## Files and safety

**Data folder** (`_resolve_data_dir`): `Documents/BulkPDFGenerator`, with fallbacks when Documents cannot be used (for example a school network's redirected folder). It holds `settings.json`, `templates/` and `app.log` (1 MB, three old copies).

**Settings and templates** are written to a temporary file and then swapped into place with `os.replace()`. `AppSettings.load()` never raises: a damaged file keeps its good values and is copied to `settings.json.bad`; an unreadable file gives defaults and is not overwritten. `TemplateConfig.load()` gives a plain message for a damaged template. Unknown keys are ignored, so files move between versions.

**Output PDFs** are written to a `.part` file and renamed. Names keep only letters, numbers, spaces, hyphens and underscores, are capped in length, and get `(1)`, `(2)` rather than overwriting.

**Logging.** `app.log` holds no student data: generation messages use row numbers only, and `diagnostics.py` records error type names and code locations, not error text.

---

## Update check and network

The app makes one kind of outbound request: `updates.check_for_update()` fetches `latest.json` from the latest GitHub release on `github.com`, and falls back to a `HEAD` request on the releases page. It never uses `api.github.com` (a whole school shares one address and would hit its limit). It runs automatically once a day, and when the teacher presses **Check for Updates** on About. `update_check_enabled` in `settings.json` turns the automatic check off. The download link is built by the app from a checked version tag. Nothing about the user or students is sent.

---

## Platforms

| | Windows | macOS | Linux (from source) |
|---|---|---|---|
| Fonts | Segoe UI | Helvetica Neue | resolved by `resolve_font_family()` |
| Open a folder or file | `os.startfile` | `open` | `xdg-open` |
| Data folder if Documents fails | `%LOCALAPPDATA%` | home folder | home folder |
| Preview cache | `%LOCALAPPDATA%` | `~/Library/Caches` | `~/.cache` |

Releases bundle Tk 8.6; `theme.FONT_SCALE` keeps text the same size on macOS.

---

## Builds and checks

- `release.yml` builds the Windows and macOS apps when a `v*` tag is pushed.
- `build-check.yml` builds both and starts each in smoke mode (`smoke_mode.py`). It publishes nothing.
- `test.yml` runs pytest on Linux, Windows and macOS.
- `scripts/verify_e2e.py` runs real batches through the window with invented students.

---

## Security notes

- Spreadsheet values are plain text for PDF fields. Nothing is run as code.
- The app has no passwords, keys or accounts.
- It reads only the files the teacher chooses, its own data folder and cache, and writes PDFs to the output folder.
