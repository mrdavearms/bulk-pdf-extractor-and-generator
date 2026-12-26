"""Stream B: what the spreadsheet readers in data_loading.py hand to the app.

B1  words like "None" and "N/A" typed in a cell stay as text; blank stays blank
B5  UTF-16 CSV loads; files that cannot be read give a plain sentence
B6  row numbers match the row Excel shows

Every file is written to tmp_path (.xlsx/.csv are git-ignored). Invented people.
"""
import openpyxl
import pandas as pd
import pytest

import data_loading
from data_loading import SpreadsheetError

NA_WORDS = ['None', 'N/A', 'NA', 'null', 'n/a', 'nan', 'NaN', 'NULL', '#N/A', '<NA>']
OLE_MAGIC = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'


def _workbook(path, sheets):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for row in rows:
            ws.append(list(row))
    wb.save(path)
    return path


def _csv(path, text, encoding='utf-8-sig'):
    path.write_bytes(text.encode(encoding))
    return path


def _plain(message):
    """A message a teacher can act on: a sentence, no library wording."""
    assert message.endswith('.')
    for jargon in ('Traceback', 'Error', 'Exception', 'pandas', 'openpyxl',
                   'zip', 'engine', 'codec', 'xlrd', 'dtype', 'BOM'):
        assert jargon not in message, message


# ── B1: NA-style words are text ──────────────────────────────────────────────

class TestNaWordsStayText:

    def test_csv_keeps_every_na_style_word(self, tmp_path):
        text = 'Surname,Note\r\n' + ''.join(
            f'Fixture{i},{word}\r\n' for i, word in enumerate(NA_WORDS))
        df = data_loading.read_csv_table(_csv(tmp_path / 's.csv', text))
        assert list(df['Note']) == NA_WORDS

    def test_xlsx_keeps_every_na_style_word(self, tmp_path):
        # "#N/A" is left out: openpyxl stores it as an Excel error value
        # (a failed VLOOKUP), which loads as a blank, as it always has.
        words = [w for w in NA_WORDS if w != '#N/A']
        rows = [['Surname', 'Note']] + [[f'Fixture{i}', w] for i, w in enumerate(words)]
        path = _workbook(tmp_path / 's.xlsx', {'Sheet1': rows})
        with data_loading.open_workbook(path) as xl:
            df = data_loading.parse_sheet(xl, 'Sheet1')
        assert list(df['Note']) == words

    def test_blank_cells_are_still_missing_values(self, tmp_path):
        df = data_loading.read_csv_table(
            _csv(tmp_path / 's.csv', 'Surname,Note,Year\r\nQuill-Fixture,,9\r\n,None,\r\n'))
        assert pd.isna(df['Note'][0]) and pd.isna(df['Surname'][1]) and pd.isna(df['Year'][1])
        assert df['Note'][1] == 'None'

        path = _workbook(tmp_path / 's.xlsx', {'S': [['Surname', 'Note'],
                                                     ['Quill-Fixture', None],
                                                     [None, 'None']]})
        with data_loading.open_workbook(path) as xl:
            df = data_loading.parse_sheet(xl, 'S')
        assert pd.isna(df['Note'][0]) and pd.isna(df['Surname'][1])
        assert df['Note'][1] == 'None'

    def test_values_are_text_and_leading_zeros_survive(self, tmp_path):
        df = data_loading.read_csv_table(
            _csv(tmp_path / 's.csv', 'ID,Year\r\n00123,9\r\n'))
        assert (df['ID'][0], df['Year'][0]) == ('00123', '9')

    def test_cp1252_fallback_keeps_curly_quotes(self, tmp_path):
        text = 'Surname\r\nO’Brien-Fixture\r\nNúñez-Fixture\r\n'
        df = data_loading.read_csv_table(_csv(tmp_path / 's.csv', text, 'cp1252'))
        assert list(df['Surname']) == ['O’Brien-Fixture', 'Núñez-Fixture']

    def test_a_trailing_comma_on_each_row_does_not_shift_the_columns(self, tmp_path):
        """pandas otherwise turns the first column into row labels, silently."""
        df = data_loading.read_csv_table(
            _csv(tmp_path / 's.csv', 'Surname,Year\r\nQuill-Fixture,9,\r\nNúñez-Fixture,10,\r\n'))
        assert list(df['Surname']) == ['Quill-Fixture', 'Núñez-Fixture']
        assert list(df['Year']) == ['9', '10']
        assert list(df.index) == [0, 1]

    @pytest.mark.parametrize('text, row', [
        # Every row is one cell too wide: pandas dropped the last one silently.
        ('Surname,Given,Student ID\r\nFixture,Ann,Marie,00123\r\nOther,Bob,Lee,00124\r\n', 2),
        # Only the first is, or only a later one.
        ('Surname,Given,Student ID\r\nFixture,Ann,Marie,00123\r\nOther,Bob,00124\r\n', 2),
        ('Surname,Given,Student ID\r\nOther,Bob,00124,\r\nFixture,Ann,Marie,00123\r\n', 3),
        # Blank lines count, and a line break inside quotes does not.
        ('\r\nSurname,Given\r\n\r\n"Fix\nture",Ann\r\nOther,Bob,00124\r\n', 5),
        # An empty extra cell before a full one is still a lost value.
        ('Surname,Given\r\nFixture,Ann,,00123\r\n', 2),
    ])
    def test_a_row_with_more_cells_than_headings_is_refused(self, tmp_path, text, row):
        with pytest.raises(data_loading.SpreadsheetError) as error:
            data_loading.read_csv_table(_csv(tmp_path / 's.csv', text))
        message = str(error.value)
        assert message.startswith(
            f'Row {row} of this file has more columns than the headings row.')
        for value in ('Fixture', 'Ann', 'Marie', 'Other', 'Bob', '00123', '00124'):
            assert value not in message

    def test_an_endless_cell_is_a_plain_message(self, tmp_path):
        """The csv module stops at 131072 characters; no error text may escape."""
        text = 'Surname,Given\r\nFixture,' + 'x' * 140000 + '\r\n'
        with pytest.raises(data_loading.SpreadsheetError, match='far too long'):
            data_loading.read_csv_table(_csv(tmp_path / 's.csv', text))


# ── B6: row numbers ──────────────────────────────────────────────────────────

class TestRowNumbers:

    def test_first_data_row_is_excel_row_two(self):
        assert data_loading.excel_row_number(0) == 2
        assert data_loading.excel_row_number(11) == 13

    def test_blank_csv_lines_keep_their_row_and_are_blank_rows(self, tmp_path):
        text = 'Surname,Year\r\nQuill-Fixture,9\r\n\r\n\r\nNúñez-Fixture,10\r\n'
        df = data_loading.read_csv_table(_csv(tmp_path / 's.csv', text))
        assert len(df) == 4
        blank = [data_loading.row_is_blank(row) for _, row in df.iterrows()]
        assert blank == [False, True, True, False]      # no PDF for a blank line
        idx = df.index[df['Surname'] == 'Núñez-Fixture'][0]
        assert data_loading.excel_row_number(idx) == 5  # line 5 of the file

    def test_blank_lines_above_the_headings_still_count(self, tmp_path):
        text = '\r\n\r\nSurname,Year\r\nQuill-Fixture,9\r\n'
        df = data_loading.read_csv_table(_csv(tmp_path / 's.csv', text))
        assert list(df.columns) == ['Surname', 'Year']
        assert data_loading.excel_row_number(df.index[0]) == 4
        assert data_loading.read_csv_header(tmp_path / 's.csv') == ['Surname', 'Year']

    def test_blank_excel_rows_keep_their_row(self, tmp_path):
        path = _workbook(tmp_path / 's.xlsx', {'S': [['Surname'], ['Quill-Fixture'],
                                                     [None], ['Núñez-Fixture']]})
        with data_loading.open_workbook(path) as xl:
            df = data_loading.parse_sheet(xl, 'S')
        idx = df.index[df['Surname'] == 'Núñez-Fixture'][0]
        assert data_loading.excel_row_number(idx) == 4


# ── Headers for the duplicate-heading check ──────────────────────────────────

class TestHeaderReaders:

    def test_csv_header_is_what_was_typed(self, tmp_path):
        path = _csv(tmp_path / 's.csv', 'Surname,Year,SURNAME\r\nA-Fixture,9,B-Fixture\r\n')
        header = data_loading.read_csv_header(path)
        assert header == ['Surname', 'Year', 'SURNAME']
        assert data_loading.find_duplicate_headers(header) == ['Surname']

    def test_sheet_header_is_what_was_typed(self, tmp_path):
        path = _workbook(tmp_path / 's.xlsx', {'S': [['Name', 'name'], ['A-Fixture', 'B']]})
        with data_loading.open_workbook(path) as xl:
            header = data_loading.read_sheet_header(xl, 'S')
        assert header == ['Name', 'name']

    def test_two_columns_headed_nan_are_duplicates_and_blank_headings_are_not(self):
        nan = float('nan')
        assert data_loading.find_duplicate_headers(['Nan', 'nan', nan, nan, '', '']) == ['Nan']


# ── load_table: the whole load in one call ───────────────────────────────────

class TestLoadTable:

    def test_csv(self, tmp_path):
        path = _csv(tmp_path / 'S.CSV', ' Surname ,Year,surname\r\nQuill-Fixture,None,x\r\n')
        result = data_loading.load_table(path)
        assert list(result.df.columns)[:2] == ['Surname', 'Year']
        assert result.df['Year'][0] == 'None'
        assert result.sheet_names == [] and result.sheet is None
        assert result.duplicate_headers == ['Surname']

    def test_one_sheet_loads_without_a_choice(self, tmp_path):
        path = _workbook(tmp_path / 's.xlsx', {'Only': [[' Surname '], ['Quill-Fixture']]})
        result = data_loading.load_table(path)
        assert list(result.df.columns) == ['Surname']
        assert (result.sheet, result.sheet_names) == ('Only', ['Only'])

    def test_many_sheets_returns_the_names_until_one_is_chosen(self, tmp_path):
        path = _workbook(tmp_path / 's.xlsx', {
            'Notes': [['Read me']], 'Students': [['Surname'], ['Quill-Fixture']]})
        first = data_loading.load_table(path)
        assert first.df is None and first.sheet_names == ['Notes', 'Students']
        chosen = data_loading.load_table(path, sheet='Students')
        assert list(chosen.df['Surname']) == ['Quill-Fixture']


# ── B5: UTF-16 and plain messages ────────────────────────────────────────────

class TestUtf16:

    @pytest.mark.parametrize('encoding', ['utf-16', 'utf-16-le', 'utf-16-be'])
    def test_utf16_csv_with_a_byte_order_mark(self, tmp_path, encoding):
        text = 'Surname,Year\r\nNúñez-Fixture,9\r\nO’Brien-Fixture,None\r\n'
        raw = text.encode(encoding)
        if encoding == 'utf-16-le':
            raw = b'\xff\xfe' + raw
        elif encoding == 'utf-16-be':
            raw = b'\xfe\xff' + raw
        path = tmp_path / 's.csv'
        path.write_bytes(raw)
        df = data_loading.read_csv_table(path)
        assert list(df.columns) == ['Surname', 'Year']
        assert list(df['Surname']) == ['Núñez-Fixture', 'O’Brien-Fixture']
        assert df['Year'][1] == 'None'
        assert data_loading.read_csv_header(path) == ['Surname', 'Year']

    def test_excel_unicode_text_export_is_tab_separated(self, tmp_path):
        path = tmp_path / 's.csv'
        path.write_bytes('Surname\tYear\r\nNúñez-Fixture\t9\r\n'.encode('utf-16'))
        df = data_loading.read_csv_table(path)
        assert list(df.columns) == ['Surname', 'Year']
        assert df['Surname'][0] == 'Núñez-Fixture'


SECRET = 'Zephyrine-Fixture'   # invented; must never appear in a message


class TestPlainMessages:

    def _message(self, call, *args):
        with pytest.raises(SpreadsheetError) as caught:
            call(*args)
        message = str(caught.value)
        _plain(message)
        assert SECRET not in message
        return message

    def test_password_protected_xlsx(self, tmp_path):
        path = tmp_path / 'locked.xlsx'
        # An encrypted workbook is an OLE container holding "EncryptedPackage".
        path.write_bytes(OLE_MAGIC + b'\0' * 504
                         + 'EncryptedPackage'.encode('utf-16-le') + b'\0' * 600)
        message = self._message(data_loading.open_workbook, path)
        assert 'password' in message and 'Excel' in message

    def test_not_really_a_workbook(self, tmp_path):
        path = tmp_path / 'broken.xlsx'
        path.write_bytes(f'{SECRET} this is not a workbook'.encode())
        message = self._message(data_loading.open_workbook, path)
        assert 'not an Excel workbook' in message

    def test_damaged_workbook(self, tmp_path):
        path = tmp_path / 'damaged.xlsx'
        path.write_bytes(b'PK\x03\x04' + SECRET.encode() * 40)
        message = self._message(data_loading.open_workbook, path)
        assert 'damaged' in message

    def test_old_xls_with_no_reader_installed(self, tmp_path):
        path = tmp_path / 'old.xls'
        path.write_bytes(OLE_MAGIC + SECRET.encode() * 60)
        message = self._message(data_loading.open_workbook, path)
        assert 'save it as .xlsx in Excel and try again' in message

    @pytest.mark.parametrize('name', ['empty.xlsx', 'empty.csv', 'empty.xls'])
    def test_empty_file(self, tmp_path, name):
        path = tmp_path / name
        path.write_bytes(b'')
        message = self._message(data_loading.load_table, path)
        assert 'empty' in message

    def test_csv_of_only_blank_lines_is_empty(self, tmp_path):
        path = _csv(tmp_path / 's.csv', '\r\n \r\n\r\n')
        assert 'empty' in self._message(data_loading.read_csv_table, path)

    def test_csv_headings_but_no_rows(self, tmp_path):
        path = _csv(tmp_path / 's.csv', f'Surname,{SECRET}\r\n\r\n')
        message = self._message(data_loading.read_csv_table, path)
        assert 'headings but no rows' in message

    def test_sheet_headings_but_no_rows(self, tmp_path):
        path = _workbook(tmp_path / 's.xlsx', {'S': [['Surname', SECRET]]})
        with data_loading.open_workbook(path) as xl:
            message = self._message(data_loading.parse_sheet, xl, 'S')
        assert 'headings but no rows' in message

    def test_empty_sheet(self, tmp_path):
        path = _workbook(tmp_path / 's.xlsx', {'S': []})
        with data_loading.open_workbook(path) as xl:
            message = self._message(data_loading.parse_sheet, xl, 'S')
        assert 'empty' in message

    def test_csv_row_with_too_many_columns_names_the_row_only(self, tmp_path):
        path = _csv(tmp_path / 's.csv',
                    f'Surname,Year\r\nQuill-Fixture,9\r\n{SECRET},9,x,y,z\r\n')
        message = self._message(data_loading.read_csv_table, path)
        assert 'row 3' in message.lower()

    def test_csv_that_is_not_text(self, tmp_path):
        path = tmp_path / 's.csv'
        path.write_bytes(b'Surname\r\n\x81\x8d\x8f\x90\x9d\xff\r\n')
        message = self._message(data_loading.read_csv_table, path)
        assert 'CSV' in message

    def test_spreadsheet_error_is_not_a_library_error_in_disguise(self):
        assert issubclass(SpreadsheetError, Exception)
        assert str(SpreadsheetError('Plain sentence.')) == 'Plain sentence.'
