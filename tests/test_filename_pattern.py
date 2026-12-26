# tests/test_filename_pattern.py
"""The file name pattern: a teacher's own name for each PDF.

Pure functions in generation.py, no window. A pattern is text with
placeholders in curly brackets. Whatever the pattern and whatever the cells
hold, the result is one safe file name inside the output folder. Every name
here is invented.
"""
import os
import re

import numpy as np
import pandas as pd
import pytest

import generation
from generation import (
    build_output_name, check_pattern, pattern_file_name, pattern_placeholders, placeholder_for_column,
    rows_sharing_a_name, unknown_placeholders, unique_output_path,
)
from models import PDFField

CTX = {'template_name': 'Camp Form', 'school_name': 'Fixture Valley College',
       'school_year': '2026'}
COLUMNS = ['Surname', 'First Name', 'Student ID', 'Class', 'Year']


def _row(surname='Quill-Fixture', first='Ada', student_id='00123', klass='9A', year='9'):
    return pd.Series([surname, first, student_id, klass, year], index=COLUMNS, dtype=object)


def _name(pattern, row=None, idx=0, ctx=CTX):
    return pattern_file_name(pattern, ctx, _row() if row is None else row, idx)


def _critical(name):
    return PDFField(field_name=name, field_type='Text', page=1, length=None,
                    is_combed=False, combed_fields=[], rect=(0, 0, 10, 10),
                    is_critical=True, excel_column=name.replace('_', ' '))


# ── What a pattern says ──────────────────────────────────────────────────────

class TestPlaceholders:

    def test_a_column_heading_in_curly_brackets_is_that_rows_value(self):
        assert _name('{Surname} {First Name}') == 'Quill-Fixture Ada.pdf'

    def test_headings_match_whatever_their_case_or_outer_spaces(self):
        assert _name('{surname}_{ FIRST NAME }') == 'Quill-Fixture_Ada.pdf'

    def test_the_four_fixed_placeholders(self):
        assert _name('{form} - {school} - {year} - row {row}', idx=3) == \
            'Camp Form - Fixture Valley College - 2026 - row 5.pdf'
        assert _name('{FORM} {School} {YEAR} {Row}') == \
            'Camp Form Fixture Valley College 2026 2.pdf'

    def test_row_is_the_number_excel_shows(self):
        assert _name('Row {row}', idx=0) == 'Row 2.pdf'
        assert _name('Row {row}', idx=41) == 'Row 43.pdf'

    def test_a_fixed_name_wins_over_a_column_with_the_same_heading(self):
        # {year} is always the school year; the Year column has its own spelling.
        assert _name('{Surname} {year}') == 'Quill-Fixture 2026.pdf'
        assert _name('{Surname} Year {column:Year}') == 'Quill-Fixture Year 9.pdf'

    def test_the_explicit_column_form_works_for_any_heading(self):
        assert _name('{column:Surname}-{Column: class }') == 'Quill-Fixture-9A.pdf'

    def test_what_the_insert_list_writes_for_a_heading(self):
        assert placeholder_for_column('Surname') == '{Surname}'
        assert placeholder_for_column('Year') == '{column:Year}'
        assert placeholder_for_column('ROW') == '{column:ROW}'
        assert placeholder_for_column('column:odd') == '{column:column:odd}'
        # A heading with a curly bracket cannot be written as a placeholder.
        assert placeholder_for_column('Odd {heading}') == ''

    def test_the_placeholders_in_a_pattern_in_order(self):
        assert pattern_placeholders('{Surname}, {First Name} ({row}) {}') == [
            'Surname', 'First Name', 'row', '']
        assert pattern_placeholders('no placeholders') == []

    def test_a_date_cell_keeps_its_day_month_and_year_apart(self):
        row = _row(klass='2008-04-21 00:00:00')
        assert _name('{Surname} {Class}', row) == 'Quill-Fixture 21-04-2008.pdf'

    def test_a_blank_cell_adds_nothing_and_leaves_no_double_space(self):
        assert _name('{Surname} {First Name} {Class}', _row(first=np.nan)) == \
            'Quill-Fixture 9A.pdf'
        assert _name('{First Name}_{Surname}', _row(first='   ')) == 'Quill-Fixture.pdf'

    def test_a_student_called_nan_keeps_their_name(self):
        assert _name('{First Name}', _row(first='Nan')) == 'Nan.pdf'

    def test_the_first_of_two_columns_with_one_heading_is_used(self):
        row = pd.Series(['Quill-Fixture', 'Other'], index=['Name', 'name'], dtype=object)
        assert _name('{name}', row) == 'Quill-Fixture.pdf'


class TestUnknownPlaceholders:

    def test_a_heading_that_is_not_in_the_spreadsheet_is_reported(self):
        assert unknown_placeholders('{Sirname} {First Name} {Clas}', COLUMNS) == [
            '{Sirname}', '{Clas}']

    def test_known_headings_and_fixed_names_are_not(self):
        assert unknown_placeholders(
            '{surname} {FORM} {school} {year} {row} {column:Year}', COLUMNS) == []

    def test_empty_brackets_and_an_unknown_explicit_column_are_reported(self):
        assert unknown_placeholders('{} {column:Nothing} {column:}', COLUMNS) == [
            '{}', '{column:Nothing}', '{column:}']

    def test_each_is_reported_once(self):
        assert unknown_placeholders('{Sirname}-{sirname}-{Sirname}', COLUMNS) == ['{Sirname}']

    def test_an_unknown_placeholder_is_never_printed_as_text(self):
        # It is reported by unknown_placeholders; the name simply leaves it out.
        assert _name('{Surname} {Sirname}') == 'Quill-Fixture.pdf'
        assert 'Sirname' not in _name('{Sirname}')

    def test_no_pattern_has_nothing_to_report(self):
        assert unknown_placeholders('', COLUMNS) == []
        assert unknown_placeholders(None, COLUMNS) == []


# ── The name is always one safe file name ────────────────────────────────────

RESERVED = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{n}' for n in range(1, 10)),
            *(f'LPT{n}' for n in range(1, 10))}

HOSTILE = [
    '../', '..\\', '../../etc/passwd', '..\\..\\Windows\\x', '/etc/x', 'C:\\x', 'C:/x',
    '\\\\server\\share\\x', 'CON', 'con', 'Con.txt', 'NUL', 'COM1', 'lpt9', 'aux.pdf',
    'A' * 400, '.', '..', '...', '. . .', '   ', '', ' x ', '.hidden', 'trailing.',
    'trailing ', 'line\nbreak', 'tab\tname', 'nul\x00byte', 'bell\x07', '\r\n',
    '{school}/../x', '{school}\\..\\x', '~/x', 'a:b', 'a*b?c<d>e|f"g', '%TEMP%\\x',
    '$(rm -rf x)', 'x/', '/x', 'x\\', '\u202egnp.exe', 'name.pdf.exe', '-rf', '--help',
    '_', '-', ' - _ ', '{', '}', '{{row}}', '{row', 'row}', '{..}', '{/}', '{column:../x}',
]


def _assert_safe(name, where):
    assert isinstance(name, str), where
    assert name.endswith('.pdf'), (where, name)
    stem = name[:-len('.pdf')]
    assert stem, (where, name)
    assert len(stem) <= 120, (where, len(stem))
    assert '/' not in name and '\\' not in name and ':' not in name, (where, name)
    assert '..' not in name, (where, name)
    assert '.' not in stem, (where, name)
    assert not any(ord(c) < 32 or ord(c) == 127 for c in name), (where, repr(name))
    assert name == name.strip() and stem == stem.strip(' .'), (where, repr(name))
    assert stem.upper() not in RESERVED, (where, name)
    assert os.path.basename(name) == name, (where, name)
    assert re.fullmatch(r'[\w \-]+\.pdf', name), (where, repr(name))


class TestHostilePatternsAndValues:
    """Acceptance 4: nothing typed, and nothing in a cell, leaves the output folder."""

    @pytest.mark.parametrize('pattern', HOSTILE)
    def test_a_hostile_pattern_is_still_one_safe_name(self, pattern, tmp_path):
        name = _name(pattern)
        _assert_safe(name, f'pattern {pattern!r}')
        self._stays_inside(tmp_path, name)

    @pytest.mark.parametrize('value', HOSTILE)
    def test_a_hostile_cell_value_is_still_one_safe_name(self, value, tmp_path):
        for pattern in ('{Surname}', '{Surname}{First Name}', 'x{Surname}', '{Surname}.',
                        '../{Surname}/../{First Name}'):
            name = _name(pattern, _row(surname=value, first=value))
            _assert_safe(name, f'value {value!r} in {pattern!r}')
            self._stays_inside(tmp_path, name)

    @pytest.mark.parametrize('value', HOSTILE)
    def test_hostile_form_school_and_year_are_still_one_safe_name(self, value, tmp_path):
        ctx = {'template_name': value, 'school_name': value, 'school_year': value}
        for pattern in ('{form}', '{school}/../x', '{year}{school}{form}', '{school}'):
            name = _name(pattern, ctx=ctx)
            _assert_safe(name, f'context {value!r} in {pattern!r}')
            self._stays_inside(tmp_path, name)

    @staticmethod
    def _stays_inside(folder, name):
        out = folder / 'out'
        out.mkdir(exist_ok=True)
        path = unique_output_path(os.path.join(str(out), name))
        assert os.path.dirname(os.path.abspath(path)) == os.path.abspath(str(out))
        assert os.path.realpath(path).startswith(os.path.realpath(str(out)) + os.sep)
        with open(path, 'wb') as handle:        # the name can really be written
            handle.write(b'x')
        assert os.listdir(str(out)) == [os.path.basename(path)]
        os.remove(path)

    def test_the_named_cases_one_by_one(self):
        assert _name('../') == 'Row_2.pdf'
        assert _name('..\\') == 'Row_2.pdf'
        assert _name('/etc/x') == 'etcx.pdf'
        assert _name('C:\\x') == 'Cx.pdf'
        # A reserved Windows name keeps its letters and gains the row number:
        # Con is also a real given name.
        assert _name('CON') == 'CON_Row_2.pdf'
        assert _name('{Surname}', _row(surname='con')) == 'con_Row_2.pdf'
        assert _name('A' * 400) == 'A' * 120 + '.pdf'
        assert _name('...') == 'Row_2.pdf'
        assert _name('     ') == 'Row_2.pdf'
        assert _name('line\nbreak') == 'linebreak.pdf'
        assert _name('{school}/../x') == 'Fixture Valley Collegex.pdf'
        assert _name('{Surname}', _row(surname='../../x'), idx=7) == 'x.pdf'
        assert _name('{Surname}', _row(surname='../..'), idx=7) == 'Row_9.pdf'

    def test_a_reserved_windows_name_is_caught_after_the_cut_too(self):
        # 120 characters, then the cut and the trim leave "NUL".
        assert _name('NUL' + ' ' * 200 + 'x') == 'NUL x.pdf'
        assert _name('NUL' + '_' * 200) == 'NUL_Row_2.pdf'

    def test_an_empty_result_falls_back_to_the_row_number(self):
        assert _name('{First Name}', _row(first=np.nan), idx=5) == 'Row_7.pdf'
        assert _name('{Sirname}', idx=0) == 'Row_2.pdf'

    def test_the_cut_never_ends_on_a_separator(self):
        assert _name('B' * 119 + '_tail') == 'B' * 119 + '.pdf'
        assert _name('B' * 118 + ' - tail') == 'B' * 118 + '.pdf'


# ── build_output_name: the one place a name is made ──────────────────────────

class TestBuildOutputName:

    CRITICAL = [_critical('Surname'), _critical('First_Name')]

    def test_no_pattern_is_the_standard_name_exactly_as_before(self):
        for ctx in (CTX, dict(CTX, filename_pattern=''), dict(CTX, filename_pattern='   ')):
            assert build_output_name(ctx, _row(), 0, self.CRITICAL) == (
                ['Quill-Fixture', 'Ada'], [],
                'Quill-Fixture_Ada_Camp Form Fixture Valley College 2026.pdf')

    def test_a_pattern_changes_only_the_file_name(self):
        ctx = dict(CTX, filename_pattern='{Class} {Surname}')
        assert build_output_name(ctx, _row(first=np.nan), 0, self.CRITICAL) == (
            ['Quill-Fixture'], ['First_Name'], '9A Quill-Fixture.pdf')

    def test_the_standard_name_still_falls_back_to_the_row_number(self):
        assert build_output_name(CTX, _row(surname=np.nan, first=np.nan), 4, self.CRITICAL) == (
            ['Row_6'], ['Surname', 'First_Name'],
            'Row_6_Camp Form Fixture Valley College 2026.pdf')


class TestTheStandardNamesHaveNotChanged:
    """No pattern gives the names version 2.19 and every build since has given."""

    ROWS = [
        (_row(), 0), (_row(first=np.nan), 1), (_row(surname=np.nan, first=np.nan), 2),
        (_row(surname='N\u00fa\u00f1ez-Fixture', first='Mateo'), 3), (_row(surname='A' * 200), 4),
        (_row(surname="O'Fixture/Reed", first=' ..\\Zed. '), 5), (_row(surname='CON', first='Nan'), 6),
        (_row(surname='***', first='x'), 7),
    ]

    @staticmethod
    def _as_before(ctx, row, idx, critical):
        """build_output_name's file name, written out as it was at 8bbf49a."""
        def safe(val):
            return "".join(c for c in str(val) if c.isalnum() or c in ' -_').strip()
        cells = {str(col).lower(): val for col, val in row.items()}
        values = [cells.get((f.excel_column or '').lower()) for f in critical]
        parts = [safe(str(v).strip()) for v in values
                 if not (v is None or (isinstance(v, float) and np.isnan(v))
                         or not str(v).strip())][:3] or [f'Row_{idx + 2}']
        tail = [safe(ctx['template_name'])] + [
            s for s in (safe(ctx['school_name']), safe(ctx['school_year'])) if s]
        return f"{'_'.join(parts)}_{' '.join(tail)}"[:120].rstrip(' _-') + '.pdf'

    @pytest.mark.parametrize('ctx', [
        CTX, dict(CTX, school_name='', school_year=''), dict(CTX, template_name='F: 1/2 (b)')])
    def test_every_row_has_the_name_it_had(self, ctx):
        critical = [_critical(n) for n in ('Surname', 'First_Name', 'Student_ID', 'Class')]
        for chosen in (critical, critical[:2], critical[:1], []):
            for row, idx in self.ROWS:
                expected = self._as_before(ctx, row, idx, chosen)
                for pattern in ({}, {'filename_pattern': ''}, {'filename_pattern': None}):
                    assert build_output_name(
                        dict(ctx, **pattern), row, idx, chosen)[2] == expected

    def test_two_of_them_word_for_word(self):
        critical = [_critical('Surname'), _critical('First_Name')]
        assert build_output_name(CTX, *self.ROWS[0], critical)[2] == \
            'Quill-Fixture_Ada_Camp Form Fixture Valley College 2026.pdf'
        assert build_output_name(CTX, *self.ROWS[2], critical)[2] == \
            'Row_4_Camp Form Fixture Valley College 2026.pdf'


class TestCheckPattern:

    DF = pd.DataFrame([['Quill', 'Ada', '1', '9A', '9'], ['Reed', 'Ada', '2', '9A', '9'],
                       ['Quill', 'Bo', '3', '9A', '9']], columns=COLUMNS, dtype=object)

    def _check(self, pattern, indices=(0, 1, 2), df=DF):
        return check_pattern(dict(CTX, filename_pattern=pattern), df, list(indices))

    def test_a_good_pattern_is_used_as_typed(self):
        assert self._check(' {Surname} {First Name} ') == ('{Surname} {First Name}', '', (), 0)

    def test_an_empty_one_means_the_standard_names_and_is_no_problem(self):
        assert self._check('') == self._check('  ') == self._check(None) == ('', '', (), 0)

    def test_an_unknown_placeholder_falls_back(self):
        assert self._check('{Surname} {Hosue}') == ('', 'unknown', ('{Hosue}',), 0)

    @pytest.mark.parametrize('pattern', ['{Surname', 'Surname}', '{Surname} {First Name', '{{row}}'])
    def test_a_bracket_without_its_partner_falls_back(self, pattern):
        assert self._check(pattern).problem == 'brackets'
        assert self._check(pattern, df=None).problem == 'brackets'

    @pytest.mark.parametrize('pattern', ['Camp', '{form}', '{Class}', '../', '{school} {year}'])
    def test_one_name_for_every_row_falls_back(self, pattern):
        if pattern == '../':                    # nothing left: each row is Row_<n>
            assert self._check(pattern) == ('../', '', (), 0)
        else:
            assert self._check(pattern) == ('', 'same', (), 0)

    def test_one_row_cannot_share_a_name(self):
        assert self._check('{form}', [1]) == ('{form}', '', (), 0)

    def test_some_rows_sharing_a_name_is_allowed_and_counted(self):
        assert self._check('{Surname}') == ('{Surname}', '', (), 1)

    def test_headings_wait_for_a_spreadsheet(self):
        assert self._check('{Anything}', df=None) == ('{Anything}', '', (), 0)


def test_a_raised_digit_does_not_hide_a_reserved_name():
    assert _name('COM\u00b9') == 'COM\u00b9_Row_2.pdf'      # Windows reserves this too


class TestRowsSharingAName:

    def test_counts_the_rows_that_would_need_a_number(self):
        assert rows_sharing_a_name(['a.pdf', 'b.pdf', 'c.pdf']) == 0
        assert rows_sharing_a_name(['a.pdf', 'A.PDF', 'b.pdf', 'a.pdf']) == 2
        assert rows_sharing_a_name([]) == 0

    def test_existing_files_keep_their_numbering_rule(self, tmp_path):
        first = tmp_path / 'Quill-Fixture Ada.pdf'
        first.write_bytes(b'kept')
        assert unique_output_path(str(first)) == str(tmp_path / 'Quill-Fixture Ada (1).pdf')


def test_the_module_logs_nothing():
    source = open(generation.__file__, encoding='utf-8').read()
    assert 'import logging' not in source
    start = source.index('# ── File name pattern')
    end = source.index('def unique_output_path')
    assert 'logger' not in source[start:end]
