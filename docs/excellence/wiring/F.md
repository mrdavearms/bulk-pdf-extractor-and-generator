# Stream F wiring note: design system, icon, preview memory

Stream F changed only `theme.py`, `visual_preview.py`, `preview_renderer.py`, the three icon files and
their tests. Everything below is a call-site change for the coordinator to apply in Stage 2.5 / Stage 3.
Line numbers are for `pdf_generator.py` at commit 164cf90 (before Stage 1 moved code); search for the
quoted text if they have shifted.

## What already works with no call-site change

- Every `COLORS[...]` and `SPACING[...]` key and every public function in `theme.py` is still there,
  with School ledger values. `apply_dark_theme(root)` now also calls `resolve_font_family()` and
  `apply_named_fonts(root)`, so the existing call order in `main()` needs no change.
- `bootstyle='primary'` is the filled teal button, `bootstyle='outline-primary'` is the quiet
  secondary (ink text, grey edge), `bootstyle='success'` is the green "Download" button.
- `setup_treeview_tags(tree)` now also lines each heading up with its column
  (`align_treeview_headings`), so both tables get left-aligned headings as long as it is called after
  the columns are set up (it is, at lines 1757 and 3394). It also defines a new `error_row` tag.
- `font()` and `mono_font()` raise any size under 10 to 10, so the 13 `font(9...)` calls are legible now.
- Focus rings, disabled states, tick boxes, radios, tabs, text boxes, dropdowns and the progress bar
  are styled in `theme.py`.

## F3: preview cache folder (required)

`pdf_generator.py` near lines 1919 and 2030, both places:

```python
cache_dir = os.path.join(self.settings.templates_directory, '.preview_cache')
self.preview_generator = VisualPreviewGenerator(pdf_path, cache_dir)
```

becomes

```python
self.preview_generator = VisualPreviewGenerator(pdf_path, default_cache_dir())
```

with `from visual_preview import VisualPreviewGenerator, default_cache_dir` at the import (line 273).
`VisualPreviewGenerator(pdf_path)` with no second argument does the same thing; passing it explicitly
keeps the call readable.

- `default_cache_dir()` returns `%LOCALAPPDATA%\BulkPDFGenerator\preview_cache` on Windows,
  `~/Library/Caches/BulkPDFGenerator/preview_cache` on macOS, and
  `$XDG_CACHE_HOME` or `~/.cache` + `/BulkPDFGenerator/preview_cache` elsewhere. It creates nothing;
  `VisualPreviewGenerator.__enter__` makes the folder, as before.
- **Leave the old folder alone.** `~/Documents/BulkPDFGenerator/templates/.preview_cache` on teachers'
  machines must not be deleted or moved by the app: it sits in a folder that is often synced, and a
  mass delete there shows up as sync activity and can look like data loss. It holds only page images
  (up to 200 MB). The hand-over can tell Dave it is safe for a teacher to delete by hand.
- `ARCHITECTURE.md` lines 126, 238 and 321 still describe `clear_cache()`, `generate_field_preview()`
  and `.preview_cache/`; stream G should update them. Removed as dead code (zero callers, no tests):
  `VisualPreviewGenerator.generate_field_preview`, `.clear_cache`, `.get_cache_size`,
  `visual_preview.format_cache_size`, `PreviewRenderer.update_generator`.
- If `verify_e2e.py` or the smoke test should not write to the real `~/Library/Caches`, patch
  `pdf_generator.default_cache_dir` there the same way `_resolve_data_dir` is patched.

## F1: hard-coded colours to replace with names

| Where | Now | Use instead |
|---|---|---|
| line 1969 `self._tab2_banner_frame.config(bg='#eff6ff')` | blue tint | `bg=COLORS['info_bg']` |
| line 1972 `fg=C['info'], bg='#eff6ff'` | blue tint | `bg=C['info_bg']` |
| line 3054 `bg = '#eff6ff'  # light blue tint` | blue tint | `bg = C['info_bg']` |
| line 2481 `Side(style='thin', color='E0E0E3')` | openpyxl cell border in the exported workbook | leave: it is spreadsheet output, not the app's screen |

Until those three are changed, the two "info" banners on Map Fields are teal text on a pale blue
left over from the old palette (5.6:1, readable, but off-palette).

For any new banner use `theme.STATUS_COLORS[kind]` (gives `(text, background)` for
`'success' | 'warning' | 'error' | 'info'`) with plain tk widgets, or the ttk styles
`theme.STRIP_FRAME[kind]` and `theme.STRIP_LABEL[kind]`.

## F1: which style each kind of button takes

One filled teal button per screen. Everything else is the quiet outline.

| Button | Style |
|---|---|
| The one action the screen exists for: "Analyse Fields" (Tab 1 before analysis), "Load & Preview Data" / "Generate PDFs for N Records" (Tab 3), "Apply", "Save", "Load this sheet" in dialogs | `bootstyle='primary'` (`theme.BUTTON_PRIMARY`) |
| Browse, Load, Change Template, Select All, Deselect All, zoom, Export Mapping File, Skip, Open Output Folder, dialog Cancel/Skip, Check for Updates | `bootstyle='outline-primary'` (`theme.BUTTON_SECONDARY`) |
| The new Cancel button while a batch runs (S1), and any "discard" | `bootstyle='outline-danger'` (`theme.BUTTON_DANGER`); `tests/test_theme_colours.py` now allows it |
| "Download" / "Download Update" | `bootstyle='success'` (`theme.BUTTON_SUCCESS`) |

Screens that currently show two filled buttons at once, to fix in S6:

- Tab 1 after analysis: "Analyze Fields" (line 1716) and "Save Template Config" (line 1830) are both
  filled. Once a form is analysed, "Save Template Config" should be the filled one and
  "Analyze Fields" the outline (or the reverse before analysis).
- Tab 3 after loading: "Load & Preview Data" (line 3236) and "Generate PDFs for N Records"
  (line 3342) are both filled. After data loads, only Generate should be filled.

The big Generate button (52 px high against 34 px for every other control) gets its height from
call-site padding, not from the theme.

## F1: text sizes and fonts at call sites

- Replace literal sizes with the scale names: `theme.FONT_SIZE_SMALL` (10), `FONT_SIZE_BODY` (11),
  `FONT_SIZE_HEADING` (13), `FONT_SIZE_TITLE` (16), `FONT_SIZE_DISPLAY` (22).
  Off-scale calls today: `font(9...)` at lines 476, 589, 1303, 1312, 1504, 1792, 2803 to 2809, 3010,
  3230, 3488 (drawn at 10 now; write 10); `font(12, 'bold')` at 3310 and 3464 (use 13);
  `font(14, 'bold')` at 1474 (use 13 or 16); `font(18...)` at 439 and 1185 (use 16);
  `font(36)` at 1449 is the fallback diamond glyph shown only if `icon.png` is missing.
- File paths (the three path boxes, the output folder line in the results panel) can use
  `theme.mono_font(theme.FONT_SIZE_SMALL)` or the `theme.LABEL_PATH` label style.
- The Map Fields column header "Status" is cut off as "Sta" (line 2807): the column is too narrow for
  the word at 10 pt. Widen it or drop the header in S6.

## F1: colour used where it is not a status

- Line 1759: `tag_configure('date_field', foreground=COLORS['warning'])` paints date rows in the
  warning colour. A date field is not a warning. Remove the tag colour (the Data Type column already
  says "Date").
- The `combed` tag used to paint whole rows in the accent colour, which read as links. `theme.py` now
  draws them in ink; nothing to change at the call site.
- Line 3883: every ready row gets `success_row` (green text). With nine of nine rows green the colour
  says nothing. Suggest: no tag for ready rows, `warning_row` or `error_row` only for rows that need a
  look.
- Validation panel: "All records have required fields populated." is drawn in the warning colour
  (the text widget's default tag). It should be the success colour, or plain ink.
- `markdown_renderer.py` line 49: the Getting Started `h1` is drawn in `C['accent']`. Headings should
  be ink (`C['text_primary']`); teal is for the action and for links.

## Emoji and symbol status icons to replace with words

Emoji draw in the system's colour font, ignore the palette, and differ between Windows and macOS.

| Line | Now | Suggested |
|---|---|---|
| 4415 | `"❌ Generation failed — no PDFs were created"` | `"Generation failed. No PDFs were created."` in a `STATUS_COLORS['error']` strip |
| 4442 | `f"✅ {success_count} PDF(s) created"` | `f"{success_count} PDFs created"` in a success strip |
| 4444 | `f"⚠ {len(warning_details)} to check"` | `f"{n} to check"` in a warning strip |
| 4446 | `f"❌ {len(error_details)} failed"` | `f"{n} failed"` in an error strip |
| 1574 | `"✓ You're on the latest version."` | `"You're on the latest version."` |
| 2930, 2986, 3105 | `"✓" if mapped else "–"` | `"Matched"` / `"Not matched"` (also fixes the "Sta" column) |
| 2940, 2942, 3001, 3004 | `"⚠ cryptic name — check visual preview"`, `"⚠ will be blank"` | `"Check the preview: unclear field name"`, `"Will be left blank"` |
| 3060 | `f"All {total} fields mapped ✓"` | `f"All {total} fields matched"` |
| 3755, 3770, 3783, 3791, 3816 | validation lines starting `"⚠ "` | `"Check: "` |
| 3370 / 3911 / 3943 | "Sel" column showing `'Yes'` or blank | heading `"Include"`; keep `Yes` / blank |

## Heading alignment

- Both tables: no change needed (see above). If a new table is added, call
  `theme.setup_treeview_tags(tree)` after its columns are configured, or
  `theme.align_treeview_headings(tree)` on its own.
- Tk gives no style option for the 2 px inset of cell text, so heading padding is 4 px to sit over it.
  Under Tk 8.6 (the release build) check on screen that heading and cell text still line up (A10).

## Icon

`icon.png` (now 512 px, 25 KB), `icon.ico` (16 to 256, 31 KB) and `icon.icns` (200 KB) are redrawn:
a document sheet with a folded corner and a teal tick, transparent background. File names are
unchanged, so neither `.spec` file nor `release.yml` needs a change. `_load_app_icon` still scales
`icon.png` to 32, 64 and 72 px. The generator script is not in the repo.

## To check in the built app (A10, Tk 8.6)

- Text size: named fonts are now set by `apply_named_fonts` through `FONT_SCALE`, so buttons, text
  boxes, dropdowns and tabs are 11 pt (15 px on Tk 8.6 macOS). They were Tk's default 13 px. Confirm
  the built macOS app matches the dev run.
- On Windows the controls grow from Segoe UI 9 pt to 11 pt. At 150% in a 1000 px wide window the five
  tabs just fit; if Stage 3 adds a Help tab, shorten a tab label or check it still fits.
- Keyboard focus: Tab through each screen and confirm the 2 px ink ring shows on buttons, text boxes,
  dropdowns, tick boxes, radios, the tab strip and the tables.
