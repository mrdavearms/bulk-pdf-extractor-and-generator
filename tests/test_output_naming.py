"""What each generated PDF is called and where it goes.

Driven through the real "Generate" path (``start_generation_tab3`` builds the
snapshot, ``run_generation_tab3`` names and writes the files) without a
window: the worker thread is replaced by a direct call. Forms and data are
generated in tmp_path.
"""
import datetime as dt
import logging
import os
from unittest import mock

import numpy as np
import pandas as pd
from pypdf import PdfReader

from models import AppSettings, PDFField
from tests._headless import build_text_form, make_app, patched_messagebox

FORM_FIELDS = ['Surname', 'First_Name', 'Student_ID', 'Class']


class _InlineThread:
    """threading.Thread stand-in that runs the worker in start()."""

    def __init__(self, target=None, args=(), kwargs=None, daemon=None):
        self._target, self._args = target, args
        self.daemon = daemon

    def start(self):
        self._target(*self._args)


def _field(name, critical=False):
    return PDFField(
        field_name=name, field_type='Text', page=1, length=None,
        is_combed=False, combed_fields=[], rect=(0, 0, 10, 10),
        is_critical=critical, excel_column=name.replace('_', ' '))


def _app(tmp_path, rows, critical=('Surname', 'First_Name'), template='Camp Form',
         school='Fixture Valley College', year='2026', output_dir=''):
    pdf = tmp_path / 'form.pdf'
    build_text_form(str(pdf), FORM_FIELDS)
    data_dir = tmp_path / 'data'
    data_dir.mkdir(exist_ok=True)

    app = make_app()
    app.pdf_template_path.set(str(pdf))
    app.excel_file_path.set(str(data_dir / 'students.xlsx'))   # only its folder is used
    app.output_dir_path.set(output_dir)
    app.template_name_var.set(template)
    app.settings = AppSettings(templates_directory=str(tmp_path / 'templates'),
                               school_name=school, school_year=year)
    app.analyzed_fields = [_field(n, critical=n in critical) for n in FORM_FIELDS]
    app.pdf_fields = list(FORM_FIELDS)
    app.df = pd.DataFrame(rows, columns=['Surname', 'First Name', 'Student ID', 'Class'],
                          dtype=object)
    app.selected_rows = {f'I{n:03d}': {'selected': True, 'index': idx}
                         for n, idx in enumerate(app.df.index)}
    app.progress_var_tab3 = mock.MagicMock()
    app.results_frame_tab3 = mock.MagicMock()
    app.generate_btn_tab3 = mock.MagicMock()
    app.update_status = mock.MagicMock()
    app.update_progress_tab3 = mock.MagicMock()
    app.generation_complete_tab3 = mock.MagicMock()
    app._show_generation_error = mock.MagicMock()
    return app


def _generate(app):
    """Press Generate. Returns (success_count, output_folder, errors, warnings)."""
    import pdf_generator
    with patched_messagebox() as boxes, \
            mock.patch.object(pdf_generator.threading, 'Thread', _InlineThread):
        app.start_generation_tab3()
    assert not boxes.showwarning.called, boxes.showwarning.call_args
    assert not app._show_generation_error.called, app._show_generation_error.call_args
    app.generation_complete_tab3.assert_called_once()
    return app.generation_complete_tab3.call_args[0]


def _pdf_names(folder):
    return sorted(n for n in os.listdir(folder) if n.endswith('.pdf'))


def _value(path, field):
    reader = PdfReader(str(path))
    try:
        return reader.get_fields()[field].get('/V')
    finally:
        reader.close()


ADA = ['Quill-Fixture', 'Ada', '00123', '9A']
MATEO = ['Núñez-Fixture', 'Mateo', '00456', '9B']


# ── The name ─────────────────────────────────────────────────────────────────

class TestFileName:

    def test_identifiers_then_template_school_and_year(self, tmp_path):
        app = _app(tmp_path, [ADA, MATEO])
        success, folder, errors, warnings = _generate(app)
        assert (success, errors, warnings) == (2, [], [])
        assert _pdf_names(folder) == [
            'Núñez-Fixture_Mateo_Camp Form Fixture Valley College 2026.pdf',
            'Quill-Fixture_Ada_Camp Form Fixture Valley College 2026.pdf',
        ]
        ada = os.path.join(folder, 'Quill-Fixture_Ada_Camp Form Fixture Valley College 2026.pdf')
        assert _value(ada, 'Surname') == 'Quill-Fixture'
        assert _value(ada, 'Student_ID') == '00123'

    def test_characters_a_file_name_cannot_hold_are_dropped(self, tmp_path):
        app = _app(tmp_path, [['O’Brien/Fixture: "Zed"', ' A.d*a? ', '1', '9A']],
                   template='Form: A/B <draft>', school='St. Fixture’s (P-12)', year='2026/27')
        _success, folder, _errors, _warnings = _generate(app)
        assert _pdf_names(folder) == [
            'OBrienFixture Zed_Ada_Form AB draft St Fixtures P-12 202627.pdf']
        # the PDF itself still holds the name as typed
        assert _value(os.path.join(folder, _pdf_names(folder)[0]), 'Surname') == \
            'O’Brien/Fixture: "Zed"'

    def test_only_the_first_three_identifiers_are_used(self, tmp_path):
        app = _app(tmp_path, [ADA], critical=FORM_FIELDS)
        _success, folder, _errors, warnings = _generate(app)
        assert _pdf_names(folder) == [
            'Quill-Fixture_Ada_00123_Camp Form Fixture Valley College 2026.pdf']
        assert warnings == []

    def test_blank_identifier_is_left_out_and_reported(self, tmp_path):
        app = _app(tmp_path, [['Quill-Fixture', np.nan, '00123', '9A'],
                              ['Núñez-Fixture', '   ', '00456', '9B']])
        success, folder, errors, warnings = _generate(app)
        assert (success, errors) == (2, [])
        assert _pdf_names(folder) == [
            'Núñez-Fixture_Camp Form Fixture Valley College 2026.pdf',
            'Quill-Fixture_Camp Form Fixture Valley College 2026.pdf',
        ]
        assert warnings == [
            'Quill-Fixture: no value for First_Name — check this file before sending it',
            'Núñez-Fixture: no value for First_Name — check this file before sending it',
        ]

    def test_row_with_no_identifier_at_all_is_named_by_its_position(self, tmp_path):
        app = _app(tmp_path, [ADA, [np.nan, np.nan, '00456', '9B']])
        _success, folder, _errors, warnings = _generate(app)
        assert 'Row_3_Camp Form Fixture Valley College 2026.pdf' in _pdf_names(folder)
        assert warnings == [
            'Row_3: no value for Surname, First_Name — check this file before sending it']

    def test_no_identifier_fields_at_all_names_every_file_by_position(self, tmp_path):
        app = _app(tmp_path, [ADA, MATEO], critical=())
        _success, folder, _errors, warnings = _generate(app)
        assert _pdf_names(folder) == [
            'Row_2_Camp Form Fixture Valley College 2026.pdf',
            'Row_3_Camp Form Fixture Valley College 2026.pdf',
        ]
        assert warnings == []

    def test_row_number_follows_the_table_index_label(self, tmp_path):
        app = _app(tmp_path, [ADA, MATEO], critical=())
        app.df.index = [10, 11]
        app.selected_rows = {'I001': {'selected': True, 'index': 11}}
        _success, folder, _errors, _warnings = _generate(app)
        assert _pdf_names(folder) == ['Row_13_Camp Form Fixture Valley College 2026.pdf']
        assert _value(os.path.join(folder, _pdf_names(folder)[0]), 'Surname') == 'Núñez-Fixture'

    def test_only_selected_rows_are_generated(self, tmp_path):
        app = _app(tmp_path, [ADA, MATEO])
        app.selected_rows['I000']['selected'] = False
        success, folder, _errors, _warnings = _generate(app)
        assert success == 1
        assert _pdf_names(folder) == [
            'Núñez-Fixture_Mateo_Camp Form Fixture Valley College 2026.pdf']

    def test_no_school_set_uses_the_word_school_and_this_year(self, tmp_path):
        app = _app(tmp_path, [ADA], school='', year='')
        _success, folder, _errors, _warnings = _generate(app)
        assert _pdf_names(folder) == [
            f'Quill-Fixture_Ada_Camp Form School {dt.datetime.now().year}.pdf']

    def test_no_template_name_uses_the_word_form(self, tmp_path):
        app = _app(tmp_path, [ADA], template='   ')
        _success, folder, _errors, _warnings = _generate(app)
        assert _pdf_names(folder) == ['Quill-Fixture_Ada_Form Fixture Valley College 2026.pdf']

    def test_saved_template_name_is_the_fallback_for_an_empty_name_box(self, tmp_path):
        app = _app(tmp_path, [ADA], template='')
        app.current_template = mock.MagicMock(template_name='Saved Name')
        _success, folder, _errors, _warnings = _generate(app)
        assert _pdf_names(folder) == [
            'Quill-Fixture_Ada_Saved Name Fixture Valley College 2026.pdf']


# ── The 120-character cap ────────────────────────────────────────────────────

class TestNameLengthCap:

    def test_a_long_name_is_cut_to_120_characters_before_the_extension(self, tmp_path):
        app = _app(tmp_path, [['A' * 130, 'Ada', '1', '9A']])
        _success, folder, _errors, _warnings = _generate(app)
        assert _pdf_names(folder) == ['A' * 120 + '.pdf']

    def test_a_name_just_under_the_cap_is_kept_whole(self, tmp_path):
        surname = 'B' * 76      # 76 + '_Ada_' + 'Camp Form Fixture Valley College 2026' = 118
        app = _app(tmp_path, [[surname, 'Ada', '1', '9A']])
        _success, folder, _errors, _warnings = _generate(app)
        expected = f'{surname}_Ada_Camp Form Fixture Valley College 2026.pdf'
        assert len(expected) == 118 + len('.pdf')
        assert _pdf_names(folder) == [expected]

    def test_a_cut_never_ends_on_a_separator(self, tmp_path):
        # 119 letters + '_' is exactly 120: the trailing '_' must go.
        app = _app(tmp_path, [['C' * 119, 'Ada', '1', '9A']], critical=('Surname',))
        _success, folder, _errors, _warnings = _generate(app)
        assert _pdf_names(folder) == ['C' * 119 + '.pdf']

    def test_a_cut_ending_on_a_space_or_hyphen_is_trimmed(self, tmp_path):
        # stem = 110 D's + '_' + 'Camp - Form …'; character 120 falls after 'Camp - '.
        app = _app(tmp_path, [['D' * 112, 'Ada', '1', '9A']], critical=('Surname',),
                   template='Camp - Form')
        _success, folder, _errors, _warnings = _generate(app)
        assert _pdf_names(folder) == ['D' * 112 + '_Camp.pdf']

    def test_names_made_identical_by_the_cut_do_not_overwrite_each_other(self, tmp_path):
        app = _app(tmp_path, [['E' * 125 + 'first', 'Ada', '1', '9A'],
                              ['E' * 125 + 'second', 'Mateo', '2', '9B']])
        success, folder, errors, _warnings = _generate(app)
        assert (success, errors) == (2, [])
        assert _pdf_names(folder) == ['E' * 120 + ' (1).pdf', 'E' * 120 + '.pdf']
        assert _value(os.path.join(folder, 'E' * 120 + '.pdf'), 'First_Name') == 'Ada'
        assert _value(os.path.join(folder, 'E' * 120 + ' (1).pdf'), 'First_Name') == 'Mateo'


# ── Never overwrite ──────────────────────────────────────────────────────────

class TestExistingFilesAreKept:

    NAME = 'Quill-Fixture_Ada_Camp Form Fixture Valley College 2026'

    def test_two_students_with_the_same_name_get_separate_files(self, tmp_path):
        twin = ['Quill-Fixture', 'Ada', '00999', '9C']
        app = _app(tmp_path, [ADA, twin])
        success, folder, errors, _warnings = _generate(app)
        assert (success, errors) == (2, [])
        assert _pdf_names(folder) == [f'{self.NAME} (1).pdf', f'{self.NAME}.pdf']
        assert _value(os.path.join(folder, f'{self.NAME}.pdf'), 'Student_ID') == '00123'
        assert _value(os.path.join(folder, f'{self.NAME} (1).pdf'), 'Student_ID') == '00999'

    def test_running_again_adds_numbered_copies_and_leaves_the_first_run_alone(self, tmp_path):
        app = _app(tmp_path, [ADA])
        _success, folder, _errors, _warnings = _generate(app)
        first = os.path.join(folder, f'{self.NAME}.pdf')
        original_bytes = open(first, 'rb').read()

        app.df.loc[0, 'Student ID'] = '77777'
        for expected_copy in (1, 2):
            app.generation_complete_tab3.reset_mock()
            _generate(app)
            assert os.path.exists(os.path.join(folder, f'{self.NAME} ({expected_copy}).pdf'))

        assert _pdf_names(folder) == [
            f'{self.NAME} (1).pdf', f'{self.NAME} (2).pdf', f'{self.NAME}.pdf']
        assert open(first, 'rb').read() == original_bytes
        assert _value(first, 'Student_ID') == '00123'
        assert _value(os.path.join(folder, f'{self.NAME} (2).pdf'), 'Student_ID') == '77777'

    def test_a_gap_in_the_numbers_is_filled_first(self, tmp_path):
        app = _app(tmp_path, [ADA])
        folder = tmp_path / 'data' / 'Completed Applications'
        folder.mkdir()
        (folder / f'{self.NAME}.pdf').write_bytes(b'kept')
        (folder / f'{self.NAME} (2).pdf').write_bytes(b'kept too')
        _generate(app)
        assert _pdf_names(folder) == [
            f'{self.NAME} (1).pdf', f'{self.NAME} (2).pdf', f'{self.NAME}.pdf']
        assert (folder / f'{self.NAME}.pdf').read_bytes() == b'kept'
        assert (folder / f'{self.NAME} (2).pdf').read_bytes() == b'kept too'

    def test_no_part_files_are_left_behind(self, tmp_path):
        app = _app(tmp_path, [ADA, MATEO])
        _success, folder, _errors, _warnings = _generate(app)
        # The run summary workbook is the one non-PDF file a batch writes.
        assert [n for n in os.listdir(folder)
                if not n.endswith('.pdf') and not n.startswith('Run summary ')] == []


# ── Where the files go ───────────────────────────────────────────────────────

class TestOutputFolder:

    def test_default_is_completed_applications_beside_the_spreadsheet(self, tmp_path):
        app = _app(tmp_path, [ADA])
        _success, folder, _errors, _warnings = _generate(app)
        assert folder == os.path.join(str(tmp_path / 'data'), 'Completed Applications')
        assert len(_pdf_names(folder)) == 1

    def test_a_chosen_folder_is_used(self, tmp_path):
        chosen = tmp_path / 'my output'
        chosen.mkdir()
        app = _app(tmp_path, [ADA], output_dir=f'  {chosen}  ')
        _success, folder, _errors, _warnings = _generate(app)
        assert folder == str(chosen)
        assert len(_pdf_names(chosen)) == 1
        assert not (tmp_path / 'data' / 'Completed Applications').exists()

    def test_a_chosen_folder_that_has_gone_falls_back_to_the_default(self, tmp_path):
        app = _app(tmp_path, [ADA], output_dir=str(tmp_path / 'deleted since'))
        _success, folder, _errors, _warnings = _generate(app)
        assert folder == os.path.join(str(tmp_path / 'data'), 'Completed Applications')
        assert not (tmp_path / 'deleted since').exists()


# ── Reporting ────────────────────────────────────────────────────────────────

class TestRowFailuresAndTheLog:

    def _failing_app(self, tmp_path):
        app = _app(tmp_path, [ADA, MATEO])
        real = app._generate_single_pdf

        def sometimes_fails(ctx, row, output_path):
            if 'Quill' in output_path:
                raise OSError(f'cannot write {output_path}')
            return real(ctx, row, output_path) + ['Class: something to check']
        app._generate_single_pdf = sometimes_fails
        return app

    def test_a_failed_row_is_reported_by_name_and_the_rest_still_generate(self, tmp_path):
        app = self._failing_app(tmp_path)
        success, folder, errors, warnings = _generate(app)
        assert success == 1
        assert _pdf_names(folder) == [
            'Núñez-Fixture_Mateo_Camp Form Fixture Valley College 2026.pdf']
        assert len(errors) == 1
        assert errors[0].startswith('Quill-Fixture_Ada: cannot write ')
        assert warnings == ['Núñez-Fixture_Mateo: Class: something to check']

    def test_app_log_gets_row_numbers_only(self, tmp_path):
        """app.log is sent with bug reports: no names, IDs, values or paths."""
        app = self._failing_app(tmp_path)
        records = []

        class _Capture(logging.Handler):
            def emit(self, record):
                records.append(record.getMessage())

        handler = _Capture()
        app.logger.addHandler(handler)
        app.logger.setLevel(logging.INFO)
        try:
            _generate(app)
        finally:
            app.logger.removeHandler(handler)

        assert records == [
            'Generation failed for spreadsheet row 2: OSError',
            'Generation warnings for spreadsheet row 3: 1',
        ]
        text = '\n'.join(records)
        for private in ('Quill', 'Ada', 'Núñez', 'Mateo', '00123', '00456', '9A', '9B',
                        str(tmp_path), 'something to check'):
            assert private not in text

    def test_nothing_selected_generates_nothing(self, tmp_path):
        import pdf_generator
        app = _app(tmp_path, [ADA])
        app.selected_rows['I000']['selected'] = False
        with patched_messagebox() as boxes, \
                mock.patch.object(pdf_generator.threading, 'Thread', _InlineThread):
            app.start_generation_tab3()
        assert not boxes.mock_calls
        assert app._strip_state == (
            'warning', 'No rows are selected. Click a row to select it, or press '
                       'Select All, then press Generate.')
        app.generation_complete_tab3.assert_not_called()
        assert not (tmp_path / 'data' / 'Completed Applications').exists()
