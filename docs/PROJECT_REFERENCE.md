# Bulk PDF Generator: project reference

Detail moved word for word from `CLAUDE.md` on 11 December 2026, when that file was cut to the rules every session needs. Nothing was deleted. Add new detail here and at most one line to `CLAUDE.md`.

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| GUI | tkinter + ttkbootstrap (the app's own light theme, "School ledger", in `theme.py`) |
| PDF reading | PyMuPDF (fitz) |
| PDF writing | pypdf |
| Data loading | pandas and openpyxl (`.xlsx` and `.csv`; not `.xls`) |
| Excel export | openpyxl |
| Image processing | Pillow |
| Packaging | PyInstaller (single-file .exe) |
| Python | 3.13 (CI and release builds; local venv is 3.14) |

## Repository

| | |
|---|---|
| **Origin** | `https://github.com/mrdavearms/bulk-pdf-extractor-and-generator.git` |
| **CI/CD** | GitHub Actions (`.github/workflows/release.yml`) |

> The old GitLab copy is retired and its remote was removed on 25 December 2026. Do not add it back, push to it or sync with it.

## Source Files

| File | Purpose |
|------|---------|
| `pdf_generator.py` | Main window: tabs and the screen side of loading and generating |
| `dialogs.py` | School details, template name and field type windows |
| `widgets.py` | Scrolling pages, status strips, links, tooltips, keyboard shortcuts |
| `theme.py` | Colours, fonts, spacing |
| `data_loading.py` | Excel and CSV reading, blank test, Excel row numbers |
| `preflight.py` | The check before generating |
| `generation.py` | File names, value formatting, filling one PDF, mapping-file column names |
| `run_summary.py` | Run summary workbook |
| `combine_pdf.py` | One combined PDF for printing |
| `sample_files.py` | "Try it with a sample form" |
| `models.py` | `PDFField`, `TemplateConfig`, `AppSettings` |
| `pdf_analyzer.py` | PDF field extraction (PyMuPDF) |
| `combed_filler.py` | Character-by-character comb filling |
| `field_values.py` | Value to tick box, radio or list value (pypdf `NameObject`) |
| `visual_preview.py` | Page rendering and two-tier cache |
| `preview_renderer.py` | Debounced preview drawn off the main thread |
| `markdown_renderer.py` | Markdown to a tkinter Text widget |
| `updates.py` | Update check and build information |
| `app_paths.py` | Data, templates and resource paths; `app.log` set-up |
| `diagnostics.py` | Error logging with no student data |
| `smoke_mode.py` | Self-test of a built app, used by `build-check.yml` |
| `_generate_version.py` | Build-time: writes `_version.py` |
| `getting_started.md` | The "How it works" guide shown on the Home tab |
| `scripts/verify_e2e.py` | End-to-end run of the real window |
| `tests/` | Test suite: `venv/bin/python -m pytest tests/ -v` |

## Key Architecture Decisions

- **Thread safety**: PDF generation runs on a background thread with `copy.deepcopy()` snapshot of all shared state. UI updates via `root.after()`.
- **PyMuPDF thread safety (CRITICAL)**: `fitz.Document` is NOT thread-safe. `_get_page_image()` must ALWAYS run on the main thread. Only pure PIL operations (`Image.copy()`, `ImageDraw`, `Image.resize()`) are safe to run off-thread. `PreviewRenderer` enforces this boundary — never move PyMuPDF calls off-thread.
- **macOS modal dialogs (CRITICAL)**: the app now reports and asks inside the window. `tkinter.messagebox.*` can open BEHIND the main window on macOS — invisible but still modal — silently freezing the app. `parent=self.root` does NOT reliably fix it. For non-blocking notifications (e.g. update-check results), report inline via a status label/button, not a messagebox. Always verify a GUI dialog change live on macOS before releasing.
- **Atomic file writes**: Template configs and settings are written to a temporary file and swapped in with `os.replace()`.
- **Dual-tier caching**: Preview renders cached in memory (LRU) and on disk (PNG).
- **Cross-platform scrolling**: `wheel_units()` in `widgets.py` branches by `sys.platform`: Windows (`delta/120`), macOS (`delta`, or `delta/120` under Tk 9), Linux (`Button-4`/`Button-5`). Tk 9 trackpads send `<TouchpadScroll>`.
- **Backward-compatible persistence**: `from_json()` filters unknown keys so newer configs load in older versions.
- **Field mapping**: `PDFField.excel_column` stores the explicit Excel column name per field. `TemplateConfig.field_excel_columns` persists these as `{field_name: col_name}`. Generation fills ONLY fields with an `excel_column`; an unmapped field ("-- not mapped --" / Clear All Mappings) is left blank. `_auto_map_fields()` gives every by-name match an explicit mapping when a spreadsheet loads (before validation) and after a template load, so normal flows lose nothing. Tab 2 is the UI for viewing and editing these mappings.
- **Non-text field filling (CRITICAL)**: checkboxes/radios fill ONLY when written as a pypdf `NameObject("/OnState")` with `auto_regenerate=True` — a plain string never ticks a box. `pdf_analyzer` captures `on_states` (`widget.button_states()`) and `options` (`widget.choice_values`); `field_values.py` maps cells to values (truthy→on-state, choice validated vs options). `_generate_single_pdf` (in `generation.py`) returns a list of per-field warnings (surfaced separately from row failures); signature fields can't be auto-filled.
- **Tab lifecycle**: Tab 2 starts disabled; enabled by `analyze_pdf_fields()` after successful analysis. `_refresh_tab2_mappings()` is the single rebuild point — called after analysis, after Excel load, and after template load.
- **Tab 2 in-place updates**: `self._mapping_rows` (list of dicts, one per field) tracks widget references for `_refresh_tab2_mappings()` in-place updates. Rebuild only when field names or count change; otherwise update comboboxes/labels in-place to avoid widget churn.
- **Data directory resilience**: `_resolve_data_dir()` (in `app_paths.py`) tries `~/Documents/BulkPDFGenerator` first; falls back to `%LOCALAPPDATA%/BulkPDFGenerator` if `makedirs` fails (common on school networks with GPO-redirected Documents folders). Both `settings_file` and `templates_directory` derive from this resolved path.
- **Build version**: `_get_build_info()` (in `updates.py`) returns a 3-tuple `(commit, date, version_tag)` — `BUILD_VERSION` is baked at build time via `git describe --tags --abbrev=0`. Result cached on `self._build_info` in `__init__` to avoid duplicate subprocess calls.
- **Update check**: `check_for_update(current_version)` is a function in `updates.py` with no GUI dependency. Called from `_run_update_check()` on a daemon thread; result dispatched to `_show_update_result()` via `root.after()` — consistent with the existing thread-safety pattern.
- **Update check must NOT use api.github.com (CRITICAL)**: the API allows 60 unauthenticated requests per hour *per IP address*, and a whole school shares one public IP — on a busy morning most staff are refused and silently never learn an update exists. Some school filters also block `api.github.com` while allowing `github.com`. The check first GETs the tiny `latest.json` manifest from `github.com/<repo>/releases/latest/download/latest.json` (attached to every release by `release.yml`; `{"version": "vX.Y", "html_url": …}`). If the latest release has no manifest it falls back to a `HEAD` to `github.com/<repo>/releases/latest` and reads `resp.url`, the tag page the 302 resolves to. No quota, main domain either way.
- **The manifest fetch is how update checks are MEASURED**: GitHub counts each fetch of a release asset, and counts a HEAD to the redirect nowhere. The repo-stats dashboard/email reads `latest.json`'s download count as "update checks" (installed copies asking for a new version). Copies older than the first release that shipped the manifest still use the redirect and stay invisible, so the figure grows as people update. Keep the file name `latest.json` and the `version` key; `tests/test_update_check.py::TestManifestIsMeasurable` guards this.
- **Two CA bundles, ordered by platform**: `_ssl_contexts()` yields the system trust store and the bundled certifi file — system-first on Windows, certifi-first elsewhere. Windows school proxies inspect HTTPS with a root certificate that lives in the Windows store but *not* in certifi, so pinning to certifi alone breaks the check permanently on exactly the target machines; a packaged macOS app has no system store OpenSSL can read, so only certifi works there. `check_for_update` retries with the second bundle **only** on an `ssl.SSLError` — offline/blocked/timeout costs one timeout, not two.
- **Off switch**: `update_check_enabled` in `settings.json` stops the automatic check. There is no control on screen. The About button still checks.
- **A failed update check must not consume the day's attempt**: `_show_startup_update_result()` writes `settings.last_update_check` only when the check actually reached GitHub; `_maybe_auto_check_update()` guards repeats within one launch with `_update_check_started`. Recording the date *before* the network call (the old behaviour) meant a laptop opened before the wifi connected left the teacher un-notified for the rest of the day, and indefinitely on a network that always fails.
- **Widget merging (CRITICAL)**: `PDFAnalyzer._merge_widgets_by_name()` runs before comb detection and collapses widgets sharing a field name (radio kids, fields repeated across pages) into one record, pooling `on_states`. Emitting one `PDFField` per widget produced duplicate spreadsheet columns (which pandas mangles to `Name.1`) and broke radio filling.
- **Choice options are flattened to export values**: PyMuPDF returns `(export, display)` tuples when `/Opt` holds pairs. `PDFAnalyzer._read_options()` keeps the export value — the one the PDF stores. Unflattened tuples used to crash analysis outright.
- **Comb grouping is type-gated**: only `Text` widgets can form a comb. A horizontal row of numbered checkboxes passes the name and geometry heuristics and would otherwise be merged, writing one character per checkbox.
- **Mapping is never silently overwritten**: `_auto_map_fields()` only fills fields with no `excel_column`; `overwrite=True` is reserved for an explicit user action. `export_mapping_file()` assigns and *persists* the column names it writes, so the sheet and the app's mapping cannot disagree.
- **Generation results are reported inline** (`results_frame_tab3`), never via messagebox — see the macOS modal rule above.

## Tab Overview

| Tab | Name on screen | Purpose |
|-----|------|---------|
| 0 | Home | Three steps, sample form, last-used files, "How it works" guide |
| 1 | 1  Analyse Form | Read fields, review types, preview, export mapping file, save template |
| 2 | 2  Map Fields | Match fields to spreadsheet columns |
| 3 | 3  Generate PDFs | Load data, check rows, choose rows, create PDFs, run summary, combined PDF |
| 4 | About | Version, Check for Updates, contact |

Keyboard shortcuts are listed in `shortcut_table()` in `widgets.py`.

## Release Workflow

Releases are built by **GitHub Actions** and published to **GitHub Releases**. The `.exe` and `.app` are NOT committed to git (`dist/` is in `.gitignore`).

**GitHub compliance rule**: never link directly to binary assets (`.exe`, `.dmg`) in the README — link to the Releases *page* only. Direct binary links triggered GitHub's storage-abuse detection and caused account suspension.

### Automated release (GitHub Actions)

```bash
git tag v2.X
git push origin --tags
```

This triggers `.github/workflows/release.yml` which:
1. Builds Windows `.exe` on `windows-latest` using `BulkPDFGenerator.spec`
2. Builds macOS `.app` on `macos-latest` using `BulkPDFGenerator_mac.spec`, ad-hoc signs it, then packages as a polished `Bulk.PDF.Generator.macOS.dmg` via `create-dmg` (background image, Applications shortcut, volume icon)
3. `CFBundleVersion` / `CFBundleShortVersionString` are injected from the git tag at build time (the spec keeps placeholder values)
4. Creates a GitHub Release with both binaries and the `latest.json` update-check manifest attached

The README download badge auto-updates via shields.io — no manual step needed.

Releases are **fully automatic** — published as soon as the build completes, no manual step needed. Release notes are auto-generated from conventional commit messages since the last tag (`fix:` → **Fixed:**, `feat:` → **New:**, `perf:` → **Performance:**, etc.). `RELEASE_NOTES.md` is an optional override for custom wording.

**Gotcha — the auto-clear of `RELEASE_NOTES.md` does NOT work reliably.** After each release the workflow opens a `ci: clear release notes…` PR set to auto-merge, but GitHub won't run the required `test` check on a bot-created PR, so the PR stays **BLOCKED forever**. After each release: manually reset `RELEASE_NOTES.md` to the comment-only template, commit (`ci:`), push test → main, and close the stuck PR.

Pre-release tags (`v2.8-beta`, `v2.8-rc1`, etc.) are automatically flagged as pre-releases on GitHub and excluded from the "Latest" badge on the README.

### Release page install instructions (LOAD-BEARING — do not delete)

The teacher-facing **download links and Windows/macOS security-warning guidance** ("Run anyway", "Open Anyway", first-launch steps) live in the `body:` template of the **Create GitHub Release** step in `.github/workflows/release.yml`. They are injected into *every* release automatically — they are **not** part of `RELEASE_NOTES.md` and must never be hand-written per release.

This block is guarded by `tests/test_release_template.py`, which fails CI (the Tests workflow runs on every push to `main`/`test`) if any required phrase is removed. If you reword the instructions, update that test's `REQUIRED_PHRASES` to match. **Never delete the install-instructions block** — teachers rely on it to get past the OS security prompts.

### CI & repository facts

- **Dependencies are pinned exactly (CRITICAL)** in `requirements.txt`. With `>=` floors, v2.15-v2.17 shipped ttkbootstrap 2.x while the code still passed `autostyle=False` to plain tk widgets, so those releases crashed at start-up while every test passed. PyMuPDF 2.x adds onnxruntime, so `dependabot.yml` ignores its major bumps; ttkbootstrap and Pillow bumps arrive as normal Dependabot PRs.
- **ttkbootstrap 2.x (migrated 2026-11-01, from 1.20.4)**: importing it no longer patches stock tkinter, so `tk.Label`/`tk.Frame`/`tk.Canvas`/`tk.Text` keep the colours the code gives them and must NOT be passed `autostyle=` (stock tkinter rejects it). Never call `enable_global_api()` or use ttkbootstrap's themed tk classes (`ttk.Canvas`, `ttk.TkLabel`, ...); `tests/test_theme_colours.py` guards all three. `theme.apply_dark_theme()` registers litera's 1.x colours as the app's own theme (`bulkpdf-litera`, since the legacy `'litera'` name goes in 3.0) with `default_button='primary'`, then pins 1.x looks 2.x changed: button padding (10, 5), disabled button colours, tab text colour, readonly dropdown fill, hover border on text boxes/dropdowns, table border. Kept 2.x's own design for scrollbars (thin, no arrows) and the progress bar (thinner, rounded). A ttkbootstrap bump can restyle ttk widgets with every test still green: check the app on screen before merging one.

- **Public repo → GitHub Actions are free** on standard runners (Linux/Windows/macOS) — builds and tests cost nothing.
- **`build-check.yml`** builds and starts both apps in smoke mode on a push to `excellence` or by hand. It publishes nothing.
- **`test.yml`** (pytest) runs on every push to `main`/`test`/`excellence` and PRs to `main`/`test`, on **Linux + Windows + macOS** (the `test` job stays Linux to keep the branch-protection check name; a `test-cross-platform` matrix adds Windows/macOS). **`release.yml`** (binary build + release) runs **only on `v*` tag pushes**.
- **`main` is protected**: pushes require the `test` status check. Authorised direct pushes succeed via admin bypass and print `remote: Bypassed rule violations…` — this is expected, not an error.

## Cross-Platform Build

Both platforms are built automatically by GitHub Actions. For local builds:
- **Windows .exe**: `python -m PyInstaller BulkPDFGenerator.spec --clean` → `dist/Bulk PDF Generator.exe`
- **macOS .app**: `python -m PyInstaller BulkPDFGenerator_mac.spec --clean` → `dist/Bulk PDF Generator.app`
- **Linux**: Run from source. No packaging currently set up.

## Git LFS

**Not used and not needed.** Binaries are distributed via GitHub Releases, not stored in git history. The `.gitignore` excludes `dist/` and `build/`. The only binaries tracked in git are small PNGs (icon, app visualisation).

## Field Data Types

Fields can be typed as `text`, `number`, or `date`:
- **Text**: pass-through
- **Number**: strips trailing `.0` from whole numbers
- **Date**: converts Excel serial numbers to DD/MM/YYYY (Australian format)

The audit dialog appears after PDF analysis with smart defaults (field names with a word starting "date", "dob", "birth", "born", "expiry", "issued" or "due" → Date). Types are persisted in the template config JSON and restored on reload. Explicit user choices (including reverting a smart-guessed Date back to Text) are preserved.

Excel serial date range validation: only serials 10000–2958465 are converted (1927-05-18 to 9999-12-31; `MIN_EXCEL_DATE_SERIAL`). Smaller numbers pass through as text so a day/month/year typed into a Date-typed box (the VCAA form's split DOB boxes) is never turned into a 1900s date. `_guess_data_type()` also never marks a split date part (name contains day/month/year) as Date.

## Dev Environment

- **Python**: Use `venv/bin/python` — system `python`/`python3` doesn't have project deps. Install pytest once: `venv/bin/pip install pytest`.
- **Run tests**: `venv/bin/python -m pytest tests/ -v`
- **End-to-end check**: `venv/bin/python scripts/verify_e2e.py` (see the `verify` skill).
- **Run the app from source**: `venv/bin/python pdf_generator.py` (launches the GUI on macOS from the shell).
- **Verify GUI logic without clicking**: instantiate `BulkPDFGenerator(tk.Tk())` with `root.withdraw()`, call the handler directly, and assert widget state (`w['text']`, `w.winfo_manager()` for packed/hidden). Proves behaviour and that no modal blocks.
- **Headless method tests**: call generation/dialog methods without the GUI via `BulkPDFGenerator.__new__(BulkPDFGenerator)` (skips `__init__`). `_generate_single_pdf` only needs the `ctx` snapshot + `format_value_tab3` (staticmethod) — no `self.*`.
- **Don't instantiate Tk in automated tests** — headless CI (Linux) has no display. The exceptions build a real window and skip where Tk cannot start: `tests/test_startup_smoke.py`, `test_verify_e2e.py`, `test_smoke_mode.py`, `test_s3_home.py`, `test_s5_keyboard.py` and `test_wiring_c.py`. Guard GUI logic with `inspect.getsource` structural tests (see `test_performance.py`), e.g. assert the startup update path contains no `messagebox`.
- **Radio-button groups CAN be tested end-to-end.** `page.widgets()` yields one widget per radio *kid*, each reporting the group's field name but only its own on-state — `PDFAnalyzer._merge_widgets_by_name()` pools them into a single `PDFField` whose `on_states` holds every option (this is what makes `normalize_button_value` apply radio rather than checkbox semantics). PyMuPDF's `add_widget` cannot author a radio group, so `tests/_form_fixture.build_radio_form()` writes the PDF bytes directly.
- **Gotcha — `test_data_fidelity.py` asserts `format_value_tab3(...)` and `data_type` sit on the SAME source line** (via `inspect.getsource`); don't split that call across lines.
- **Reviewing a session's work**: this repo is committed+pushed to `test` continuously, so by review time `HEAD == origin/test` and `/security-review` (or any diff-vs-upstream) sees an empty diff. Review against the session's starting commit instead: `git diff <base>..HEAD`.
- **Performance tests**: `tests/test_performance.py` uses `inspect.getsource()` to verify structural patterns (anti-patterns absent from source) rather than flaky timing assertions. 33 tests covering threading, debounce, batch updates, throttling, dialog geometry.
- **Main class**: `BulkPDFGenerator` (not `BulkPDFApp` or similar)
- **About tab method**: `setup_tab_about()` (not `setup_tab4_about`)
- **Generation worker method**: `run_generation_tab3()` (not `generate_pdfs_worker` or similar)
- **Mocking**: patch at the module level — e.g. `patch.object(_generate_version.os.path, 'abspath', ...)` not `patch('os.path.abspath')`

## Developer

Dave Armstrong — Principal, Wangaratta High School
Email: Dave.Armstrong@education.vic.gov.au

---

## Original wording of the rewritten sections

The opening of the old `CLAUDE.md`, rewritten in the new file:

# Bulk PDF Generator — Project Context

## What This Is

A Python desktop app (tkinter/ttkbootstrap GUI) that batch-fills PDF forms from spreadsheet data. Originally built for VCAA Special Examination Arrangements forms but works with any PDF form. Distributed as a single Windows `.exe` via PyInstaller.

**This is NOT a web app. It does NOT deploy to Google Cloud.** It is a local desktop application.
