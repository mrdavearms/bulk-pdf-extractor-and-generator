"""Stage 3, step S1: the Generate tab is safe to use.

One batch at a time, analysis without pressing Analyse, Cancel, closing
mid-batch, and old results cleared on load. Driven through the app's real
methods without a window (tests/_headless.py); forms and data are invented
and generated in tmp_path.
"""
import os
import tkinter as tk
from unittest import mock

import fitz
import openpyxl
import pandas as pd

import pdf_generator
from models import AppSettings, PDFField
from pdf_generator import BulkPDFGenerator
from tests._form_fixture import build_mixed_form
from tests._headless import (
    Var, build_seven_field_form, build_text_form, make_app, patched_messagebox,
)

FORM_FIELDS = ['Surname', 'First_Name', 'Student_ID', 'Class']
ROWS = [['Quill-Fixture', 'Ada', '00123', '9A'],
        ['Núñez-Fixture', 'Mateo', '00456', '9B'],
        ['Okafor-Fixture', 'Zara', '00789', '9C']]


class _InlineThread:
    """threading.Thread stand-in that runs the worker in start()."""

    def __init__(self, target=None, args=(), kwargs=None, daemon=None):
        self._target, self._args = target, args
        self.daemon = daemon

    def start(self):
        self._target(*self._args)

    def is_alive(self):
        return False


class _HeldThread:
    """threading.Thread stand-in that records the worker and runs it on demand."""
    made = []

    def __init__(self, target=None, args=(), kwargs=None, daemon=None):
        self._target, self._args = target, args
        self.daemon = daemon
        self.started = False
        self.finished = False
        _HeldThread.made.append(self)

    def start(self):
        self.started = True

    def is_alive(self):
        return self.started and not self.finished

    def run_now(self):
        self._target(*self._args)
        self.finished = True


def _field(name, critical=False):
    return PDFField(
        field_name=name, field_type='Text', page=1, length=None,
        is_combed=False, combed_fields=[], rect=(0, 0, 10, 10),
        is_critical=critical, excel_column=name.replace('_', ' '))


def _batch_app(tmp_path, rows=ROWS):
    """An app with data loaded and every row selected, ready to press Generate."""
    pdf = tmp_path / 'form.pdf'
    build_text_form(str(pdf), FORM_FIELDS)
    data_dir = tmp_path / 'data'
    data_dir.mkdir(exist_ok=True)

    app = make_app()
    app.pdf_template_path.set(str(pdf))
    app.excel_file_path.set(str(data_dir / 'students.xlsx'))   # only its folder is used
    app.template_name_var.set('Camp Form')
    app.settings = AppSettings(templates_directory=str(tmp_path / 'templates'),
                               school_name='Fixture Valley College', school_year='2026')
    app.analyzed_fields = [_field(n, critical=n in ('Surname', 'First_Name'))
                           for n in FORM_FIELDS]
    app.pdf_fields = list(FORM_FIELDS)
    app.df = pd.DataFrame(rows, columns=['Surname', 'First Name', 'Student ID', 'Class'],
                          dtype=object)
    app.selected_rows = {f'I{n:03d}': {'selected': True, 'index': idx}
                         for n, idx in enumerate(app.df.index)}
    app.progress_var_tab3 = mock.MagicMock()
    app.results_frame_tab3 = mock.MagicMock()
    app.generate_btn_tab3 = mock.MagicMock()
    app.selection_count_label_tab3 = mock.MagicMock()
    app.tree_tab3 = mock.MagicMock()
    app.tree_tab3.item.return_value = ['Yes', 1, 'x', 'Ready']
    app.update_status = mock.MagicMock()
    app.update_progress_tab3 = mock.MagicMock()
    app.generation_complete_tab3 = mock.MagicMock()
    app._show_generation_error = mock.MagicMock()
    return app


def _out_dir(tmp_path):
    return tmp_path / 'data' / 'Completed Applications'


def _pdfs(folder):
    return sorted(n for n in os.listdir(folder) if n.endswith('.pdf'))


def _button_states(app):
    return [c.kwargs.get('state') for c in app.generate_btn_tab3.config.call_args_list
            if 'state' in c.kwargs]


# ── 1. One batch at a time ───────────────────────────────────────────────────

class TestOneBatchAtATime:

    def test_two_clicks_and_a_row_toggle_start_one_worker_and_write_n_files(self, tmp_path):
        app = _batch_app(tmp_path)
        _HeldThread.made = []
        with patched_messagebox(), \
                mock.patch.object(pdf_generator.threading, 'Thread', _HeldThread):
            app.start_generation_tab3()
            # The teacher clicks a row, Select All and Deselect All while the
            # batch runs, then presses Generate again.
            app.tree_tab3.identify_row.return_value = 'I001'
            app.toggle_selection_tab3(mock.MagicMock(y=5))
            app.deselect_all_tab3()
            app.select_all_tab3()
            app.start_generation_tab3()
            app.start_generation_tab3()

            assert len(_HeldThread.made) == 1, "a second worker was started mid-batch"
            assert tk.NORMAL not in _button_states(app), \
                "the Generate button was re-enabled while a batch was running"

            _HeldThread.made[0].run_now()

        app.generation_complete_tab3.assert_called_once()
        assert app.generation_complete_tab3.call_args[0][0] == len(ROWS)
        names = _pdfs(_out_dir(tmp_path))
        assert len(names) == len(ROWS), names
        assert not [n for n in names if '(1)' in n], names

    def test_a_new_batch_can_start_once_the_first_has_finished(self, tmp_path):
        app = _batch_app(tmp_path)
        _HeldThread.made = []
        with patched_messagebox(), \
                mock.patch.object(pdf_generator.threading, 'Thread', _HeldThread):
            app.start_generation_tab3()
            _HeldThread.made[0].run_now()
            app.start_generation_tab3()
        assert len(_HeldThread.made) == 2

    def test_a_batch_that_fails_outright_frees_the_button_again(self, tmp_path):
        app = _batch_app(tmp_path)
        app.pdf_template_path.set(str(tmp_path / 'gone.pdf'))   # the worker cannot open it
        app._analyzed_pdf_path = None
        _HeldThread.made = []
        with patched_messagebox(), \
                mock.patch.object(pdf_generator.threading, 'Thread', _HeldThread):
            app.start_generation_tab3()
            _HeldThread.made[0].run_now()
            app._show_generation_error.assert_called_once()
            app.start_generation_tab3()
        assert len(_HeldThread.made) == 2


# ── 3. Cancel ────────────────────────────────────────────────────────────────

class TestCancel:

    def test_the_worker_stops_after_the_row_it_is_on(self, tmp_path):
        app = _batch_app(tmp_path)
        real = BulkPDFGenerator._generate_single_pdf
        written = []

        def fill_then_cancel(ctx, row, output_path):
            result = real(app, ctx, row, output_path)
            written.append(output_path)
            app.cancel_generation_tab3()        # Cancel pressed while row 1 is written
            return result
        app._generate_single_pdf = fill_then_cancel

        with patched_messagebox(), \
                mock.patch.object(pdf_generator.threading, 'Thread', _InlineThread):
            app.start_generation_tab3()

        assert len(written) == 1
        app.generation_complete_tab3.assert_called_once()
        call = app.generation_complete_tab3.call_args
        assert call[0][0] == 1                      # one PDF created
        assert call[1] == {'stopped_of': len(ROWS)}
        # The run summary workbook is written on Cancel too; nothing else may be there.
        files = [n for n in os.listdir(_out_dir(tmp_path)) if not n.startswith('Run summary ')]
        assert len(files) == 1 and files[0].endswith('.pdf'), files   # no .part left

    def test_a_finished_batch_is_not_reported_as_stopped(self, tmp_path):
        app = _batch_app(tmp_path)
        with patched_messagebox(), \
                mock.patch.object(pdf_generator.threading, 'Thread', _InlineThread):
            app.start_generation_tab3()
        assert app.generation_complete_tab3.call_args[1] == {}

    def test_cancel_does_nothing_when_no_batch_is_running(self, tmp_path):
        app = _batch_app(tmp_path)
        app.cancel_generation_tab3()
        with patched_messagebox(), \
                mock.patch.object(pdf_generator.threading, 'Thread', _InlineThread):
            app.start_generation_tab3()
        assert app.generation_complete_tab3.call_args[0][0] == len(ROWS)

    def test_what_the_teacher_is_told(self):
        summary = BulkPDFGenerator.batch_summary
        assert summary(3, [], []) == ('success', '3 PDFs created.')
        assert summary(1, [], []) == ('success', '1 PDF created.')
        assert summary(9, ['a', 'b'], []) == ('warning', '9 PDFs created. 2 to check.')
        assert summary(7, ['a'], ['b', 'c']) == (
            'error', '7 PDFs created. 1 to check. 2 failed.')
        assert summary(4, [], [], stopped_of=39) == (
            'warning', 'Stopped. 4 of 39 PDFs created.')
        assert summary(4, [], ['x'], stopped_of=39) == (
            'error', 'Stopped. 4 of 39 PDFs created. 1 failed.')
        for _kind, text in (summary(3, ['a'], ['b']), summary(1, [], [], stopped_of=2)):
            assert not set(text) & set('✅⚠❌')


# ── 4. Closing mid-batch ─────────────────────────────────────────────────────

class TestClosingMidBatch:

    def _running_app(self):
        app = make_app()
        app.root = mock.MagicMock()
        app._close_preview_generator = mock.MagicMock()
        app._show_close_confirm = mock.MagicMock()
        app._generating = True
        app._generation_thread = mock.MagicMock()
        app._generation_thread.is_alive.return_value = True
        return app

    def test_closing_while_a_batch_runs_asks_first(self):
        app = self._running_app()
        with patched_messagebox() as boxes:
            app.on_closing()
        app._show_close_confirm.assert_called_once()
        app.root.destroy.assert_not_called()
        assert app._closing is False
        assert not boxes.mock_calls, "must ask inline: a message box can freeze macOS"

    def test_closing_with_no_batch_closes_at_once(self):
        app = self._running_app()
        app._generating = False
        app.on_closing()
        app._show_close_confirm.assert_not_called()
        app.root.destroy.assert_called_once()
        assert app._closing is True

    def test_stop_and_close_waits_for_the_row_in_hand_then_closes(self):
        app = self._running_app()
        app.stop_and_close()
        assert app._cancel_requested is True
        app.root.destroy.assert_not_called()          # worker still on its row
        delay, callback = app.root.after.call_args[0][:2]
        assert delay <= 200
        extra = app.root.after.call_args[0][2:]

        app._generation_thread.is_alive.return_value = False
        callback(*extra)
        app.root.destroy.assert_called_once()
        assert app._closing is True

    def test_stop_and_close_gives_up_waiting_after_five_seconds(self):
        app = self._running_app()
        with mock.patch.object(pdf_generator.time, 'monotonic', return_value=100.0):
            app.stop_and_close()
        delay, callback = app.root.after.call_args[0][:2]
        extra = app.root.after.call_args[0][2:]
        with mock.patch.object(pdf_generator.time, 'monotonic', return_value=105.1):
            callback(*extra)
        app.root.destroy.assert_called_once()

    def test_keep_going_leaves_the_batch_alone(self):
        app = self._running_app()
        app._hide_close_confirm = mock.MagicMock()
        app.keep_going()
        app._hide_close_confirm.assert_called_once()
        assert app._cancel_requested is False
        app.root.destroy.assert_not_called()

    def test_the_worker_posts_nothing_once_the_window_is_closing(self):
        app = make_app()
        app.root = mock.MagicMock()
        app._closing = True
        app._post_to_ui(mock.MagicMock())
        app.root.after.assert_not_called()

    def test_the_worker_does_not_raise_when_the_window_has_gone(self):
        app = make_app()
        app.root = mock.MagicMock()
        app.root.after.side_effect = RuntimeError('main thread is not in main loop')
        app._post_to_ui(mock.MagicMock())               # must not raise
        app.root.after.side_effect = tk.TclError('application has been destroyed')
        app._post_to_ui(mock.MagicMock())

    def test_late_callbacks_do_nothing_after_close(self):
        app = make_app()
        app._closing = True
        app._generating = True
        handler = mock.MagicMock()
        app._batch_ended_tab3(handler, (1, 'folder', [], []))
        handler.assert_not_called()
        app.update_progress_tab3(50, 'x', 1, 2)         # no widgets: must not raise


# ── 5. Old results cleared on load ───────────────────────────────────────────

def _load_app(tmp_path, data_file):
    pdf = tmp_path / 'form.pdf'
    if not pdf.exists():
        build_text_form(str(pdf), FORM_FIELDS)
    app = make_app()
    app.pdf_template_path.set(str(pdf))
    app.excel_file_path.set(str(data_file))
    app.analyzed_fields = [_field(n) for n in FORM_FIELDS]
    app.selected_rows = {}
    app._pick_excel_sheet = mock.MagicMock(return_value=None)
    app._rebuild_preview_treeview = mock.MagicMock()
    app.validate_data_tab3 = mock.MagicMock()
    app.show_preview_tab3 = mock.MagicMock()
    app.select_all_tab3 = mock.MagicMock()
    app._refresh_tab2_mappings = mock.MagicMock()
    app.generate_btn_tab3 = mock.MagicMock()
    app.results_frame_tab3 = mock.MagicMock()
    app.progress_var_tab3 = mock.MagicMock()
    app.progress_label_tab3 = mock.MagicMock()
    app.status_label = mock.MagicMock()
    return app


CSV_TEXT = ("Surname,First Name,Student ID,Class\n"
            "Quill-Fixture,Ada,00123,9A\n"
            "Núñez-Fixture,Mateo,00456,9B\n"
            "Okafor-Fixture,Zara,00789,9C\n")


class TestOldResultsClearedOnLoad:

    def test_a_good_load_clears_the_last_batch_and_says_what_was_loaded(self, tmp_path):
        csv = tmp_path / 'Students.csv'
        csv.write_bytes(CSV_TEXT.encode('utf-8-sig'))
        app = _load_app(tmp_path, csv)
        with patched_messagebox():
            app.load_data_tab3()

        app.results_frame_tab3.pack_forget.assert_called()
        app.progress_var_tab3.set.assert_called_with(0)
        app.progress_label_tab3.config.assert_called_with(text='')
        assert app.status_label.config.call_args[1]['text'] == 'Loaded 3 rows from Students.csv'
        kind, text = app._strip_state
        assert text.startswith('Loaded 3 rows from Students.csv')
        assert kind in ('success', 'warning')

    def test_a_failed_load_clears_the_last_batch_too(self, tmp_path):
        broken = tmp_path / 'broken.xlsx'
        broken.write_bytes(b'this is not a workbook')
        app = _load_app(tmp_path, broken)
        with patched_messagebox():
            app.load_data_tab3()

        app.results_frame_tab3.pack_forget.assert_called()
        app.progress_var_tab3.set.assert_called_with(0)
        app.progress_label_tab3.config.assert_called_with(text='')
        kind, text = app._strip_state
        assert kind == 'error'
        assert 'broken.xlsx' in text

    def test_loading_is_refused_while_a_batch_runs(self, tmp_path):
        csv = tmp_path / 'Students.csv'
        csv.write_bytes(CSV_TEXT.encode('utf-8-sig'))
        app = _load_app(tmp_path, csv)
        app._generating = True
        with patched_messagebox():
            app.load_data_tab3()
        assert app.df is None
        app.results_frame_tab3.pack_forget.assert_not_called()
        app.generate_btn_tab3.config.assert_not_called()


# ── 2. Generating without pressing Analyse still ticks boxes ─────────────────

def _mixed_workbook(path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(['Student Name', 'Approved', 'State', 'Subject'])
    ws.append(['Ada Quill-Fixture', 'Yes', 'NSW', 'English'])
    ws.append(['Mateo Núñez-Fixture', 'No', 'VIC', 'Maths'])
    wb.save(path)


def _fresh_app(tmp_path, pdf):
    """A just-opened app: nothing analysed, the form and spreadsheet chosen on Tab 3."""
    xlsx = tmp_path / 'students.xlsx'
    _mixed_workbook(xlsx)
    app = make_app()
    app.pdf_template_path.set(str(pdf))
    app.excel_file_path.set(str(xlsx))
    app.output_dir_path.set('')
    app.naming_option_var = Var('auto')
    app.settings = AppSettings(templates_directory=str(tmp_path / 'templates'),
                               school_name='Fixture Valley College', school_year='2026')
    app.selected_rows = {}
    for name in ('preview_canvas', 'fields_tree', 'stats_label', 'header_status',
                 'status_template', 'notebook', 'update_status', '_refresh_tab2_mappings',
                 '_rebuild_preview_treeview', 'validate_data_tab3', 'select_all_tab3',
                 'generate_btn_tab3', 'results_frame_tab3', 'progress_var_tab3',
                 'progress_label_tab3',
                 'update_progress_tab3', 'generation_complete_tab3',
                 '_show_generation_error', '_pick_excel_sheet'):
        setattr(app, name, mock.MagicMock())
    app.fields_tree.get_children.return_value = []

    def select_everything():
        app.selected_rows = {f'I{n:03d}': {'selected': True, 'index': idx}
                             for n, idx in enumerate(app.df.index)}
    app.show_preview_tab3 = select_everything
    return app


def _no_windows():
    """Patches that fail the test if analysis opens a dialog or touches a real preview."""
    return (mock.patch.object(pdf_generator, 'VisualPreviewGenerator'),
            mock.patch.object(pdf_generator, 'PreviewRenderer'),
            mock.patch.object(pdf_generator.FieldTypeAuditDialog, '__init__',
                              side_effect=AssertionError('the field-type dialog opened')),
            mock.patch.object(pdf_generator, 'TemplateNameDialog',
                              side_effect=AssertionError('the name dialog opened')))


def _box_values(folder):
    """{Student_Name: Approved value} for every PDF in folder."""
    found = {}
    for name in _pdfs(folder):
        doc = fitz.open(os.path.join(folder, name))
        values = {w.field_name: w.field_value for w in doc[0].widgets()}
        doc.close()
        found[values['Student_Name']] = values['Approved']
    return found


class TestGenerateWithoutPressingAnalyse:

    def test_a_yes_cell_ticks_the_box(self, tmp_path):
        pdf = tmp_path / 'form.pdf'
        build_mixed_form(str(pdf))
        app = _fresh_app(tmp_path, pdf)
        p1, p2, p3, p4 = _no_windows()
        with patched_messagebox() as boxes, p1, p2, p3, p4, \
                mock.patch.object(pdf_generator.threading, 'Thread', _InlineThread):
            app.load_data_tab3()
            app.start_generation_tab3()

        assert not boxes.mock_calls, boxes.mock_calls
        app._show_generation_error.assert_not_called()
        app.generation_complete_tab3.assert_called_once()
        success, folder, errors, warnings = app.generation_complete_tab3.call_args[0]
        assert (success, errors, warnings) == (2, [], [])
        boxes_by_student = _box_values(folder)
        assert boxes_by_student['Ada Quill-Fixture'] not in (False, 'Off', '', None), \
            f"a 'Yes' cell left the box unticked: {boxes_by_student}"
        assert boxes_by_student['Mateo Núñez-Fixture'] in (False, 'Off', '', None)

    def test_the_form_is_read_before_columns_are_matched(self, tmp_path):
        pdf = tmp_path / 'form.pdf'
        build_mixed_form(str(pdf))
        app = _fresh_app(tmp_path, pdf)
        p1, p2, p3, p4 = _no_windows()
        with patched_messagebox(), p1, p2, p3, p4:
            app.load_data_tab3()
        by_name = {f.field_name: f for f in app.analyzed_fields}
        assert by_name['Approved'].field_type == 'CheckBox'
        assert {n: f.excel_column for n, f in by_name.items()} == {
            'Student_Name': 'Student Name', 'Approved': 'Approved',
            'State': 'State', 'Subject': 'Subject'}
        assert pdf_generator._same_path(app._analyzed_pdf_path, str(pdf))
        assert app._review_offer_tab3 is True      # the inline "Review field types" line

    def test_guessed_types_are_used_as_the_dialog_would_have_offered_them(self, tmp_path):
        pdf = tmp_path / 'form.pdf'
        build_seven_field_form(str(pdf))
        app = _fresh_app(tmp_path, pdf)
        p1, p2, p3, p4 = _no_windows()
        with patched_messagebox(), p1, p2, p3, p4:
            app.load_data_tab3()
        types = {f.field_name: f.data_type for f in app.analyzed_fields}
        assert types['Date_of_Birth'] == 'date'
        assert types['Surname'] == 'text'

    def test_a_form_already_analysed_is_not_analysed_again(self, tmp_path):
        pdf = tmp_path / 'form.pdf'
        build_mixed_form(str(pdf))
        app = _fresh_app(tmp_path, pdf)
        p1, p2, p3, p4 = _no_windows()
        with patched_messagebox(), p1, p2, p3, p4:
            app.load_data_tab3()                       # first load reads the form
            name_field = next(f for f in app.analyzed_fields
                              if f.field_name == 'Student_Name')
            name_field.excel_column = 'Subject'        # a mapping set by hand, not saved
            name_field.data_type = 'number'            # a type choice, not saved
            with mock.patch.object(pdf_generator, 'PDFAnalyzer',
                                   side_effect=AssertionError('analysed again')):
                # same file, written the way a different Browse dialog might
                # (not os.path.relpath: on Windows the temp folder can be on another drive)
                app.pdf_template_path.set(os.path.join(str(pdf.parent), '.', pdf.name))
                app.load_data_tab3()
                with mock.patch.object(pdf_generator.threading, 'Thread', _InlineThread):
                    app.start_generation_tab3()
        name_field = next(f for f in app.analyzed_fields if f.field_name == 'Student_Name')
        assert (name_field.excel_column, name_field.data_type) == ('Subject', 'number')

    def test_a_different_form_chosen_after_loading_is_read_before_generating(self, tmp_path):
        pdf = tmp_path / 'form.pdf'
        build_mixed_form(str(pdf))
        other = tmp_path / 'other form.pdf'
        build_text_form(str(other), ['Student_Name', 'State'])
        app = _fresh_app(tmp_path, pdf)
        p1, p2, p3, p4 = _no_windows()
        _HeldThread.made = []
        with patched_messagebox() as boxes, p1, p2, p3, p4, \
                mock.patch.object(pdf_generator.threading, 'Thread', _HeldThread):
            app.load_data_tab3()
            app.pdf_template_path.set(str(other))
            app.start_generation_tab3()
            # Nothing is generated on that click: the teacher sees the new
            # checks first.
            assert _HeldThread.made == []
            assert sorted(f.field_name for f in app.analyzed_fields) == ['State', 'Student_Name']
            assert all(f.excel_column for f in app.analyzed_fields)
            assert app._strip_state[0] == 'warning'
            app.start_generation_tab3()
            assert len(_HeldThread.made) == 1
        assert not boxes.mock_calls

    def test_a_locked_form_is_reported_inline_and_generate_stays_off(self, tmp_path):
        locked = tmp_path / 'locked.pdf'
        doc = fitz.open()
        doc.new_page(width=200, height=200)
        doc.save(str(locked), encryption=fitz.PDF_ENCRYPT_AES_256,
                 user_pw='secret', owner_pw='secret')
        doc.close()
        app = _fresh_app(tmp_path, locked)
        p1, p2, p3, p4 = _no_windows()
        with patched_messagebox() as boxes, p1, p2, p3, p4:
            app.load_data_tab3()
        assert not boxes.mock_calls, boxes.mock_calls
        kind, text = app._strip_state
        assert kind == 'error'
        assert 'protected with a password' in text
        assert tk.NORMAL not in _button_states(app)
        assert app.df is None

    def test_a_form_with_no_fields_is_reported_inline_and_generate_stays_off(self, tmp_path):
        flat = tmp_path / 'flat.pdf'
        doc = fitz.open()
        doc.new_page(width=200, height=200)
        doc.save(str(flat))
        doc.close()
        app = _fresh_app(tmp_path, flat)
        p1, p2, p3, p4 = _no_windows()
        with patched_messagebox() as boxes, p1, p2, p3, p4:
            app.load_data_tab3()
        assert not boxes.mock_calls, boxes.mock_calls
        kind, text = app._strip_state
        assert kind == 'error'
        assert 'no fillable form fields' in text
        assert tk.NORMAL not in _button_states(app)
        assert app.df is None

    def test_generation_never_starts_with_nothing_analysed(self, tmp_path):
        """The plain-text fallback in generation.py must be unreachable from the app."""
        app = _batch_app(tmp_path)
        app.analyzed_fields = []
        app.pdf_template_path.set(str(tmp_path / 'gone.pdf'))
        _HeldThread.made = []
        with patched_messagebox(), \
                mock.patch.object(pdf_generator.threading, 'Thread', _HeldThread):
            app.start_generation_tab3()
        assert _HeldThread.made == []
        assert app._strip_state[0] == 'error'
