# tests/_headless.py
"""Helpers for driving BulkPDFGenerator methods without a Tk window.

Linux CI has no display, so these build the app object with ``__new__`` (no
``__init__``, no Tk) and give it plain stand-ins for the few widgets a method
touches. The methods under test are the app's real ones.
"""
import logging
from unittest import mock

import fitz


class Var:
    """Stand-in for a tk.StringVar."""

    def __init__(self, value=''):
        self._value = value

    def get(self):
        return self._value

    def set(self, value):
        self._value = value


class ImmediateRoot:
    """Stand-in for the Tk root: after()/after_idle() run the callback at once."""

    def after(self, _delay, callback=None, *args):
        if callback is not None:
            callback(*args)

    def after_idle(self, callback, *args):
        callback(*args)


def make_app():
    """A BulkPDFGenerator with no window. Callers add the attributes they need."""
    from pdf_generator import BulkPDFGenerator
    app = BulkPDFGenerator.__new__(BulkPDFGenerator)
    app.root = ImmediateRoot()
    app.logger = logging.getLogger('bulk_pdf_generator.tests')
    app.logger.addHandler(logging.NullHandler())
    app.logger.propagate = False
    app._closing = False
    app.analyzed_fields = []
    app.pdf_fields = []
    app.df = None
    app.current_template = None
    app._analyzed_pdf_path = None
    app.pdf_template_path = Var()
    app.excel_file_path = Var()
    app.output_dir_path = Var()
    app.template_name_var = Var()
    return app


def build_seven_field_form(path):
    """The same form tests/fixtures/v2_19/_make_fixtures.py analysed."""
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


def build_text_form(path, field_names):
    """A one-page form with one plain text box per name."""
    doc = fitz.open()
    page = doc.new_page(width=420, height=60 + 30 * len(field_names))
    for i, name in enumerate(field_names):
        w = fitz.Widget()
        w.field_name = name
        w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
        w.rect = fitz.Rect(150, 30 + 30 * i, 350, 50 + 30 * i)
        page.add_widget(w)
    doc.save(path)
    doc.close()


def patched_messagebox():
    """Patch the app's message boxes so none can open; returns the patcher."""
    import pdf_generator
    return mock.patch.object(pdf_generator, 'messagebox')
