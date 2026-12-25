"""Stream B, B3: letters the form's font cannot draw.

pypdf stores the value correctly but draws "?" for letters outside the form
font's single-byte tables, and embeds no font. The app cannot fix the
drawing, so it must say so. These tests read the DRAWN text back with PyMuPDF
(the widget's appearance stream), not the stored value, and check that
generation.undrawable_chars agrees with what was drawn.

The forms here have text boxes only, so the PDF does not ask the viewer to
redraw fields and PyMuPDF shows what pypdf drew, as a print would.
"""
import logging

import fitz
import pandas as pd
import pytest
from pypdf import PdfReader

import generation
from models import PDFField
from tests._headless import build_text_form, make_app

# (value, draws correctly) as measured on the VCAA sample form and on the
# fixture form, pypdf 7.4.0.
MEASURED = [
    ('Ada Quill-Fixture', True),
    ('Zoë O’Brien-Fixture', True),          # curly apostrophe
    ('Łukasz Žižek-Fixture', True),         # central European table
    ('Şule Ğ-Fixture', True),               # Turkish table
    ('Ā ē ķ Fixture', True),                # Baltic table
    ('Mateo Núñez — “9A” €5', True),
    ('Nguyễn Thị Ánh', False),              # Vietnamese
    ('李小龙', False),                       # Chinese
    ('Ştefan Ğ ő', False),                  # letters from two tables at once
    ('Ωmega', False),
]


def _field(name, **extra):
    return PDFField(
        field_name=name, field_type='Text', page=1, length=None,
        is_combed=extra.pop('is_combed', False),
        combed_fields=extra.pop('combed_fields', []), rect=(0, 0, 10, 10),
        excel_column=name, **extra)


def _fill(pdf, out, fields, row):
    app = make_app()
    reader = PdfReader(str(pdf))
    try:
        ctx = {'_reader': reader, 'analyzed_fields': fields, 'pdf_fields': [],
               'combed_padding': False, 'combed_align': 'left'}
        return app._generate_single_pdf(ctx, pd.Series(row), str(out))
    finally:
        reader.close()


def _drawn(pdf):
    """{field name: (stored value, text PyMuPDF finds drawn in the box)}."""
    out = {}
    doc = fitz.open(str(pdf))
    try:
        for page in doc:
            for widget in page.widgets():
                box = fitz.Rect(widget.rect)
                out[widget.field_name] = (
                    widget.field_value, page.get_textbox(box).strip())
    finally:
        doc.close()
    return out


@pytest.fixture(autouse=True)
def _quiet_pypdf():
    """pypdf logs the cell value when it cannot encode it; keep test output clean."""
    logger = logging.getLogger('pypdf')
    before = logger.level
    logger.setLevel(logging.ERROR)
    yield
    logger.setLevel(before)


class TestTheRuleMatchesWhatIsDrawn:

    @pytest.mark.parametrize('value,draws', MEASURED)
    def test_drawn_text_agrees_with_the_rule(self, tmp_path, value, draws):
        pdf, out = tmp_path / 'form.pdf', tmp_path / 'out.pdf'
        build_text_form(str(pdf), ['Name'])
        warnings = _fill(pdf, out, [_field('Name')], {'Name': value})
        stored, drawn = _drawn(out)['Name']

        assert stored == value                      # the value itself is never damaged
        assert (drawn == value) is draws            # what a print would show
        assert (generation.undrawable_chars(value) == '') is draws
        assert generation.can_draw(value) is draws
        assert bool(warnings) is (not draws)
        if not draws:
            assert '?' in drawn

    def test_the_helper_names_each_letter_once_in_order(self):
        assert generation.undrawable_chars('Nguyễn Thị Ánh, Nguyễn') == 'ễị'
        assert generation.undrawable_chars('李小龙') == '李小龙'
        assert generation.undrawable_chars('') == ''
        assert generation.undrawable_chars('line one\nline two\ttab') == ''


class TestTheWarning:

    def test_it_names_the_field_and_says_what_to_do(self, tmp_path):
        pdf, out = tmp_path / 'form.pdf', tmp_path / 'out.pdf'
        build_text_form(str(pdf), ['First_Name', 'Surname'])
        warnings = _fill(pdf, out, [_field('First_Name'), _field('Surname')],
                         {'First_Name': 'Ánh', 'Surname': 'Nguyễn'})
        assert len(warnings) == 1
        warning = warnings[0]
        assert warning.startswith('Surname: ')
        assert 'stored correctly' in warning
        assert 'may print as "?"' in warning
        assert 'check this PDF' in warning
        assert 'ễ' in warning

    def test_no_warning_for_values_that_draw(self, tmp_path):
        pdf, out = tmp_path / 'form.pdf', tmp_path / 'out.pdf'
        build_text_form(str(pdf), ['First_Name', 'Surname'])
        warnings = _fill(pdf, out, [_field('First_Name'), _field('Surname')],
                         {'First_Name': 'Łukasz', 'Surname': 'O’Brien-Fixture'})
        assert warnings == []

    def test_fields_filled_by_name_alone_are_checked_too(self, tmp_path):
        pdf, out = tmp_path / 'form.pdf', tmp_path / 'out.pdf'
        build_text_form(str(pdf), ['Surname'])
        app = make_app()
        reader = PdfReader(str(pdf))
        try:
            ctx = {'_reader': reader, 'analyzed_fields': [], 'pdf_fields': ['Surname']}
            warnings = app._generate_single_pdf(
                ctx, pd.Series({'Surname': '李小龙'}), str(out))
        finally:
            reader.close()
        assert len(warnings) == 1 and warnings[0].startswith('Surname: ')
        assert _drawn(out)['Surname'] == ('李小龙', '???')

    def test_one_box_per_letter_is_judged_letter_by_letter(self, tmp_path):
        """Each box is drawn on its own, so letters from two tables both draw."""
        boxes = [f'Code[{i}]' for i in range(3)]
        pdf, out = tmp_path / 'form.pdf', tmp_path / 'out.pdf'
        build_text_form(str(pdf), boxes)
        comb = _field('Code', is_combed=True, combed_fields=boxes)

        warnings = _fill(pdf, out, [comb], {'Code': 'Şőa'})
        drawn = _drawn(out)
        assert [drawn[b][1] for b in boxes] == ['Ş', 'ő', 'a']
        assert warnings == []

        warnings = _fill(pdf, out, [comb], {'Code': 'aễb'})
        drawn = _drawn(out)
        assert [drawn[b][1] for b in boxes] == ['a', '?', 'b']
        assert len(warnings) == 1 and warnings[0].startswith('Code: ')

    def test_the_log_gets_no_cell_value(self, tmp_path):
        """The app's own logger must not receive the name (pypdf's is not ours)."""
        pdf, out = tmp_path / 'form.pdf', tmp_path / 'out.pdf'
        build_text_form(str(pdf), ['Surname'])
        app = make_app()
        records = []

        class _Capture(logging.Handler):
            def emit(self, record):
                records.append(record.getMessage())

        handler = _Capture()
        app.logger.addHandler(handler)
        app.logger.setLevel(logging.DEBUG)
        reader = PdfReader(str(pdf))
        try:
            ctx = {'_reader': reader, 'analyzed_fields': [_field('Surname')],
                   'pdf_fields': [], 'combed_padding': False, 'combed_align': 'left'}
            app._generate_single_pdf(ctx, pd.Series({'Surname': 'Nguyễn'}), str(out))
        finally:
            reader.close()
            app.logger.removeHandler(handler)
        assert records == []
