"""Faults found by the independent window review of 26 December 2026.

Each is checked by calling the app's real methods with no window
(tests/_headless.py). Every name here is invented.
"""
import inspect
from unittest import mock

import pdf_generator
from pdf_generator import BulkPDFGenerator
from tests.test_s4_preflight import CLEAN, _HeldThread, _loaded_app


class _TracedVar:
    """A tk.StringVar stand-in that calls its write traces, as Tk does."""

    def __init__(self, value=''):
        self._value, self._traces = value, []

    def get(self):
        return self._value

    def set(self, value):
        self._value = value
        for callback in self._traces:
            callback('name', '', 'write')

    def trace_add(self, _mode, callback):
        self._traces.append(callback)


def _ui(app):
    """The widgets of the other tabs that these methods touch."""
    for name in ('header_status', 'status_template', 'notebook', 'stats_label',
                 'preview_canvas', 'fields_tree', 'populate_recent_templates',
                 '_close_preview_generator'):
        setattr(app, name, mock.MagicMock())
    app.fields_tree.get_children.return_value = []
    app.naming_option_var = _TracedVar('auto')
    return app


def _generate_state(app):
    """The Generate button's state after the last change to it."""
    states = [call.kwargs['state'] for call in app.generate_btn_tab3.config.call_args_list
              if 'state' in call.kwargs]
    return str(states[-1])


def _batches_started(app, **options):
    """Press Generate; how many batches began."""
    _HeldThread.made = []
    with mock.patch.object(pdf_generator.threading, 'Thread', _HeldThread):
        app.start_generation_tab3(**options)
    return len(_HeldThread.made)


# ── 1. Another spreadsheet chosen, but not loaded ────────────────────────────

class TestAnotherSpreadsheetChosen:

    def _app(self, tmp_path):
        app = _ui(_loaded_app(tmp_path, CLEAN))
        app.excel_file_path = _TracedVar(app.excel_file_path.get())
        app._watch_spreadsheet_path_tab3()
        folder = tmp_path / 'new'
        folder.mkdir()
        self.new = folder / '9B.csv'
        self.new.write_text(CLEAN.replace('Quill', 'Newkid'))
        return app

    def _browse_to(self, app, path):
        with mock.patch.object(pdf_generator.filedialog, 'askopenfilename',
                               return_value=str(path)):
            app.select_excel_tab3()

    def test_generate_goes_off_and_the_strip_says_what_to_press(self, tmp_path):
        app = self._app(tmp_path)
        self._browse_to(app, self.new)
        assert _generate_state(app) == 'disabled'
        kind, text = app._strip_state
        assert kind == 'warning'
        assert '9B.csv' in text and 'Load & Preview Data' in text

    def test_ticking_a_row_does_not_switch_it_back_on(self, tmp_path):
        app = self._app(tmp_path)
        self._browse_to(app, self.new)
        app.select_all_tab3()
        assert _generate_state(app) == 'disabled'

    def test_the_old_rows_are_never_generated(self, tmp_path):
        app = self._app(tmp_path)
        self._browse_to(app, self.new)
        assert _batches_started(app) == 0
        assert _batches_started(app, confirmed=True) == 0
        assert app._strip_state[0] == 'warning'
        assert 'Load & Preview Data' in app._strip_state[1]

    def test_loading_it_brings_generate_back(self, tmp_path):
        app = self._app(tmp_path)
        self._browse_to(app, self.new)
        app.load_data_tab3()
        assert _generate_state(app) == 'normal'
        assert _batches_started(app) == 1

    def test_choosing_the_loaded_file_again_brings_generate_back(self, tmp_path):
        app = self._app(tmp_path)
        self._browse_to(app, self.new)
        self._browse_to(app, tmp_path / 'students.csv')
        assert _generate_state(app) == 'normal'
        assert app._strip_state == ('success', '3 rows ready.')

    def test_a_running_batch_keeps_its_message(self, tmp_path):
        app = self._app(tmp_path)
        assert _batches_started(app) == 1
        running = app._strip_state
        self._browse_to(app, self.new)
        assert app._strip_state == running

    def test_when_that_batch_ends_the_button_says_why_it_is_off(self, tmp_path):
        app = self._app(tmp_path)
        assert _batches_started(app) == 1
        self._browse_to(app, self.new)
        app._generating = False
        app.update_selection_count_tab3()
        assert app.generate_btn_tab3.config.call_args == mock.call(
            text="Generate PDFs (load the spreadsheet first)", state='disabled')

    def test_the_window_watches_the_path(self):
        source = inspect.getsource(BulkPDFGenerator.setup_tab3_generate)
        assert 'self._watch_spreadsheet_path_tab3()' in source
