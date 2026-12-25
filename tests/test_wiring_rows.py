# tests/test_wiring_rows.py
"""One row number everywhere, and it is the one Excel shows.

The headings are row 1 and the first student is row 2 (decision of
25 December 2026, docs/excellence/DECISIONS.md). The record list's "#"
column, the validation list, the results list, the fallback file name
``Row_N_...``, app.log and the check-before-generating report must all agree,
or a teacher is sent to the wrong student.

Drives the app's real load, preview, validation and generation with no
window. Every name here is invented.
"""
import logging
from unittest import mock

from models import AppSettings
from preflight import run_preflight
from tests.test_loading_spreadsheets import _load
from tests.test_output_naming import _generate, _pdf_names
from tests.test_wiring_b import _csv, _screen_app

# Line 1 headings, line 2 a student, line 3 empty, line 4 a student with no
# surname (so the file is named by its row), line 5 a student.
CSV = ('Surname,Student ID\n'
       'Quill-Fixture,00123\n'
       '\n'
       ',00789\n'
       'Reed-Fixture,00456\n')


def _loaded_app(tmp_path, text=CSV):
    app = _screen_app(tmp_path, _csv(tmp_path, text))
    boxes = _load(app)
    assert not boxes.showerror.called, boxes.showerror.call_args
    for item in app.selected_rows.values():
        item['selected'] = True                 # "Select all", as the app does after a load
    app.output_dir_path.set('')
    app.template_name_var.set('Camp Form')
    app.settings = AppSettings(templates_directory=str(tmp_path / 'templates'),
                               school_name='Fixture Valley College', school_year='2026')
    for name in ('progress_var_tab3', 'results_frame_tab3', 'update_status',
                 'update_progress_tab3', 'generation_complete_tab3',
                 '_show_generation_error'):
        setattr(app, name, mock.MagicMock())
    return app


def _log_of(app, action):
    records = []
    handler = logging.Handler()
    handler.emit = lambda record: records.append(record.getMessage())
    app.logger.addHandler(handler)
    app.logger.setLevel(logging.INFO)
    try:
        result = action()
    finally:
        app.logger.removeHandler(handler)
    return result, records


class TestRowNumbersMatchExcel:

    def test_the_record_list_shows_the_rows_excel_shows(self, tmp_path):
        app = _loaded_app(tmp_path)
        assert [(row[1], row[2]) for row in app.tree_tab3.rows] == [
            (2, 'Quill-Fixture'), (4, ''), (5, 'Reed-Fixture')]

    def test_the_row_after_an_empty_csv_line_keeps_its_line_number(self, tmp_path):
        app = _loaded_app(tmp_path, 'Surname,Student ID\n'
                                    'Quill-Fixture,00123\n'
                                    '\n'
                                    'Reed-Fixture,00456\n')
        assert [(row[1], row[2]) for row in app.tree_tab3.rows] == [
            (2, 'Quill-Fixture'), (4, 'Reed-Fixture')]

    def test_validation_names_the_same_row(self, tmp_path):
        app = _loaded_app(tmp_path)
        assert '• Row 4: Missing Surname' in app.validation_text_tab3.text

    def test_file_name_results_line_and_log_name_the_same_row(self, tmp_path):
        app = _loaded_app(tmp_path)
        (_success, folder, errors, warnings), records = _log_of(app, lambda: _generate(app))
        assert errors == []
        assert _pdf_names(folder) == [
            'Quill-Fixture_Camp Form Fixture Valley College 2026.pdf',
            'Reed-Fixture_Camp Form Fixture Valley College 2026.pdf',
            'Row_4_Camp Form Fixture Valley College 2026.pdf',
        ]
        assert warnings == [
            'Row_4: no value for Surname — check this file before sending it']
        assert records == ['Generation warnings for spreadsheet row 4: 1']

    def test_a_failed_row_is_logged_under_the_same_number(self, tmp_path):
        app = _loaded_app(tmp_path)
        real = app._generate_single_pdf

        def fails_for_the_unnamed_row(ctx, row, output_path):
            if 'Row_4_' in output_path:
                raise OSError('cannot write ' + output_path)
            return real(ctx, row, output_path)
        app._generate_single_pdf = fails_for_the_unnamed_row
        (_success, _folder, errors, _warnings), records = _log_of(app, lambda: _generate(app))
        assert len(errors) == 1 and errors[0].startswith('Row_4: ')
        assert records == ['Generation failed for spreadsheet row 4: OSError']

    def test_the_check_before_generating_report_agrees(self, tmp_path):
        app = _loaded_app(tmp_path)
        findings = run_preflight(app.df, app.analyzed_fields)
        assert [(f.row, f.field, f.code) for f in findings] == [
            (4, 'Surname', 'missing_identifier')]
