# tests/test_wiring_b.py
"""Stage 2.5 wiring of stream B: the app reads spreadsheets through
data_loading, tests blankness with data_loading.is_blank, and shows a
spreadsheet it cannot read as one plain sentence in the Generate tab's strip.

data_loading, generation and field_values have their own tests. These drive
the app's real load_data_tab3, validate_data_tab3 and show_preview_tab3 with
no window, on files written to tmp_path. Every name here is invented.
"""
import logging
from unittest import mock

import openpyxl
import pandas as pd
import pytest

import data_loading
from tests.test_loading_spreadsheets import _app, _load, _write_workbook


class FakeTree:
    """Stand-in for the preview table: remembers the rows it was given."""

    def __init__(self):
        self.rows = []

    def get_children(self):
        return []

    def delete(self, _item):
        pass

    def insert(self, _parent, _where, values=(), tags=()):
        self.rows.append(tuple(values))
        return f'I{len(self.rows):03d}'


class FakeText:
    """Stand-in for the Validation box: remembers its text."""

    def __init__(self):
        self.text = ''

    def config(self, **_options):
        pass

    def delete(self, *_range):
        self.text = ''

    def insert(self, _where, text, *_tags):
        self.text += text


def _screen_app(tmp_path, data_file, critical=('Surname',)):
    """_app, but with the real validation and preview writing to stand-ins."""
    app = _app(tmp_path, data_file)
    del app.validate_data_tab3      # the instance mocks; the class methods return
    del app.show_preview_tab3
    for field in app.analyzed_fields:
        field.is_critical = field.field_name in critical
    app._rebuild_preview_treeview = lambda: setattr(
        app, '_preview_columns', app._get_preview_fields())
    app.tree_tab3 = FakeTree()
    app.validation_text_tab3 = FakeText()
    app.summary_label_tab3 = mock.MagicMock()
    app.selection_count_label_tab3 = mock.MagicMock()
    return app


def _csv(tmp_path, text, name='students.csv', encoding='utf-8-sig'):
    path = tmp_path / name
    path.write_bytes(text.encode(encoding))
    return path


# ── The load goes through data_loading ───────────────────────────────────────

class TestTheAppReadsThroughDataLoading:

    def test_load_table_is_what_reads_the_file(self, tmp_path):
        csv = _csv(tmp_path, 'Surname,Student ID\nQuill-Fixture,00123\n')
        app = _app(tmp_path, csv)
        with mock.patch.object(data_loading, 'load_table',
                               wraps=data_loading.load_table) as load_table:
            _load(app)
        load_table.assert_called_once_with(str(csv))
        assert list(app.df['Student ID']) == ['00123']

    def test_csv_words_that_mean_nothing_stay_as_typed(self, tmp_path):
        csv = _csv(tmp_path, 'Surname,Student ID,Medication\n'
                             'Quill-Fixture,00123,None\n'
                             'Reed-Fixture,00456,N/A\n'
                             'Marsh-Fixture,00789,\n')
        app = _app(tmp_path, csv)
        boxes = _load(app)
        assert not boxes.showerror.called, boxes.showerror.call_args
        assert list(app.df['Medication'][:2]) == ['None', 'N/A']
        assert pd.isna(app.df['Medication'][2])

    def test_workbook_words_that_mean_nothing_stay_as_typed(self, tmp_path):
        xlsx = tmp_path / 'students.xlsx'
        _write_workbook(xlsx, {'Sheet1': [
            ['Surname', 'Student ID', 'Medication'],
            ['Quill-Fixture', '00123', 'None'],
            ['Reed-Fixture', '00456', 'N/A'],
            ['Marsh-Fixture', '00789', None]]})
        app = _app(tmp_path, xlsx)
        _load(app)
        assert list(app.df['Medication'][:2]) == ['None', 'N/A']
        assert pd.isna(app.df['Medication'][2])

    def test_several_sheets_are_asked_about_once_then_loaded(self, tmp_path):
        xlsx = tmp_path / 'students.xlsx'
        _write_workbook(xlsx, {
            'Notes': [['Read me'], ['first']],
            'Students': [['Surname', 'Student ID'], ['Quill-Fixture', '00123']]})
        app = _app(tmp_path, xlsx)
        app._pick_excel_sheet.return_value = 'Students'
        _load(app)
        app._pick_excel_sheet.assert_called_once_with(['Notes', 'Students'])
        assert list(app.df['Surname']) == ['Quill-Fixture']

    def test_duplicate_headings_come_from_the_load(self, tmp_path):
        csv = _csv(tmp_path, 'Surname,Student ID,surname \nQuill-Fixture,00123,Q\n')
        app = _app(tmp_path, csv)
        _load(app)
        assert app._duplicate_headers == ['Surname']


# ── A spreadsheet that cannot be read: one plain sentence, inline ────────────

class TestSpreadsheetProblemsAreShownInline:

    def test_a_file_that_is_not_a_workbook(self, tmp_path):
        broken = tmp_path / 'students.xlsx'
        broken.write_bytes(b'Surname,Student ID\nQuill-Fixture,00123\n')
        app = _app(tmp_path, broken)
        _load(app)
        kind, text = app._strip_state
        assert kind == 'error'
        assert text == ('students.xlsx could not be loaded. This file is not an Excel '
                        'workbook, whatever its name says. Open it in Excel, choose Save '
                        'As, pick "Excel Workbook (.xlsx)" and try again.')
        assert app.df is None
        app.generate_btn_tab3.config.assert_not_called()

    def test_headings_but_no_students(self, tmp_path):
        csv = _csv(tmp_path, 'Surname,Student ID\n')
        app = _app(tmp_path, csv)
        _load(app)
        kind, text = app._strip_state
        assert kind == 'error'
        assert 'has headings but no rows of data' in text
        assert app.df is None

    def test_a_password_protected_workbook(self, tmp_path):
        locked = tmp_path / 'students.xlsx'
        locked.write_bytes(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1' + b'\x00' * 64
                           + 'EncryptedPackage'.encode('utf-16-le') + b'\x00' * 64)
        app = _app(tmp_path, locked)
        _load(app)
        kind, text = app._strip_state
        assert kind == 'error'
        assert text.startswith('students.xlsx could not be loaded. This workbook is '
                               'protected with a password')

    def test_rows_loaded_earlier_stay_and_the_strip_says_so(self, tmp_path):
        good = _csv(tmp_path, 'Surname,Student ID\nQuill-Fixture,00123\n')
        app = _app(tmp_path, good)
        _load(app)
        assert len(app.df) == 1
        app.excel_file_path.set(str(_csv(tmp_path, 'Surname,Student ID\n', name='empty.csv')))
        _load(app)
        kind, text = app._strip_state
        assert kind == 'error'
        assert 'has headings but no rows of data' in text
        assert text.endswith(' The rows loaded earlier are still listed.')
        assert list(app.df['Surname']) == ['Quill-Fixture']

    def test_only_the_kind_of_problem_goes_to_the_log(self, tmp_path):
        csv = _csv(tmp_path, 'Surname,Student ID\n', name='Zelda Fixture-Person.csv')
        app = _app(tmp_path, csv)
        records = []
        handler = logging.Handler()
        handler.emit = lambda record: records.append(record.getMessage())
        app.logger.addHandler(handler)
        try:
            _load(app)
        finally:
            app.logger.removeHandler(handler)
        assert records == ['Spreadsheet not loaded: SpreadsheetError']

    def test_anything_else_still_gets_the_general_message(self, tmp_path):
        csv = _csv(tmp_path, 'Surname,Student ID\nQuill-Fixture,00123\n')
        app = _app(tmp_path, csv)
        with mock.patch.object(data_loading, 'load_table',
                               side_effect=RuntimeError('Zelda Fixture-Person')):
            _load(app)
        assert app._strip_state == ('error', 'students.csv could not be loaded.')


# ── B6: blank means blank, not the word "nan" ────────────────────────────────

class TestAStudentCalledNan:

    CSV = ('Surname,Student ID\n'
           'Nan,00123\n'
           'nan,00456\n'
           ',00789\n')

    def test_the_preview_shows_the_name_and_ready(self, tmp_path):
        app = _screen_app(tmp_path, _csv(tmp_path, self.CSV))
        boxes = _load(app)
        assert not boxes.showerror.called, boxes.showerror.call_args
        shown = [(row[2], row[-1]) for row in app.tree_tab3.rows]
        assert shown == [('Nan', 'Ready'), ('nan', 'Ready'), ('', 'Check: blank Surname')]

    def test_validation_counts_only_the_really_blank_one(self, tmp_path):
        app = _screen_app(tmp_path, _csv(tmp_path, self.CSV))
        boxes = _load(app)
        assert not boxes.showerror.called, boxes.showerror.call_args
        assert app.validation_text_tab3.text.startswith(
            'To check: 1 row has a blank identifier:\n')
        assert app._load_counts == (3, 2, 1)

    def test_no_blank_test_compares_with_the_word_nan(self):
        import inspect
        import pdf_generator
        source = inspect.getsource(pdf_generator)
        assert "'nan'" not in source and '"nan"' not in source


# ── Preflight uses the same blank rule for ticks and dropdowns as generation ─

class TestPreflightBlankChoiceRule:

    @staticmethod
    def _field(name, ftype, **extra):
        from models import PDFField
        return PDFField(field_name=name, field_type=ftype, page=1, length=None,
                        is_combed=False, combed_fields=[], rect=(0, 0, 10, 10),
                        excel_column=name, **extra)

    @pytest.mark.parametrize('word', ['N/A', 'n/a', 'NA', 'None', 'null', 'nan', '#N/A'])
    @pytest.mark.parametrize('ftype, extra', [
        ('CheckBox', {'on_states': ['Yes']}),
        ('RadioButton', {'on_states': ['Male', 'Female']}),
        ('ComboBox', {'options': ['VIC', 'NSW']}),
        ('ListBox', {'options': ['Maths']}),
    ])
    def test_a_word_that_means_nothing_is_not_reported(self, ftype, extra, word):
        """Generation leaves the box alone for these, so there is nothing to fix."""
        from preflight import run_preflight
        df = pd.DataFrame({'Pick': [word]}, dtype=str)
        assert run_preflight(df, [self._field('Pick', ftype, **extra)]) == []

    def test_a_real_option_called_none_is_still_checked(self):
        """"None" is an answer on this form, so a wrong value beside it is reported
        and "None" itself is accepted."""
        from preflight import run_preflight
        radio = self._field('Pick', 'RadioButton', on_states=['None', 'Some'])
        df = pd.DataFrame({'Pick': ['none', 'N/A', 'Lots']}, dtype=str)
        found = [(f.row, f.code) for f in run_preflight(df, [radio])]
        assert found == [(4, 'bad_tick')]

    def test_a_value_that_ticks_nothing_is_still_an_error(self):
        from preflight import run_preflight
        box = self._field('Pick', 'CheckBox', on_states=['Yes'])
        df = pd.DataFrame({'Pick': ['maybe']}, dtype=str)
        assert [(f.row, f.code, f.severity) for f in run_preflight(df, [box])] == [
            (2, 'bad_tick', 'error')]

    def test_generation_agrees(self, tmp_path):
        """The rule preflight now shares: these cells leave the box untouched."""
        from field_values import is_blank_choice
        assert is_blank_choice('N/A', ['Yes'])
        assert not is_blank_choice('None', ['None', 'Some'])
