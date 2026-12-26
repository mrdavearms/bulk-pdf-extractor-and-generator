"""Stream B: what one cell becomes in the PDF and in the file name.

B1  "None" / "N/A" print as text; in tick and dropdown columns they are blank
    unless the form really has that option
B2  a real Excel date cell prints DD/MM/YYYY in any field type
B6  a student called "Nan" is a student, not a blank

Forms are built in tmp_path. Invented people. No Tk.
"""
import pandas as pd
import pytest
from pypdf import PdfReader

import field_values
import generation
from models import PDFField
from tests._form_fixture import build_mixed_form, build_radio_form
from tests._headless import build_text_form, make_app

NAN = float('nan')
NA_WORDS = ['None', 'N/A', 'NA', 'null', 'n/a', 'nan', 'NaN', 'NULL', '#N/A', '<NA>']


def _field(name, ftype='Text', column=None, **extra):
    return PDFField(
        field_name=name, field_type=ftype, page=1, length=None,
        is_combed=False, combed_fields=[], rect=(0, 0, 10, 10),
        excel_column=column or name, **extra)


def _fill(pdf, out, fields, row):
    app = make_app()
    reader = PdfReader(str(pdf))
    try:
        ctx = {'_reader': reader, 'analyzed_fields': fields, 'pdf_fields': [],
               'combed_padding': False, 'combed_align': 'left'}
        warnings = app._generate_single_pdf(ctx, pd.Series(row), str(out))
    finally:
        reader.close()
    filled = PdfReader(str(out))
    try:
        values = {k: v.get('/V') for k, v in filled.get_fields().items()}
    finally:
        filled.close()
    return warnings, values


# ── B1: text fields ──────────────────────────────────────────────────────────

class TestNaWordsInTextFields:

    @pytest.mark.parametrize('word', NA_WORDS)
    def test_the_word_reaches_the_pdf(self, tmp_path, word):
        pdf = tmp_path / 'form.pdf'
        build_text_form(str(pdf), ['Medication', 'Surname'])
        warnings, values = _fill(
            pdf, tmp_path / 'out.pdf',
            [_field('Medication'), _field('Surname')],
            {'Medication': word, 'Surname': 'Quill-Fixture'})
        assert values['Medication'] == word
        assert warnings == []

    def test_a_blank_cell_is_still_blank(self, tmp_path):
        pdf = tmp_path / 'form.pdf'
        build_text_form(str(pdf), ['Medication', 'Surname'])
        _warnings, values = _fill(
            pdf, tmp_path / 'out.pdf',
            [_field('Medication'), _field('Surname')],
            {'Medication': NAN, 'Surname': 'Quill-Fixture'})
        assert values['Medication'] in (None, '')


# ── B1 / A3: tick and dropdown columns ───────────────────────────────────────

class TestNaWordsInTickAndChoiceColumns:

    @pytest.mark.parametrize('word', NA_WORDS + ['', '  ', NAN, None])
    def test_blank_for_a_field_without_that_option(self, word):
        assert field_values.is_blank_choice(word, ['Yes']) is True
        assert field_values.is_blank_choice(word, ['VIC', 'NSW']) is True

    @pytest.mark.parametrize('word', ['Yes', 'no', 'x', 'VIC', 'maybe', '0', 'Nancy', 'Nan Fixture'])
    def test_real_values_are_not_blank(self, word):
        assert field_values.is_blank_choice(word, ['Yes']) is False

    def test_not_blank_when_the_form_really_has_that_option(self):
        assert field_values.is_blank_choice('n/a', ['Yes', 'No', 'N/A']) is False
        assert field_values.is_blank_choice('None', ['None', 'Extra time']) is False
        assert field_values.is_blank_choice('NA', ['Extra time']) is True

    @pytest.mark.parametrize('word', NA_WORDS)
    def test_no_warning_and_nothing_written(self, tmp_path, word):
        pdf = tmp_path / 'form.pdf'
        build_mixed_form(str(pdf))
        fields = [
            _field('Student_Name'),
            _field('Approved', 'CheckBox', on_states=['Yes']),
            _field('State', 'ComboBox', options=['VIC', 'NSW', 'QLD', 'WA']),
            _field('Subject', 'ListBox', options=['Maths', 'English', 'Science']),
        ]
        warnings, values = _fill(pdf, tmp_path / 'out.pdf', fields, {
            'Student_Name': 'Ada Quill-Fixture', 'Approved': word,
            'State': word, 'Subject': word})
        assert warnings == []
        assert values['Approved'] in (None, 'Off', '/Off')
        assert values['State'] in (None, '')
        assert values['Subject'] in (None, '', [])

    def test_radio_group_with_no_such_option_is_left_alone(self, tmp_path):
        pdf = tmp_path / 'radio.pdf'
        build_radio_form(str(pdf))
        fields = [_field('Gender', 'RadioButton', on_states=['Male', 'Female'])]
        warnings, values = _fill(pdf, tmp_path / 'out.pdf', fields, {'Gender': 'N/A'})
        assert [w for w in warnings if 'tick' in w] == []
        assert values['Gender'] in (None, 'Off', '/Off')

    def test_dropdown_whose_real_option_is_none_gets_it(self, tmp_path):
        import fitz
        pdf = tmp_path / 'form.pdf'
        doc = fitz.open()
        page = doc.new_page(width=300, height=200)
        w = fitz.Widget()
        w.field_name = 'Provision'
        w.field_type = fitz.PDF_WIDGET_TYPE_COMBOBOX
        w.rect = fitz.Rect(50, 50, 250, 70)
        w.choice_values = ['None', 'Extra time']
        page.add_widget(w)
        doc.save(str(pdf))
        doc.close()
        fields = [_field('Provision', 'ComboBox', options=['None', 'Extra time'])]
        warnings, values = _fill(pdf, tmp_path / 'out.pdf', fields, {'Provision': 'none'})
        assert warnings == []
        assert values['Provision'] == 'None'

    def test_a_wrong_value_still_warns(self, tmp_path):
        pdf = tmp_path / 'form.pdf'
        build_mixed_form(str(pdf))
        fields = [_field('Approved', 'CheckBox', on_states=['Yes']),
                  _field('State', 'ComboBox', options=['VIC', 'NSW'])]
        warnings, _values = _fill(pdf, tmp_path / 'out.pdf', fields,
                                  {'Approved': 'maybe', 'State': 'Victoria'})
        assert len(warnings) == 2


# ── B2: date cells in fields that are not typed as dates ─────────────────────

class TestDateCellsInAnyField:

    @pytest.mark.parametrize('data_type', ['text', 'number', 'date'])
    def test_a_date_cell_prints_as_an_australian_date(self, data_type):
        value = generation.format_value_tab3('2008-04-21 00:00:00', data_type=data_type)
        assert value == '21/04/2008'

    def test_default_type_is_covered_too(self):
        assert generation.format_value_tab3(' 2010-12-01 00:00:00 ') == '01/12/2010'

    @pytest.mark.parametrize('cell', [
        '39559', '39559.0', '21', '4', '2008',          # serials and split day/month/year boxes
        '2008-04-21', '2008-04-21 09:30:00',            # typed text, or a real time of day
        '2008-04-21 00:00:00.5', '2008-04-21T00:00:00',
        'Seen 2008-04-21 00:00:00', '2008-13-45 00:00:00',
        '21/04/2008', '00123',
    ])
    @pytest.mark.parametrize('data_type', ['text', 'number'])
    def test_nothing_else_is_converted_outside_date_fields(self, cell, data_type):
        expected = '39559' if (cell, data_type) == ('39559.0', 'number') else cell
        assert generation.format_value_tab3(cell, data_type=data_type) == expected

    def test_the_pdf_gets_the_date_in_a_plain_text_field(self, tmp_path):
        pdf = tmp_path / 'form.pdf'
        build_text_form(str(pdf), ['Assessed_On', 'DOB_Day'])
        fields = [_field('Assessed_On'), _field('DOB_Day')]
        assert all(f.data_type == 'text' for f in fields)
        warnings, values = _fill(pdf, tmp_path / 'out.pdf', fields,
                                 {'Assessed_On': '2008-04-21 00:00:00', 'DOB_Day': '21'})
        assert values == {'Assessed_On': '21/04/2008', 'DOB_Day': '21'}
        assert warnings == []

    def test_fields_filled_by_name_alone_get_it_too(self, tmp_path):
        pdf = tmp_path / 'form.pdf'
        build_text_form(str(pdf), ['Assessed'])
        app = make_app()
        reader = PdfReader(str(pdf))
        try:
            ctx = {'_reader': reader, 'analyzed_fields': [], 'pdf_fields': ['Assessed']}
            app._generate_single_pdf(ctx, pd.Series({'Assessed': '2008-04-21 00:00:00'}),
                                     str(tmp_path / 'out.pdf'))
        finally:
            reader.close()
        filled = PdfReader(str(tmp_path / 'out.pdf'))
        try:
            assert filled.get_fields()['Assessed'].get('/V') == '21/04/2008'
        finally:
            filled.close()


# ── B6: "Nan" is a name ──────────────────────────────────────────────────────

CTX = {'template_name': 'Camp Form', 'school_name': '', 'school_year': ''}


class TestAStudentCalledNan:

    @pytest.mark.parametrize('name', ['Nan', 'nan', 'NAN', 'None', 'N/A', 'null'])
    def test_the_name_goes_in_the_file_name(self, name):
        surname = _field('Surname', column='Surname')
        row = pd.Series({'Surname': name, 'Year': '9'})
        parts, blank, filename = generation.build_output_name(CTX, row, 0, [surname])
        assert blank == []
        assert parts == [generation._safe(name)]
        assert filename == f'{generation._safe(name)}_Camp Form.pdf'

    @pytest.mark.parametrize('cell', [NAN, None, '', '   ', pd.NA])
    def test_a_real_blank_is_still_reported(self, cell):
        surname = _field('Surname', column='Surname')
        row = pd.Series({'Surname': cell, 'Year': '9'}, dtype=object)
        parts, blank, filename = generation.build_output_name(CTX, row, 4, [surname])
        assert blank == ['Surname']
        assert filename.startswith('Row_')

    def test_is_blank_is_about_real_blankness(self):
        import data_loading
        for blank in (NAN, None, '', '  ', pd.NA):
            assert data_loading.is_blank(blank) is True
        for present in ('Nan', 'nan', 'None', 'N/A', '0', 0, 'x'):
            assert data_loading.is_blank(present) is False

    def test_a_row_holding_only_the_name_nan_is_not_a_blank_row(self):
        import data_loading
        assert data_loading.row_is_blank(pd.Series(['nan', NAN], dtype=object)) is False
        assert data_loading.row_is_blank(pd.Series([NAN, '  '], dtype=object)) is True

    def test_the_name_reaches_the_pdf(self, tmp_path):
        pdf = tmp_path / 'form.pdf'
        build_text_form(str(pdf), ['First_Name'])
        _warnings, values = _fill(pdf, tmp_path / 'out.pdf',
                                  [_field('First_Name')], {'First_Name': 'nan'})
        assert values['First_Name'] == 'nan'


# ── Infinity is not a date ───────────────────────────────────────────────────

@pytest.mark.parametrize('word', ['inf', '-inf', 'Infinity', '1e999'])
@pytest.mark.parametrize('data_type', ['date', 'number', 'text'])
def test_infinity_prints_as_typed(word, data_type):
    """int(float('inf')) raises OverflowError, which stopped the whole check."""
    assert generation.format_value_tab3(word, data_type=data_type) == word


@pytest.mark.parametrize('data_type', ['date', 'number', 'text'])
def test_a_float_infinity_does_not_raise(data_type):
    assert generation.format_value_tab3(float('inf'), data_type=data_type) == 'inf'
