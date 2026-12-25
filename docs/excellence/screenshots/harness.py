"""Read-only UX audit harness: drives the app in-process and captures its own windows.

Usage: harness.py <prefix> <font_scale> <WxH>
Writes only under this scratch folder.
"""
import json
import os
import shutil
import subprocess
import sys
import time
import tkinter as tk
import tkinter.font as tkfont
import traceback
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
REPO = Path('/Users/davidarmstrong/Antigravity/VCAA_PDF_App')
sys.path.insert(0, str(REPO))
os.chdir(HERE)

PREFIX, SCALE, GEOM = sys.argv[1], float(sys.argv[2]), sys.argv[3]
SHOTS = HERE / 'shots2'
SHOTS.mkdir(exist_ok=True)
WORK = HERE / f'work_{PREFIX}_{os.getpid()}'
(WORK / 'appdata').mkdir(parents=True)
(WORK / 'out').mkdir()

PDF = HERE / 'samples' / 'Evidence Application sample PDF from VCAA.pdf'
XLSX = HERE / 'samples' / 'sample data.xlsx'
PROBLEM = WORK / 'problem data.xlsx'

import openpyxl  # noqa: E402


def build_problem_workbook():
    """Copy of the sample data with invented rows: a blank surname, a renamed column, many rows."""
    wb = openpyxl.load_workbook(XLSX)
    ws = wb['Sheet1']
    headers = [c.value for c in ws[1]]
    base = [c.value for c in ws[2]]
    for i in range(30):
        row = list(base)
        row[0] = f'Fixture{i:02d}'
        row[1] = 'Testy'
        ws.append(row)
    ws.cell(row=3, column=1).value = None          # missing surname
    for idx, h in enumerate(headers, start=1):
        if h and str(h).strip() == 'Provision 2':
            ws.cell(row=1, column=idx).value = 'Prov two'
    del wb['Sheet2']
    wb.save(PROBLEM)


build_problem_workbook()

log = {'shots': [], 'messageboxes': [], 'tk_errors': [], 'focus': {}, 'widgets': {}}


def win_ids():
    out = subprocess.run([str(HERE / 'winid'), str(os.getpid())],
                         capture_output=True, text=True).stdout
    rows = []
    for line in out.splitlines():
        p = line.split(None, 5)
        rows.append((p[0], p[5] if len(p) > 5 else '', float(p[3]) * float(p[4])))
    rows.sort(key=lambda r: -r[2])
    return rows


def pump(root, ms):
    end = time.time() + ms / 1000
    while time.time() < end:
        root.update()
        time.sleep(0.01)


def shoot(root, name, title='Bulk PDF Generator'):
    pump(root, 350)
    path = SHOTS / f'{PREFIX}_{name}.png'
    errs = []
    for attempt in range(5):
        for wid, wname, _area in win_ids():
            if title in wname:
                r = subprocess.run(['screencapture', '-x', '-o', '-l', wid, str(path)],
                                   capture_output=True, text=True)
                if r.returncode == 0:
                    log['shots'].append((str(path), 0, f'attempt {attempt}'))
                    return
                errs.append(r.stderr.strip())
        pump(root, 500)
    log['shots'].append((str(path), -1, f'no capturable window titled {title!r} {errs[:2]}'))


def describe(w):
    cls = w.winfo_class()
    txt = ''
    try:
        txt = str(w.cget('text'))
    except Exception:
        pass
    return f"{cls}:{txt[:40]}" if txt else cls


def focus_order(root, start, limit=70):
    order = []
    start.focus_force()
    root.update()
    w = start
    seen = set()
    for _ in range(limit):
        w = w.tk_focusNext()
        if w is None or str(w) in seen:
            break
        seen.add(str(w))
        if w.winfo_toplevel() is root and w.winfo_viewable():
            order.append(describe(w))
    return order


def dump_clickables(root, tag):
    """Sizes (in Tk pixels) of every mapped button/combobox/entry/clickable label."""
    rows = []

    def walk(w):
        try:
            cls = w.winfo_class()
            if w.winfo_viewable() and cls in ('TButton', 'TCombobox', 'TEntry', 'TRadiobutton', 'Label'):
                clickable = cls != 'Label' or bool(w.bind('<Button-1>'))
                if clickable:
                    rows.append((describe(w), w.winfo_width(), w.winfo_height(),
                                 str(w.cget('takefocus')) if 'takefocus' in w.keys() else ''))
        except Exception:
            pass
        for c in w.winfo_children():
            walk(c)
    walk(root)
    log['widgets'][tag] = rows


def main():
    import pdf_generator as pg
    import theme

    root = tk.Tk()
    if SCALE != 1.0:
        theme.FONT_SCALE = theme.FONT_SCALE * SCALE
        for fname in tkfont.names(root):
            f = tkfont.nametofont(fname)
            f.configure(size=round(f.cget('size') * SCALE))
    root.report_callback_exception = (
        lambda *exc: log['tk_errors'].append(''.join(traceback.format_exception(*exc))))

    def record_box(kind):
        def _box(*args, **kwargs):
            log['messageboxes'].append(f"{kind}: {args[:2]}")
            return False if kind.startswith('ask') else None
        return _box

    def answer_dialogs(_self, window=None):
        target = window if window is not None else _self
        if isinstance(target, pg.FieldTypeAuditDialog):
            pump(root, 300)
            shoot(root, '05_audit_dialog', 'Review Field Types')
            target.on_apply()
        elif isinstance(target, pg.SchoolSetupDialog):
            pump(root, 300)
            shoot(root, '04_school_dialog', 'School Setup')
            target.name_var.set('Fixture High School')
            target.on_save()
        elif isinstance(target, tk.Toplevel) and target.title() == 'Select Sheet':
            pump(root, 300)
            shoot(root, '08_sheet_picker', 'Select Sheet')

            def find(w):
                for c in w.winfo_children():
                    if c.winfo_class() == 'TButton' and 'Load this sheet' in str(c.cget('text')):
                        return c
                    r = find(c)
                    if r:
                        return r
            find(target).invoke()
        else:
            log['messageboxes'].append(f"unexpected dialog {type(target).__name__}")
            target.destroy()

    patches = [mock.patch.object(pg, '_resolve_data_dir', return_value=str(WORK / 'appdata')),
               mock.patch.object(pg.BulkPDFGenerator, '_maybe_auto_check_update', lambda self: None),
               mock.patch.object(tk.Misc, 'wait_window', answer_dialogs)]
    for k in ('askopenfilename', 'asksaveasfilename', 'askdirectory'):
        patches.append(mock.patch.object(pg.filedialog, k, lambda *a, **kw: ''))
    for k in ('showerror', 'showwarning', 'showinfo', 'askyesno', 'askokcancel', 'askyesnocancel'):
        patches.append(mock.patch.object(pg.messagebox, k, record_box(k)))
    for p in patches:
        p.start()

    done = {'gen': None}
    app = None
    try:
        pg.resolve_font_family()
        pg.apply_dark_theme(root)
        app = pg.BulkPDFGenerator(root)
        root.geometry(GEOM + '+40+40')
        root.minsize(400, 300)
        root.lift()
        log['font_family'] = theme.SYSTEM_FONTS['family']
        log['tk'] = tk.TkVersion
        log['geometry_requested'] = GEOM

        orig_complete = app.generation_complete_tab3

        def complete(*a, **k):
            orig_complete(*a, **k)
            done['gen'] = a
        app.generation_complete_tab3 = complete

        nb = app.notebook
        steps = []

        def s_empty():
            log['geometry_actual'] = root.geometry()
            nb.select(0); shoot(root, '01_tab0_getting_started')
            nb.select(1); shoot(root, '02_tab1_empty')
            dump_clickables(root, 'tab1_empty')
            log['focus']['tab1_empty'] = focus_order(root, nb)
            nb.select(3); shoot(root, '03_tab3_empty')
            dump_clickables(root, 'tab3_empty')
            log['focus']['tab3_empty'] = focus_order(root, nb)
            log['tab2_state_initial'] = str(nb.tab(2, 'state'))
            # empty-state actions a confused teacher might try
            app.load_data_tab3()
            app.prompt_school_setup()
            nb.select(4); shoot(root, '12_about')

        def s_analyse():
            nb.select(1)
            app.pdf_template_path.set(str(PDF))
            app.analyze_pdf_fields()

        def s_after_analyse():
            kids = app.fields_tree.get_children()
            app.fields_tree.selection_set(kids[0])
            app.fields_tree.focus(kids[0])
            pump(root, 1200)
            shoot(root, '06_tab1_analysed_top')
            app.tab1_container.canvas.yview_moveto(1.0)
            pump(root, 400)
            shoot(root, '06b_tab1_analysed_bottom')
            app.tab1_container.canvas.yview_moveto(0.0)
            nb.select(2); shoot(root, '07_tab2_no_data')

        def s_load():
            nb.select(3)
            app.excel_file_path.set(str(XLSX))
            app.output_dir_path.set(str(WORK / 'out'))
            app.load_data_tab3()

        def s_after_load():
            shoot(root, '09_tab3_loaded_top')
            dump_clickables(root, 'tab3_loaded')
            log['focus']['tab3_loaded'] = focus_order(root, nb)
            app.tab3_container.canvas.yview_moveto(1.0)
            pump(root, 300)
            shoot(root, '09b_tab3_loaded_bottom')
            app.tab3_container.canvas.yview_moveto(0.0)
            nb.select(2); shoot(root, '10_tab2_mapped')
            dump_clickables(root, 'tab2_mapped')
            log['focus']['tab2_mapped'] = focus_order(root, nb, limit=20)
            nb.select(3)
            app.start_generation_tab3()

        def s_wait_gen(elapsed=0):
            if done['gen'] is None and elapsed < 60000:
                root.after(200, s_wait_gen, elapsed + 200)
                return
            pump(root, 300)
            shoot(root, '11_tab3_results')
            log['results_summary'] = app.results_summary_tab3.cget('text')
            log['status_bar'] = app.status_label.cget('text')
            log['results_detail'] = app.results_detail_tab3.get('1.0', 'end')[:1500]
            log['out_files'] = sorted(os.listdir(WORK / 'out'))[:4]
            root.after(100, s_problem)

        def s_problem():
            app.excel_file_path.set(str(PROBLEM))
            app.load_data_tab3()
            root.after(600, s_after_problem)

        def s_after_problem():
            shoot(root, '13_tab3_problem_top')
            log['validation_text'] = app.validation_text_tab3.get('1.0', 'end')
            log['validation_height_lines'] = app.validation_text_tab3.cget('height')
            log['summary_label'] = app.summary_label_tab3.cget('text')
            app.tab3_container.canvas.yview_moveto(1.0)
            pump(root, 300)
            shoot(root, '13b_tab3_problem_bottom')
            nb.select(2); shoot(root, '14_tab2_problem')
            nb.select(3)
            app.deselect_all_tab3()
            app.tab3_container.canvas.yview_moveto(0.0)
            shoot(root, '15_tab3_none_selected')
            root.after(100, root.quit)

        chain = [s_empty, s_analyse, s_after_analyse, s_load, s_after_load, s_wait_gen]

        def run(i=0):
            if i >= len(chain):
                return
            try:
                chain[i]()
            except Exception:
                log['tk_errors'].append(traceback.format_exc())
            if chain[i] is not s_wait_gen:
                root.after(700, run, i + 1)
        root.after(800, run)
        root.after(170000, root.quit)
        root.mainloop()
    finally:
        for p in patches:
            p.stop()
        try:
            if app:
                app._closing = True
                app._close_preview_generator()
        except Exception:
            pass
        root.destroy()
        (HERE / f'log_{PREFIX}.json').write_text(json.dumps(log, indent=1, default=str))


main()
