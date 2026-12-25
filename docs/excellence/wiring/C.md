# Wiring note: stream C (start-up and crash capture) and stream D, part 2 (D1, D2)

Written 25 December 2026 by the stream C builder (Fable 5.2). Changed: `models.py`, `app_paths.py`,
`updates.py`, new `diagnostics.py`, new tests `tests/test_stream_c_*.py` and `tests/test_stream_d_updates.py`.
`pdf_generator.py` was not edited. Line numbers are for `pdf_generator.py` at commit ea96894; search
for the quoted text if they have shifted.

**Every replacement below was applied to a scratch copy of the tree and checked there:** the full
test suite passed with no existing test edited, and `scripts/verify_e2e.py` ended `verify_e2e: PASSED`.
Until the wiring is applied nothing in the app's behaviour changes except what is listed next.

## What already works with no call-site change

- **D1.** `check_for_update` never returns a link taken from the download. The tag must match
  `v<digits>(.<digits>){0,3}(-<letters, digits, dots>)?` (at most 40 characters) and the link is
  built as `<repo>/releases/tag/<tag>`. A manifest link that is not exactly that page, or a
  redirect that landed somewhere else, gives `<repo>/releases/latest`. A manifest whose `version`
  is not a release tag is treated like a manifest with no tag: the HEAD fallback is asked.
- **C1 for templates.** `TemplateConfig.from_file` raises `TemplateLoadError` (a `ValueError`) for a
  list, `null`, an empty or cut-short file, missing keys or wrong value types. The existing
  `except Exception` in `load_template_config` already shows it; step 6 makes the wording plain.
- `AppSettings.from_file` no longer raises on `[]`, `null`, UTF-16 or cp1252 files (it did: the app
  would not open), and no longer returns `None` in a text field.

## Decisions the coordinator should know about

1. **A new settings field is written to `settings.json` only once it differs from its default.**
   `tests/test_saved_files.py::TestAppSettingsRoundTrip::test_to_json_holds_every_field` asserts the
   exact six keys v2.19 wrote. Writing the five new keys always would break that test, and the
   brief says not to edit existing tests. Leaving a default out keeps the test true and means a
   file is byte-for-byte v2.19's until a new setting is used. If you would sooner write all eleven
   keys always, delete the four-line loop at the top of `AppSettings.to_json` and update that test
   and `test_a_new_field_is_written_only_once_it_is_used`.
2. **The per-row log line stays as it is** (`type(e).__name__` only).
   `tests/test_output_naming.py::TestRowFailuresAndTheLog::test_app_log_gets_row_numbers_only`
   asserts its exact text, so it cannot gain frame lines without editing that test.
3. **Template files with wrong value types are refused, not half-loaded.** A template whose
   mapping silently dropped would fill PDFs wrongly. Every template the app has ever written has
   the right types; only a hand-edited file is affected.

## Rules for any code that logs or saves

- **Never pass a caught error to the logger.** No `logger.exception(...)`, no `exc_info=`, no
  `str(e)`. Use `crash_summary = diagnostics.safe_summary(e)` and log `crash_summary`. Put the
  summary in a local first: `tests/test_audit_2026_11.py` fails any `logger.` call whose
  arguments read a variable named `e`, `exc`, `value`, `row`, `filename` and so on.
- **Never log `str(TemplateLoadError)`, `LoadOutcome.bad_copy` or any path.** Log `.detail`
  (key names and type names only). `user_message` / `message` are for the screen.
- **Every settings save goes through `settings.save_to_file(path)`** and treats `False` or
  `OSError` as "not saved". It returns `False`, writing nothing, when the settings file could not
  be opened at start-up (`settings.save_blocked`), so the daily update check cannot write defaults
  over a teacher's real file. Save call sites today: `load_settings` (step 3),
  `prompt_school_setup` (step 4), `_show_startup_update_result` (line 732, already inside
  `try/except OSError`; no change needed). Stage 3 adds more (last paths, `school_prompt_shown`,
  the update switch): same rule, and never build an `AppSettings` afresh to save it (the block
  and the session-only templates folder live on the loaded object).
- **Never attach a handler to the root logger or to `pypdf`'s.** `_setup_app_logging` attaches
  its one handler to `bulk_pdf_generator` only, so library loggers cannot reach app.log (they
  propagate up to the root, never sideways). Nothing about its configuration had to change for
  that; `tests/test_stream_c_logging.py::TestLibraryLoggersStayOut` now guards it.

## Call-site changes in `pdf_generator.py`

### 1. Imports

`import diagnostics` must be a plain top-level import so PyInstaller bundles the new module with no `.spec` change. `import smoke_mode` is stream D's line (wiring/D.md); it is shown here because step 11 uses it. Add it once.

Find (line 36):

```python
from app_paths import get_resource_path, _resolve_data_dir, _setup_app_logging
```

Replace with:

```python
from app_paths import (
    get_resource_path, _resolve_data_dir, _setup_app_logging, app_logger,
    usable_templates_dir,
)
import diagnostics
import smoke_mode
```

Find (line 42):

```python
from models import PDFField, TemplateConfig, AppSettings
```

Replace with:

```python
from models import PDFField, TemplateConfig, TemplateLoadError, AppSettings
```

### 2. C2 and C1: `__init__` order (logging first, then settings, then the templates folder)

This replaces the bare `os.makedirs`, which raised on `templates_directory: null`, an empty value, a dead network path or a path from the teacher's other computer, and stopped the app opening. `_resolve_data_dir` is still called through this module's global, as the smoke and end-to-end tests need. On Windows `_templates.path` differs from the Documents default only by a slash, so `reason` (not a string compare) decides whether to log.

Find (line 111):

```python
        _data_dir = _resolve_data_dir()
        self.settings_file = os.path.join(_data_dir, 'settings.json')
        self.settings = self.load_settings()

        # If templates_directory still points to the Documents default, remap it to
        # the resolved data dir (covers the fallback case transparently).
        _docs_default = os.path.expanduser("~/Documents/BulkPDFGenerator/templates")
        if self.settings.templates_directory == _docs_default:
            self.settings.templates_directory = os.path.join(_data_dir, 'templates')

        # Ensure templates directory exists
        os.makedirs(self.settings.templates_directory, exist_ok=True)

        self.logger = _setup_app_logging(_data_dir)
        self.logger.info("BulkPDFGenerator started (build %s)", _version_tag)
```

Replace with:

```python
        _data_dir = _resolve_data_dir()

        # Logging first, so a failure in anything below is on record.
        self.logger = _setup_app_logging(_data_dir)
        self.logger.info("BulkPDFGenerator started (build %s)", _version_tag)

        self.settings_file = os.path.join(_data_dir, 'settings.json')
        self.settings = self.load_settings()

        # A templates folder that exists: the saved one, or <data dir>/templates
        # when the saved one is the Documents default or cannot be used today.
        # Never raises. The saved folder stays what is written to settings.json.
        _templates = usable_templates_dir(self.settings.templates_directory, _data_dir)
        if _templates.path != self.settings.templates_directory:
            self.settings.use_templates_directory_for_session(_templates.path)
        if _templates.reason in ('fallback', 'temporary'):
            self.logger.warning(
                "Saved templates folder could not be used; using a %s folder this session",
                _templates.reason)
```

### 3. C1: `load_settings`

`self.logger` now exists before this runs (step 2). `tests/test_saved_files.py::TestAppLoadsAndCreatesSettings` passes unchanged with this body. `self.settings_load_status` is there for Stage 3 to show an inline notice (never a message box at start-up): for `'repaired'`, "Some settings could not be read and were reset. The old file was kept as settings.json.bad"; for `'unreadable'`, "Settings could not be opened, so changes will not be saved this time".

Find (line 221):

```python
        """Load app settings or create defaults."""
        if os.path.exists(self.settings_file):
            return AppSettings.from_file(self.settings_file)
        else:
            # Create default settings
            settings = AppSettings.get_defaults()
            os.makedirs(os.path.dirname(self.settings_file), exist_ok=True)
            settings.save_to_file(self.settings_file)
            return settings
```

Replace with:

```python
        """Load app settings or create defaults. Never raises.

        A damaged file keeps its valid values and is copied to settings.json.bad
        first; a file that cannot be opened right now gives defaults that refuse
        to save, so the real file is not replaced (see AppSettings.load).
        """
        outcome = AppSettings.load(self.settings_file)
        self.settings_load_status = outcome.status   # 'ok' | 'missing' | 'repaired' | 'unreadable'
        if outcome.status in ('repaired', 'unreadable'):
            self.logger.warning("Settings %s: %s", outcome.status, outcome.detail)
        if outcome.status in ('missing', 'repaired'):
            # First run, or write the repaired values back (the original is in .bad).
            try:
                outcome.settings.save_to_file(self.settings_file)
            except OSError:
                pass  # read-only data folder: carry on with what is in memory
        return outcome.settings
```

### 4. C1: the school prompt's save (save call site 2 of 3)

`save_to_file` now returns `False` when saving is blocked for the session, and it could already raise `OSError` here with nothing catching it.

Find (line 241):

```python
            self.settings.school_name = dialog.result_name
            self.settings.school_year = dialog.result_year
            self.settings.save_to_file(self.settings_file)
            self.update_status(
                f"School set: {dialog.result_name} ({dialog.result_year})", 'success'
            )
```

Replace with:

```python
            self.settings.school_name = dialog.result_name
            self.settings.school_year = dialog.result_year
            try:
                saved = self.settings.save_to_file(self.settings_file)
            except OSError:
                saved = False
            if saved:
                self.update_status(
                    f"School set: {dialog.result_name} ({dialog.result_year})", 'success'
                )
            else:
                self.update_status(
                    "School set for this session only (settings could not be saved)", 'warning'
                )
```

### 5. D2: the off switch in `_maybe_auto_check_update`

`_should_check_for_update` gained an optional third argument; the two-argument form still means "on". `tests/test_auto_update.py` passes unchanged (it needs both `_should_check_for_update` and `last_update_check` in this method's source). `_run_update_check` (the button) is not changed and ignores the switch.

Find (line 709):

```python
        if not _should_check_for_update(self.settings.last_update_check, today):
            return
```

Replace with:

```python
        if not _should_check_for_update(self.settings.last_update_check, today,
                                        self.settings.update_check_enabled):
            return
```

### 6. C3: load template `except` (showed a dialog, logged nothing)

`TemplateConfig.from_file` now raises `TemplateLoadError` (a `ValueError`) for every damaged shape, with plain words in `user_message` and no path. The second `except` keeps the old behaviour for anything else and adds the log line.

Find (line 1081):

```python
        except Exception as e:
            self.update_status(f"Failed to load template", 'error')
            messagebox.showerror("Error", f"Failed to load template:\n{str(e)}")
```

Replace with:

```python
        except TemplateLoadError as error:
            # error.detail holds key names only; str(error) holds the file's path.
            self.logger.warning("Template not loaded (%s): %s", error.kind, error.detail)
            self.update_status(f"Failed to load template", 'error')
            messagebox.showerror("Error", f"Failed to load template:\n{error.user_message}")
        except Exception as e:
            crash_summary = diagnostics.safe_summary(e)
            self.logger.error("Load template failed: %s", crash_summary)
            self.update_status(f"Failed to load template", 'error')
            messagebox.showerror("Error", f"Failed to load template:\n{str(e)}")
```

### 7. C3: analyse `except` (showed a dialog, logged nothing)

Find (line 1248):

```python
        except Exception as e:
            self._close_preview_generator()  # Guarantee cleanup on error
            self.update_status(f"Analysis failed: {str(e)}", 'error')
```

Replace with:

```python
        except Exception as e:
            crash_summary = diagnostics.safe_summary(e)
            self.logger.error("Analyse PDF failed: %s", crash_summary)
            self._close_preview_generator()  # Guarantee cleanup on error
            self.update_status(f"Analysis failed: {str(e)}", 'error')
```

### 8. C3: `logger.exception("Zoom render failed")`

`logger.exception` writes the exception's message and the full paths of every frame.

Find (line 1387):

```python
        except Exception:
            # Windowed .exe has no console, so a print() would be lost.
            # Route to the rotating log file like all other diagnostics.
            self.logger.exception("Zoom render failed")
```

Replace with:

```python
        except Exception as error:
            # Windowed .exe has no console, so a print() would be lost.
            # Route to the rotating log file like all other diagnostics.
            crash_summary = diagnostics.safe_summary(error)
            self.logger.error("Zoom render failed: %s", crash_summary)
```

### 9. C3: load data `except` (showed a dialog, logged nothing)

pandas and openpyxl messages quote cell values and the file's path, so only the summary may be logged.

Find (line 2667):

```python
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load data:\n{str(e)}")
```

Replace with:

```python
        except Exception as e:
            crash_summary = diagnostics.safe_summary(e)
            self.logger.error("Load data failed: %s", crash_summary)
            messagebox.showerror("Error", f"Failed to load data:\n{str(e)}")
```

### 10. C3: `logger.exception("Generation batch failed")`

The words `Generation batch failed` must stay inside a `self.logger.<level>(...)` call: `tests/test_audit_2026_11.py::TestNoStudentDataInAppLog` looks for them there.

Find (line 3104):

```python
            err_msg = str(e)  # Capture before 'e' goes out of scope (PEP 3110)
            self.logger.exception("Generation batch failed")
```

Replace with:

```python
            err_msg = str(e)  # Capture before 'e' goes out of scope (PEP 3110)
            crash_summary = diagnostics.safe_summary(e)
            self.logger.error("Generation batch failed: %s", crash_summary)
```

### 11. C3: hooks in `main()`

Install before the Windows block so even a failure creating the window is caught. `app_logger()` is the same object `_setup_app_logging` later gives its file to, so the hooks can be installed before the data folder is known. Stream D's `if smoke_mode.requested(): smoke_mode.run(root, BulkPDFGenerator)` block stays where D.md puts it (after the icon block); `smoke_mode.run` swaps `root.report_callback_exception` for its own during a build check, which is what D.md expects.

Find (line 3216):

```python
def main():
    # On Windows, set the AppUserModelID BEFORE creating any windows.
```

Replace with:

```python
def main():
    # Crash capture before anything else. The hooks write type names and code
    # locations only (diagnostics.py), so app.log stays free of student data.
    diagnostics.install(app_logger())
    if not smoke_mode.requested():
        # Open app.log now, so a failure while building the window is on record.
        # (A build-check run opens its own log in its scratch folder instead.)
        _setup_app_logging(_resolve_data_dir())

    # On Windows, set the AppUserModelID BEFORE creating any windows.
```

Find (line 3230):

```python
    root = tk.Tk()

    # Force window to front on launch
```

Replace with:

```python
    root = tk.Tk()
    # Tk reports errors in button commands and after() callbacks here, not
    # through sys.excepthook.
    root.report_callback_exception = diagnostics.tk_callback_handler(app_logger())

    # Force window to front on launch
```

## Not wired here: left for Stage 3

- **Two more `except` blocks show a dialog and log nothing**: export mapping (line 1678) and save
  template (line 1772). Same two lines as step 7, with `"Export mapping failed: %s"` and
  `"Save template failed: %s"`.
- **Tell the teacher about a callback error.** `diagnostics.tk_callback_handler(logger, on_error=f)`
  calls `f('KeyError')` (the bare type name, nothing else) after logging. Once the status strip
  exists: `root.report_callback_exception = diagnostics.tk_callback_handler(app.logger,
  on_error=lambda name: app.update_status(f"Something went wrong ({name}). Details are in app.log.", 'error'))`
  after `app = BulkPDFGenerator(root)`.
- **A moved PDF.** `TemplateConfig.load(filepath, look_in=[...])` never raises and returns
  `TemplateLoadOutcome(template, status, detail, message, pdf_path)` with status `'ok'`,
  `'pdf_moved'`, `'missing'`, `'damaged'` or `'unreadable'`. For `'pdf_moved'` the template is
  returned and `pdf_path` is a PDF with the saved file name found beside the template or in a
  `look_in` folder, else `''`. The stored `pdf_path` is never changed by loading. Stretch 2 ("find
  a moved PDF") can offer `outcome.pdf_path`; the current "PDF Not Found" block needs no change.
- **The new settings** (`update_check_enabled`, `last_pdf_path`, `last_data_path`,
  `last_output_dir`, `school_prompt_shown`) exist and load; nothing sets them yet.
- **Start-up time on a dead network path.** `usable_templates_dir` tries the saved folder once.
  On Windows, `os.makedirs` on a server that is not there can wait many seconds before failing.
  It no longer stops the app, but the window appears late. Not fixed.

## Interface

```python
# models.py
AppSettings.load(filepath) -> LoadOutcome                # never raises
LoadOutcome.settings / .status / .detail / .bad_copy / .dropped / .may_save
    # status: 'ok' | 'missing' | 'repaired' | 'unreadable'
AppSettings.from_file(filepath) -> AppSettings           # unchanged contract: defaults on any failure
AppSettings.save_to_file(filepath) -> bool               # False = blocked this session, nothing written
AppSettings.save_blocked -> bool
AppSettings.use_templates_directory_for_session(path)    # in memory only; the saved folder is kept on disk
TemplateConfig.from_file(filepath) -> TemplateConfig     # raises TemplateLoadError (ValueError)
TemplateLoadError.kind / .detail / .user_message         # kind: 'missing' | 'unreadable' | 'damaged'
TemplateConfig.load(filepath, look_in=()) -> TemplateLoadOutcome    # never raises
TemplateConfig.pdf_exists() -> bool
TemplateConfig.find_pdf(look_in=()) -> str

# app_paths.py
app_logger() -> logging.Logger
_setup_app_logging(data_dir) -> logging.Logger           # never raises; safe to call first and again
usable_templates_dir(configured, data_dir) -> TemplatesDir(path, reason)
    # reason: 'configured' | 'default' | 'fallback' | 'temporary'

# diagnostics.py
safe_summary(error) -> str
log_exception(logger, where, error)                      # see the note on step 10 before using it
install(logger) / uninstall()
tk_callback_handler(logger, on_error=None) -> callable

# updates.py
is_release_tag(tag) -> bool
release_link(tag) -> str
_should_check_for_update(last_check_iso, today_iso, enabled=True) -> bool
```

`diagnostics.log_exception` is not used in the steps above on purpose: the privacy scan in
`tests/test_audit_2026_11.py` only sees `self.logger.<level>(...)` calls, and expects the generation
messages to be in them.

## What a damaged settings file looks like afterwards

| Start-up finds | Session uses | On disk afterwards | app.log |
|---|---|---|---|
| good file | its values | unchanged | nothing |
| no file | defaults | defaults written | nothing |
| empty, `[]`, `null`, cut short, NUL bytes | defaults | `settings.json.bad` holds the original bytes; `settings.json` rewritten with defaults | `Settings repaired: settings file is ...; original kept as settings.json.bad` |
| UTF-16 or cp1252 | every value | `.bad` copy; rewritten as UTF-8 | `Settings repaired: settings file was saved as utf-16; ...` |
| `"school_name": null`, a number where text belongs | every valid value, defaults for the rest | `.bad` copy; rewritten | `Settings repaired: unusable values dropped: school_name; ...` |
| unknown keys only | its values | unchanged | nothing |
| cannot be opened (locked, permission) | defaults | **untouched; nothing is saved this session** | `Settings unreadable: settings file could not be opened (PermissionError); ...` |

An older `.bad` is never overwritten (`.bad.1`, `.bad.2`, ...), and the same damaged bytes are
copied once however many times the app starts. If the copy itself cannot be written, the damaged
file is not saved over either.
