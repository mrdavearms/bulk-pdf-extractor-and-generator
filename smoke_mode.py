"""Smoke mode: prove a built app can start and fill a form, then exit.

The build check (.github/workflows/build-check.yml) starts the packaged
.exe / .app with the environment variable BULKPDF_SMOKE_DIR set to an
existing, empty folder. main() then hands over to run() below, which:

  1. keeps the app's data (settings.json, templates, app.log) in a scratch
     folder inside BULKPDF_SMOKE_DIR, never ~/Documents;
  2. skips the automatic update check, so CI runs do not add to the
     latest.json download count that measures real installs. Nothing here
     touches the network;
  3. builds the real main window, then, under the running main loop, analyses
     a tiny invented form, loads a three-row invented workbook and generates;
  4. opens the three PDFs with pypdf and checks every value;
  5. writes smoke-ok.txt, or smoke-failed.txt holding only the name of the
     exception type, and exits the process with code 0 or 1.

No message box is ever shown (they are replaced, and one being asked for
fails the run). A watchdog ends the run after WATCHDOG_MS even if the app
hangs.

A teacher never sets the variable, so never reaches this code. If it were
set by accident the worst case is three invented PDFs in that folder and the
app closing.

This module must not import pdf_generator: in the packaged app that file is
the `__main__` script, and importing it by name would load a second copy.
run() is given the app class and finds its module from that.
"""
import os
import sys
import threading
import traceback

ENV_VAR = 'BULKPDF_SMOKE_DIR'
OK_MARKER = 'smoke-ok.txt'
FAILED_MARKER = 'smoke-failed.txt'
WATCHDOG_MS = 60_000          # the main-loop watchdog
HARD_LIMIT_S = 75             # a thread timer, in case the main loop itself is stuck

# Invented students: name, student ID, approved.
STUDENTS = [
    ('Zara Fixture-One', '00123', 'Yes'),
    ('Mateo Fixture-Two', '00456', 'No'),
    ('Ada Fixture-Three', '00789', 'Yes'),
]
HEADERS = ['Name', 'Student ID', 'Approved']
MESSAGE_BOXES = ('showerror', 'showwarning', 'showinfo', 'askyesno', 'askokcancel',
                 'askyesnocancel', 'askquestion', 'askretrycancel')


class SmokeFailure(Exception):
    """Base for the failures below. Only the class name reaches the marker."""


class SmokeTimedOut(SmokeFailure):
    pass


class SmokeMessageBoxShown(SmokeFailure):
    pass


class SmokeUnexpectedDialog(SmokeFailure):
    pass


class SmokeTkCallbackError(SmokeFailure):
    pass


class SmokeDataDirNotRedirected(SmokeFailure):
    pass


class SmokeGenerationReportedErrors(SmokeFailure):
    pass


class SmokeWrongPdfCount(SmokeFailure):
    pass


class SmokeWrongPdfValues(SmokeFailure):
    pass


# ── Pure parts (no Tk) ───────────────────────────────────────────────────────

def smoke_dir(environ=None):
    """The folder named by BULKPDF_SMOKE_DIR, or None if unset or not a folder."""
    environ = os.environ if environ is None else environ
    value = (environ.get(ENV_VAR) or '').strip()
    if value and os.path.isdir(value):
        return os.path.abspath(value)
    return None


def requested(environ=None):
    """True when the app was started in smoke mode."""
    return smoke_dir(environ) is not None


def write_marker(folder, error=None):
    """Write smoke-ok.txt, or smoke-failed.txt naming the exception type only.

    The message and traceback are left out on purpose: the marker is printed
    in a public CI log. Returns the path written.
    """
    for stale in (OK_MARKER, FAILED_MARKER):
        try:
            os.remove(os.path.join(folder, stale))
        except OSError:
            pass
    if error is None:
        path, text = os.path.join(folder, OK_MARKER), 'ok\n'
    else:
        kind = error if isinstance(error, type) else type(error)
        path, text = os.path.join(folder, FAILED_MARKER), kind.__name__ + '\n'
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text)
    return path


def build_form(path):
    """A one-page form: two text fields and a checkbox."""
    import fitz
    doc = fitz.open()
    page = doc.new_page(width=420, height=300)
    for row, (name, ftype, width) in enumerate([
            ('Name', fitz.PDF_WIDGET_TYPE_TEXT, 200),
            ('Student_ID', fitz.PDF_WIDGET_TYPE_TEXT, 200),
            ('Approved', fitz.PDF_WIDGET_TYPE_CHECKBOX, 20)]):
        widget = fitz.Widget()
        widget.field_name = name
        widget.field_type = ftype
        top = 40 + row * 45
        widget.rect = fitz.Rect(150, top, 150 + width, top + 20)
        page.add_widget(widget)
    doc.save(path)
    doc.close()


def build_workbook(path):
    import openpyxl
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = 'Data Entry'
    sheet.append(HEADERS)
    for row in STUDENTS:
        sheet.append(list(row))
    for r in range(2, len(STUDENTS) + 2):
        sheet.cell(row=r, column=2).number_format = '@'   # keep leading zeros
    workbook.save(path)


def expected_values():
    return sorted((name, sid, approved == 'Yes') for name, sid, approved in STUDENTS)


def read_outputs(out_dir):
    """(name, student id, ticked) for every PDF in out_dir, sorted."""
    from pypdf import PdfReader
    found = []
    for file_name in sorted(os.listdir(out_dir)):
        if not file_name.lower().endswith('.pdf'):
            continue
        reader = PdfReader(os.path.join(out_dir, file_name))
        try:
            values = {k: v.get('/V') for k, v in (reader.get_fields() or {}).items()}
        finally:
            reader.close()
        box = str(values.get('Approved'))
        found.append((str(values.get('Name')), str(values.get('Student_ID')),
                      box not in ('None', '/Off', 'Off')))
    return sorted(found)


def check_outputs(out_dir):
    found = read_outputs(out_dir)
    if len(found) != len(STUDENTS):
        raise SmokeWrongPdfCount()
    if found != expected_values():
        raise SmokeWrongPdfValues()


# ── The run (needs Tk) ───────────────────────────────────────────────────────

def _set(patches, owner, name, value):
    patches.append((owner, name, getattr(owner, name)))
    setattr(owner, name, value)


def execute(root, app_class, folder, watchdog_ms=WATCHDOG_MS):
    """Drive one batch through a real app window. Returns None, or the failure.

    `root` is the Tk root main() made and themed; `app_class` is
    BulkPDFGenerator. Everything patched here is put back before returning,
    so a test can call this in-process. The window is destroyed.
    """
    import tkinter as tk
    import tkinter.messagebox as messagebox

    data_dir = os.path.join(folder, 'appdata')
    out_dir = os.path.join(folder, 'output')
    form = os.path.join(folder, 'Fixture Form.pdf')
    workbook = os.path.join(folder, 'fixture students.xlsx')
    state = {'failure': None, 'completed': None, 'app': None}
    patches = []

    def fail(error):
        if state['failure'] is None:
            state['failure'] = error
        try:
            root.quit()
        except Exception:
            pass

    def box(*_args, **_kwargs):
        fail(SmokeMessageBoxShown())
        return None

    def answer_dialog(_self, window=None):
        # The field-type check after analysis is answered by its own Apply
        # button. Any other modal window would block a build that nobody is
        # watching, so it fails the run.
        target = window if window is not None else _self
        if type(target).__name__ == 'FieldTypeAuditDialog' and hasattr(target, 'on_apply'):
            target.on_apply()
            return
        fail(SmokeUnexpectedDialog())
        try:
            target.destroy()
        except Exception:
            pass

    def on_tk_error(*_exc):
        fail(SmokeTkCallbackError())

    try:
        os.makedirs(data_dir, exist_ok=True)
        os.makedirs(out_dir, exist_ok=True)
        build_form(form)
        build_workbook(workbook)

        root.withdraw()
        root.report_callback_exception = on_tk_error

        # Data folder: replace _resolve_data_dir wherever the app's modules
        # hold it, so it is redirected however the code is split up.
        app_module = sys.modules[app_class.__module__]
        resolve = getattr(app_module, '_resolve_data_dir', None)
        if resolve is None:
            raise SmokeDataDirNotRedirected()
        for module in list(sys.modules.values()):
            if module is not None and getattr(module, '_resolve_data_dir', None) is resolve:
                _set(patches, module, '_resolve_data_dir', lambda: data_dir)
        # Update check: never in smoke mode.
        _set(patches, app_class, '_maybe_auto_check_update', lambda self: None)
        for name in MESSAGE_BOXES:
            _set(patches, messagebox, name, box)
        _set(patches, tk.Misc, 'wait_window', answer_dialog)

        app = app_class(root)
        state['app'] = app
        settings_file = os.path.abspath(getattr(app, 'settings_file', ''))
        if not settings_file.startswith(os.path.abspath(data_dir) + os.sep):
            raise SmokeDataDirNotRedirected()

        finish = app.generation_complete_tab3

        def complete(*args, **kwargs):
            finish(*args, **kwargs)
            state['completed'] = (args, kwargs)
        app.generation_complete_tab3 = complete

        def step_analyse():
            app.pdf_template_path.set(form)
            app.analyze_pdf_fields()
            root.after(200, step_load)

        def step_load():
            app.excel_file_path.set(workbook)
            app.output_dir_path.set(out_dir)
            app.load_data_tab3()
            root.after(500, step_generate)

        def step_generate():
            app.start_generation_tab3()
            root.after(100, wait_for_finish)

        def wait_for_finish():
            if state['completed'] is not None:
                root.after(200, root.quit)      # let the inline result draw
            else:
                root.after(100, wait_for_finish)

        root.after(100, step_analyse)
        root.after(watchdog_ms, lambda: fail(SmokeTimedOut()))
        if state['failure'] is None:    # a quit() before mainloop() is lost
            root.mainloop()

        if state['failure'] is None:
            args, kwargs = state['completed']
            success = args[0] if args else kwargs.get('success_count')
            errors = args[2] if len(args) > 2 else kwargs.get('error_details')
            if success != len(STUDENTS) or errors:
                raise SmokeGenerationReportedErrors()
            check_outputs(out_dir)
    except Exception as error:      # noqa: BLE001 - any failure fails the run
        if state['failure'] is None:
            state['failure'] = error
    finally:
        for owner, name, original in reversed(patches):
            setattr(owner, name, original)
        app = state['app']
        if app is not None:
            try:
                app._closing = True
                app._close_preview_generator()
            except Exception:
                pass
        try:
            root.destroy()
        except Exception:
            pass
        _close_log(data_dir)
    return state['failure']


def _close_log(data_dir):
    """Close the app.log opened in data_dir so the folder can be deleted."""
    import logging
    logger = logging.getLogger('bulk_pdf_generator')
    for handler in list(logger.handlers):
        if data_dir in getattr(handler, 'baseFilename', ''):
            logger.removeHandler(handler)
            handler.close()


def _exit_now(code):
    # os._exit, not sys.exit: a worker thread or a half-destroyed window must
    # not be able to keep an unattended build waiting.
    try:
        sys.stdout.flush()
        sys.stderr.flush()
    except Exception:
        pass
    os._exit(code)


def run(root, app_class, exit_process=_exit_now):
    """Run the smoke check and exit the process. Called from main().

    Exit code 0 with smoke-ok.txt written, or 1 with smoke-failed.txt.
    """
    folder = smoke_dir()
    if folder is None:              # main() checks requested() first
        return exit_process(1)

    def hard_stop():
        try:
            write_marker(folder, SmokeTimedOut)
        finally:
            exit_process(1)

    timer = threading.Timer(HARD_LIMIT_S, hard_stop)
    timer.daemon = True
    timer.start()
    try:
        failure = execute(root, app_class, folder)
    except BaseException as error:  # noqa: BLE001 - nothing may escape to a dialog
        failure = error
    timer.cancel()
    if failure is not None and not getattr(sys, 'frozen', False):
        # Source runs only: a developer's terminal gets the traceback. The
        # packaged app has no console, and the marker stays type-only.
        traceback.print_exception(type(failure), failure, failure.__traceback__)
    try:
        write_marker(folder, failure)
    except Exception:
        return exit_process(1)
    return exit_process(0 if failure is None else 1)
