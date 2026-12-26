"""The record list must follow the mapping.

A teacher loads a spreadsheet, sees "Missing: First name" on every row because
the field had no column, fixes the match on the Map Fields tab and comes back.
The rows used to keep saying "Missing" while the strip said they were ready.
"""
import pandas as pd

from models import PDFField
from tests._headless import make_app


class FakeTree:
    """Just enough of a Treeview to hold rows of values and tags."""

    def __init__(self):
        self.rows = {}

    def item(self, item_id, option=None, **changes):
        if changes:
            self.rows[item_id].update(changes)
            return None
        return self.rows[item_id][option]


def _field(name, column):
    return PDFField(field_name=name, field_type='Text', page=1, length=None,
                    is_combed=False, combed_fields=[], rect=(0, 0, 1, 1),
                    is_critical=True, excel_column=column)


def _app(first_name_column):
    app = make_app()
    app.df = pd.DataFrame({'Surname': ['Fixture', ''], 'Given': ['Testy', 'Sample']})
    app.analyzed_fields = [_field('surname', 'Surname'),
                           _field('First name', first_name_column)]
    app._preview_columns = list(app.analyzed_fields)
    app._row_marks = {}
    app.tree_tab3 = FakeTree()
    app.selected_rows = {}
    for n, idx in enumerate(app.df.index):
        item_id = f'I{n}'
        cells, missing = app._row_cells_tab3(app.df.loc[idx])
        status = app._row_status_text(missing, 'warning_row' if missing else None)
        app.tree_tab3.rows[item_id] = {
            'values': ('Yes', idx + 2) + tuple(cells) + (status,),
            'tags': ('odd', 'warning_row') if missing else ('odd',)}
        app.selected_rows[item_id] = {'index': idx, 'selected': True}
    return app


def test_a_row_stops_saying_missing_once_its_field_has_a_column():
    app = _app(first_name_column=None)
    assert app.tree_tab3.rows['I0']['values'][-1] == 'Check: blank First name'

    app.analyzed_fields[1].excel_column = 'Given'
    app._apply_row_marks_tab3()

    row = app.tree_tab3.rows['I0']
    assert row['values'][-1] == 'Ready'
    assert 'warning_row' not in row['tags']
    assert row['values'][3] == 'Testy', "the column shows the newly matched value"
    assert row['values'][0] == 'Yes', "the tick is kept"


def test_a_row_still_missing_a_value_keeps_saying_so():
    app = _app(first_name_column=None)
    app.analyzed_fields[1].excel_column = 'Given'
    app._apply_row_marks_tab3()

    row = app.tree_tab3.rows['I1']
    assert row['values'][-1] == 'Check: blank surname'
    assert 'warning_row' in row['tags']


def test_a_row_starts_saying_missing_when_its_match_is_removed():
    app = _app(first_name_column='Given')
    assert app.tree_tab3.rows['I0']['values'][-1] == 'Ready'

    app.analyzed_fields[1].excel_column = None
    app._apply_row_marks_tab3()

    row = app.tree_tab3.rows['I0']
    assert row['values'][-1] == 'Check: blank First name'
    assert 'warning_row' in row['tags']
