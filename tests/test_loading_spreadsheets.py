"""Loading a spreadsheet the way the app does it today (Tab 3, "Load data").

These drive the real ``BulkPDFGenerator.load_data_tab3`` without a window, on
files generated in tmp_path (.xlsx/.csv are git-ignored, so none is committed).
What a teacher typed must be what the app holds: leading zeros, accents, curly
quotes, the right sheet.
"""
import datetime as dt
from unittest import mock

import openpyxl
import pandas as pd
import pytest

from models import PDFField
from tests._headless import build_text_form, make_app, patched_messagebox

FORM_FIELDS = ['Surname', 'Student_ID', 'Date_of_Birth', 'Year']


def _field(name, excel_column=None):
    return PDFField(
        field_name=name, field_type='Text', page=1, length=None,
        is_combed=False, combed_fields=[], rect=(0, 0, 10, 10),
        excel_column=excel_column)


def _app(tmp_path, data_file):
    pdf = tmp_path / 'form.pdf'
    if not pdf.exists():
        build_text_form(str(pdf), FORM_FIELDS)
    app = make_app()
    app.pdf_template_path.set(str(pdf))
    app.excel_file_path.set(str(data_file))
    app.analyzed_fields = [_field(n) for n in FORM_FIELDS]
    app.selected_rows = {'stale': {'selected': True, 'index': 99}}
    app._duplicate_headers = ['stale']
    app._pick_excel_sheet = mock.MagicMock(return_value=None)
    app._rebuild_preview_treeview = mock.MagicMock()
    app.validate_data_tab3 = mock.MagicMock()
    app.show_preview_tab3 = mock.MagicMock()
    app.select_all_tab3 = mock.MagicMock()
    app._refresh_tab2_mappings = mock.MagicMock()
    app.generate_btn_tab3 = mock.MagicMock()
    return app


def _load(app):
    with patched_messagebox() as boxes:
        app.load_data_tab3()
    return boxes


def _write_workbook(path, sheets):
    """sheets: {name: [header_row, row, ...]}; str cells are stored as text."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for row in rows:
            ws.append(list(row))
        for cells in ws.iter_rows():
            for cell in cells:
                if isinstance(cell.value, str):
                    cell.number_format = '@'
    wb.save(path)


STUDENT_ROWS = [
    [' Surname ', 'Student ID', 'Date of Birth', 'Year'],
    ['Quill-Fixture', '00123', dt.datetime(2010, 4, 21), 9],
    ['Núñez-Fixture', '00456', 40544, 10],
    ['O’Brien-Fixture', '7', None, None],
]


# ── Excel ────────────────────────────────────────────────────────────────────

class TestExcelLoading:

    def test_single_sheet_loads_without_asking(self, tmp_path):
        xlsx = tmp_path / 'students.xlsx'
        _write_workbook(xlsx, {'Sheet1': STUDENT_ROWS})
        app = _app(tmp_path, xlsx)
        boxes = _load(app)

        assert not boxes.showerror.called, boxes.showerror.call_args
        app._pick_excel_sheet.assert_not_called()
        assert list(app.df.columns) == ['Surname', 'Student ID', 'Date of Birth', 'Year']
        assert len(app.df) == 3

    def test_every_cell_arrives_as_the_text_the_app_expects(self, tmp_path):
        xlsx = tmp_path / 'students.xlsx'
        _write_workbook(xlsx, {'Sheet1': STUDENT_ROWS})
        app = _app(tmp_path, xlsx)
        _load(app)
        df = app.df

        # leading zeros kept
        assert list(df['Student ID']) == ['00123', '00456', '7']
        # accents and the curly apostrophe kept
        assert list(df['Surname']) == ['Quill-Fixture', 'Núñez-Fixture', 'O’Brien-Fixture']
        # a real date cell arrives as the string format_value_tab3 converts
        assert df['Date of Birth'][0] == '2010-04-21 00:00:00'
        # a date typed as a serial number stays that number
        assert df['Date of Birth'][1] == '40544'
        # whole numbers have no ".0"
        assert list(df['Year'][:2]) == ['9', '10']
        # empty cells are missing values, not the text "nan" or "None"
        assert pd.isna(df['Date of Birth'][2])
        assert pd.isna(df['Year'][2])
        # every value that is present is a str
        present = [v for column in df.columns for v in df[column] if not pd.isna(v)]
        assert len(present) == 10
        assert all(isinstance(v, str) for v in present)

    def test_loaded_dates_print_as_australian_dates(self, tmp_path):
        xlsx = tmp_path / 'students.xlsx'
        _write_workbook(xlsx, {'Sheet1': STUDENT_ROWS})
        app = _app(tmp_path, xlsx)
        _load(app)
        fmt = app.format_value_tab3
        assert fmt(app.df['Date of Birth'][0], data_type='date') == '21/04/2010'
        assert fmt(app.df['Date of Birth'][1], data_type='date') == '01/01/2011'
        assert fmt(app.df['Date of Birth'][2], data_type='date') == ''
        assert fmt(app.df['Student ID'][0], data_type='number') == '00123'

    def test_many_sheets_asks_and_loads_the_chosen_one(self, tmp_path):
        xlsx = tmp_path / 'exported.xlsx'
        _write_workbook(xlsx, {
            'Field Mapping': [['PDF Field', 'Column'], ['Surname', 'Surname']],
            'Data Entry': STUDENT_ROWS,
            'Instructions': [['Read me']],
        })
        app = _app(tmp_path, xlsx)
        app._pick_excel_sheet.return_value = 'Data Entry'
        boxes = _load(app)

        assert not boxes.showerror.called, boxes.showerror.call_args
        app._pick_excel_sheet.assert_called_once_with(
            ['Field Mapping', 'Data Entry', 'Instructions'])
        assert list(app.df.columns) == ['Surname', 'Student ID', 'Date of Birth', 'Year']
        assert list(app.df['Student ID']) == ['00123', '00456', '7']

    def test_a_different_choice_loads_that_sheet(self, tmp_path):
        xlsx = tmp_path / 'exported.xlsx'
        _write_workbook(xlsx, {
            'Field Mapping': [['PDF Field', 'Column'], ['Surname', 'Surname']],
            'Data Entry': STUDENT_ROWS,
        })
        app = _app(tmp_path, xlsx)
        app._pick_excel_sheet.return_value = 'Field Mapping'
        _load(app)
        assert list(app.df.columns) == ['PDF Field', 'Column']

    def test_cancelling_the_sheet_picker_changes_nothing(self, tmp_path):
        xlsx = tmp_path / 'exported.xlsx'
        _write_workbook(xlsx, {'A': STUDENT_ROWS, 'B': STUDENT_ROWS})
        app = _app(tmp_path, xlsx)
        app._pick_excel_sheet.return_value = None
        boxes = _load(app)

        assert app.df is None
        assert not boxes.showerror.called
        assert app.selected_rows == {'stale': {'selected': True, 'index': 99}}
        app.validate_data_tab3.assert_not_called()
        app.generate_btn_tab3.config.assert_not_called()

    def test_uppercase_extension_is_still_read_as_excel(self, tmp_path):
        xlsx = tmp_path / 'STUDENTS.XLSX'
        _write_workbook(xlsx, {'Sheet1': STUDENT_ROWS})
        app = _app(tmp_path, xlsx)
        _load(app)
        assert list(app.df['Student ID']) == ['00123', '00456', '7']

    def test_duplicate_headers_are_noticed(self, tmp_path):
        xlsx = tmp_path / 'dupes.xlsx'
        _write_workbook(xlsx, {'Sheet1': [
            ['Surname', 'Year', 'surname ', 'Year'],
            ['Quill-Fixture', 9, 'Other-Fixture', 10],
        ]})
        app = _app(tmp_path, xlsx)
        _load(app)
        assert app._duplicate_headers == ['Surname', 'Year']

    def test_no_duplicates_clears_the_previous_warning(self, tmp_path):
        xlsx = tmp_path / 'students.xlsx'
        _write_workbook(xlsx, {'Sheet1': STUDENT_ROWS})
        app = _app(tmp_path, xlsx)
        _load(app)
        assert app._duplicate_headers == []


# ── CSV ──────────────────────────────────────────────────────────────────────

CSV_TEXT = (
    'Surname, Student ID ,Date of Birth,Year\r\n'
    'Quill-Fixture,00123,21/04/2010,9\r\n'
    'Núñez-Fixture,00456,2011-01-01,10\r\n'
    'O’Brien-Fixture,7,,\r\n'
)


class TestCsvLoading:

    def _assert_loaded(self, app):
        df = app.df
        assert list(df.columns) == ['Surname', 'Student ID', 'Date of Birth', 'Year']
        assert list(df['Surname']) == ['Quill-Fixture', 'Núñez-Fixture', 'O’Brien-Fixture']
        assert list(df['Student ID']) == ['00123', '00456', '7']
        assert list(df['Date of Birth'][:2]) == ['21/04/2010', '2011-01-01']
        assert list(df['Year'][:2]) == ['9', '10']
        assert pd.isna(df['Date of Birth'][2])
        assert pd.isna(df['Year'][2])

    def test_utf8_with_bom_as_excel_saves_it(self, tmp_path):
        csv = tmp_path / 'students.csv'
        csv.write_bytes(CSV_TEXT.encode('utf-8-sig'))
        assert csv.read_bytes().startswith(b'\xef\xbb\xbf')
        app = _app(tmp_path, csv)
        boxes = _load(app)
        assert not boxes.showerror.called, boxes.showerror.call_args
        self._assert_loaded(app)          # first header has no BOM stuck to it
        app._pick_excel_sheet.assert_not_called()

    def test_plain_utf8_without_bom(self, tmp_path):
        csv = tmp_path / 'students.csv'
        csv.write_bytes(CSV_TEXT.encode('utf-8'))
        app = _app(tmp_path, csv)
        _load(app)
        self._assert_loaded(app)

    def test_windows_cp1252_falls_back_and_keeps_curly_quotes(self, tmp_path):
        csv = tmp_path / 'students.csv'
        raw = CSV_TEXT.encode('cp1252')
        assert b'\x92' in raw and b'\xf1' in raw      # ’ and ñ as Excel on Windows writes them
        with pytest.raises(UnicodeDecodeError):
            raw.decode('utf-8')
        csv.write_bytes(raw)
        app = _app(tmp_path, csv)
        boxes = _load(app)
        assert not boxes.showerror.called, boxes.showerror.call_args
        self._assert_loaded(app)

    def test_uppercase_extension_is_still_read_as_csv(self, tmp_path):
        csv = tmp_path / 'STUDENTS.CSV'
        csv.write_bytes(CSV_TEXT.encode('utf-8-sig'))
        app = _app(tmp_path, csv)
        _load(app)
        self._assert_loaded(app)

    def test_duplicate_headers_are_noticed_in_both_encodings(self, tmp_path):
        text = 'Surname,Year,SURNAME\r\nNúñez-Fixture,9,Other-Fixture\r\n'
        for encoding in ('utf-8-sig', 'cp1252'):
            csv = tmp_path / f'dupes-{encoding}.csv'
            csv.write_bytes(text.encode(encoding))
            app = _app(tmp_path, csv)
            _load(app)
            assert app._duplicate_headers == ['Surname'], encoding
            # pandas renamed the second one; the first keeps the data
            assert list(app.df.columns) == ['Surname', 'Year', 'SURNAME']


# ── What a successful load does next ─────────────────────────────────────────

class TestAfterASuccessfulLoad:

    def test_state_is_reset_and_the_screen_is_refreshed_in_order(self, tmp_path):
        csv = tmp_path / 'students.csv'
        csv.write_bytes(CSV_TEXT.encode('utf-8-sig'))
        app = _app(tmp_path, csv)
        calls = mock.MagicMock()
        calls.attach_mock(app._rebuild_preview_treeview, 'rebuild')
        calls.attach_mock(app.validate_data_tab3, 'validate')
        calls.attach_mock(app.show_preview_tab3, 'preview')
        calls.attach_mock(app.select_all_tab3, 'select_all')
        _load(app)

        assert app.pdf_fields == FORM_FIELDS
        assert app.selected_rows == {}
        assert app.column_mapping == {
            'surname': 'Surname', 'student id': 'Student ID',
            'date of birth': 'Date of Birth', 'year': 'Year'}
        assert app.field_mapping == {
            'surname': 'Surname', 'student_id': 'Student_ID',
            'date_of_birth': 'Date_of_Birth', 'year': 'Year'}
        assert [c[0] for c in calls.mock_calls] == ['rebuild', 'validate', 'preview', 'select_all']
        import tkinter as tk
        app.generate_btn_tab3.config.assert_called_once_with(state=tk.NORMAL)

    def test_unmapped_fields_are_matched_to_columns_by_name(self, tmp_path):
        csv = tmp_path / 'students.csv'
        csv.write_bytes(CSV_TEXT.encode('utf-8-sig'))
        app = _app(tmp_path, csv)
        app.analyzed_fields[0].excel_column = 'Year'      # set by hand: must survive
        _load(app)
        assert {f.field_name: f.excel_column for f in app.analyzed_fields} == {
            'Surname': 'Year', 'Student_ID': 'Student ID',
            'Date_of_Birth': 'Date of Birth', 'Year': 'Year'}


# ── Refusals ─────────────────────────────────────────────────────────────────

class TestLoadRefusals:

    def test_missing_pdf(self, tmp_path):
        csv = tmp_path / 'students.csv'
        csv.write_bytes(CSV_TEXT.encode('utf-8-sig'))
        app = _app(tmp_path, csv)
        app.pdf_template_path.set(str(tmp_path / 'gone.pdf'))
        boxes = _load(app)
        assert not boxes.mock_calls
        assert app._strip_state == (
            'error', 'The PDF form could not be found. Choose it with Browse, then load again.')
        assert app.df is None

    def test_missing_spreadsheet(self, tmp_path):
        app = _app(tmp_path, tmp_path / 'gone.xlsx')
        boxes = _load(app)
        assert not boxes.mock_calls
        assert app._strip_state == (
            'error', 'The spreadsheet could not be found. Choose it with Browse, then load again.')
        assert app.df is None

    def test_pdf_with_no_form_fields(self, tmp_path):
        import fitz
        csv = tmp_path / 'students.csv'
        csv.write_bytes(CSV_TEXT.encode('utf-8-sig'))
        app = _app(tmp_path, csv)
        flat = tmp_path / 'flat.pdf'
        doc = fitz.open()
        doc.new_page(width=200, height=200)
        doc.save(str(flat))
        doc.close()
        app.pdf_template_path.set(str(flat))
        boxes = _load(app)
        assert not boxes.mock_calls
        assert app._strip_state == ('error', 'This PDF has no fillable form fields.')
        assert app.df is None

    def test_unreadable_spreadsheet_is_reported_not_raised(self, tmp_path):
        broken = tmp_path / 'broken.xlsx'
        broken.write_bytes(b'this is not a workbook')
        app = _app(tmp_path, broken)
        boxes = _load(app)
        assert not boxes.mock_calls
        kind, message = app._strip_state
        assert kind == 'error'
        assert message.startswith('broken.xlsx could not be loaded. ')
        app.generate_btn_tab3.config.assert_not_called()

    def test_the_template_pdf_is_not_left_open(self, tmp_path):
        """Windows cannot rename or reopen a PDF the app still holds open."""
        import pdf_generator
        csv = tmp_path / 'students.csv'
        csv.write_bytes(CSV_TEXT.encode('utf-8-sig'))
        app = _app(tmp_path, csv)
        opened = []
        real_reader = pdf_generator.PdfReader

        def tracking_reader(*args, **kwargs):
            reader = real_reader(*args, **kwargs)
            opened.append(reader)
            return reader

        with mock.patch.object(pdf_generator, 'PdfReader', tracking_reader):
            _load(app)
        assert len(opened) == 1
        assert opened[0].stream.closed
