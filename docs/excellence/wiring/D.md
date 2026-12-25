# Wiring note: stream D, part 1 (workflows and smoke mode)

Written 25 December 2026 by the stream D builder (Fable 5.2). Part 1 covers D3, D4 and D6.
`pdf_generator.py` was not edited; the two changes it needs are below.

## Do this before the first push of `excellence` that includes `build-check.yml`

`build-check.yml` runs on every push to `excellence`. Until `main()` is wired, the built app
ignores `BULKPDF_SMOKE_DIR`, opens its normal window and never exits, so both build-check
jobs fail after 180 seconds with "The app did not exit". That failure is correct, but an
unwired build is also a `v2.19`-versioned app on a CI runner, so its 2-second automatic
update check would fetch `latest.json` and add to the install count. Wire first, then push.

## 1. `pdf_generator.main()`

Add `import smoke_mode` with the other top-level imports (a plain import, so PyInstaller
bundles the module with no `.spec` change). Then, in `main()`, replace the last two lines:

```python
    app = BulkPDFGenerator(root)
    root.mainloop()
```

with:

```python
    if smoke_mode.requested():
        # Build check only (BULKPDF_SMOKE_DIR is set): fill one invented form,
        # write a marker and exit. Never returns.
        smoke_mode.run(root, BulkPDFGenerator)

    app = BulkPDFGenerator(root)
    root.mainloop()
```

Keep it after `apply_dark_theme(root)` and the Windows icon block, so the smoke run builds
the window exactly as a teacher's launch does. `run()` takes the class, not an instance: it
has to redirect the data folder before `BulkPDFGenerator.__init__` runs.

If stream C adds crash hooks to `main()`, install them before this block. `run()` replaces
`root.report_callback_exception` for the length of the smoke run (a Tk callback error fails
the run as `SmokeTkCallbackError`).

## 2. `BulkPDFGenerator._maybe_auto_check_update`

`smoke_mode.run()` already replaces this method with a no-op before the window is built, so
the scheduled `root.after(2000, self._maybe_auto_check_update)` does nothing. Add a second
guard in the method itself, so the skip does not depend on that patch surviving a refactor.
First lines of the method body, before the `_closing` check:

```python
        if smoke_mode.requested():
            return  # build check: never count as an installed copy checking for updates
```

If D2 moves the automatic check into `updates.py`, put the same guard wherever the network
call is started automatically. The manual "Check for updates" button needs no guard: smoke
mode never presses it.

## What smoke mode relies on in the app (tell stream D if any of these change)

`smoke_mode.execute()` drives the app the way `scripts/verify_e2e.py` does. It uses:

- a module-level `_resolve_data_dir()` reachable from the module `BulkPDFGenerator` is
  defined in (it is replaced in every loaded module that holds the same function, so moving
  it to `app_paths.py` and importing it back is fine). If it is missing, or `app.settings_file`
  ends up outside the scratch folder, the run fails as `SmokeDataDirNotRedirected`;
- `app.pdf_template_path`, `app.excel_file_path`, `app.output_dir_path` (StringVars);
- `app.analyze_pdf_fields()`, `app.load_data_tab3()`, `app.start_generation_tab3()`;
- `app.generation_complete_tab3(success_count, output_folder, error_details, ...)`;
- `app._close_preview_generator()` and `app._closing`;
- the field-type dialog being a class named `FieldTypeAuditDialog` with `on_apply()`.

Stage 3 note: any **new** modal window at start-up or during Analyse, Load or Generate (for
example the first-run school prompt) fails the smoke run as `SmokeUnexpectedDialog`, and any
`messagebox.*` call fails it as `SmokeMessageBoxShown`. Either skip that prompt when
`smoke_mode.requested()` is true, or teach `answer_dialog` in `smoke_mode.py` to answer it.
Modules must call `messagebox.showerror(...)` through the module (not
`from tkinter.messagebox import showerror`), or the replacement will not catch the call.

## Interface

```python
smoke_mode.ENV_VAR                      # 'BULKPDF_SMOKE_DIR'
smoke_mode.requested(environ=None)      # True when the variable names an existing folder
smoke_mode.smoke_dir(environ=None)      # that folder, or None
smoke_mode.run(root, app_class)         # runs the check, writes the marker, exits 0 or 1
smoke_mode.execute(root, app_class, folder, watchdog_ms=60_000)   # returns None or the failure
smoke_mode.write_marker(folder, error=None)   # smoke-ok.txt, or smoke-failed.txt (type name only)
```

Inside the folder it writes `appdata/` (settings.json, app.log), `output/` (three PDFs),
`Fixture Form.pdf`, `fixture students.xlsx` and one marker. Limits: a main-loop watchdog at
60 seconds and a thread timer at 75 seconds that exits the process even if the main loop is
stuck. It imports nothing that can reach the network.

## Not tested, and why

**The `release` job in `release.yml` has not been run and cannot be**: it only runs when a
`v*` tag is pushed, which only Dave does. What stands in for a run:

- `tests/test_workflows.py` parses all three workflow files on every push;
- each changed shell script was compared with the old one: with the tag filled in, the text
  is identical, and the pre-release and manifest steps were run both ways with the same output;
- `build-check.yml` exercises the two build jobs' steps (install, bake version, PyInstaller,
  code sign, create-dmg, rename) on real runners once `excellence` is pushed. It has not run
  yet either: nothing was pushed.

Residual risk at the next tag: a pinned action hash behaving differently from the moving tag
it replaced (each hash is what that tag pointed to on 25 December 2026, so this is the same
code a release that day would have used), or the release job needing a permission beyond
`contents: write` and `pull-requests: write` (it has exactly the two it had before). If the
release job fails, nothing is published; fix and push a new tag. Watch the first tagged run.

Also not covered by the build check: the "Inject version into mac spec" step (needs a tag)
and anything about how the app looks.

## Other things to know

- `test.yml` now installs `pyyaml==6.0.3` beside pytest, because `tests/test_workflows.py`
  parses YAML. It is a test-only tool and is not in `requirements.txt`, so it is not shipped.
- `.github/dependabot.yml` is unchanged: its `github-actions` entry updates hash-pinned
  actions and the `# vX.Y.Z` comment together.
- D5 (spec trims) is cut by amendment A5; the `.spec` files were not touched.
