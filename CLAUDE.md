# Bulk PDF Generator: Claude Code context

This file holds what every session needs. The detail (tech stack, file tour, every architecture decision with its reason, tab overview, release workflow, dev notes) is in [docs/PROJECT_REFERENCE.md](docs/PROJECT_REFERENCE.md), moved there word for word on 11 December 2026. Put new detail there and at most one line here.

## What this is

A Python desktop app (tkinter + ttkbootstrap) that batch-fills PDF forms from spreadsheet data. It was built for VCAA Special Examination Arrangements forms but works with any PDF form. Teachers download it as a Windows `.exe` or macOS `.app` from GitHub Releases. It is a local desktop app: not a web app, and nothing deploys to Google Cloud.

## Repository, branches and releases

- The real remote is `origin` on GitHub (`mrdavearms/bulk-pdf-extractor-and-generator`). The old GitLab copy is retired and its `gitlab` remote was removed on 25 December 2026: do not add it back, push to it or sync with it.
- Work is committed and pushed to `test` continuously. A push to `main` or `test` runs only the Tests workflow (Linux, Windows and macOS); branch pushes never build binaries.
- `main` is protected by the `test` check. Authorised direct pushes print `remote: Bypassed rule violations…`, which is expected.
- Pushing a `v*` tag builds and publishes a release to teachers straight away, with no manual step.
- Before any `v*` tag, Dave opens the built app and checks the buttons, tabs and dropdowns look right (a ttkbootstrap change can restyle them with every test green). A session preparing a release stops here and asks Dave to confirm he has checked; it does not tag.
- After each release the `ci: clear release notes…` PR stays blocked for good, because GitHub won't run the required `test` check on a bot-created PR. Reset `RELEASE_NOTES.md` to the comment-only template by hand, commit (`ci:`), push test then main, and close the stuck PR.
- Link the README to the Releases page only, not to `.exe` or `.dmg` assets: direct binary links triggered GitHub's storage-abuse detection and got the account suspended.
- The teacher install instructions ("Run anyway", "Open Anyway") live in the `body:` of the Create GitHub Release step in `.github/workflows/release.yml`, not in `RELEASE_NOTES.md`. Teachers rely on them to get past the OS security prompts, so the block stays; `tests/test_release_template.py` guards it, and its `REQUIRED_PHRASES` must change with any rewording.

## Ask Dave before changing these (hard to undo once teachers have it)

- Releases: tagging, `release.yml`, the `.spec` files, `latest.json` or the update check. `scripts/hooks/block-release.sh` (wired up in `.claude/settings.json`) stops Claude creating or pushing `v*` tags, pushing to `gitlab` or changing a GitHub release; Dave runs those himself.
- What `settings.json` and the saved template `.json` files hold (`models.py` `to_dict`/`from_file`). Teachers' saved files must still load after an update.
- Any new network call. Student data never leaves the teacher's computer; the update check is the only call and sends nothing about them.

## High-risk files

A mistake in these is a security, privacy or data-loss problem, so they are never built by a Sonnet helper (Dave, 25 December 2026): `models.py`, the update-check code, `.github/workflows/`, both `.spec` files, `scripts/hooks/`, `requirements.txt`, and any code that writes to `app.log`.

## Silent traps (each fails with no error)

- `fitz.Document` is not thread-safe. `_get_page_image()` and every other PyMuPDF call stay on the main thread; only pure PIL work (`Image.copy()`, `ImageDraw`, `Image.resize()`) may run off-thread. `PreviewRenderer` enforces this boundary.
- On macOS `tkinter.messagebox.*` can open behind the main window, invisible but still modal, and freeze the app; `parent=self.root` doesn't reliably fix it. Report results inline (a status label, `results_frame_tab3`), and check any dialog change live on macOS before releasing.
- The update check uses `github.com`, not `api.github.com`: the API allows 60 unauthenticated requests an hour per IP, a whole school shares one IP, and some school filters block the API host. It GETs `latest.json` from `releases/latest/download/`, falling back to a `HEAD` on `releases/latest`.
- GitHub's download count for `latest.json` is how update checks are measured (the repo-stats dashboard reads it). Keep the file name `latest.json` and the `version` key; `tests/test_update_check.py::TestManifestIsMeasurable` guards this.
- `_ssl_contexts()` tries the system trust store first on Windows (school proxies' inspection root is only there) and certifi first elsewhere (a packaged macOS app can only use certifi). It retries with the second bundle only on `ssl.SSLError`.
- A failed update check must not use up the day's attempt: `settings.last_update_check` is written only when the check reached GitHub.
- Checkboxes and radios tick only when written as a pypdf `NameObject("/OnState")` with `auto_regenerate=True`; a plain string never ticks a box.
- `PDFAnalyzer._merge_widgets_by_name()` runs before comb detection. One `PDFField` per widget produced duplicate spreadsheet columns (`Name.1`) and broke radio filling. Only `Text` widgets can form a comb.
- Generation fills only fields with an `excel_column`. `_auto_map_fields()` fills only unmapped fields; `overwrite=True` is for an explicit user action.
- Dependencies are pinned exactly in `requirements.txt`. With `>=` floors, v2.15 to v2.17 crashed at start-up while every test passed. A ttkbootstrap bump can restyle ttk widgets with every test green, so look at the app on screen before merging one.
- With ttkbootstrap 2.x, stock tk widgets must not get `autostyle=`, `enable_global_api()` stays uncalled, and ttkbootstrap's themed tk classes (`ttk.Canvas`, `ttk.TkLabel`) stay unused; `tests/test_theme_colours.py` guards all three.
- Only Excel serials from 10000 to 2958465 (`MIN_EXCEL_DATE_SERIAL`) become DD/MM/YYYY dates, so the VCAA form's split date-of-birth boxes are never turned into 1900s dates.
- `test_data_fidelity.py` asserts that `format_value_tab3(...)` and `data_type` sit on the same source line; don't split that call.
- `app.log` holds no student data: generation messages log spreadsheet row numbers only, never names or cell values, because teachers send the file with bug reports and it often sits in a synced Documents folder (commit d28d7b8). Don't add logging that writes them; `tests/test_audit_2026_11.py::TestNoStudentDataInAppLog` guards the generation path.

## Commands

- Use `venv/bin/python`; the system Python lacks the project's dependencies. Tests: `venv/bin/python -m pytest tests/ -v`. Run the app: `venv/bin/python pdf_generator.py`.
- Before calling a change to analysis, mapping, filling, loading, generation or logging done, run the `verify` skill (`venv/bin/python scripts/verify_e2e.py`: one real batch through the app window with invented students).
- Automated tests don't start Tk, because Linux CI has no display; `tests/test_startup_smoke.py` and `tests/test_verify_e2e.py` are the exceptions (they skip without a display). Guard GUI logic with `inspect.getsource` structural tests instead.
- Local builds: `python -m PyInstaller BulkPDFGenerator.spec --clean` (Windows) or `BulkPDFGenerator_mac.spec` (macOS). CI builds both for releases.
- To review a session's work, diff against its starting commit (`git diff <base>..HEAD`): by then `HEAD` usually equals `origin/test`, so a diff against upstream is empty.
