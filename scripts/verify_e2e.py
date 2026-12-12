"""End-to-end check: fill a form from a spreadsheet through the real app window.

Run:  venv/bin/python scripts/verify_e2e.py [--keep]

What it does, in a scratch folder (never ~/Documents, never samples/):
  1. Builds a test form PDF (text, comb, checkbox, dropdown, a full date and a
     split date-of-birth box) and a one-sheet workbook of three invented
     students.
  2. Opens the real BulkPDFGenerator window (hidden) under a running Tk main
     loop, so the generation worker's root.after() calls behave as they do for
     a teacher. Analyse -> Load data -> Generate, with the field-type dialog
     answered by its own Apply button.
  3. Opens every PDF it wrote with pypdf and checks each field value.
  4. Reads the app.log the run wrote and fails if any invented name, ID or
     cell value is in it.
  5. Checks the result showed inline (results_frame_tab3) and no message box
     or Tk callback error happened.

Exit 0 = passed, 1 = a check failed. Prints one line per check.
It cannot see how the window looks, the packaged .app/.exe, Windows, or radio
groups (PyMuPDF cannot author one; tests/test_field_types.py covers them).
"""
import argparse
import datetime as dt
import os
import shutil
import sys
import tempfile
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
STUDENTS = [
    # Name, Student ID, DOB (Excel serial), DOB Day, Approved, State, Code
    ('Zara O’Brien-Fixture', '00123', 40289, 21, 'Yes', 'VIC', 'AB12CD'),
    ('Mateo Núñez-Fixture', '00456', 40544, 1, 'No', 'NSW', 'ZX98YW'),
    ('Ada Quill-Fixture', '00789', 40908, 31, 'yes', 'QLD', 'QQ11RR'),
]
HEADERS = ['Name', 'Student ID', 'Date of Birth', 'DOB Day', 'Approved', 'State', 'Code']


def excel_serial_to_ddmmyyyy(serial):
    return (dt.date(1899, 12, 30) + dt.timedelta(days=serial)).strftime('%d/%m/%Y')


def build_form(path):
    doc = fitz.open()
    page = doc.new_page(width=420, height=500)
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
    doc.save(path)
    doc.close()


def build_workbook(path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Data Entry'
    ws.append(HEADERS)
    for row in STUDENTS:
        ws.append(list(row))
    for r in range(2, len(STUDENTS) + 2):
        ws.cell(row=r, column=2).number_format = '@'   # keep leading zeros
    wb.save(path)


class Run:
    def __init__(self, scratch):
        self.scratch = Path(scratch)
        self.data_dir = self.scratch / 'appdata'
        self.out_dir = self.scratch / 'output'
        self.pdf = self.scratch / 'Fixture Form.pdf'
        self.xlsx = self.scratch / 'fixture students.xlsx'
        self.results = []          # (ok, message)
        self.dialogs = []          # message boxes or unexpected windows
        self.tk_errors = []
        self.completed = None      # args passed to generation_complete_tab3

    def check(self, ok, message):
        self.results.append((bool(ok), message))

    def drive(self):
        import pdf_generator as pg

        self.data_dir.mkdir()
        self.out_dir.mkdir()
        build_form(str(self.pdf))
        build_workbook(str(self.xlsx))

        def record_box(kind):
            def _box(*args, **kwargs):
                self.dialogs.append(f"messagebox.{kind}: {args[:2]}")
                return False if kind.startswith('ask') else None
            return _box

        def answer_dialogs(_self, window=None):
            target = window if window is not None else _self
            if isinstance(target, pg.FieldTypeAuditDialog):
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

            original_complete = app.generation_complete_tab3

            def complete(*args, **kwargs):
                original_complete(*args, **kwargs)
                self.completed = (args, kwargs)
            app.generation_complete_tab3 = complete

            def step_analyse():
                app.pdf_template_path.set(str(self.pdf))
                app.analyze_pdf_fields()
                root.after(200, step_load)

            def step_load():
                app.excel_file_path.set(str(self.xlsx))
                app.output_dir_path.set(str(self.out_dir))
                app.load_data_tab3()
                root.after(500, step_generate)

            def step_generate():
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
        self.check(len(fields) == 7, f"analysis found {len(fields)} of 7 fields")
        unmapped = [n for n, f in fields.items() if not f.excel_column]
        self.check(not unmapped, f"auto-map mapped every field (unmapped: {unmapped or 'none'})")
        critical = sorted(n for n, f in fields.items() if f.is_critical)
        self.check(critical == ['Name', 'Student_ID'],
                   f"Name and Student_ID marked as identifiers (got {critical})")
        self.check(fields.get('Date_of_Birth') and fields['Date_of_Birth'].data_type == 'date',
                   "Date_of_Birth typed as a date")
        self.check(fields.get('DOB_Day') and fields['DOB_Day'].data_type != 'date',
                   "split DOB_Day box not typed as a date")
        self.check(self.completed is not None, "generation finished")
        if self.completed:
            args, _ = self.completed
            success, _folder = args[0], args[1]
            errors = args[2] if len(args) > 2 else []
            warnings = args[3] if len(args) > 3 else []
            self.check(success == len(STUDENTS),
                       f"{success} of {len(STUDENTS)} PDFs reported created")
            self.check(not errors, f"no row errors ({len(errors)})")
            self.check(not warnings, f"no value warnings ({len(warnings)})")
        self.check(app.results_frame_tab3.winfo_manager() == 'pack',
                   "result shown inline in results_frame_tab3")
        summary = app.results_summary_tab3.cget('text')
        self.check(f"{len(STUDENTS)} PDF(s) created" in summary, f"inline summary: {summary!r}")

    def close_log(self):
        import logging
        logger = logging.getLogger('bulk_pdf_generator')
        for handler in list(logger.handlers):
            if str(self.data_dir) in getattr(handler, 'baseFilename', ''):
                logger.removeHandler(handler)
                handler.close()

    def inspect_outputs(self):
        pdfs = sorted(self.out_dir.glob('*.pdf'))
        self.check(len(pdfs) == len(STUDENTS), f"{len(pdfs)} PDF files in the output folder")
        for name, sid, dob, day, approved, state, code in STUDENTS:
            match = [p for p in pdfs if p.name.startswith(name.split('’')[0].split(' ')[0])]
            if len(match) != 1:
                self.check(False, f"one output file for {name} (found {len(match)})")
                continue
            reader = PdfReader(str(match[0]))
            values = {k: v.get('/V') for k, v in (reader.get_fields() or {}).items()}
            ticked = approved.lower() == 'yes'
            expect = {
                'Name': name,
                'Student_ID': sid,
                'Date_of_Birth': excel_serial_to_ddmmyyyy(dob),
                'DOB_Day': str(day),
                'State': state,
                'Code': code,
            }
            bad = {k: (str(values.get(k)), v) for k, v in expect.items()
                   if str(values.get(k)) != v}
            box = str(values.get('Approved'))
            box_ok = (box not in ('None', '/Off', 'Off')) if ticked else box in ('None', '/Off', 'Off')
            if not box_ok:
                bad['Approved'] = (box, 'ticked' if ticked else 'not ticked')
            self.check(not bad, f"{match[0].name}: all 7 fields correct"
                       + (f" (wrong: {bad})" if bad else ''))

    def inspect_log(self):
        log = self.data_dir / 'app.log'
        if not log.exists():
            self.check(False, "app.log was written")
            return
        text = log.read_text(encoding='utf-8', errors='replace')
        self.check('BulkPDFGenerator started' in text, "app.log is this run's log")
        leaked = [v for row in STUDENTS for v in (row[0], row[0].split()[0], row[1], row[6])
                  if v in text]
        self.check(not leaked, f"no student data in app.log (found: {leaked or 'none'})")

    def report(self):
        self.check(not self.dialogs, f"no message boxes or stray dialogs ({self.dialogs or 'none'})")
        self.check(not self.tk_errors, "no Tk callback errors"
                   + (f":\n{chr(10).join(self.tk_errors)}" if self.tk_errors else ''))
        print(f"verify_e2e: {len(STUDENTS)} invented students, scratch folder {self.scratch}")
        for ok, message in self.results:
            print(f"  {'PASS' if ok else 'FAIL'}  {message}")
        failed = sum(1 for ok, _ in self.results if not ok)
        print(f"verify_e2e: {'PASSED' if not failed else f'FAILED ({failed} checks)'}")
        return 0 if not failed else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--keep', action='store_true',
                        help='keep the scratch folder (form, workbook, outputs, app.log)')
    args = parser.parse_args()

    scratch = tempfile.mkdtemp(prefix='bulkpdf-verify-')
    run = Run(scratch)
    try:
        run.drive()
        run.inspect_outputs()
        run.inspect_log()
    except Exception:
        run.check(False, "script crashed:\n" + traceback.format_exc())
    code = run.report()
    if not args.keep:
        shutil.rmtree(scratch, ignore_errors=True)
    return code


if __name__ == '__main__':
    sys.exit(main())
