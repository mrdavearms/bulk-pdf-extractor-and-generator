"""End-to-end check: fill a form from a spreadsheet through the real app window.

Run:  venv/bin/python scripts/verify_e2e.py [--keep]

What it does, in a scratch folder (never ~/Documents, never samples/):
  1. Builds a test form PDF (text, comb, checkbox, dropdown, a full date and a
     split date-of-birth box) and a one-sheet workbook of four invented
     students. Their cells include the words "None" and "N/A", a real Excel
     date in a plain text field, and a student whose whole name is "Nan".
  2. Opens the real BulkPDFGenerator window (hidden) under a running Tk main
     loop, so the generation worker's root.after() calls behave as they do for
     a teacher. Analyse -> Load data -> Generate, with the field-type dialog
     answered by its own Apply button. Load is the real Load button: the
     file is read on a worker thread while the strip says "Reading <file
     name>..." and Load and Generate are off.
  3. Opens every PDF it wrote with pypdf and checks each field value.
  4. Reads the app.log every pass wrote and fails if any invented name, ID or
     cell value is in it, or if the start-up line is missing.
  5. Checks the result showed inline (results_frame_tab3) and no message box
     or Tk callback error happened. The check before generating says
     "4 rows ready.", the run summary workbook lists every row with its
     status and real file name, and (the combined box is ticked in this pass)
     one combined PDF holds a page per student while four PDFs are reported.
  6. During that batch presses Generate twice more and Select All, and checks
     one worker ran and exactly one file per student was written.
  7. Second pass, a fresh app: Load data -> Generate with NO Analyse step and
     no dialog. The form is read automatically, so the checkbox still ticks.
  8. Third pass, a fresh app: presses Cancel while the first PDF is written.
     Exactly one file, no .part file, and "Stopped. 1 of 4 PDFs created."
     The run summary marks the three rows not reached as skipped, and no
     combined PDF is made although the box is ticked.
  9. Fourth pass, a fresh app: loads a file that is not a workbook, a
     password-protected workbook and a CSV with headings only. Each must put
     one plain sentence in the status strip and load nothing. Then the good
     workbook loads and generates as usual.
 10. Fifth pass: the app is started with a damaged settings.json. It must
     open, keep the original as settings.json.bad, say so in the status bar
     and still generate every PDF.


 11. Sixth pass: one student's code is too long for its six boxes. Generate
     must ask in the strip ("1 row has a problem that will change what is
     printed. Generate anyway?"). "Go back and fix the rows" writes nothing; "Generate anyway"
     writes all four PDFs.
 12. Seventh pass, a first run: an empty data folder. The window opens on the
     Home tab with the school card inline and no window in front of it. "Not
     now" puts the card away for good; "Try it with a sample form" makes the
     sample form and its five invented students and loads them; step 3 opens
     the Generate tab; Generate writes five PDFs, each checked field by field.

Exit 0 = passed, 1 = a check failed. Prints one line per check.
It cannot see how the window looks, the packaged .app/.exe, Windows, or radio
groups (PyMuPDF cannot author one; tests/test_field_types.py covers them).
"""
import argparse
import datetime as dt
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
import traceback
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import fitz  # noqa: E402
import openpyxl  # noqa: E402
from pypdf import PdfReader  # noqa: E402

TIMEOUT_MS = 60_000

# Invented students. The curly apostrophe and accents test text fidelity.
# "None" and "N/A" in the Medication column are text a teacher typed and must
# print as typed (B1). "N/A" in the Approved column leaves the box unticked
# with no warning (A3). Assessed On holds real Excel date cells for a plain
# text field and must print as DD/MM/YYYY (B2). The fourth student's whole
# name is "Nan" and must be treated as a name, not a blank (B6).
STUDENTS = [
    # Name, Student ID, DOB (Excel serial), DOB Day, Approved, State, Code,
    # Medication, Assessed On (a real date cell)
    ('Zara O’Brien-Fixture', '00123', 40289, 21, 'Yes', 'VIC', 'AB12CD',
     'None', dt.datetime(2026, 3, 9)),
    ('Mateo Núñez-Fixture', '00456', 40544, 1, 'No', 'NSW', 'ZX98YW',
     'N/A', dt.datetime(2026, 11, 30)),
    ('Ada Quill-Fixture', '00789', 40908, 31, 'yes', 'QLD', 'QQ11RR',
     'Ibuprofen', dt.datetime(2025, 12, 1)),
    ('Nan', '00999', 41000, 2, 'N/A', 'WA', 'NN00AA',
     'NA', dt.datetime(2026, 2, 28)),
]
HEADERS = ['Name', 'Student ID', 'Date of Birth', 'DOB Day', 'Approved', 'State', 'Code',
           'Medication', 'Assessed On']
FIELD_COUNT = 9

# Cell values too ordinary to search app.log for: a log line may well hold
# the word "None".
ORDINARY_WORDS = {'None', 'N/A', 'NA'}

# What a damaged settings.json looks like: cut off part-way through a save.
DAMAGED_SETTINGS = b'{\n  "templates_directory": "/nowhere",\n  "school_name": "Fixture Ridge Seco'
SCHOOL_IN_DAMAGED_SETTINGS = 'Fixture Ridge'


def students_for(mode):
    """The invented students a pass loads."""
    if mode != 'too-long':
        return list(STUDENTS)
    rows = [list(row) for row in STUDENTS]
    rows[1][6] = TOO_LONG_CODE
    return [tuple(row) for row in rows]


def private_values():
    """Every invented name, ID and cell value that must never reach app.log."""
    values = [TOO_LONG_CODE]
    for name, sid, dob, _day, _approved, _state, code, medication, assessed in STUDENTS:
        values += [name, name.split()[0], sid, code, excel_serial_to_ddmmyyyy(dob),
                   assessed.strftime('%d/%m/%Y'), str(assessed)]
        if medication not in ORDINARY_WORDS:
            values.append(medication)
    return values


def excel_serial_to_ddmmyyyy(serial):
    return (dt.date(1899, 12, 30) + dt.timedelta(days=serial)).strftime('%d/%m/%Y')


def build_form(path):
    doc = fitz.open()
    page = doc.new_page(width=420, height=600)
    y = 40

    def add(name, ftype, **extra):
        nonlocal y
        w = fitz.Widget()
        w.field_name = name
        w.field_type = ftype
        w.rect = fitz.Rect(150, y, 150 + extra.pop('width', 200), y + 20)
        for k, v in extra.items():
            setattr(w, k, v)
        page.add_widget(w)
        y += 45

    add('Name', fitz.PDF_WIDGET_TYPE_TEXT)
    add('Student_ID', fitz.PDF_WIDGET_TYPE_TEXT)
    add('Date_of_Birth', fitz.PDF_WIDGET_TYPE_TEXT)
    add('DOB_Day', fitz.PDF_WIDGET_TYPE_TEXT, width=40)
    add('Approved', fitz.PDF_WIDGET_TYPE_CHECKBOX, width=20)
    add('State', fitz.PDF_WIDGET_TYPE_COMBOBOX, choice_values=['VIC', 'NSW', 'QLD', 'WA'])
    add('Code', fitz.PDF_WIDGET_TYPE_TEXT, width=120, text_maxlen=6,
        field_flags=fitz.PDF_TX_FIELD_IS_COMB)
    add('Medication', fitz.PDF_WIDGET_TYPE_TEXT)
    # Not a date field: the name has none of the words that make one.
    add('Assessed_On', fitz.PDF_WIDGET_TYPE_TEXT)
    doc.save(path)
    doc.close()


def build_workbook(path, students=STUDENTS):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Data Entry'
    ws.append(HEADERS)
    for row in students:
        ws.append(list(row))
    for r in range(2, len(students) + 2):
        ws.cell(row=r, column=2).number_format = '@'   # keep leading zeros
    wb.save(path)


PASSES = ('analyse', 'no-analyse', 'cancel', 'refused', 'damaged-settings', 'too-long',
          'first-run')
# Passes that tick "Also make one combined PDF for printing".
COMBINED_TICKED = ('analyse', 'cancel')
COMBINED_NAME = 'Fixture Form - all for printing.pdf'
PAGES_PER_FORM = 1
# The 'too-long' pass: the second student's code has nine letters; the form
# has six boxes, so the PDF holds the first six.
TOO_LONG_CODE = 'ZX98YWQRS'
# Passes that press Analyse on Tab 1 first (and answer its field-type dialog).
ANALYSE_FIRST = ('analyse', 'refused', 'damaged-settings', 'too-long')


def build_refused_files(folder):
    """Three files the app must refuse: (label, path, words the strip must hold)."""
    not_a_workbook = folder / 'not a workbook.xlsx'
    not_a_workbook.write_bytes(
        ('Name,Student ID\n' + ''.join(f'{row[0]},{row[1]}\n' for row in STUDENTS))
        .encode('utf-8'))
    locked = folder / 'locked.xlsx'
    locked.write_bytes(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1' + b'\x00' * 64
                       + 'EncryptedPackage'.encode('utf-16-le') + b'\x00' * 64)
    headings_only = folder / 'headings only.csv'
    headings_only.write_bytes(','.join(HEADERS).encode('utf-8-sig') + b'\n')
    return [
        ('a file that is not a workbook', not_a_workbook, 'is not an Excel workbook'),
        ('a password-protected workbook', locked, 'protected with a password'),
        ('a CSV with headings only', headings_only, 'headings but no rows of data'),
    ]


class Run:
    def __init__(self, scratch, mode='analyse'):
        self.mode = mode
        self.workers = 0           # times the generation worker was started
        self.mid_run_button = None  # Generate button state while the batch ran
        self.scratch = Path(scratch)
        self.data_dir = self.scratch / 'appdata'
        self.out_dir = self.scratch / 'output'
        self.pdf = self.scratch / 'Fixture Form.pdf'
        self.xlsx = self.scratch / 'fixture students.xlsx'
        self.results = []          # (ok, message)
        self.dialogs = []          # message boxes or unexpected windows
        self.tk_errors = []
        self.completed = None      # args passed to generation_complete_tab3
        self.refusals = []         # 'refused' pass: what each bad file led to
        self.startup_status = ''   # the status bar's text as the window opened
        self.students = students_for(mode)
        self.count_line = None     # the check's count line once the data had loaded
        self.loads = []            # each press of Load: what the window said while reading
        self.confirm = {}          # 'too-long' pass: what the inline question did

    def check(self, ok, message):
        self.results.append((bool(ok), message))

    def drive(self):
        import pdf_generator as pg

        self.data_dir.mkdir()
        self.out_dir.mkdir()
        build_form(str(self.pdf))
        build_workbook(str(self.xlsx), self.students)
        if self.mode == 'damaged-settings':
            (self.data_dir / 'settings.json').write_bytes(DAMAGED_SETTINGS)
        refused_files = build_refused_files(self.scratch) if self.mode == 'refused' else []

        def record_box(kind):
            def _box(*args, **kwargs):
                self.dialogs.append(f"messagebox.{kind}: {args[:2]}")
                return False if kind.startswith('ask') else None
            return _box

        def answer_dialogs(_self, window=None):
            target = window if window is not None else _self
            if isinstance(target, pg.FieldTypeAuditDialog) and self.mode in ANALYSE_FIRST:
                target.on_apply()          # the dialog's own Apply button
            else:
                self.dialogs.append(f"unexpected dialog: {type(target).__name__}")
                target.destroy()

        root = tk.Tk()
        root.withdraw()
        root.report_callback_exception = (
            lambda *exc: self.tk_errors.append(''.join(traceback.format_exception(*exc))))

        boxes = {f'messagebox.{k}': record_box(k) for k in
                 ('showerror', 'showwarning', 'showinfo', 'askyesno',
                  'askokcancel', 'askyesnocancel')}
        patches = [mock.patch.object(pg, '_resolve_data_dir', return_value=str(self.data_dir)),
                   mock.patch.object(pg.BulkPDFGenerator, '_maybe_auto_check_update',
                                     lambda self: None),
                   mock.patch.object(tk.Misc, 'wait_window', answer_dialogs)]
        patches += [mock.patch.object(pg.messagebox, name.split('.')[1], fn)
                    for name, fn in boxes.items()]
        for p in patches:
            p.start()
        try:
            pg.resolve_font_family()
            pg.apply_dark_theme(root)
            app = pg.BulkPDFGenerator(root)
            self.app = app
            self.startup_status = app.status_label.cget('text')

            original_complete = app.generation_complete_tab3

            def complete(*args, **kwargs):
                original_complete(*args, **kwargs)
                self.completed = (args, kwargs)
            app.generation_complete_tab3 = complete

            original_worker = app.run_generation_tab3

            def worker(ctx):
                self.workers += 1
                original_worker(ctx)
            app.run_generation_tab3 = worker

            if self.mode == 'cancel':
                # Press the real Cancel button while the first PDF is being
                # written: the worker waits here until the main thread has
                # pressed it, so the timing is the same on every machine.
                fill_one = app._generate_single_pdf
                pressed = threading.Event()

                def press_cancel():
                    self.cancel_was_showing = (
                        app.progress_frame_tab3.winfo_manager() == 'pack')
                    app.cancel_btn_tab3.invoke()
                    pressed.set()

                def fill_then_wait(ctx, row, output_path):
                    result = fill_one(ctx, row, output_path)
                    if not pressed.is_set():
                        root.after(0, press_cancel)
                        pressed.wait(10)
                    return result
                app._generate_single_pdf = fill_then_wait

            def step_analyse():
                app.pdf_template_path.set(str(self.pdf))
                if self.mode in ANALYSE_FIRST:
                    app.analyze_pdf_fields()
                root.after(200, step_refused if refused_files else step_load)

            def press_load(path, then):
                # The real Load button: the file is read on a worker thread,
                # so note what the window says meanwhile and wait for it.
                app.excel_file_path.set(str(path))
                app.load_btn_tab3.invoke()
                self.loads.append({
                    'file': path.name, 'reading': app._loading,
                    'strip': app._strip_state,
                    'load': str(app.load_btn_tab3.cget('state')),
                    'generate': str(app.generate_btn_tab3.cget('state'))})

                def wait(n):
                    if app._loading and n < 300:
                        root.after(50, wait, n + 1)
                        return
                    self.loads[-1]['finished'] = not app._loading
                    self.loads[-1]['load_after'] = str(app.load_btn_tab3.cget('state'))
                    then()
                root.after(50, wait, 0)

            def step_refused(n=0):
                # Three files the app cannot read, one after another, before
                # the good workbook. No box may open for any of them; one that
                # does is noted against its file and stays in self.dialogs, so
                # the pass's own "no message boxes" check fails as well.
                if n == len(refused_files):
                    root.after(100, step_load)
                    return
                label, path, wanted = refused_files[n]
                before = len(self.dialogs)

                def refused():
                    kind, text = app._strip_state
                    self.refusals.append({
                        'label': label, 'file': path.name, 'wanted': wanted,
                        'kind': kind, 'text': text, 'boxes': self.dialogs[before:],
                        'nothing_loaded': app.df is None,
                        'generate': str(app.generate_btn_tab3.cget('state'))})
                    step_refused(n + 1)
                press_load(path, refused)

            def step_load():
                app.output_dir_path.set(str(self.out_dir))
                press_load(self.xlsx, lambda: root.after(500, step_generate))

            def strip_buttons():
                return [str(b.cget('text')) for b in app.status_strip_tab3.buttons]

            def step_generate():
                self.count_line = app.check_count_strip_tab3.text
                if self.mode in COMBINED_TICKED:
                    app.combine_check_tab3.invoke()      # tick the real box
                self.combined_ticked = bool(app.combine_var_tab3.get())
                if self.mode == 'too-long':
                    # Generate must ask first. "Go back" writes nothing; the
                    # second time, "Generate anyway" starts the batch.
                    app.generate_btn_tab3.invoke()
                    self.confirm['asked'] = app.status_strip_tab3.text
                    self.confirm['buttons'] = strip_buttons()
                    self.confirm['workers_after_asking'] = self.workers
                    app.status_strip_tab3.buttons[1].invoke()          # Go back
                    self.confirm['after_go_back'] = (
                        app.status_strip_tab3.text, strip_buttons(), self.workers,
                        len(list(self.out_dir.iterdir())))
                    app.generate_btn_tab3.invoke()
                    self.confirm['asked_again'] = strip_buttons()
                    app.status_strip_tab3.buttons[0].invoke()          # Generate anyway
                    self.confirm['workers_after_anyway'] = self.workers
                    root.after(100, wait_for_finish, 0)
                    return
                app.start_generation_tab3()
                if self.mode == 'analyse':
                    # An impatient teacher: Generate twice more, and Select
                    # All, while the batch runs.
                    app.start_generation_tab3()
                    app.select_all_tab3()
                    self.mid_run_button = str(app.generate_btn_tab3.cget('state'))
                    app.start_generation_tab3()
                root.after(100, wait_for_finish, 0)

            def wait_for_finish(elapsed):
                if self.completed is not None:
                    root.after(200, root.quit)   # let the inline panel draw
                elif elapsed > TIMEOUT_MS:
                    self.check(False, f"generation did not finish in {TIMEOUT_MS // 1000}s")
                    root.quit()
                else:
                    root.after(100, wait_for_finish, elapsed + 100)

            root.after(100, step_analyse)
            root.after(TIMEOUT_MS + 5000, root.quit)   # backstop
            root.mainloop()

            self.inspect_window(app)
        finally:
            for p in patches:
                p.stop()
            try:
                app._close_preview_generator()
            except Exception:
                pass
            root.destroy()
            self.close_log()

    def inspect_window(self, app):
        fields = {f.field_name: f for f in app.analyzed_fields}
        self.check(len(fields) == FIELD_COUNT,
                   f"analysis found {len(fields)} of {FIELD_COUNT} fields")
        unmapped = [n for n, f in fields.items() if not f.excel_column]
        self.check(not unmapped, f"auto-map mapped every field (unmapped: {unmapped or 'none'})")
        critical = sorted(n for n, f in fields.items() if f.is_critical)
        self.check(critical == ['Name', 'Student_ID'],
                   f"Name and Student_ID marked as identifiers (got {critical})")
        self.check(fields.get('Date_of_Birth') and fields['Date_of_Birth'].data_type == 'date',
                   "Date_of_Birth typed as a date")
        self.check(fields.get('DOB_Day') and fields['DOB_Day'].data_type != 'date',
                   "split DOB_Day box not typed as a date")
        self.check(fields.get('Assessed_On') and fields['Assessed_On'].data_type != 'date',
                   "Assessed_On is a plain text field, not typed as a date")
        if self.mode == 'refused':
            self.inspect_refusals()
        if self.mode == 'damaged-settings':
            self.inspect_damaged_settings(app)
        if self.mode == 'no-analyse':
            self.check(app.review_types_row_tab3.winfo_manager() == 'pack',
                       'the "Review field types" line is offered inline')
        self.check(self.completed is not None, "generation finished")
        self.check(self.workers == 1, f"one generation worker ran (ran: {self.workers})")
        expected = 1 if self.mode == 'cancel' else len(STUDENTS)
        self.check_loads()
        self.check_preflight(app)
        if self.completed:
            args, kwargs = self.completed
            success, _folder = args[0], args[1]
            errors = args[2] if len(args) > 2 else []
            warnings = args[3] if len(args) > 3 else []
            self.check(success == expected,
                       f"{success} of {expected} PDFs reported created")
            self.check(not errors, f"no row errors ({len(errors)})")
            if self.mode == 'too-long':
                self.check(len(warnings) == 1 and 'Code' in warnings[0],
                           f"the shortened code is reported as a value to check ({len(warnings)})")
            else:
                self.check(not warnings, f"no value warnings ({len(warnings)})")
            if self.mode == 'cancel':
                self.check(kwargs.get('stopped_of') == len(STUDENTS),
                           f"batch reported as stopped early ({kwargs})")
        self.check(app.results_frame_tab3.winfo_manager() == 'pack',
                   "result shown inline in results_frame_tab3")
        summary = app.results_summary_tab3.cget('text')
        if self.mode == 'cancel':
            wanted = f"Stopped. 1 of {len(STUDENTS)} PDFs created."
            self.check(getattr(self, 'cancel_was_showing', False),
                       "the Cancel button was on screen while the batch ran")
        elif self.mode == 'too-long':
            wanted = f"{len(STUDENTS)} PDFs created. 1 to check."
        else:
            wanted = f"{len(STUDENTS)} PDFs created."
        self.check(summary == wanted, f"inline summary: {summary!r}")
        self.detail_text = app.results_detail_tab3.get('1.0', 'end')
        self.summary_button = app.results_summary_btn_tab3.winfo_manager() == 'pack'
        if self.mode == 'analyse':
            self.check(self.mid_run_button == 'disabled',
                       f"Generate stayed off during the batch (was {self.mid_run_button})")
        self.check(str(app.generate_btn_tab3.cget('state')) == 'normal',
                   "Generate is back on after the batch")
        self.check(app.progress_frame_tab3.winfo_manager() == '',
                   "progress bar and Cancel are put away after the batch")

    def check_loads(self):
        """Each press of Load read the file off the main thread and said so."""
        expected = 4 if self.mode == 'refused' else 1
        self.check(len(self.loads) == expected,
                   f"Load was pressed {len(self.loads)} time(s)")
        for load in self.loads:
            said = load['strip'] == ('info', f"Reading {load['file']}...")
            self.check(load['reading'] and said,
                       f"{load['file']}: the strip said it was being read ({load['strip'][1]!r})")
            self.check(load['load'] == 'disabled' and load['generate'] == 'disabled',
                       f"{load['file']}: Load and Generate were off while it was read")
            self.check(load.get('finished') and load.get('load_after') == 'normal',
                       f"{load['file']}: the read finished and Load came back on")

    def check_preflight(self, app):
        """The check before generating, as the teacher saw it."""
        if self.mode == 'too-long':
            line = (f"{len(STUDENTS) - 1} rows ready. 1 row has a problem that will "
                    f"change what is printed.")
        else:
            line = f"{len(STUDENTS)} rows ready."
        self.check(self.count_line == line,
                   f"the check before generating said {self.count_line!r}")
        if self.mode != 'too-long':
            return
        c = self.confirm
        self.check(c.get('asked') == "1 row has a problem that will change what is "
                                     "printed. Generate anyway?",
                   f"Generate asked first, in the strip ({c.get('asked')!r})")
        self.check(c.get('buttons') == ['Generate anyway', 'Go back and fix the rows'],
                   f"with two worded buttons ({c.get('buttons')})")
        self.check(c.get('workers_after_asking') == 0, "nothing was started while it asked")
        text, buttons, workers, files = c.get('after_go_back', ('', ['?'], -1, -1))
        self.check(text == self.count_line and buttons == [] and workers == 0 and files == 0,
                   f"Go back wrote nothing and showed the check again "
                   f"({text!r}, buttons {buttons}, workers {workers}, files {files})")
        self.check(c.get('asked_again') == ['Generate anyway', 'Go back and fix the rows'],
                   "pressing Generate again asks again")
        self.check(c.get('workers_after_anyway') == 1, "Generate anyway started the batch")
        shown = app.validation_text_tab3.get('1.0', 'end')
        self.check(f"Row 3, column 'Code': '{TOO_LONG_CODE}' is 9 characters but the form "
                   f"has room for 6" in shown,
                   "the Validation list names the row, the column and the problem")

    def inspect_refusals(self):
        self.check(len(self.refusals) == 3, f"three unreadable files were tried ({len(self.refusals)})")
        for r in self.refusals:
            self.check(r['kind'] == 'error' and r['wanted'] in r['text'],
                       f"{r['label']}: plain sentence shown inline ({r['kind']}: {r['text']!r})")
            self.check(r['text'].startswith(r['file'] + ' could not be loaded. '),
                       f"{r['label']}: the strip names the file")
            self.check(r['nothing_loaded'] and r['generate'] == 'disabled',
                       f"{r['label']}: nothing loaded and Generate stays off")
            self.check(not r['boxes'],
                       f"{r['label']}: no message box at all "
                       f"({len(r['boxes'])} shown: {r['boxes'] or 'none'})")
            leaked = [v for v in private_values() if v in r['text']
                      or any(v in b for b in r['boxes'])]
            self.check(not leaked, f"{r['label']}: the message quotes nothing from the file "
                                   f"(found: {leaked or 'none'})")

    def inspect_damaged_settings(self, app):
        self.check(getattr(app, 'settings_load_status', None) == 'repaired',
                   f"damaged settings were repaired at start-up "
                   f"(status: {getattr(app, 'settings_load_status', None)})")
        self.check(self.startup_status == (
            "Your settings file was damaged. A copy was kept as settings.json.bad "
            "and the readable settings were restored."),
            f"the status bar said so as the window opened ({self.startup_status!r})")
        bad = self.data_dir / 'settings.json.bad'
        self.check(bad.exists() and bad.read_bytes() == DAMAGED_SETTINGS,
                   "the damaged file was kept, byte for byte, as settings.json.bad")
        try:
            import json
            rewritten = json.loads((self.data_dir / 'settings.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            rewritten = None
        self.check(isinstance(rewritten, dict), "settings.json was rewritten as valid JSON")

    def close_log(self):
        import logging
        logger = logging.getLogger('bulk_pdf_generator')
        for handler in list(logger.handlers):
            if str(self.data_dir) in getattr(handler, 'baseFilename', ''):
                logger.removeHandler(handler)
                handler.close()

    def inspect_outputs(self):
        combined = [p for p in self.out_dir.glob('*.pdf') if p.name == COMBINED_NAME]
        pdfs = sorted(p for p in self.out_dir.glob('*.pdf') if p.name != COMBINED_NAME)
        students = self.students[:1] if self.mode == 'cancel' else self.students
        self.check(len(pdfs) == len(students),
                   f"exactly {len(students)} student PDF files in the output folder "
                   f"(found {len(pdfs)})")
        summaries = sorted(p for p in self.out_dir.iterdir()
                           if p.name.startswith('Run summary ') and p.suffix == '.xlsx')
        leftovers = sorted(p.name for p in self.out_dir.iterdir()
                           if p.suffix != '.pdf' and p not in summaries)
        self.check(not leftovers, f"no part-written files left behind ({leftovers or 'none'})")
        self.inspect_summary(summaries, pdfs)
        self.inspect_combined(combined)
        for name, sid, dob, day, approved, state, code, medication, assessed in students:
            match = [p for p in pdfs if p.name.startswith(name.split('’')[0].split(' ')[0])]
            if len(match) != 1:
                self.check(False, f"one output file for {name} (found {len(match)})")
                continue
            reader = PdfReader(str(match[0]))
            values = {k: v.get('/V') for k, v in (reader.get_fields() or {}).items()}
            reader.close()
            ticked = approved.lower() == 'yes'
            expect = {
                'Name': name,
                'Student_ID': sid,
                'Date_of_Birth': excel_serial_to_ddmmyyyy(dob),
                'DOB_Day': str(day),
                'State': state,
                'Code': code[:6],
                'Medication': medication,                       # "None" stays None
                'Assessed_On': assessed.strftime('%d/%m/%Y'),   # a real date cell
            }
            bad = {k: (str(values.get(k)), v) for k, v in expect.items()
                   if str(values.get(k)) != v}
            box = str(values.get('Approved'))
            box_ok = (box not in ('None', '/Off', 'Off')) if ticked else box in ('None', '/Off', 'Off')
            if not box_ok:
                bad['Approved'] = (box, 'ticked' if ticked else 'not ticked')
            self.check(not bad, f"{match[0].name}: all {FIELD_COUNT} fields correct"
                       + (f" (wrong: {bad})" if bad else ''))

        if self.mode != 'cancel':
            named_nan = [p.name for p in pdfs if p.name.startswith('Nan_00999_')]
            self.check(len(named_nan) == 1,
                       f"the student named Nan has a PDF named for them ({named_nan or 'none'})")

    def inspect_summary(self, summaries, pdfs):
        """The run summary lists every selected row with its status and file."""
        self.check(len(summaries) == 1,
                   f"one run summary workbook beside the PDFs ({[p.name for p in summaries]})")
        if len(summaries) != 1:
            return
        name = summaries[0].name
        self.check(f"A summary of this run was saved as {name}." in getattr(self, 'detail_text', ''),
                   "the results panel names the summary file")
        self.check(getattr(self, 'summary_button', False),
                   'an "Open summary" button is offered beside "Open Output Folder"')
        book = openpyxl.load_workbook(str(summaries[0]))
        rows = list(book['Rows'].iter_rows(min_row=2, values_only=True))
        book.close()
        made = 1 if self.mode == 'cancel' else len(self.students)
        expected = []
        for n, student in enumerate(self.students):
            if n >= made:
                status = 'skipped'
            elif self.mode == 'too-long' and student[6] == TOO_LONG_CODE:
                status = 'check'
            else:
                status = 'created'
            expected.append((n + 2, status))
        self.check([(r[0], r[2]) for r in rows] == expected,
                   f"the summary lists every row with the right status "
                   f"({[(r[0], r[2]) for r in rows]})")
        listed = sorted(r[3] for r in rows if r[3])
        self.check(listed == sorted(p.name for p in pdfs),
                   f"the summary's file names are the files on disk ({len(listed)} named)")
        self.check(all(not r[3] for r in rows[made:]),
                   "rows that were not reached have no file name")
        self.check(COMBINED_NAME not in [r[3] for r in rows],
                   "the combined PDF is not a row of the summary")

    def inspect_combined(self, combined):
        ticked = getattr(self, 'combined_ticked', False)
        self.check(ticked == (self.mode in COMBINED_TICKED),
                   f"the combined box is {'ticked' if ticked else 'not ticked'} in this pass")
        if self.mode == 'analyse':
            self.check(len(combined) == 1, f"one combined PDF was made ({len(combined)})")
            if combined:
                reader = PdfReader(str(combined[0]))
                pages = len(reader.pages)
                names = [str((reader.get_fields() or {}).get(f's{n}.Name', {}).get('/V'))
                         for n in range(len(self.students))]
                reader.close()
                wanted = PAGES_PER_FORM * len(self.students)
                self.check(pages == wanted,
                           f"the combined PDF has {pages} pages ({PAGES_PER_FORM} per form x "
                           f"{len(self.students)} rows)")
                self.check(names == [s[0] for s in self.students],
                           "the combined PDF keeps each student's own values, in order")
            self.check(f"One combined PDF for printing was saved as {COMBINED_NAME}."
                       in getattr(self, 'detail_text', ''),
                       "the results panel names the combined PDF")
        else:
            self.check(not combined,
                       "no combined PDF was made" + (" (the batch was cancelled)"
                                                     if self.mode == 'cancel' else ''))

    def inspect_log(self):
        log = self.data_dir / 'app.log'
        if not log.exists():
            self.check(False, "app.log was written")
            return
        text = log.read_text(encoding='utf-8', errors='replace')
        self.check('BulkPDFGenerator started' in text, "app.log is this run's log")
        leaked = [v for v in private_values() if v in text]
        self.check(not leaked, f"no student data in app.log (found: {leaked or 'none'})")
        self.check(str(self.scratch) not in text and self.xlsx.name not in text
                   and 'Run summary' not in text and COMBINED_NAME not in text,
                   "no folder or file name in app.log")
        if self.mode == 'refused':
            self.check(text.count('Spreadsheet not loaded: SpreadsheetError') == 3,
                       "app.log has one line per refused file, with the kind of error only")
        if self.mode == 'damaged-settings':
            self.check('Settings repaired' in text, "app.log records the settings repair")
            self.check(text.index('BulkPDFGenerator started') < text.find('Settings repaired'),
                       "logging started before settings were loaded")
            self.check(SCHOOL_IN_DAMAGED_SETTINGS not in text,
                       "nothing from the damaged settings file is in app.log")

    TITLES = {'analyse': 'Analyse, Load, Generate',
              'no-analyse': 'Load, Generate (no Analyse step)',
              'cancel': 'Cancel during the batch',
              'refused': 'Unreadable spreadsheets, then Load, Generate',
              'damaged-settings': 'Start with a damaged settings.json',
              'too-long': 'A value too long for its boxes: Generate asks first'}

    def report(self):
        """Print this pass's checks. Returns the number that failed."""
        self.check(not self.dialogs, f"no message boxes or stray dialogs ({self.dialogs or 'none'})")
        self.check(not self.tk_errors, "no Tk callback errors"
                   + (f":\n{chr(10).join(self.tk_errors)}" if self.tk_errors else ''))
        print(f"verify_e2e [{self.TITLES[self.mode]}]: {len(STUDENTS)} invented students, "
              f"scratch folder {self.scratch}")
        for ok, message in self.results:
            print(f"  {'PASS' if ok else 'FAIL'}  {message}")
        return sum(1 for ok, _ in self.results if not ok)


class FirstRun:
    """A teacher's first minute: empty data folder, "Not now", the sample, Generate.

    Everything is pressed through the Home tab's own buttons. The students are
    the app's own invented sample (sample_files.py).
    """

    def __init__(self, scratch):
        self.scratch = Path(scratch)
        self.data_dir = self.scratch / 'appdata'
        self.results = []
        self.dialogs = []
        self.tk_errors = []
        self.completed = None
        self.seen = {}

    def check(self, ok, message):
        self.results.append((bool(ok), message))

    def drive(self):
        import pdf_generator as pg
        import sample_files

        self.data_dir.mkdir()
        self.students = [dict(zip(sample_files._HEADINGS, row)) for row in sample_files._STUDENTS]

        def record_box(kind):
            def _box(*args, **kwargs):
                self.dialogs.append(f"messagebox.{kind}: {args[:2]}")
                return False if kind.startswith('ask') else None
            return _box

        def any_window(_self, window=None):
            target = window if window is not None else _self
            self.dialogs.append(f"unexpected dialog: {type(target).__name__}")
            target.destroy()

        root = tk.Tk()
        root.withdraw()
        root.report_callback_exception = (
            lambda *exc: self.tk_errors.append(''.join(traceback.format_exception(*exc))))
        patches = [mock.patch.object(pg, '_resolve_data_dir', return_value=str(self.data_dir)),
                   mock.patch.object(pg.BulkPDFGenerator, '_maybe_auto_check_update',
                                     lambda self: None),
                   mock.patch.object(tk.Misc, 'wait_window', any_window)]
        patches += [mock.patch.object(pg.messagebox, kind, record_box(kind)) for kind in
                    ('showerror', 'showwarning', 'showinfo', 'askyesno',
                     'askokcancel', 'askyesnocancel')]
        for p in patches:
            p.start()
        app = None
        seen = self.seen
        try:
            pg.resolve_font_family()
            pg.apply_dark_theme(root)
            app = pg.BulkPDFGenerator(root)
            original_complete = app.generation_complete_tab3

            def complete(*args, **kwargs):
                original_complete(*args, **kwargs)
                self.completed = (args, kwargs)
            app.generation_complete_tab3 = complete

            def settings_on_disk():
                import json
                try:
                    return json.loads((self.data_dir / 'settings.json').read_text(encoding='utf-8'))
                except (OSError, ValueError):
                    return {}

            def step_first_look():
                seen['tab'] = app.notebook.index(app.notebook.select())
                seen['card'] = app.home_school_card is not None
                seen['step3'] = str(app.home_steps['go']['button'].cget('state'))
                seen['why'] = ' '.join(app.home_steps['go'][part].cget('text')
                                       for part in ('state', 'help'))
                seen['dialogs_at_start'] = list(self.dialogs)
                app.home_school_later_btn.invoke()          # "Not now"
                seen['card_after'] = app.home_school_card is not None
                seen['settings_after_not_now'] = settings_on_disk()
                root.after(100, step_sample)

            def step_sample():
                app.home_sample_btn.invoke()                # "Try it with a sample form"
                seen['pdf'] = app.pdf_template_path.get()
                seen['xlsx'] = app.excel_file_path.get()
                seen['rows'] = None if app.df is None else len(app.df)
                seen['note'] = app._home_note
                seen['step3_after'] = str(app.home_steps['go']['button'].cget('state'))
                root.after(300, step_continue)

            def step_continue():
                app.home_steps['go']['button'].invoke()     # "Check and create the PDFs"
                seen['tab_after'] = app.notebook.index(app.notebook.select())
                seen['count_line'] = app.check_count_strip_tab3.text
                seen['strip'] = app._strip_state
                seen['generate'] = str(app.generate_btn_tab3.cget('state'))
                app.generate_btn_tab3.invoke()
                root.after(100, wait_for_finish, 0)

            def wait_for_finish(elapsed):
                if self.completed is not None:
                    root.after(200, root.quit)
                elif elapsed > TIMEOUT_MS:
                    self.check(False, f"generation did not finish in {TIMEOUT_MS // 1000}s")
                    root.quit()
                else:
                    root.after(100, wait_for_finish, elapsed + 100)

            root.after(300, step_first_look)
            root.after(TIMEOUT_MS + 5000, root.quit)
            root.mainloop()
            seen['summary'] = app.results_summary_tab3.cget('text')
            seen['detail'] = app.results_detail_tab3.get('1.0', 'end')
            seen['settings_at_end'] = settings_on_disk()
        finally:
            for p in patches:
                p.stop()
            try:
                app._close_preview_generator()
            except Exception:
                pass
            root.destroy()
            import logging
            logger = logging.getLogger('bulk_pdf_generator')
            for handler in list(logger.handlers):
                if str(self.data_dir) in getattr(handler, 'baseFilename', ''):
                    logger.removeHandler(handler)
                    handler.close()

    def inspect(self):
        seen, n = self.seen, len(self.students)
        sample_dir = self.data_dir / 'Sample'
        self.check(seen.get('tab') == 0, f"the window opened on the Home tab (tab {seen.get('tab')})")
        self.check(seen.get('card') is True and not seen.get('dialogs_at_start'),
                   "first run: the school card is on the Home tab, and no window opened")
        self.check(seen.get('step3') == 'disabled' and 'Choose your PDF form' in seen.get('why', ''),
                   f"step 3 is off and says why ({seen.get('why')!r})")
        after = seen.get('settings_after_not_now', {})
        self.check(seen.get('card_after') is False and after.get('school_prompt_shown') is True
                   and after.get('school_name') == '',
                   '"Not now" put the card away and saved that it was shown, with no school')
        self.check(Path(seen.get('pdf', '')).parent == sample_dir
                   and Path(seen.get('xlsx', '')).parent == sample_dir
                   and os.path.isfile(seen.get('pdf', '')) and os.path.isfile(seen.get('xlsx', '')),
                   "the sample form and workbook were made in the data folder's Sample folder")
        kind, note = seen.get('note', ('', ''))
        self.check(seen.get('rows') == n and kind == 'info' and 'invented' in note,
                   f"the sample loaded {seen.get('rows')} rows and Home says they are invented "
                   f"({note!r})")
        self.check(seen.get('step3_after') == 'normal', "step 3 is on once both files are chosen")
        self.check(seen.get('tab_after') == 3 and seen.get('generate') == 'normal',
                   "step 3 opened the Generate tab with Generate ready")
        self.check(seen.get('count_line') == f"{n} rows ready.",
                   f"the check before generating said {seen.get('count_line')!r}")
        self.check(self.completed is not None, "generation finished")
        self.check(seen.get('summary') == f"{n} PDFs created.",
                   f"inline summary: {seen.get('summary')!r}")
        self.check('Saved in the folder Completed Applications.' in seen.get('detail', '')
                   and str(self.scratch) not in seen.get('detail', ''),
                   "the results panel names the output folder without its full path")
        end = seen.get('settings_at_end', {})
        self.check(end.get('last_pdf_path') == seen.get('pdf')
                   and end.get('last_data_path') == seen.get('xlsx'),
                   "the form and spreadsheet are remembered for next time (paths only)")

        out = sample_dir / 'Completed Applications'
        pdfs = sorted(out.glob('*.pdf')) if out.is_dir() else []
        self.check(len(pdfs) == n, f"exactly {n} PDF files in the output folder (found {len(pdfs)})")
        filled = []
        for path in pdfs:
            reader = PdfReader(str(path))
            filled.append({k: v.get('/V') for k, v in (reader.get_fields() or {}).items()})
            reader.close()
        for student in self.students:
            mine = [v for v in filled if str(v.get('Student_ID')) == student['Student ID']]
            if len(mine) != 1:
                self.check(False, f"one PDF for sample student {student['Student ID']} "
                                  f"(found {len(mine)})")
                continue
            values = mine[0]
            expect = {'First_Name': student['First Name'], 'Last_Name': student['Last Name'],
                      'Date_of_Birth': student['Date of Birth'],
                      'Year_Level': student['Year Level']}
            bad = {k: (str(values.get(k)), v) for k, v in expect.items()
                   if str(values.get(k)) != v}
            box = str(values.get('Needs_Extra_Time'))
            ticked = student['Needs Extra Time'] == 'Yes'
            if (box not in ('None', '/Off', 'Off')) != ticked:
                bad['Needs_Extra_Time'] = (box, 'ticked' if ticked else 'not ticked')
            self.check(not bad, f"sample student {student['Student ID']}: all 6 fields correct"
                       + (f" (wrong: {bad})" if bad else ''))

        log = self.data_dir / 'app.log'
        text = log.read_text(encoding='utf-8', errors='replace') if log.exists() else ''
        self.check('BulkPDFGenerator started' in text, "app.log is this run's log")
        private = [s['First Name'] for s in self.students] + [s['Student ID'] for s in self.students]
        leaked = [v for v in private if v in text]
        self.check(not leaked and str(self.scratch) not in text and 'Sample students' not in text,
                   f"no sample student, folder or file name in app.log (found: {leaked or 'none'})")

    def report(self):
        self.check(not self.dialogs, f"no message boxes or stray dialogs ({self.dialogs or 'none'})")
        self.check(not self.tk_errors, "no Tk callback errors"
                   + (f":\n{chr(10).join(self.tk_errors)}" if self.tk_errors else ''))
        print(f"verify_e2e [First run: Not now, the sample, Generate]: "
              f"{len(getattr(self, 'students', []))} invented sample students, "
              f"scratch folder {self.scratch}")
        for ok, message in self.results:
            print(f"  {'PASS' if ok else 'FAIL'}  {message}")
        return sum(1 for ok, _ in self.results if not ok)


def run_pass(mode, folder):
    """One pass in this process. Returns the number of failed checks."""
    if mode == 'first-run':
        run = FirstRun(folder)
        try:
            run.drive()
            run.inspect()
        except Exception:
            run.check(False, "script crashed:\n" + traceback.format_exc())
        return run.report()
    run = Run(folder, mode)
    try:
        run.drive()
        run.inspect_outputs()
        run.inspect_log()
    except Exception:
        run.check(False, "script crashed:\n" + traceback.format_exc())
    return run.report()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--keep', action='store_true',
                        help='keep the scratch folder (form, workbook, outputs, app.log)')
    parser.add_argument('--one-pass', choices=PASSES, help=argparse.SUPPRESS)
    parser.add_argument('--folder', help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.one_pass:
        return 1 if run_pass(args.one_pass, args.folder) else 0

    # Each pass needs a fresh app, and ttkbootstrap keeps one theme object
    # per process tied to the first window, so each pass is its own process.
    scratch = tempfile.mkdtemp(prefix='bulkpdf-verify-')
    failed = 0
    for mode in PASSES:
        folder = os.path.join(scratch, mode)
        os.mkdir(folder)
        done = subprocess.run(
            [sys.executable, os.path.abspath(__file__), '--one-pass', mode, '--folder', folder],
            capture_output=True, text=True, encoding='utf-8', timeout=150,
            env=dict(os.environ, PYTHONIOENCODING='utf-8'))
        sys.stdout.write(done.stdout)
        if done.returncode != 0:
            failed += 1
            if '  FAIL  ' not in done.stdout:
                print(f"  FAIL  the {mode} pass ended with exit code {done.returncode}")
                sys.stdout.write(done.stderr[-2000:])
    print(f"verify_e2e: {'PASSED' if not failed else f'FAILED ({failed} of {len(PASSES)} passes)'}")
    if not args.keep:
        shutil.rmtree(scratch, ignore_errors=True)
    return 0 if not failed else 1


if __name__ == '__main__':
    sys.exit(main())
