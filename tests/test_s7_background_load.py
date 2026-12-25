# tests/test_s7_background_load.py
"""Stage 3, step S7: the Load button reads the spreadsheet off the main thread.

A big workbook takes seconds to read, and the window used to freeze while it
did. The Load button now says "Reading <file name>..." in the strip, switches
Load and Generate off, and reads the file on a worker thread. Everything that
touches the window or PyMuPDF (the sheet picker, analysis, the preview) still
runs on the main thread, when the worker hands its result back.

load_data_tab3() called plainly still reads before it returns: the build
check and the tests rely on that. Driven with no window. Every name is
invented.
"""
import inspect
import logging
import threading
import tkinter as tk
from unittest import mock

import data_loading
import pdf_generator
from pdf_generator import BulkPDFGenerator
from tests._headless import patched_messagebox
from tests.test_loading_spreadsheets import _write_workbook
from tests.test_wiring_b import _csv, _screen_app

CSV = ('Surname,Student ID\n'
       'Quill-Fixture,00123\n'
       'Núñez-Fixture,00456\n'
       'Okafor-Fixture,00789\n')
PRIVATE = ['Quill', 'Núñez', 'Okafor', '00123', '00456', '00789']


_RealThread = threading.Thread     # pdf_generator.threading.Thread is patched in these tests


class QueueRoot:
    """Stand-in for the Tk root: after() only queues; drain() is the main loop."""

    def __init__(self):
        self.queued = []

    def after(self, _delay, callback=None, *args):
        if callback is not None:
            self.queued.append((callback, args))

    def after_idle(self, callback, *args):
        self.queued.append((callback, args))

    def drain(self):
        while self.queued:
            callback, args = self.queued.pop(0)
            callback(*args)


class _Held:
    """threading.Thread stand-in: start() does nothing until finish() is called,
    which runs the worker on a real second thread and waits for it."""

    made = []

    def __init__(self, target=None, args=(), kwargs=None, daemon=None):
        self._target, self._args = target, args
        self.daemon = daemon
        self.started = False
        _Held.made.append(self)

    def start(self):
        self.started = True

    def is_alive(self):
        return False

    def finish(self):
        worker = _RealThread(target=self._target, args=self._args)
        worker.start()
        worker.join(10)
        assert not worker.is_alive()


def _app(tmp_path, data_file):
    app = _screen_app(tmp_path, data_file)
    app.root = QueueRoot()
    app.load_btn_tab3 = mock.MagicMock()
    app._generating = False
    _Held.made = []
    return app


def _press_load(app):
    """The Load button. Returns the held worker thread (or None)."""
    with patched_messagebox() as boxes, \
            mock.patch.object(pdf_generator.threading, 'Thread', _Held):
        app.load_pressed_tab3()
    assert not boxes.mock_calls, boxes.mock_calls
    return _Held.made[-1] if _Held.made else None


def _states(button):
    return [c.kwargs['state'] for c in button.config.call_args_list if 'state' in c.kwargs]


class TestTheLoadButton:

    def test_it_is_wired_to_the_background_read(self):
        source = inspect.getsource(BulkPDFGenerator.setup_tab3_generate)
        assert 'text="Load & Preview Data", command=self.load_pressed_tab3,' in source

    def test_reading_is_said_and_the_buttons_go_off_before_anything_is_read(self, tmp_path):
        app = _app(tmp_path, _csv(tmp_path, CSV))
        with mock.patch.object(data_loading, 'load_table') as load_table:
            held = _press_load(app)
        load_table.assert_not_called()             # not on the main thread
        assert held.started and held.daemon is True
        assert app._strip_state == ('info', 'Reading students.csv...')
        assert app._loading is True
        assert app.df is None
        assert _states(app.load_btn_tab3) == [tk.DISABLED]
        assert _states(app.generate_btn_tab3) == [tk.DISABLED]

    def test_the_file_is_read_on_the_worker_and_shown_on_the_main_thread(self, tmp_path):
        app = _app(tmp_path, _csv(tmp_path, CSV))
        seen = {}
        real_load, real_validate = data_loading.load_table, app.validate_data_tab3

        def load_table(*args, **kwargs):
            seen['read'] = threading.get_ident()
            return real_load(*args, **kwargs)

        def validate(*args, **kwargs):
            seen['validate'] = threading.get_ident()
            return real_validate(*args, **kwargs)
        app.validate_data_tab3 = validate

        with mock.patch.object(data_loading, 'load_table', load_table):
            held = _press_load(app)
            held.finish()
        assert app.df is None and app._loading is True    # nothing until the main loop turns
        app.root.drain()

        main = threading.get_ident()
        assert seen['read'] != main
        assert seen['validate'] == main
        assert list(app.df['Surname']) == ['Quill-Fixture', 'Núñez-Fixture', 'Okafor-Fixture']
        assert app._loading is False
        assert app._strip_state[1].startswith('Loaded 3 rows from students.csv')
        assert _states(app.load_btn_tab3) == [tk.DISABLED, tk.NORMAL]
        assert _states(app.generate_btn_tab3)[-1] == tk.NORMAL

    def test_the_worker_touches_no_window_and_no_pymupdf(self):
        source = inspect.getsource(BulkPDFGenerator._read_spreadsheet_tab3)
        assert 'data_loading.load_table(' in source
        assert 'self._post_to_ui(' in source
        for banned in ('fitz', 'self.root', '.config(', '_set_strip', 'PDFAnalyzer', 'tk.'):
            assert banned not in source, banned

    def test_an_unreadable_file_is_reported_and_load_comes_back_on(self, tmp_path):
        broken = tmp_path / 'broken.xlsx'
        broken.write_bytes(b'this is not a workbook')
        app = _app(tmp_path, broken)
        records = []
        handler = logging.Handler()
        handler.emit = lambda record: records.append(record.getMessage())
        app.logger.addHandler(handler)
        try:
            held = _press_load(app)
            held.finish()
            app.root.drain()
        finally:
            app.logger.removeHandler(handler)
        kind, message = app._strip_state
        assert kind == 'error' and message.startswith('broken.xlsx could not be loaded. ')
        assert app.df is None and app._loading is False
        assert _states(app.load_btn_tab3) == [tk.DISABLED, tk.NORMAL]
        assert _states(app.generate_btn_tab3)[-1] == tk.DISABLED
        assert records == ['Spreadsheet not loaded: SpreadsheetError']

    def test_any_other_failure_shows_no_error_text(self, tmp_path):
        app = _app(tmp_path, _csv(tmp_path, CSV))
        with mock.patch.object(data_loading, 'load_table',
                               side_effect=RuntimeError('Zelda Fixture-Person')):
            held = _press_load(app)
            held.finish()
            app.root.drain()
        assert app._strip_state == ('error', 'students.csv could not be loaded.')
        assert app._loading is False


class TestSeveralSheets:

    def _workbook(self, tmp_path):
        path = tmp_path / 'students.xlsx'
        _write_workbook(path, {
            'Notes': [['Surname', 'Student ID'], ['Other-Fixture', '9']],
            'Students': [['Surname', 'Student ID'], ['Quill-Fixture', '00123']]})
        return path

    def test_the_picker_runs_on_the_main_thread_and_the_sheet_is_read_on_a_worker(self, tmp_path):
        app = _app(tmp_path, self._workbook(tmp_path))
        seen = {}

        def pick(sheet_names):
            seen['picker'] = threading.get_ident()
            seen['names'] = list(sheet_names)
            return 'Students'
        app._pick_excel_sheet = pick

        with patched_messagebox(), mock.patch.object(pdf_generator.threading, 'Thread', _Held):
            app.load_pressed_tab3()
            _Held.made[0].finish()
            app.root.drain()                   # the picker; then a second read begins
            assert seen['picker'] == threading.get_ident()
            assert seen['names'] == ['Notes', 'Students']
            assert len(_Held.made) == 2 and app._loading is True
            assert app._strip_state == ('info', 'Reading students.xlsx...')
            _Held.made[1].finish()
            app.root.drain()
        assert list(app.df['Surname']) == ['Quill-Fixture']
        assert app._loading is False

    def test_cancelling_the_picker_loads_nothing_and_says_so(self, tmp_path):
        app = _app(tmp_path, self._workbook(tmp_path))
        app._pick_excel_sheet = lambda names: None
        held = _press_load(app)
        held.finish()
        app.root.drain()
        assert app.df is None and app._loading is False
        assert app._strip_state == ('info', 'No sheet was chosen, so nothing was loaded.')
        assert _states(app.load_btn_tab3) == [tk.DISABLED, tk.NORMAL]


class TestLateResults:

    def test_a_result_for_a_file_no_longer_chosen_is_thrown_away(self, tmp_path):
        first = _csv(tmp_path, CSV, name='first.csv')
        second = _csv(tmp_path, 'Surname,Student ID\nOther-Fixture,1\n', name='second.csv')
        app = _app(tmp_path, first)
        held = _press_load(app)
        with mock.patch.object(pdf_generator.filedialog, 'askopenfilename',
                               return_value=str(second)):
            app.select_excel_tab3()            # Browse, while first.csv is still being read
        assert app._loading is False
        assert app._strip_state == (
            'info', 'The spreadsheet was changed while the last one was being read. '
                    'Press Load & Preview Data to load second.csv.')
        assert _states(app.load_btn_tab3) == [tk.DISABLED, tk.NORMAL]
        held.finish()
        app.root.drain()                       # the late result arrives
        assert app.df is None
        assert app._strip_state[1].startswith('The spreadsheet was changed')

    def test_the_newer_load_wins_when_both_finish(self, tmp_path):
        first = _csv(tmp_path, CSV, name='first.csv')
        second = _csv(tmp_path, 'Surname,Student ID\nOther-Fixture,1\n', name='second.csv')
        app = _app(tmp_path, first)
        old = _press_load(app)
        with mock.patch.object(pdf_generator.filedialog, 'askopenfilename',
                               return_value=str(second)):
            app.select_excel_tab3()
        new = _press_load(app)
        new.finish()
        old.finish()                           # the older read finishes last
        app.root.drain()
        assert list(app.df['Surname']) == ['Other-Fixture']
        assert app._strip_state[1].startswith('Loaded 1 row from second.csv')

    def test_a_second_press_while_reading_starts_nothing(self, tmp_path):
        app = _app(tmp_path, _csv(tmp_path, CSV))
        _press_load(app)
        _press_load(app)
        with patched_messagebox():
            app.load_data_tab3()               # nor does a plain call
        assert len(_Held.made) == 1
        assert app.df is None


class TestClosingMidLoad:

    def test_nothing_is_posted_once_the_window_is_closing(self, tmp_path):
        app = _app(tmp_path, _csv(tmp_path, CSV))
        held = _press_load(app)
        app._closing = True
        held.finish()                          # must not raise
        assert app.root.queued == []
        assert app.df is None

    def test_a_window_that_has_gone_does_not_raise_in_the_worker(self, tmp_path):
        app = _app(tmp_path, _csv(tmp_path, CSV))
        held = _press_load(app)
        app.root.after = mock.MagicMock(side_effect=tk.TclError('application has been destroyed'))
        held.finish()
        assert app.df is None

    def test_a_result_already_queued_is_dropped_when_closing(self, tmp_path):
        app = _app(tmp_path, _csv(tmp_path, CSV))
        held = _press_load(app)
        held.finish()
        app._closing = True
        app.root.drain()
        assert app.df is None


class TestGenerateWaitsForTheLoad:

    def test_generate_does_nothing_while_the_file_is_being_read(self, tmp_path):
        app = _app(tmp_path, _csv(tmp_path, CSV))
        _press_load(app)
        app.selected_rows = {'I001': {'selected': True, 'index': 0}}
        with patched_messagebox(), \
                mock.patch.object(pdf_generator.threading, 'Thread') as thread:
            app.start_generation_tab3()
        thread.assert_not_called()
        assert app._strip_state == ('info', 'Reading students.csv...')

    def test_selecting_rows_does_not_switch_generate_back_on(self, tmp_path):
        app = _app(tmp_path, _csv(tmp_path, CSV))
        _press_load(app)
        app.selected_rows = {'I001': {'selected': True, 'index': 0}}
        app.update_selection_count_tab3()
        assert _states(app.generate_btn_tab3)[-1] == tk.DISABLED

    def test_load_is_refused_while_a_batch_runs(self, tmp_path):
        app = _app(tmp_path, _csv(tmp_path, CSV))
        app._generating = True
        assert _press_load(app) is None
        assert app._strip_state[0] == 'warning'
        assert app._loading is False


class TestThePlainCallStillReadsBeforeItReturns:

    def test_no_thread_is_used(self, tmp_path):
        app = _app(tmp_path, _csv(tmp_path, CSV))
        with patched_messagebox(), \
                mock.patch.object(pdf_generator.threading, 'Thread') as thread:
            app.load_data_tab3()
        thread.assert_not_called()
        assert list(app.df['Surname']) == ['Quill-Fixture', 'Núñez-Fixture', 'Okafor-Fixture']
        assert app._loading is False


def test_nothing_private_reaches_the_log(tmp_path):
    app = _app(tmp_path, _csv(tmp_path, CSV))
    records = []
    handler = logging.Handler()
    handler.emit = lambda record: records.append(record.getMessage())
    app.logger.addHandler(handler)
    app.logger.setLevel(logging.DEBUG)
    try:
        held = _press_load(app)
        held.finish()
        app.root.drain()
    finally:
        app.logger.removeHandler(handler)
    text = '\n'.join(records)
    assert not [value for value in PRIVATE + ['students.csv', str(tmp_path)] if value in text], text
