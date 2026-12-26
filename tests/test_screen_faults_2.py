"""The second round of faults from the screenshot review of 26 December 2026.

Checked with no window (tests/_headless.py). Every name here is invented.
"""
import inspect
from unittest import mock

import pytest

import pdf_generator
from pdf_generator import BulkPDFGenerator
from tests._headless import Var, make_app
from tests.test_s4_preflight import CLEAN, MIXED, _loaded_app, _toggle


class TestStoppedRun:

    def _ran(self, tmp_path, stopped_of):
        app = _loaded_app(tmp_path, CLEAN)
        del app.update_status
        app.status_label = mock.MagicMock()
        for name in ('results_frame_tab3', 'progress_var_tab3', 'progress_label_tab3'):
            setattr(app, name, mock.MagicMock())
        app._run_files = {'summary': None, 'combined': None, 'combine_failed': False}
        app._remember_paths = mock.MagicMock()

        def show(*_args, **_kwargs):
            app._results_showing = True
        app._show_results_panel_tab3 = show
        app.generation_complete_tab3(1, str(tmp_path), stopped_of=stopped_of)
        return app

    def _deselect_everything(self, app):
        for row in (2, 3, 4):
            _toggle(app, row)
        app._recheck_selection_tab3()

    def test_a_new_message_clears_the_stopped_run(self, tmp_path):
        app = self._ran(tmp_path, stopped_of=3)
        self._deselect_everything(app)
        assert app._strip_state[1] == "No rows are selected."
        app.results_frame_tab3.pack_forget.assert_called_once_with()
        assert app._results_showing is False
        assert app._status_text == 'Ready'

    def test_a_finished_run_stays_on_screen(self, tmp_path):
        app = self._ran(tmp_path, stopped_of=None)
        self._deselect_everything(app)
        app.results_frame_tab3.pack_forget.assert_not_called()


class TestOneNameForEachKindOfRow:
    """"A problem" changes what is printed; anything else is "to check"."""

    def test_a_blank_identifier_is_something_to_check(self):
        status = BulkPDFGenerator._row_status_text
        assert status(['Surname'], 'warning_row') == 'Check: blank Surname'

    def test_a_row_with_a_problem_too_is_called_a_problem(self):
        status = BulkPDFGenerator._row_status_text
        assert status(['Surname'], 'error_row') == (
            'Problem: see Validation above; blank Surname')

    def test_the_list_points_up_to_the_box(self):
        status = BulkPDFGenerator._row_status_text
        assert status([], 'error_row') == 'Problem: see Validation above'
        assert status([], 'warning_row') == 'Check: see Validation above'

    def test_the_box_and_the_line_under_the_list_match(self, tmp_path):
        app = _loaded_app(tmp_path, MIXED)
        box = app.validation_text_tab3.text
        assert 'To check: 1 row has a blank identifier:\n' in box
        assert ': blank Surname' in box
        assert 'record(s)' not in box and 'critical' not in box
        summary = app.summary_label_tab3.config.call_args.kwargs['text']
        assert summary.endswith('1 has a blank identifier, marked Check or Problem in the list.')
