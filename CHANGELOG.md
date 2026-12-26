# Changelog

All notable changes to Bulk PDF Generator are documented here.

## [v2.20] — 2026-12-26

Changes since v2.19.

### Added

- A Home screen with three steps: choose your PDF form, choose your spreadsheet, then check and create the PDFs.
- "Try it with a sample form": a practice form and five invented students.
- A check of every row before generating, for values that will be cut off, tick boxes or list values that will not work, missing names and similar. If there are problems the app asks before going ahead.
- A run summary spreadsheet in the output folder, listing each row, its file and anything to check.
- An option to also make one combined PDF for printing.
- A Cancel button while PDFs are being made. Files already made are kept.
- If you close the window while PDFs are being made, the app asks before stopping.
- Keyboard shortcuts: Ctrl/Cmd+O for the PDF form, Ctrl/Cmd+L for the spreadsheet, Ctrl/Cmd+G or Ctrl/Cmd+Return to create the PDFs.
- Links to reuse your last form, spreadsheet and output folder.
- Your own names for the PDF files, made from headings in your spreadsheet, with an example shown as you type. Leave the box empty to keep the standard names.
- If a saved template's PDF has moved, the app looks for a form with the same name in a few likely folders and asks before using it.
- A setting to turn the daily update check off (`update_check_enabled` in `settings.json`; there is no switch on screen).

### Changed

- A new look, a new icon, and Australian spelling ("Analyse"). Tabs are Home, 1 Analyse Form, 2 Map Fields, 3 Generate PDFs and About.
- No more pop-up message boxes. Messages and questions appear inside the window. Choosing a sheet, reviewing field types and naming a template still open a small window.
- The school name and year are asked for on the Home screen and can be skipped.
- You can go straight to generating. The form's fields are read for you if you have not analysed it.
- A large spreadsheet loads without freezing the window.
- Row numbers match the row numbers Excel shows. This includes the file name used when a row has no name or number (`Row_2` is the first row under the headings).
- The update download link is built by the app from a checked version number.
- Preview pictures are cached in a local folder instead of Documents.
- Updated libraries: pypdf 7.4.0 and cryptography 51.0.1.

### Fixed

- Spreadsheets that cannot be read (old `.xls`, password-protected, damaged or empty files) now give a plain message.
- Words such as "None" and "N/A" are kept as text, and a student named Nan is no longer treated as blank.
- A real date cell in a text or number field could print as 2008-04-21 00:00:00. It now prints as DD/MM/YYYY.
- CSV files saved as UTF-16 now load.
- A CSV whose rows end in a stray comma no longer shifts every value one column.
- A spreadsheet with headings and no rows is now refused with a plain message.
- Scrolling a page with the mouse wheel no longer changes the value of a drop-down list under the pointer.
- Generate stays off while PDFs are being made, so a second batch cannot start on top of the first.
- Damaged settings and template files are handled with a plain message. A damaged settings file keeps its good values, and the original is copied to `settings.json.bad`.
- Names, numbers and other student data are kept out of `app.log`, including when the app crashes.
- The preview's memory limit now applies to pages read from its cache.
- Fields with one box per letter are now drawn with each letter in its own box. Before, viewers that show the stored drawing, such as macOS Preview, cut off the start of the value ("D'Brien" for "Zoë O'Brien"). The value saved in the PDF was always complete.
- Choosing a different spreadsheet now switches Generate off until it is loaded. Before, Generate could make PDFs from the spreadsheet loaded earlier.
- Loading a saved template or analysing another form now checks the rows again.
- A CSV row with a value beyond the last heading is refused with a message naming the row. Before, a value could be lost without warning.
- Saving a template under a name another template uses now saves "name (2)". A "/" in a name becomes "-".
- A cell holding "inf" in a date column no longer empties the check before generating.
- On a Mac, Command+Q while PDFs are being made now asks before stopping.
- On Windows, Return presses the focused button while Num Lock is on.
- The Home page no longer stays blank when its tab is shown again (Tk 8.6 on a Mac).

## [v2.15] — 2026-09-07

- **Fixed: wrong dates of birth on the VCAA form** — The form's separate day, month and year boxes were treated as whole dates, so 21/4/2008 could come out as 20 / 03 / 30/0. Day, month and year now go in exactly as typed. Re-generate and check any VCAA forms made with an earlier version.
- **Fixed: names with apostrophes from Windows spreadsheets** — A CSV saved from Excel on Windows turned O’Brien into "O?Brien" in the preview, the PDF and the file name.
- **Fixed: settings from one form leaking onto another** — With a saved template loaded, analysing a different PDF quietly applied the old template's box lengths, date types and column matches to the new form.
- **Fixed: file names said "Form" until a template was saved** — Generated PDFs are named after the form as soon as it has been analysed.
- **Fixed: loading a template whose PDF has moved** — The app said "Template Loaded" and jumped to the Generate tab with nothing loaded. It now names the missing PDF and explains how to fix it.
- **Browse buttons no longer hidden** — On the Generate tab they sat off the right edge of the window at the default size. Pages now fit the window width.
- **Mouse-wheel scrolling works everywhere on a page** — It used to work only with the pointer over empty background, not over text, buttons or boxes.
- **Main buttons stay on screen** — "Save Template Config" and "Generate PDFs" (with the progress bar and results) now sit in a bar at the bottom of their tabs instead of far down a scrolling page.
- **Clearer results after generating** — A blank PDF, or a student with no surname or first name, is now listed under "values need a quick check" instead of being reported as generated cleanly.
- **"-- not mapped --" really means blank** — A field set to not mapped (or cleared with "Clear All Mappings") is left empty in the PDF. Previously it was filled anyway whenever the field name matched a column.

## [v2.7.5] — 2026-03-20

- **Fixed: macOS dialog input** — School name, template name, and sheet picker dialogs now accept keyboard input immediately on macOS Tahoe (26).
- **Faster macOS startup** — Eliminated redundant icon loading (1.3 MB image was opened 3 times, now once). ~24% faster startup.
- **Polished macOS DMG installer** — The disk image now opens with a professional background, drag-to-Applications arrow, and volume icon.
- **Ad-hoc code signing** — The macOS app is now signed, reducing Gatekeeper warnings.

## [v2.7.4] — 2026-03-20

- **Polished macOS DMG installer** — Professional background, drag-to-Applications arrow, and volume icon.
- **Ad-hoc code signing** — macOS app is now signed, reducing Gatekeeper warnings on subsequent versions.
- **Accurate macOS version metadata** — `CFBundleVersion` is now injected from the git tag at build time instead of being hardcoded.
- **Updated Gatekeeper instructions** — Release notes now cover both the classic right-click method (macOS 14 and earlier) and the System Settings path (macOS 15+).

## [v2.7.3] — 2026-03-20

- **Fixed: "Check for Updates" failing on Mac** — The update checker now works reliably on macOS. Previously it failed with an SSL certificate error because bundled Mac apps couldn't access the system certificate store.

## [v2.7.2] — 2026-03-19

- **Fixed: "Check for Updates" failing on Mac** — SSL certificate error fix for macOS (superseded by v2.7.3 with further fixes).

## [v2.7.1] — 2026-03-17

- **Fixed: crash on first launch** — Tab 2 (Map Fields) crashed immediately on opening due to a font configuration error. All Windows and macOS users on v2.7 were affected.

## [v2.7] — 2026-03-17

- **Check for Updates** — New button in the About tab lets you check for the latest version without leaving the app.
- **Fixed: crash on launch** on some school network accounts where the Documents folder is redirected to a network drive. The app now falls back to a local folder automatically.

## [v2.6] — 2026-03-15

- **Automated CI/CD** — Windows `.exe` and macOS `.app` are now built automatically via GitHub Actions. No more manual builds.
- **Dynamic version badge** — README version badge now auto-updates from the latest release.
- **Build status badge** — README shows live build status from GitHub Actions.

## [v2.5.6] — 2026-03-10

- About tab and Excel export updated to reference GitHub (migrated from GitLab).

## [v2.5.5] — 2026-03-10

- **Tab 2: Field Mapping Editor** — Tab 2 is now a live mapping editor replacing the previous disabled placeholder. Visual mapping grid, Auto-Map All, Clear All Mappings, live status indicators, persistent mappings saved to template JSON.
- **Tab 3 warning** — Validation now flags fields that have no mapping and won't auto-match any Excel column, with a prompt to fix them in Tab 2.

## [v2.5.4] — 2026-03-09

- **Security patch** — Upgrades pypdf 6.7.1 to 6.8.0, patching 4 Dependabot security advisories (infinite loop, RAM exhaustion, inefficient decoding).

## [v2.5.3] — 2026-03-09

- Windows release for v2.5 features.

## [v2.5] — 2026-03-09

- **Smart field type detection** — date/dob/birth fields auto-typed as Date.
- **Field Type Audit dialog** — Review and override field types after PDF analysis.
- **Date conversion** — Excel serial dates converted to DD/MM/YYYY (Australian format).
- **Number formatting** — Whole numbers strip trailing `.0`.
- **Combed field improvements** — Single-field detection, truncation handling.

## [v2.1] — 2026-02-22

- **Multi-sheet Excel support** — Sheet picker dialog for Excel files with multiple sheets.
- Atomic file writes for crash-safe settings and configs.
- LRU page cache for PDF preview.
- Fixed combed-field sequential detection and file-handle leak in preview renderer.

## [v2.0] — 2026-02-22

- Initial release of Bulk PDF Generator as a Windows executable.

[v2.7.5]: https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/releases/tag/v2.7.5
[v2.7.4]: https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/releases/tag/v2.7.4
[v2.7.3]: https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/releases/tag/v2.7.3
[v2.7.2]: https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/releases/tag/v2.7.2
[v2.7.1]: https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/releases/tag/v2.7.1
[v2.7]: https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/releases/tag/v2.7
[v2.6]: https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/releases/tag/v2.6
[v2.5.6]: https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/releases/tag/v2.5.6
[v2.5.5]: https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/releases/tag/v2.5.5
[v2.5.4]: https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/releases/tag/v2.5.4
[v2.5.3]: https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/releases/tag/v2.5.3
[v2.5]: https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/releases/tag/v2.5
[v2.1]: https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/releases/tag/v2.1
[v2.0]: https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/releases/tag/v2.0
