"""How the JSON files in this folder were made (run once, 25 December 2026).

They are what the v2.19 release writes to a teacher's disk, produced by
running the v2.19 code itself, not by hand:

    mkdir /tmp/v219 && git archive v2.19 | tar -x -C /tmp/v219
    venv/bin/python tests/fixtures/v2_19/_make_fixtures.py /tmp/v219

* settings.json  - v2.19 ``AppSettings.save_to_file`` with every field set.
* template.json  - v2.19 ``BulkPDFGenerator.save_template_config`` (the Save
  Template button) for a generated seven-field form, driven without a window.

All names, the school and the paths are invented. tests/test_saved_files.py
asserts every value in both files, so do not regenerate them from newer code:
their point is that files saved by v2.19 keep loading.
"""
import json
import os
import sys
import tempfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))


def build_form(path):
    import fitz
    doc = fitz.open()
    page = doc.new_page(width=420, height=500)
    y = 40

    def add(name, ftype, **extra):
        nonlocal y
        w = fitz.Widget()
        w.field_name = name
        w.field_type = ftype
        w.rect = fitz.Rect(150, y, 150 + extra.pop('width', 200), y + 20)
        for k, v in extra.items():
            setattr(w, k, v)
        page.add_widget(w)
        y += 45

    add('Surname', fitz.PDF_WIDGET_TYPE_TEXT)
    add('Student_ID', fitz.PDF_WIDGET_TYPE_TEXT)
    add('Date_of_Birth', fitz.PDF_WIDGET_TYPE_TEXT)
    add('Year_Level', fitz.PDF_WIDGET_TYPE_TEXT, width=40)
    add('Approved', fitz.PDF_WIDGET_TYPE_CHECKBOX, width=20)
    add('State', fitz.PDF_WIDGET_TYPE_COMBOBOX, choice_values=['VIC', 'NSW', 'QLD', 'WA'])
    add('Code', fitz.PDF_WIDGET_TYPE_TEXT, width=120, text_maxlen=6,
        field_flags=fitz.PDF_TX_FIELD_IS_COMB)
    doc.save(path)
    doc.close()


class _Var:
    def __init__(self, value):
        self._value = value

    def get(self):
        return self._value


def main(v219_dir):
    sys.path.insert(0, v219_dir)
    import models
    import pdf_generator as pg
    from pdf_analyzer import PDFAnalyzer
    assert os.path.dirname(os.path.abspath(models.__file__)) == os.path.abspath(v219_dir)
    assert os.path.dirname(os.path.abspath(pg.__file__)) == os.path.abspath(v219_dir)

    # settings.json
    models.AppSettings(
        templates_directory='C:/Users/teacher/Documents/BulkPDFGenerator/templates',
        combed_field_padding=True,
        combed_field_align='right',
        school_name='Fixture Valley College',
        school_year='2026',
        last_update_check='2026-12-01',
    ).save_to_file(os.path.join(HERE, 'settings.json'))

    # template.json, through the app's own Save Template code
    with tempfile.TemporaryDirectory() as tmp:
        pdf = os.path.join(tmp, 'form.pdf')
        build_form(pdf)
        with PDFAnalyzer(pdf) as analyzer:
            fields = analyzer.analyze_fields()
    by_name = {f.field_name: f for f in fields}
    by_name['Surname'].is_critical = True
    by_name['Student_ID'].is_critical = True
    by_name['Date_of_Birth'].data_type = 'date'
    by_name['Year_Level'].data_type = 'number'
    by_name['Surname'].excel_column = 'Family Name'
    by_name['Student_ID'].excel_column = 'Student ID'
    by_name['Date_of_Birth'].excel_column = 'Date of Birth'
    by_name['Year_Level'].excel_column = 'Year Level'
    by_name['Approved'].excel_column = 'Approved'
    by_name['State'].excel_column = 'State'
    # 'Code' is left unmapped on purpose.

    with tempfile.TemporaryDirectory() as templates_dir:
        app = pg.BulkPDFGenerator.__new__(pg.BulkPDFGenerator)
        app.analyzed_fields = fields
        app.template_name_var = _Var('Sample Exam Form 2026')
        app.pdf_template_path = _Var('C:/Users/teacher/Forms/Sample Exam Form.pdf')
        app.settings = models.AppSettings(templates_directory=templates_dir)
        app.populate_recent_templates = lambda: None
        with mock.patch.object(pg, 'messagebox') as boxes:
            app.save_template_config()
        assert not boxes.showerror.called, boxes.showerror.call_args
        saved = os.path.join(templates_dir, 'Sample Exam Form 2026.json')
        with open(saved, encoding='utf-8') as f:
            text = f.read()
    json.loads(text)
    with open(os.path.join(HERE, 'template.json'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    print('wrote settings.json and template.json')


if __name__ == '__main__':
    main(sys.argv[1])
