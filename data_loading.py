"""Spreadsheet helpers for Bulk PDF Generator (no Tk).

find_duplicate_headers and row_is_blank came from BulkPDFGenerator in
pdf_generator.py, where each is still reachable under its old name. The
readers below it are what "Load data" calls to open a .csv or .xlsx.

What the readers return: every cell is the text the teacher typed (str),
and a truly blank cell is NaN (test it with is_blank or pd.isna). Words
such as "None", "N/A" and "nan" are text, not blanks. The table's index
label is the row's position in the file: label 0 is the row Excel shows
as row 2 (see excel_row_number).

A file that cannot be read raises SpreadsheetError, whose message is a
plain sentence for the teacher. It never holds the file's contents.
"""

import csv
import importlib.util
import io
import os
import re
import zipfile
from collections import namedtuple

import pandas as pd

# keep_default_na=False stops pandas turning "None", "N/A", "NA", "null" and
# "nan" into blanks; na_values=[''] keeps an empty cell blank.
_NA = {'keep_default_na': False, 'na_values': ['']}

_OLE_MAGIC = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'   # old .xls, or an encrypted workbook
_ZIP_MAGIC = b'PK'


class SpreadsheetError(Exception):
    """A spreadsheet could not be loaded. str(error) is safe to show as it is."""


LoadResult = namedtuple(
    'LoadResult', 'df sheet_names warnings sheet duplicate_headers',
    defaults=(None, None))


def is_blank(value) -> bool:
    """True for a cell with nothing in it: missing, empty or only spaces.

    The words "nan", "None" and "N/A" are not blank; a student can be
    called Nan.
    """
    if value is None:
        return True
    try:
        if pd.isna(value):
            return True
    except (TypeError, ValueError):
        return False
    return str(value).strip() == ''


def excel_row_number(idx) -> int:
    """The row number Excel shows for the table row labelled *idx*.

    The headings are row 1, so the first data row (label 0) is row 2.
    """
    return int(idx) + 2


def find_duplicate_headers(raw_headers) -> list:
    """Column headers that appear more than once (case-insensitively).

    pandas mangles the second occurrence to 'Name.1', which then matches no
    PDF field — the column looks present but silently fills nothing.
    """
    seen = {}
    duplicates = []
    for header in raw_headers or []:
        if is_blank(header):
            continue
        key = str(header).strip().lower()
        if key in seen:
            if seen[key] not in duplicates:
                duplicates.append(seen[key])
        else:
            seen[key] = str(header).strip()
    return duplicates


def row_is_blank(row) -> bool:
    """True only when EVERY cell in the row is empty.

    The preview used to drop any row whose first preview column was blank,
    so a student missing only their surname disappeared from the table —
    unselectable, ungeneratable — while validation still counted them. The
    two disagreed, and the missing student was invisible.
    """
    for value in row.values:
        if pd.isna(value):
            continue
        if str(value).strip() != '':
            return False
    return True


# ── Reading a CSV ────────────────────────────────────────────────────────────

_EMPTY_FILE = ("This file is empty. Open it in Excel, check it has a row of "
               "headings with your students underneath, save it and try again.")
_NO_ROWS = ("This spreadsheet has headings but no rows of data. Add your "
            "students under the headings, save it and try again.")
_IN_USE = ("This file could not be opened. If it is open in Excel, close it "
           "there and try again.")


def _read_bytes(path) -> bytes:
    try:
        with open(path, 'rb') as f:
            return f.read()
    except OSError:
        raise SpreadsheetError(_IN_USE) from None


def _csv_text(path):
    """(text, is_utf16) for a CSV file.

    UTF-16 is recognised by its byte-order mark (Excel's "Unicode Text").
    Otherwise UTF-8, then cp1252: Excel on Windows writes cp1252, and
    latin-1 would turn curly quotes (O’Brien) into control characters.
    """
    raw = _read_bytes(path)
    try:
        if raw[:2] in (b'\xff\xfe', b'\xfe\xff'):
            return raw.decode('utf-16'), True
        try:
            return raw.decode('utf-8-sig'), False
        except UnicodeDecodeError:
            return raw.decode('cp1252'), False
    except UnicodeDecodeError:
        raise SpreadsheetError(
            "This file is not a CSV the app can read. Open it in Excel, "
            "choose Save As, pick \"CSV UTF-8\" or \"Excel Workbook (.xlsx)\" "
            "and try again.") from None


def _csv_layout(path):
    """(text, lines above the headings, separator) for a CSV file."""
    text, is_utf16 = _csv_text(path)
    lines = text.splitlines()
    above = 0
    while above < len(lines) and not lines[above].strip():
        above += 1
    if above == len(lines):
        raise SpreadsheetError(_EMPTY_FILE)
    # Excel's "Unicode Text" export is UTF-16 with tabs between the columns.
    heading = lines[above]
    sep = '\t' if is_utf16 and '\t' in heading and ',' not in heading else ','
    return text, above, sep


def _too_many_columns(row_number=None) -> SpreadsheetError:
    where = f"Row {row_number} of this file" if row_number else "A row in this file"
    return SpreadsheetError(
        f"{where} has more columns than the headings row. Open the file "
        f"in Excel, fix that row, save it and try again.")


def _refuse_rows_wider_than_headings(text, above, sep):
    """Raise SpreadsheetError if a row has a value beyond the last heading.

    With index_col=False pandas drops such a value and only warns, so a comma
    inside a name moved every later cell and lost the last one. Empty extra
    cells (a stray comma at the end of the row) lose nothing and are allowed.
    """
    width = None
    try:
        # newline='' leaves line breaks inside quotes to the csv module.
        for number, cells in enumerate(
                csv.reader(io.StringIO(text, newline=''), delimiter=sep), start=1):
            if number <= above:
                continue
            if width is None:
                width = len(cells)
            elif any(cell.strip() for cell in cells[width:]):
                raise _too_many_columns(number)
    except csv.Error:
        raise SpreadsheetError(
            "This file has a cell that is far too long to be read, often "
            "because of a stray quotation mark. Open the file in Excel, fix "
            "that cell, save it and try again.") from None


def read_csv_table(path) -> pd.DataFrame:
    """Read a .csv as text cells. See the module docstring for what comes back.

    skip_blank_lines=False keeps an empty line as a blank row (row_is_blank
    skips it later), so each row's label still matches its line in the file.
    index_col=False stops pandas using the first column as row labels when
    every row ends with a stray comma, which shifted every value one column.
    """
    text, above, sep = _csv_layout(path)
    _refuse_rows_wider_than_headings(text, above, sep)
    try:
        df = pd.read_csv(io.StringIO(text), dtype=str, sep=sep, header=above,
                         skip_blank_lines=False, index_col=False, **_NA)
    except pd.errors.EmptyDataError:
        raise SpreadsheetError(_EMPTY_FILE) from None
    except pd.errors.ParserError as e:
        # pandas' text names the line and the counts, never the contents.
        found = re.search(r'line (\d+)', str(e))
        raise _too_many_columns(found.group(1) if found else None) from None
    # Lines above the headings still count towards the row Excel shows.
    df.index = range(above, above + len(df))
    _require_rows(df)
    return df


def read_csv_header(path) -> list:
    """The headings row of a .csv exactly as typed (for find_duplicate_headers)."""
    text, above, sep = _csv_layout(path)
    raw = pd.read_csv(io.StringIO(text), dtype=str, sep=sep, header=None,
                      skiprows=above, nrows=1, skip_blank_lines=False, **_NA)
    return list(raw.iloc[0]) if not raw.empty else []


def _require_rows(df):
    if not len(df.columns):
        raise SpreadsheetError(
            "This sheet is empty. Choose the sheet that has your students "
            "on it, or add them, save the file and try again.")
    if all(row_is_blank(row) for _, row in df.iterrows()):
        raise SpreadsheetError(_NO_ROWS)


# ── Reading an Excel workbook ────────────────────────────────────────────────

def open_workbook(path) -> pd.ExcelFile:
    """Open a workbook for parse_sheet / read_sheet_header. Use it in a ``with``.

    Raises SpreadsheetError for a password-protected, damaged, empty or
    old-format (.xls) file.
    """
    path = os.fspath(path)
    try:
        with open(path, 'rb') as f:
            head = f.read(8)
            rest = f.read() if head == _OLE_MAGIC else b''
    except OSError:
        raise SpreadsheetError(_IN_USE) from None

    if not head:
        raise SpreadsheetError(_EMPTY_FILE)
    if head == _OLE_MAGIC:
        if 'EncryptedPackage'.encode('utf-16-le') in rest:
            raise SpreadsheetError(
                "This workbook is protected with a password, so the app cannot "
                "open it. Open it in Excel, remove the password (File, Info, "
                "Protect Workbook), save it and try again.")
        if importlib.util.find_spec('xlrd') is None:
            raise SpreadsheetError(
                "This is an old-style Excel file (.xls), which the app cannot "
                "read. Open it, save it as .xlsx in Excel and try again.")
    elif not head.startswith(_ZIP_MAGIC):
        raise SpreadsheetError(
            "This file is not an Excel workbook, whatever its name says. Open "
            "it in Excel, choose Save As, pick \"Excel Workbook (.xlsx)\" and "
            "try again.")

    try:
        return pd.ExcelFile(path)
    except PermissionError:
        raise SpreadsheetError(_IN_USE) from None
    except Exception:
        # zipfile.BadZipFile, KeyError, openpyxl's InvalidFileException...
        # Their text can quote the file, so none of it is passed on.
        raise SpreadsheetError(
            "This workbook is damaged and cannot be opened. Open it in Excel "
            "(Excel will offer to repair it), save it under a new name and "
            "try again.") from None


def parse_sheet(xl, sheet) -> pd.DataFrame:
    """Read one sheet as text cells. See the module docstring for what comes back."""
    df = pd.read_excel(xl, sheet_name=sheet, dtype=str, **_NA)
    _require_rows(df)
    return df


def read_sheet_header(xl, sheet) -> list:
    """The headings row of a sheet exactly as typed (for find_duplicate_headers)."""
    raw = pd.read_excel(xl, sheet_name=sheet, dtype=str, header=None, nrows=1, **_NA)
    return list(raw.iloc[0]) if not raw.empty else []


def load_table(path, sheet=None) -> LoadResult:
    """Load a .csv, or one sheet of a workbook, ready for the app.

    Returns LoadResult(df, sheet_names, warnings, sheet, duplicate_headers).
    Column names are stripped of spaces. For a workbook with several sheets
    and no *sheet* given, df is None and sheet_names lists them: ask which
    one, then call again with it. No Tk and no PyMuPDF, so this may run off
    the main thread.
    """
    path = os.fspath(path)
    if path.lower().endswith('.csv'):
        df = read_csv_table(path)
        sheet_names, chosen = [], None
        raw_header = _quietly(read_csv_header, path)
    else:
        with open_workbook(path) as xl:
            sheet_names = list(xl.sheet_names)
            chosen = sheet if sheet is not None else (
                sheet_names[0] if len(sheet_names) == 1 else None)
            if chosen is None:
                return LoadResult(None, sheet_names, [], None, [])
            df = parse_sheet(xl, chosen)
            raw_header = _quietly(read_sheet_header, xl, chosen)

    df.columns = [str(col).strip() for col in df.columns]
    return LoadResult(df, sheet_names, [], chosen, find_duplicate_headers(raw_header))


def _quietly(reader, *args):
    try:
        return reader(*args)
    except Exception:
        return []   # never block a load over the duplicate-heading warning
