"""CombedFieldFiller: one character per box, and what happens when the text
does not fit. Truncation is data loss on a legal-name field, so the warning
the teacher sees is asserted word for word."""
import fitz
import pandas as pd
import pytest
from pypdf import PdfReader

from combed_filler import CombedFieldFiller
from models import PDFField
from tests._headless import make_app


def _boxes(name='Surname', count=5, **kw):
    """A comb made of `count` separate one-character PDF fields."""
    return PDFField(
        field_name=name, field_type='Text-Combed', page=1, length=count,
        is_combed=True, combed_fields=[f'{name}[{i}]' for i in range(count)],
        rect=(0, 0, 10, 10), **kw)


def _single_comb(name='Code', length=6, **kw):
    """One PDF field with the comb property (MaxLen boxes drawn by the viewer)."""
    return PDFField(
        field_name=name, field_type='Text-Combed', page=1, length=length,
        is_combed=True, combed_fields=[], rect=(0, 0, 10, 10), **kw)


def _plain(name='Notes'):
    return PDFField(
        field_name=name, field_type='Text', page=1, length=None,
        is_combed=False, combed_fields=[], rect=(0, 0, 10, 10))


class TestDefaults:

    def test_default_settings(self):
        filler = CombedFieldFiller()
        assert filler.padding is False
        assert filler.align == 'left'

    def test_settings_are_read(self):
        filler = CombedFieldFiller(settings={'padding': True, 'align': 'right'})
        assert filler.padding is True
        assert filler.align == 'right'


class TestFillField:

    def test_plain_field_is_passed_through_whole(self):
        assert CombedFieldFiller().fill_field(_plain(), '  a long note  ') == \
            {'Notes': '  a long note  '}

    def test_plain_field_value_becomes_a_string(self):
        assert CombedFieldFiller().fill_field(_plain(), 42) == {'Notes': '42'}

    def test_exact_fit_puts_one_character_in_each_box(self):
        assert CombedFieldFiller().fill_field(_boxes(count=4), 'Quil') == {
            'Surname[0]': 'Q', 'Surname[1]': 'u', 'Surname[2]': 'i', 'Surname[3]': 'l'}

    def test_short_text_leaves_the_remaining_boxes_empty(self):
        assert CombedFieldFiller().fill_field(_boxes(count=5), 'Ada') == {
            'Surname[0]': 'A', 'Surname[1]': 'd', 'Surname[2]': 'a',
            'Surname[3]': '', 'Surname[4]': ''}

    def test_surrounding_spaces_are_stripped_first(self):
        assert CombedFieldFiller().fill_field(_boxes(count=3), '  Ada ') == {
            'Surname[0]': 'A', 'Surname[1]': 'd', 'Surname[2]': 'a'}

    def test_long_text_is_cut_to_the_number_of_boxes(self):
        assert CombedFieldFiller().fill_field(_boxes(count=5), 'Quillfeather') == {
            'Surname[0]': 'Q', 'Surname[1]': 'u', 'Surname[2]': 'i',
            'Surname[3]': 'l', 'Surname[4]': 'l'}

    def test_box_count_wins_over_a_stale_length(self):
        field = _boxes(count=3)
        field.length = 10            # the boxes that exist are the real capacity
        assert CombedFieldFiller().fill_field(field, 'Quill') == {
            'Surname[0]': 'Q', 'Surname[1]': 'u', 'Surname[2]': 'i'}

    def test_right_align_pads_on_the_left(self):
        filler = CombedFieldFiller(settings={'align': 'right'})
        assert filler.fill_field(_boxes(count=5), '42') == {
            'Surname[0]': ' ', 'Surname[1]': ' ', 'Surname[2]': ' ',
            'Surname[3]': '4', 'Surname[4]': '2'}

    def test_padding_fills_the_remaining_boxes_with_spaces(self):
        filler = CombedFieldFiller(settings={'padding': True})
        assert filler.fill_field(_boxes(count=4), 'Ab') == {
            'Surname[0]': 'A', 'Surname[1]': 'b', 'Surname[2]': ' ', 'Surname[3]': ' '}

    def test_empty_text_clears_every_box(self):
        assert CombedFieldFiller().fill_field(_boxes(count=2), '') == {
            'Surname[0]': '', 'Surname[1]': ''}

    def test_non_ascii_characters_take_one_box_each(self):
        assert CombedFieldFiller().fill_field(_boxes(count=4), 'Núñe') == {
            'Surname[0]': 'N', 'Surname[1]': 'ú', 'Surname[2]': 'ñ', 'Surname[3]': 'e'}

    def test_single_field_comb_is_written_to_its_own_name(self):
        assert CombedFieldFiller().fill_field(_single_comb(length=6), ' AB12CD ') == \
            {'Code': 'AB12CD'}

    def test_single_field_comb_is_cut_to_its_length(self):
        assert CombedFieldFiller().fill_field(_single_comb(length=6), 'AB12CD99') == \
            {'Code': 'AB12CD'}

    def test_single_field_comb_without_a_length_is_not_cut(self):
        assert CombedFieldFiller().fill_field(_single_comb(length=None), 'AB12CD99') == \
            {'Code': 'AB12CD99'}

    def test_single_field_comb_ignores_align_and_padding(self):
        filler = CombedFieldFiller(settings={'align': 'right', 'padding': True})
        assert filler.fill_field(_single_comb(length=6), 'AB') == {'Code': 'AB'}


class TestValidateOverflow:

    def test_text_that_fits(self):
        assert CombedFieldFiller().validate_overflow(_boxes(count=5), ' Ada ') == {
            'is_valid': True, 'will_truncate': False, 'original_length': 3,
            'field_length': 5, 'truncated_text': None}

    def test_text_that_is_exactly_full(self):
        result = CombedFieldFiller().validate_overflow(_boxes(count=5), 'Quill')
        assert result['is_valid'] is True
        assert result['will_truncate'] is False

    def test_text_that_is_too_long(self):
        assert CombedFieldFiller().validate_overflow(_boxes(count=5), 'Quillfeather') == {
            'is_valid': False, 'will_truncate': True, 'original_length': 12,
            'field_length': 5, 'truncated_text': 'Quill'}

    def test_single_field_comb_uses_its_length(self):
        assert CombedFieldFiller().validate_overflow(_single_comb(length=6), 'AB12CD99') == {
            'is_valid': False, 'will_truncate': True, 'original_length': 8,
            'field_length': 6, 'truncated_text': 'AB12CD'}

    def test_plain_field_never_overflows(self):
        assert CombedFieldFiller().validate_overflow(_plain(), 'x' * 500) == {
            'is_valid': True, 'will_truncate': False, 'original_length': 500,
            'field_length': None, 'truncated_text': None}

    def test_the_warning_agrees_with_what_fill_field_writes(self):
        filler = CombedFieldFiller()
        field = _boxes(count=5)
        written = ''.join(filler.fill_field(field, 'Quillfeather').values())
        assert filler.validate_overflow(field, 'Quillfeather')['truncated_text'] == written


# ── The warning a teacher sees, through the app's generation code ────────────

def _generate(tmp_path, field, widget_names, value, **widget_extra):
    pdf = str(tmp_path / 'form.pdf')
    doc = fitz.open()
    page = doc.new_page(width=400, height=200)
    for i, name in enumerate(widget_names):
        w = fitz.Widget()
        w.field_name = name
        w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
        w.rect = fitz.Rect(20 + i * 30, 50, 20 + i * 30 + widget_extra.get('width', 25), 70)
        for k, v in widget_extra.items():
            if k != 'width':
                setattr(w, k, v)
        page.add_widget(w)
    doc.save(pdf)
    doc.close()

    field.excel_column = 'Value'
    out = str(tmp_path / 'out.pdf')
    reader = PdfReader(pdf)
    try:
        ctx = {'_reader': reader, 'analyzed_fields': [field], 'pdf_fields': [],
               'combed_padding': False, 'combed_align': 'left'}
        warnings = make_app()._generate_single_pdf(ctx, pd.Series({'Value': value}), out)
    finally:
        reader.close()
    written = PdfReader(out)
    try:
        values = {k: v.get('/V') for k, v in written.get_fields().items()}
    finally:
        written.close()
    return warnings, values


class TestTruncationWarningInGeneration:

    def test_multi_box_comb_warns_and_writes_the_cut_text(self, tmp_path):
        field = _boxes(count=5)
        warnings, values = _generate(
            tmp_path, field, field.combed_fields, 'Quillfeather')
        assert warnings == [
            "Surname: 'Quillfeather' is too long (12 characters, room for 5) "
            "— saved as 'Quill'"]
        assert [values[f'Surname[{i}]'] for i in range(5)] == list('Quill')

    def test_single_field_comb_warns_and_writes_the_cut_text(self, tmp_path):
        field = _single_comb(length=6)
        warnings, values = _generate(
            tmp_path, field, ['Code'], 'AB12CD99', width=150,
            text_maxlen=6, field_flags=fitz.PDF_TX_FIELD_IS_COMB)
        assert warnings == [
            "Code: 'AB12CD99' is too long (8 characters, room for 6) — saved as 'AB12CD'"]
        assert values['Code'] == 'AB12CD'

    def test_text_that_fits_gives_no_warning(self, tmp_path):
        field = _boxes(count=5)
        warnings, values = _generate(tmp_path, field, field.combed_fields, 'Ada')
        assert warnings == []
        assert [values[f'Surname[{i}]'] for i in range(5)] == ['A', 'd', 'a', '', '']

    @pytest.mark.parametrize('align,padding,expected', [
        ('right', False, [' ', ' ', ' ', '4', '2']),
        ('left', True, ['4', '2', ' ', ' ', ' ']),
    ])
    def test_align_and_padding_settings_reach_the_pdf(self, tmp_path, align, padding, expected):
        field = _boxes(count=5)
        pdf = str(tmp_path / 'form.pdf')
        doc = fitz.open()
        page = doc.new_page(width=400, height=200)
        for i, name in enumerate(field.combed_fields):
            w = fitz.Widget()
            w.field_name = name
            w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
            w.rect = fitz.Rect(20 + i * 30, 50, 45 + i * 30, 70)
            page.add_widget(w)
        doc.save(pdf)
        doc.close()
        field.excel_column = 'Value'
        out = str(tmp_path / 'out.pdf')
        reader = PdfReader(pdf)
        try:
            ctx = {'_reader': reader, 'analyzed_fields': [field], 'pdf_fields': [],
                   'combed_padding': padding, 'combed_align': align}
            make_app()._generate_single_pdf(ctx, pd.Series({'Value': '42'}), out)
        finally:
            reader.close()
        written = PdfReader(out)
        try:
            values = {k: v.get('/V') for k, v in written.get_fields().items()}
        finally:
            written.close()
        assert [values[n] for n in field.combed_fields] == expected
